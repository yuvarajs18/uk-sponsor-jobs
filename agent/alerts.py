"""Saved searches ("notify me about these") and the notifications sent after each update.

After every update, new jobs are checked against each saved search. Matches are:
  - kept per account in the app database (store.py), shown under the bell,
  - shown as a macOS notification for scheduled runs (the 6-hourly update).
With no saved searches, you're told about all new jobs.
"""
from __future__ import annotations

import logging
import os
import subprocess
import sys
import uuid
from datetime import datetime, timezone

from . import repo, store, userdata
from .filters import Filters

log = logging.getLogger(__name__)
MAX_ALERTS = 30
KEEP_NOTES = 60
FILTER_KEYS = {"categories", "job_types", "locations", "keywords", "exclude", "hide_no_sponsorship", "near_km"}


def clean_filters(f: dict) -> dict:
    """Only known filter keys, sensible sizes. Anything else is dropped."""
    out = {}
    for k, v in (f or {}).items():
        if k not in FILTER_KEYS or not v:
            continue
        if k == "hide_no_sponsorship":
            out[k] = bool(v)
        elif k == "near_km":
            try:
                out[k] = max(0, min(int(v), 500))
            except (TypeError, ValueError):
                continue
        elif isinstance(v, list):
            out[k] = [str(x)[:60] for x in v[:20] if str(x).strip()]
    return {k: v for k, v in out.items() if v}


# ---------------------------------------------------------------- saved searches
def list_alerts() -> list[dict]:
    return repo.alerts_all()


def add_alert(filters: dict, label: str) -> tuple[dict, bool]:
    """Returns (alert, created). The same search isn't saved twice."""
    uid = userdata.current()
    if not uid:
        raise ValueError("Not signed in")
    clean = clean_filters(filters)
    for a in list_alerts():
        if a["filters"] == clean:
            return a, False
    if len(list_alerts()) >= MAX_ALERTS:
        raise ValueError(f"You can watch up to {MAX_ALERTS} searches. Remove one first.")
    a = {"id": uuid.uuid4().hex[:10], "label": str(label)[:120], "filters": clean, "created": store.now()}
    repo.alert_add(a)
    return a, True


def remove_alert(alert_id: str) -> bool:
    return repo.alert_delete(str(alert_id)[:40])


# ---------------------------------------------------------------- notifications
def list_notes() -> list[dict]:
    return repo.notes_all(KEEP_NOTES)


def mark_read() -> None:
    repo.notes_mark_read()


def desktop(title: str, body: str) -> None:
    """A macOS notification banner. Does nothing elsewhere."""
    if sys.platform != "darwin":
        return
    q = lambda s: s.replace("\\", "\\\\").replace('"', '\\"')  # noqa: E731
    try:
        subprocess.run(["osascript", "-e", f'display notification "{q(body)}" with title "{q(title)}" sound name "Glass"'],
                       timeout=10, check=False, capture_output=True)
    except (OSError, subprocess.SubprocessError) as exc:
        log.warning("Desktop notification failed: %s", exc)


def after_run(con, run_started: str, cfg: dict, cats: dict, describe, show_desktop: bool = False) -> list[dict]:
    """Check this run's new jobs against every account's saved searches."""
    new_rows = con.execute("SELECT * FROM jobs WHERE active=1 AND first_seen >= ?", (run_started,)).fetchall()
    users = repo.all_user_ids()
    made = []
    for uid in users:
        with userdata.as_user(uid):
            made += _after_run_one(new_rows, cfg, cats, show_desktop)
    return made


def _after_run_one(new_rows, cfg: dict, cats: dict, show_desktop: bool) -> list[dict]:
    alerts = list_alerts() or [{"id": "all", "label": "all jobs", "filters": {}}]
    made = []
    for a in alerts:
        try:
            flt = Filters.build(cfg, cats, use_config=False, **a["filters"])
        except SystemExit:  # a category that no longer exists
            continue
        rows = [r for r in new_rows if flt.match_row(r)]
        if not rows:
            continue
        companies = sorted({r["company"] for r in rows})
        n = len(rows)
        title = f"{n} new {a['label']}" if n != 1 else f"1 new job: {rows[0]['title']}"
        body = (f"At {', '.join(companies[:3])}{' and more' if len(companies) > 3 else ''}. "
                f"Open {os.getenv('SITE_URL') or 'http://127.0.0.1:8765'} to see them.")
        made.append({"id": uuid.uuid4().hex[:10], "at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                     "alert_id": a["id"], "title": title, "body": body, "filters": a["filters"], "count": n,
                     "job_ids": [r["id"] for r in rows[:50]], "read": False})
    if made:
        repo.notes_add(made, KEEP_NOTES)
        if show_desktop:
            if len(made) == 1:
                desktop(made[0]["title"], made[0]["body"])
            else:
                total = sum(m["count"] for m in made)
                desktop(f"{total} new jobs for your saved searches", "; ".join(m["title"] for m in made[:3]))
    log.info("Notifications: %d saved search(es) had new jobs", len(made))
    return made
