"""Supabase: sign-in (Supabase Auth), each person's data (Postgres with row-level security), and the
job snapshot the updater uploads (Storage). Used when SUPABASE_URL is set; otherwise the app keeps
everything on this computer (store.py) as before.

Settings (environment, or .env):
    SUPABASE_URL                 https://<project>.supabase.co
    SUPABASE_ANON_KEY            the public "anon" / publishable key (safe in the browser)
    SUPABASE_SERVICE_ROLE_KEY    the secret "service_role" key: server and updater only, never the browser

Each person's data is read and written with *their own* sign-in token, so the database's row-level
security decides what they can see, not only this code. The secret key is used only for: rate limits,
deleting an account, the updater's notifications, and the job snapshot.
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import tarfile
import threading
import time
from pathlib import Path

import requests

log = logging.getLogger(__name__)
TIMEOUT = 15
BUCKET = "snapshots"
_http = threading.local()


class CloudError(Exception):
    def __init__(self, message: str, status: int = 502):
        super().__init__(message)
        self.status = status


def enabled() -> bool:
    return bool(os.getenv("SUPABASE_URL"))


def url() -> str:
    return os.environ["SUPABASE_URL"].rstrip("/")


def anon_key() -> str:
    return os.getenv("SUPABASE_ANON_KEY") or os.getenv("SUPABASE_PUBLISHABLE_KEY") or ""


def service_key() -> str:
    k = os.getenv("SUPABASE_SERVICE_ROLE_KEY") or os.getenv("SUPABASE_SECRET_KEY") or ""
    if not k:
        raise CloudError("SUPABASE_SERVICE_ROLE_KEY isn’t set.", 500)
    return k


def public_config() -> dict:
    """What the browser needs to sign people in. The anon key is public by design."""
    return {"auth": "supabase", "url": url(), "key": anon_key()}


def _session() -> requests.Session:
    s = getattr(_http, "s", None)
    if s is None:
        s = _http.s = requests.Session()
    return s


def _headers(token: str | None, service: bool = False) -> dict:
    if service:
        k = service_key()
        h = {"apikey": k}
        if not k.startswith("sb_secret_"):  # new-style secret keys go in apikey only
            h["Authorization"] = f"Bearer {k}"
        return h
    return {"apikey": anon_key(), "Authorization": f"Bearer {token}"}


def _check(r: requests.Response, what: str) -> requests.Response:
    if r.status_code >= 400:
        try:
            msg = r.json()
        except ValueError:
            msg = r.text[:300]
        log.warning("Supabase %s failed: %s %s", what, r.status_code, msg)
        text = (msg.get("message") or msg.get("msg") or "") if isinstance(msg, dict) else ""
        if "limit reached" in text:
            raise ValueError("You’ve reached the limit for this. Remove some first.")
        raise CloudError("The database didn’t accept that. Please try again.", 502)
    return r


# ---------------------------------------------------------------- sign-in
_seen: dict[str, tuple[float, dict]] = {}
_seen_lock = threading.Lock()


def user_for(token: str | None) -> dict | None:
    """The person a Supabase access token belongs to, checked with Supabase (cached for a minute)."""
    if not token or len(token) > 4096:
        return None
    key = hashlib.sha256(token.encode()).hexdigest()
    t = time.time()
    with _seen_lock:
        hit = _seen.get(key)
        if hit and hit[0] > t:
            return hit[1]
    try:
        r = _session().get(f"{url()}/auth/v1/user", headers=_headers(token), timeout=TIMEOUT)
    except requests.RequestException as exc:
        log.warning("Couldn't reach Supabase Auth: %s", exc)
        raise CloudError("Can’t reach the sign-in service right now. Try again in a moment.", 503)
    if r.status_code != 200:
        return None
    u = r.json()
    meta = u.get("user_metadata") or {}
    user = {"id": u["id"], "email": u.get("email") or "", "name": str(meta.get("name") or "")[:200],
            "created": u.get("created_at") or ""}
    with _seen_lock:
        if len(_seen) > 5000:
            _seen.clear()
        _seen[key] = (t + 60, user)
    return user


def forget_token(token: str | None) -> None:
    if token:
        with _seen_lock:
            _seen.pop(hashlib.sha256(token.encode()).hexdigest(), None)


def update_name(token: str, name: str) -> None:
    r = _session().put(f"{url()}/auth/v1/user", headers=_headers(token), json={"data": {"name": name[:200]}}, timeout=TIMEOUT)
    if r.status_code < 400:
        forget_token(token)


def password_ok(email: str, password: str) -> bool:
    """Confirm a password before something irreversible (deleting the account)."""
    r = _session().post(f"{url()}/auth/v1/token", params={"grant_type": "password"},
                        headers={"apikey": anon_key()}, json={"email": email, "password": password}, timeout=TIMEOUT)
    return r.status_code == 200


def delete_user(user_id: str) -> None:
    """Delete the account; the database deletes all of its rows with it (ON DELETE CASCADE)."""
    _check(_session().delete(f"{url()}/auth/v1/admin/users/{user_id}", headers=_headers(None, True), timeout=TIMEOUT),
           "delete user")


def all_users() -> list[dict]:
    out, page = [], 1
    while True:
        r = _check(_session().get(f"{url()}/auth/v1/admin/users", params={"page": page, "per_page": 1000},
                                  headers=_headers(None, True), timeout=TIMEOUT), "list users")
        batch = r.json().get("users", [])
        out += [{"id": u["id"], "email": u.get("email") or ""} for u in batch]
        if len(batch) < 1000:
            return out
        page += 1


# ---------------------------------------------------------------- data (PostgREST)
def rest(method: str, table: str, token: str | None, params: dict | None = None, body=None,
         prefer: str | None = None) -> requests.Response:
    """One call to the database's REST API. With a token, row-level security applies; without one,
    the secret key is used (updater only) and callers must filter by user_id themselves."""
    h = _headers(token, service=token is None)
    if prefer:
        h["Prefer"] = prefer
    try:
        r = _session().request(method, f"{url()}/rest/v1/{table}", headers=h, params=params, json=body, timeout=TIMEOUT)
    except requests.RequestException as exc:
        log.warning("Couldn't reach Supabase: %s", exc)
        raise CloudError("Can’t reach the database right now. Try again in a moment.", 503)
    return _check(r, f"{method} {table}")


def rate_hit(key: str, limit: int, window_s: int) -> bool:
    try:
        r = rest("POST", "rpc/rate_hit", None, body={"p_key": key[:200], "p_limit": limit, "p_window_s": int(window_s)})
        return bool(r.json())
    except CloudError:
        return True  # if the limiter itself is down, don't lock everyone out


# ---------------------------------------------------------------- job snapshot (Storage)
SNAP_FILES = ("jobs.db", "places.json", "boards.json")


def _storage(method: str, path: str, **kw) -> requests.Response:
    return _session().request(method, f"{url()}/storage/v1/object/{BUCKET}/{path}", headers={**_headers(None, True), **kw.pop("headers", {})},
                              timeout=kw.pop("timeout", 120), **kw)


def push_snapshot(data_dir: Path) -> dict:
    """Upload the jobs, the latest sponsor register and the map's place names (updater, after each run)."""
    import sqlite3
    import tempfile
    buf = io.BytesIO()
    with tempfile.TemporaryDirectory() as tmp, tarfile.open(fileobj=buf, mode="w:gz") as tar:
        clean = Path(tmp) / "jobs.db"
        src = sqlite3.connect(data_dir / "jobs.db")
        try:
            src.execute("VACUUM INTO ?", (str(clean),))  # one consistent file, no WAL
        finally:
            src.close()
        tar.add(clean, arcname="jobs.db")
        for name in SNAP_FILES[1:]:
            if (data_dir / name).exists():
                tar.add(data_dir / name, arcname=name)
        regs = sorted((data_dir / "sponsors").glob("*.csv"))
        if regs:
            tar.add(regs[-1], arcname=f"sponsors/{regs[-1].name}")
    meta = {"version": str(int(time.time())), "bytes": buf.tell()}
    _check(_storage("POST", "data.tar.gz", data=buf.getvalue(),
                    headers={"Content-Type": "application/gzip", "x-upsert": "true"}), "upload snapshot")
    _check(_storage("POST", "meta.json", data=json.dumps(meta).encode(),
                    headers={"Content-Type": "application/json", "x-upsert": "true", "Cache-Control": "no-cache"}), "upload meta")
    log.info("Uploaded job snapshot %s (%.1f MB)", meta["version"], meta["bytes"] / 1e6)
    return meta


def remote_version() -> str | None:
    r = _storage("GET", "meta.json", timeout=TIMEOUT)
    if r.status_code in (400, 404):
        return None
    return _check(r, "read meta").json().get("version")


def pull_snapshot(dest: Path) -> str | None:
    """Download the latest snapshot into dest (made if missing). Returns its version, or None if there isn't one yet."""
    version = remote_version()
    if not version:
        return None
    r = _check(_storage("GET", "data.tar.gz"), "download snapshot")
    dest.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(r.content), mode="r:gz") as tar:
        tar.extractall(dest, filter="data")  # refuses absolute paths, "..", links outside dest
    return version


_snap = {"version": None, "checked": 0.0, "dir": None}
_snap_lock = threading.Lock()


def ensure_snapshot(check_every: float = 300) -> Path | None:
    """On the hosted site: keep a current copy of the jobs in /tmp, checking for a newer one every few minutes."""
    with _snap_lock:
        if time.time() - _snap["checked"] < check_every and _snap["dir"]:
            return _snap["dir"]
        _snap["checked"] = time.time()
        try:
            v = remote_version()
            if v and v != _snap["version"]:
                d = Path(os.getenv("SNAPSHOT_DIR", "/tmp")) / f"data-{v}"
                if not (d / "jobs.db").exists():
                    pull_snapshot(d)
                _snap.update(version=v, dir=d)
                log.info("Using job snapshot %s", v)
        except (requests.RequestException, CloudError, tarfile.TarError) as exc:
            log.warning("Couldn't refresh the job snapshot: %s", exc)
        return _snap["dir"]


# ---------------------------------------------------------------- moving local data to Supabase
def import_local(email: str) -> dict:
    """Copy one local account's profile, applications, saved searches, notifications and chats into the
    Supabase account with the same email (create it on the site first). Passwords can't be moved:
    Supabase stores its own. Rows that already exist there are kept as they are."""
    from . import store
    email = email.strip().lower()
    c = store.con()
    row = c.execute("SELECT id FROM users WHERE email=?", (email,)).fetchone()
    if not row:
        raise SystemExit(f"No local account for {email}.")
    local = row["id"]
    remote = next((u["id"] for u in all_users() if u["email"].lower() == email), None)
    if not remote:
        raise SystemExit(f"No Supabase account for {email} yet: sign up on the site first, then run this again.")
    out = {}

    def put(table, rows, conflict):
        if rows:
            rest("POST", table, None, body=rows, prefer="resolution=ignore-duplicates,return=minimal",
                 params={"on_conflict": conflict})
        out[table] = len(rows)

    loads = json.loads
    put("profiles", [{"user_id": remote, "data": loads(r["data"]), "updated": r["updated"]}
                     for r in c.execute("SELECT * FROM profiles WHERE user_id=?", (local,))], "user_id")
    put("applications", [{"user_id": remote, "job_id": r["job_id"], "data": loads(r["data"]), "stage": r["stage"], "updated": r["updated"]}
                         for r in c.execute("SELECT * FROM applications WHERE user_id=?", (local,))], "user_id,job_id")
    put("alerts", [{"id": r["id"], "user_id": remote, "label": r["label"], "filters": loads(r["filters"]), "created": r["created"]}
                   for r in c.execute("SELECT * FROM alerts WHERE user_id=?", (local,))], "id")
    put("notifications", [{"id": r["id"], "user_id": remote, "at": r["at"], "data": loads(r["data"]), "read": bool(r["read"])}
                          for r in c.execute("SELECT * FROM notifications WHERE user_id=? ORDER BY at DESC LIMIT 60", (local,))], "id")
    put("chats", [{"id": r["id"], "user_id": remote, "title": r["title"], "data": loads(r["data"]), "updated": r["updated"]}
                  for r in c.execute("SELECT * FROM chats WHERE user_id=? ORDER BY updated DESC LIMIT 50", (local,))], "user_id,id")
    return out
