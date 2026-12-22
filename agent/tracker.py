"""Your applications: saved -> applied -> interview -> offer (or rejected), with dates and notes.

Stored per account in the app database (store.py). Follow-up nudges come from here: a job saved
days ago and not applied to, or an application with no reply after two weeks.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from . import repo, store, userdata

STAGES = ["saved", "applied", "interview", "offer", "rejected"]
MAX_ITEMS = 1000


def load() -> dict:
    return {e["id"]: e for e in repo.apps_all()}


def _clip(v, n: int) -> str:
    return str(v or "")[:n]


def set_stage(job: dict, stage: str, note: str | None = None) -> dict:
    """job needs id, title, company, url. stage '' removes it."""
    uid = userdata.current()
    if not uid:
        raise ValueError("Not signed in")
    jid = _clip(job.get("id"), 200)
    if stage and stage not in STAGES:
        raise ValueError(f"Unknown stage {stage}")
    if not stage:
        repo.app_delete(jid)
        return {}
    e = repo.app_get(jid)
    if e is None:
        if repo.app_count() >= MAX_ITEMS:
            raise ValueError("You’re tracking the maximum number of jobs. Remove some first.")
        e = {
            "id": jid, "title": _clip(job.get("title"), 300), "company": _clip(job.get("company"), 200),
            "url": _clip(job.get("url"), 2000), "place": _clip(job.get("place") or job.get("location"), 200), "history": []}
    if e.get("stage") != stage:
        e["stage"] = stage
        e["history"] = (e.get("history", []) + [{"stage": stage, "at": store.now()}])[-50:]
    if note is not None:
        e["note"] = _clip(note, 2000)
    e["updated"] = store.now()
    repo.app_put(jid, e, stage, e["updated"])
    return e


def nudges() -> list[str]:
    """Gentle reminders worth showing in the chat."""
    out = []
    now = datetime.now(timezone.utc)
    for e in load().values():
        since = now - datetime.fromisoformat(e["history"][-1]["at"]) if e.get("history") else timedelta(0)
        if e["stage"] == "saved" and since > timedelta(days=3):
            out.append(f"You saved **{e['title']}** at {e['company']} {since.days} days ago. Popular roles fill fast, so it's worth applying soon.")
        if e["stage"] == "applied" and since > timedelta(days=14):
            out.append(f"It's been {since.days} days since you applied to **{e['title']}** at {e['company']}. A short, polite follow-up email is fine now.")
    return out[:3]
