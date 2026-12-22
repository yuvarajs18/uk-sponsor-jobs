"""SQLite store. Jobs are upserted every run; jobs that disappear from a source are marked closed."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,              -- source:source_id
    source TEXT, title TEXT, company TEXT, location TEXT, description TEXT,
    url TEXT, salary TEXT, contract TEXT, posted_at TEXT,
    category TEXT, categories TEXT, job_type TEXT,
    sponsor_name TEXT, sponsor_town TEXT, sponsor_routes TEXT, sponsor_rating TEXT,
    sponsorship_signal TEXT, emails TEXT,
    ai_summary TEXT, ai_skills TEXT, ai_seniority TEXT, ai_done INTEGER DEFAULT 0,
    first_seen TEXT, last_seen TEXT, active INTEGER DEFAULT 1, notified INTEGER DEFAULT 0,
    place TEXT, region TEXT, lat REAL, lon REAL, remote INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS jobs_cat ON jobs(category);
CREATE INDEX IF NOT EXISTS jobs_active ON jobs(active);
CREATE TABLE IF NOT EXISTS runs (
    started TEXT, finished TEXT, register_release TEXT, fetched INTEGER, matched INTEGER, new INTEGER, errors TEXT
);
"""

# Columns refreshed on every sighting (first_seen / notified / ai_* are kept).
_UPDATABLE = [
    "title", "company", "location", "description", "url", "salary", "contract", "posted_at",
    "category", "categories", "job_type", "sponsor_name", "sponsor_town", "sponsor_routes",
    "sponsor_rating", "sponsorship_signal", "emails", "place", "region", "lat", "lon", "remote",
]
_ADDED = {"place": "TEXT", "region": "TEXT", "lat": "REAL", "lon": "REAL", "remote": "INTEGER DEFAULT 0"}


def connect(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path)
    con.row_factory = sqlite3.Row
    con.executescript(SCHEMA)
    have = {r[1] for r in con.execute("PRAGMA table_info(jobs)")}
    for col, kind in _ADDED.items():  # databases created by older versions
        if col not in have:
            con.execute(f"ALTER TABLE jobs ADD COLUMN {col} {kind}")
    return con


_readers = __import__("threading").local()


def reader(path: Path) -> sqlite3.Connection:
    """A read-only connection for the web server, one per thread and reused.

    Read-only means a bug or a crafted request in the web app can never change or delete jobs;
    only the updater (which uses connect()) writes.
    """
    key = str(path)
    c = getattr(_readers, key, None)
    if c is None:
        if not path.exists():
            connect(path).close()  # first run: create the schema
        connect(path).close()      # bring older databases up to date once per thread
        c = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=15, check_same_thread=True)
        c.row_factory = sqlite3.Row
        setattr(_readers, key, c)
    return c


def upsert(con: sqlite3.Connection, row: dict, now: str) -> bool:
    """Insert or refresh one job. Returns True if it is new."""
    row = {k: (json.dumps(v) if isinstance(v, (list, set)) else v) for k, v in row.items()}
    exists = con.execute("SELECT 1 FROM jobs WHERE id=?", (row["id"],)).fetchone()
    if exists:
        sets = ", ".join(f"{c}=:{c}" for c in _UPDATABLE if c in row)
        con.execute(f"UPDATE jobs SET {sets}, last_seen=:now, active=1 WHERE id=:id", {**row, "now": now})
        return False
    row.update(first_seen=now, last_seen=now)
    cols = ", ".join(row)
    con.execute(f"INSERT INTO jobs ({cols}) VALUES ({', '.join(':' + c for c in row)})", row)
    return True


def close_missing(con: sqlite3.Connection, sources_ok: list[str], run_start: str) -> int:
    """Jobs from a source that ran cleanly but weren't seen this run have been taken down."""
    if not sources_ok:
        return 0
    q = f"UPDATE jobs SET active=0 WHERE active=1 AND last_seen < ? AND source IN ({','.join('?' * len(sources_ok))})"
    return con.execute(q, (run_start, *sources_ok)).rowcount
