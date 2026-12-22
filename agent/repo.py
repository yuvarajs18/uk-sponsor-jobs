"""Each person's data, wherever it lives: Supabase (when SUPABASE_URL is set) or the local SQLite
database (store.py). Profile, applications, saved searches, notifications, chats and visits all go
through here, always for the person userdata.current() names.

On Supabase every call carries that person's own sign-in token, so row-level security applies.
Only the updater (no token) uses the secret key, and then every query names the user explicitly.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from . import cloud, store, userdata


def _uid() -> str:
    uid = userdata.current()
    if not uid:
        raise ValueError("Not signed in")
    return uid


def _cloud() -> bool:
    return cloud.enabled()


def _rest(method, table, params=None, body=None, prefer=None):
    return cloud.rest(method, table, userdata.token(), params, body, prefer)


def _iso(v) -> str | None:
    """Timestamps as the jobs store them (UTC, seconds), so they compare as text."""
    if not v:
        return None
    try:
        return datetime.fromisoformat(str(v).replace("Z", "+00:00")).astimezone(timezone.utc).isoformat(timespec="seconds")
    except ValueError:
        return str(v)


# ---------------------------------------------------------------- profile
def profile_get() -> tuple[dict, str] | None:
    uid = userdata.current()
    if not uid:
        return None
    if _cloud():
        m = userdata.memo()
        if "profile" not in m:
            rows = _rest("GET", "profiles", {"select": "data,updated", "user_id": f"eq.{uid}"}).json()
            m["profile"] = (rows[0]["data"], rows[0]["updated"]) if rows else None
        return m["profile"]
    row = store.con().execute("SELECT data, updated FROM profiles WHERE user_id=?", (uid,)).fetchone()
    return (json.loads(row["data"]), row["updated"]) if row else None


def profile_put(data: dict, updated: str) -> None:
    uid = _uid()
    if _cloud():
        _rest("POST", "profiles", body={"user_id": uid, "data": data, "updated": updated},
              prefer="resolution=merge-duplicates,return=minimal")
        userdata.memo()["profile"] = (data, updated)
        return
    store.con().execute("INSERT OR REPLACE INTO profiles VALUES (?,?,?)", (uid, store.dumps(data), updated))


# ---------------------------------------------------------------- visits
def touch_visit() -> str | None:
    """Mark a visit (30+ minutes apart starts a new one). Returns when the previous visit began."""
    uid = _uid()
    if _cloud():
        return _iso(_rest("POST", "rpc/touch_visit", body={}).json())
    from . import auth
    return auth.touch_visit(uid)


# ---------------------------------------------------------------- applications
def apps_all() -> list[dict]:
    uid = userdata.current()
    if not uid:
        return []
    if _cloud():
        return [r["data"] for r in _rest("GET", "applications", {"select": "data", "user_id": f"eq.{uid}", "order": "updated.desc"}).json()]
    rows = store.con().execute("SELECT data FROM applications WHERE user_id=? ORDER BY updated DESC", (uid,))
    return [json.loads(r["data"]) for r in rows]


def app_get(job_id: str) -> dict | None:
    uid = _uid()
    if _cloud():
        rows = _rest("GET", "applications", {"select": "data", "user_id": f"eq.{uid}", "job_id": f"eq.{job_id}"}).json()
        return rows[0]["data"] if rows else None
    row = store.con().execute("SELECT data FROM applications WHERE user_id=? AND job_id=?", (uid, job_id)).fetchone()
    return json.loads(row["data"]) if row else None


def app_count() -> int:
    uid = _uid()
    if _cloud():
        r = _rest("GET", "applications", {"select": "job_id", "user_id": f"eq.{uid}", "limit": "1"}, prefer="count=exact")
        return int((r.headers.get("Content-Range") or "*/0").split("/")[-1] or 0)
    return store.con().execute("SELECT COUNT(*) FROM applications WHERE user_id=?", (uid,)).fetchone()[0]


def app_put(job_id: str, data: dict, stage: str, updated: str) -> None:
    uid = _uid()
    if _cloud():
        _rest("POST", "applications", body={"user_id": uid, "job_id": job_id, "data": data, "stage": stage, "updated": updated},
              prefer="resolution=merge-duplicates,return=minimal")
        return
    store.con().execute("INSERT OR REPLACE INTO applications VALUES (?,?,?,?,?)", (uid, job_id, store.dumps(data), stage, updated))


def app_delete(job_id: str) -> None:
    uid = _uid()
    if _cloud():
        _rest("DELETE", "applications", {"user_id": f"eq.{uid}", "job_id": f"eq.{job_id}"})
        return
    store.con().execute("DELETE FROM applications WHERE user_id=? AND job_id=?", (uid, job_id))


# ---------------------------------------------------------------- saved searches
def alerts_all() -> list[dict]:
    uid = userdata.current()
    if not uid:
        return []
    if _cloud():
        rows = _rest("GET", "alerts", {"select": "id,label,filters,created", "user_id": f"eq.{uid}", "order": "created"}).json()
        return [dict(r) for r in rows]
    rows = store.con().execute("SELECT * FROM alerts WHERE user_id=? ORDER BY created", (uid,))
    return [{"id": r["id"], "label": r["label"], "filters": json.loads(r["filters"]), "created": r["created"]} for r in rows]


def alert_add(a: dict) -> None:
    uid = _uid()
    if _cloud():
        _rest("POST", "alerts", body={**a, "user_id": uid}, prefer="return=minimal")
        return
    store.con().execute("INSERT INTO alerts VALUES (?,?,?,?,?)", (a["id"], uid, a["label"], store.dumps(a["filters"]), a["created"]))


def alert_delete(alert_id: str) -> bool:
    uid = _uid()
    if _cloud():
        return bool(_rest("DELETE", "alerts", {"user_id": f"eq.{uid}", "id": f"eq.{alert_id}"}, prefer="return=representation").json())
    return store.con().execute("DELETE FROM alerts WHERE id=? AND user_id=?", (alert_id, uid)).rowcount > 0


# ---------------------------------------------------------------- notifications
def notes_all(limit: int) -> list[dict]:
    uid = userdata.current()
    if not uid:
        return []
    if _cloud():
        rows = _rest("GET", "notifications", {"select": "data,read", "user_id": f"eq.{uid}", "order": "at.desc", "limit": str(limit)}).json()
        return [{**r["data"], "read": bool(r["read"])} for r in rows]
    rows = store.con().execute("SELECT data, read FROM notifications WHERE user_id=? ORDER BY at DESC LIMIT ?", (uid, limit))
    return [{**json.loads(r["data"]), "read": bool(r["read"])} for r in rows]


def notes_mark_read() -> None:
    uid = _uid()
    if _cloud():
        _rest("PATCH", "notifications", {"user_id": f"eq.{uid}", "read": "eq.false"}, body={"read": True}, prefer="return=minimal")
        return
    store.con().execute("UPDATE notifications SET read=1 WHERE user_id=?", (uid,))


def notes_add(items: list[dict], keep: int) -> None:
    """Updater only: add notifications for the current user and keep the newest `keep`."""
    uid = _uid()
    if _cloud():  # the database trims to the newest 60 itself
        _rest("POST", "notifications", body=[{"id": m["id"], "user_id": uid, "at": m["at"], "data": m, "read": False} for m in items],
              prefer="return=minimal")
        return
    with store.tx() as c:
        for m in items:
            c.execute("INSERT INTO notifications VALUES (?,?,?,?,0)", (m["id"], uid, m["at"], store.dumps(m)))
        c.execute("""DELETE FROM notifications WHERE user_id=? AND id NOT IN
                     (SELECT id FROM notifications WHERE user_id=? ORDER BY at DESC LIMIT ?)""", (uid, uid, keep))


# ---------------------------------------------------------------- chats
def chats_all(limit: int) -> list[dict]:
    uid = _uid()
    if _cloud():
        rows = _rest("GET", "chats", {"select": "id,title,data,updated", "user_id": f"eq.{uid}", "order": "updated.desc", "limit": str(limit)}).json()
        return [{"id": r["id"], "title": r["title"], "updated": r["updated"], **r["data"]} for r in rows]
    rows = store.con().execute("SELECT id, title, data, updated FROM chats WHERE user_id=? ORDER BY updated DESC LIMIT ?", (uid, limit))
    return [{"id": r["id"], "title": r["title"], "updated": r["updated"], **json.loads(r["data"])} for r in rows]


def chat_put(chat_id: str, title: str, data: dict, updated: float, keep: int) -> None:
    uid = _uid()
    if _cloud():  # the database keeps the newest 50 itself
        _rest("POST", "chats", body={"id": chat_id, "user_id": uid, "title": title, "data": data, "updated": updated},
              prefer="resolution=merge-duplicates,return=minimal")
        return
    with store.tx() as c:
        c.execute("INSERT OR REPLACE INTO chats VALUES (?,?,?,?,?)", (chat_id, uid, title, store.dumps(data), updated))
        c.execute("""DELETE FROM chats WHERE user_id=? AND id NOT IN
                     (SELECT id FROM chats WHERE user_id=? ORDER BY updated DESC LIMIT ?)""", (uid, uid, keep))


def chat_delete(chat_id: str) -> bool:
    uid = _uid()
    if _cloud():
        return bool(_rest("DELETE", "chats", {"user_id": f"eq.{uid}", "id": f"eq.{chat_id}"}, prefer="return=representation").json())
    return store.con().execute("DELETE FROM chats WHERE user_id=? AND id=?", (uid, chat_id)).rowcount > 0


# ---------------------------------------------------------------- everyone (updater)
def all_user_ids() -> list[str]:
    if _cloud():
        return [u["id"] for u in cloud.all_users()]
    return [r[0] for r in store.con().execute("SELECT id FROM users")]
