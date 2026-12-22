"""Accounts: sign up, sign in, sessions. Standard library only; stored in the app database (store.py).

- Passwords are hashed with scrypt and a random salt; the password itself is never stored.
- A session is a random token in an HttpOnly cookie. Only its SHA-256 is stored, so a copy of
  the database can't be used to sign in. Signing in always issues a new token.
- Guessing is slowed down per email and per network address, and the limits survive restarts.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import time
import uuid

from . import store

SESSION_DAYS = 30
COOKIE = "sid"
EMAIL_RX = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,189}\.[^@\s]{2,63}$")
COMMON = {"password", "password1", "password123", "12345678", "123456789", "1234567890", "qwertyuiop",
          "qwerty123", "iloveyou", "11111111", "abc12345", "letmein1", "welcome1", "football", "baseball"}
_DUMMY = None  # a real hash to check against when the email doesn't exist, so timing gives nothing away


class AuthError(Exception):
    def __init__(self, message: str, field: str = "", status: int = 400):
        super().__init__(message)
        self.field, self.status = field, status


def _hash(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    h = hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32, maxmem=64 * 1024 * 1024)
    return f"scrypt${salt.hex()}${h.hex()}"


def _check(password: str, stored: str) -> bool:
    try:
        _, salt, _h = stored.split("$")
        return hmac.compare_digest(_hash(password, bytes.fromhex(salt)), stored)
    except ValueError:
        return False


def _public(row) -> dict:
    return {"id": row["id"], "email": row["email"], "name": row["name"], "created": row["created"]}


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _new_session(c, user_id: str) -> str:
    token = secrets.token_urlsafe(32)
    c.execute("INSERT INTO sessions VALUES (?,?,?)", (_token_hash(token), user_id, time.time() + SESSION_DAYS * 86400))
    c.execute("DELETE FROM sessions WHERE expires < ?", (time.time(),))
    return token


def _check_password_rules(password: str, email: str) -> None:
    if len(password or "") < 8:
        raise AuthError("Use at least 8 characters for your password.", "password")
    if len(password) > 200:
        raise AuthError("That password is too long. Use 200 characters or fewer.", "password")
    if password.lower() in COMMON or password.lower() == email or len(set(password)) < 4:
        raise AuthError("That password is too easy to guess. Try a short phrase instead.", "password")


def signup(email: str, password: str, name: str = "", ip: str = "") -> tuple[dict, str]:
    email = (email or "").strip().lower()
    name = re.sub(r"[\x00-\x1f\x7f]", "", (name or "").strip())[:80]
    if not EMAIL_RX.match(email):
        raise AuthError("Enter an email address like name@example.com.", "email")
    _check_password_rules(password, email)
    if not store.hit(f"signup:{ip}", 10, 3600):
        raise AuthError("Too many new accounts from this network. Try again in an hour.", "", 429)
    pw = _hash(password)
    with store.tx() as c:
        if c.execute("SELECT 1 FROM users WHERE email=?", (email,)).fetchone():
            raise AuthError("There’s already an account with this email. Sign in instead.", "email", 409)
        first = c.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0
        uid = uuid.uuid4().hex[:16]
        c.execute("INSERT INTO users (id, email, name, pw, created) VALUES (?,?,?,?,?)", (uid, email, name, pw, store.now()))
        token = _new_session(c, uid)
        user = _public(c.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone())
    if first:
        store.import_legacy(uid)  # the first account keeps what was saved before accounts existed
    return user, token


def login(email: str, password: str, ip: str = "") -> tuple[dict, str]:
    global _DUMMY
    email = (email or "").strip().lower()[:254]
    password = (password or "")[:200]
    if not store.hit(f"login-ip:{ip}", 30, 900):
        raise AuthError("Too many sign-in attempts from this network. Wait 15 minutes, then try again.", "", 429)
    if not store.hit(f"login:{email}", 5, 900):
        raise AuthError("Too many tries for this account. Wait 15 minutes, then try again.", "", 429)
    row = store.con().execute("SELECT * FROM users WHERE email=?", (email,)).fetchone()
    if row is None:
        _DUMMY = _DUMMY or _hash("not-a-real-password")
        _check(password, _DUMMY)  # same work either way
        raise AuthError("That email and password don’t match. Check them and try again.", "password", 401)
    if not _check(password, row["pw"]):
        raise AuthError("That email and password don’t match. Check them and try again.", "password", 401)
    store.clear_hits(f"login:{email}")
    with store.tx() as c:
        return _public(row), _new_session(c, row["id"])


def user_for(token: str | None) -> dict | None:
    if not token or len(token) > 100:
        return None
    row = store.con().execute("""SELECT u.* FROM sessions s JOIN users u ON u.id = s.user_id
                                 WHERE s.token=? AND s.expires > ?""", (_token_hash(token), time.time())).fetchone()
    return _public(row) if row else None


def logout(token: str | None) -> None:
    if token:
        store.con().execute("DELETE FROM sessions WHERE token=?", (_token_hash(token),))


def update_name(user_id: str, name: str) -> None:
    store.con().execute("UPDATE users SET name=? WHERE id=?", ((name or "").strip()[:80], user_id))


def touch_visit(user_id: str) -> str | None:
    """Mark a visit (a gap of 30+ minutes starts a new one). Returns when the previous visit began."""
    with store.tx() as c:
        row = c.execute("SELECT last_seen, prev_seen FROM users WHERE id=?", (user_id,)).fetchone()
        if row is None:
            return None
        last, now = row["last_seen"], store.now()
        from datetime import datetime
        if not last or (datetime.fromisoformat(now) - datetime.fromisoformat(last)).total_seconds() > 1800:
            c.execute("UPDATE users SET prev_seen=?, last_seen=? WHERE id=?", (last, now, user_id))
            return last
        c.execute("UPDATE users SET last_seen=? WHERE id=?", (now, user_id))
        return row["prev_seen"]


def set_password(email: str, password: str) -> None:
    """For whoever runs the server: reset a forgotten password (run.py reset-password EMAIL)."""
    email = (email or "").strip().lower()
    _check_password_rules(password, email)
    with store.tx() as c:
        row = c.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
        if not row:
            raise AuthError("No account with that email.", "email", 404)
        c.execute("UPDATE users SET pw=? WHERE id=?", (_hash(password), row["id"]))
        c.execute("DELETE FROM sessions WHERE user_id=?", (row["id"],))


def delete_account(user_id: str, password: str) -> None:
    row = store.con().execute("SELECT pw FROM users WHERE id=?", (user_id,)).fetchone()
    if not store.hit(f"delete:{user_id}", 5, 900):
        raise AuthError("Too many tries. Wait 15 minutes, then try again.", "", 429)
    if not row or not _check(password or "", row["pw"]):
        raise AuthError("That password isn’t right.", "password", 401)
    store.con().execute("DELETE FROM users WHERE id=?", (user_id,))  # cascades to everything of theirs


def list_users() -> list[dict]:
    return [dict(r) for r in store.con().execute("SELECT email, name, created FROM users ORDER BY created")]
