"""The app database: accounts, sessions and each person's own data, in one SQLite file.

data/app.db (override with APP_DB=/path/to/file.db, used by the tests).

- WAL mode, so reads never wait for writes and a crash can't leave a half-written file.
- Foreign keys with ON DELETE CASCADE, so deleting an account deletes everything that was theirs.
- Every query uses ? placeholders: no values are ever pasted into SQL text.
- backup() makes a consistent copy while the app is running (kept for 7 days).
The jobs themselves stay in data/jobs.db, which the updater owns.
"""
from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

log = logging.getLogger(__name__)
DATA = Path(__file__).resolve().parent.parent / "data"
BACKUPS = DATA / "backups"
_local = threading.local()
_init_lock = threading.Lock()
_ready: set[str] = set()

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL DEFAULT '',
    pw TEXT NOT NULL,
    created TEXT NOT NULL,
    last_seen TEXT,            -- start of the current visit
    prev_seen TEXT             -- start of the visit before, for "new since your last visit"
);
CREATE TABLE IF NOT EXISTS sessions (
    token TEXT PRIMARY KEY,    -- SHA-256 of the cookie value, never the value itself
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id);
CREATE TABLE IF NOT EXISTS profiles (
    user_id TEXT PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    data TEXT NOT NULL,        -- JSON: name, cv, visa, goal, extra_skills, skills
    updated TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS applications (
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    job_id TEXT NOT NULL,
    data TEXT NOT NULL,        -- JSON: title, company, url, place, stage, note, history
    stage TEXT NOT NULL,
    updated TEXT NOT NULL,
    PRIMARY KEY (user_id, job_id)
);
CREATE TABLE IF NOT EXISTS alerts (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    label TEXT NOT NULL,
    filters TEXT NOT NULL,     -- JSON
    created TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS alerts_user ON alerts(user_id);
CREATE TABLE IF NOT EXISTS notifications (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    at TEXT NOT NULL,
    data TEXT NOT NULL,        -- JSON: alert_id, title, body, filters, count, job_ids
    read INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS notes_user ON notifications(user_id, at);
CREATE TABLE IF NOT EXISTS chats (
    id TEXT NOT NULL,
    user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    data TEXT NOT NULL,        -- JSON: messages (with the job results shown) and the active filters
    updated REAL NOT NULL,     -- milliseconds, as the page counts them
    PRIMARY KEY (user_id, id)
);
CREATE INDEX IF NOT EXISTS chats_user ON chats(user_id, updated);
CREATE TABLE IF NOT EXISTS attempts (  -- rate limiting that survives restarts
    key TEXT NOT NULL,
    at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS attempts_key ON attempts(key, at);
"""


def path() -> Path:
    return Path(os.environ.get("APP_DB") or DATA / "app.db")


def con() -> sqlite3.Connection:
    """One connection per thread, created on first use."""
    p = str(path())
    c = getattr(_local, "con", None)
    if c is None or getattr(_local, "path", None) != p:
        Path(p).parent.mkdir(parents=True, exist_ok=True)
        c = sqlite3.connect(p, timeout=15, isolation_level=None)  # autocommit; use tx() for groups
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys = ON")
        c.execute("PRAGMA busy_timeout = 15000")
        with _init_lock:
            if p not in _ready:
                c.execute("PRAGMA journal_mode = WAL")
                c.executescript(SCHEMA)
                _ready.add(p)
        _local.con, _local.path = c, p
    return c


class tx:
    """with store.tx() as c: ...  - all-or-nothing writes."""

    def __enter__(self) -> sqlite3.Connection:
        self.c = con()
        self.c.execute("BEGIN IMMEDIATE")
        return self.c

    def __exit__(self, exc_type, *_):
        self.c.execute("ROLLBACK" if exc_type else "COMMIT")


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def dumps(o) -> str:
    return json.dumps(o, ensure_ascii=False, separators=(",", ":"))


# ---------------------------------------------------------------- rate limiting
def hit(key: str, limit: int, window_s: int) -> bool:
    """Record an attempt; False if `key` already had `limit` attempts in the window."""
    t = time.time()
    with tx() as c:
        c.execute("DELETE FROM attempts WHERE at < ?", (t - 86400,))
        n = c.execute("SELECT COUNT(*) FROM attempts WHERE key=? AND at > ?", (key, t - window_s)).fetchone()[0]
        if n >= limit:
            return False
        c.execute("INSERT INTO attempts VALUES (?, ?)", (key, t))
    return True


def clear_hits(key: str) -> None:
    con().execute("DELETE FROM attempts WHERE key=?", (key,))


# ---------------------------------------------------------------- backups
def backup(keep_days: int = 7) -> Path | None:
    """A consistent copy of the database, safe while the app runs. One per day."""
    if not path().exists():
        return None
    BACKUPS.mkdir(parents=True, exist_ok=True)
    dest = BACKUPS / f"app-{datetime.now():%Y-%m-%d}.db"
    if not dest.exists():
        out = sqlite3.connect(dest)
        try:
            con().backup(out)
        finally:
            out.close()
        log.info("Database backed up to %s", dest)
    cutoff = time.time() - keep_days * 86400
    for old in BACKUPS.glob("app-*.db"):
        if old.stat().st_mtime < cutoff:
            old.unlink()
    return dest


def migrate_old_accounts() -> int:
    """One-time move from the first version of accounts (data/accounts.db + data/users/<id>/*.json).

    Password hashes and sessions are copied as they are, so nobody has to sign in again. The old
    files are then archived in data/pre-accounts/. Safe to call on every start.
    """
    old = DATA / "accounts.db"
    if not old.exists():
        return 0
    src = sqlite3.connect(old)
    src.row_factory = sqlite3.Row
    try:
        users = src.execute("SELECT * FROM users").fetchall()
        sessions = src.execute("SELECT * FROM sessions").fetchall()
    finally:
        src.close()
    with tx() as c:
        for u in users:
            c.execute("INSERT OR IGNORE INTO users (id, email, name, pw, created) VALUES (?,?,?,?,?)",
                      (u["id"], u["email"], u["name"], u["pw"], u["created"]))
        for se in sessions:
            c.execute("INSERT OR IGNORE INTO sessions VALUES (?,?,?)", (se["token"], se["user_id"], se["expires"]))
    for u in users:
        d = DATA / "users" / u["id"]
        if d.is_dir():
            import_legacy(u["id"], d)
    archive = DATA / "pre-accounts"
    archive.mkdir(exist_ok=True)
    old.rename(archive / f"accounts-{int(time.time())}.db")
    if (DATA / "users").is_dir():
        (DATA / "users").rename(archive / f"users-{int(time.time())}")
    log.info("Moved %d account(s) into the app database", len(users))
    return len(users)


def import_legacy(user_id: str, folder: Path | None = None) -> list[str]:
    """Bring JSON files saved before this database (in data/, or an old per-account folder) into
    this account, then archive the files."""
    moved = []
    folder = folder or DATA
    files = {n: folder / n for n in ("profile.json", "tracker.json", "alerts.json", "notifications.json")}

    def read(n):
        try:
            return json.loads(files[n].read_text())
        except (FileNotFoundError, ValueError):
            return None

    with tx() as c:
        if (p := read("profile.json")):
            c.execute("INSERT OR REPLACE INTO profiles VALUES (?,?,?)", (user_id, dumps(p), now()))
            moved.append("profile")
        for e in (read("tracker.json") or {}).values():
            c.execute("INSERT OR REPLACE INTO applications VALUES (?,?,?,?,?)",
                      (user_id, e["id"], dumps(e), e.get("stage", "saved"), e.get("updated") or now()))
            moved.append("application")
        for a in read("alerts.json") or []:
            c.execute("INSERT OR IGNORE INTO alerts VALUES (?,?,?,?,?)",
                      (a["id"], user_id, a["label"], dumps(a["filters"]), a.get("created") or now()))
            moved.append("alert")
        for nt in read("notifications.json") or []:
            c.execute("INSERT OR IGNORE INTO notifications VALUES (?,?,?,?,?)",
                      (nt["id"], user_id, nt["at"], dumps(nt), int(bool(nt.get("read")))))
    if folder == DATA:
        archive = DATA / "pre-accounts"
        for f in files.values():
            if f.exists():
                archive.mkdir(exist_ok=True)
                f.rename(archive / f.name)
    return moved
