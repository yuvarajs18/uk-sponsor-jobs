"""Email digest of newly found jobs (SMTP, e.g. Gmail with an app password)."""
from __future__ import annotations

import html
import json
import logging
import os
import smtplib
import sqlite3
from collections import defaultdict
from email.message import EmailMessage

log = logging.getLogger(__name__)


def configured() -> bool:
    return all(os.getenv(k) for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD", "EMAIL_TO"))


def send_digest(con: sqlite3.Connection, only_categories: list[str] | None = None, max_jobs: int = 300, keep=None) -> int:
    if not configured():
        log.info("Email not configured (see .env.example); skipping digest")
        return 0
    rows = con.execute(
        "SELECT * FROM jobs WHERE active=1 AND notified=0 AND sponsorship_signal != 'Says NO sponsorship' "
        "ORDER BY category, job_type, first_seen DESC"
    ).fetchall()
    if only_categories:
        rows = [r for r in rows if r["category"] in only_categories]
    if keep:
        rows = [r for r in rows if keep(r)]
    if not rows:
        log.info("No new jobs to email")
        return 0
    rows = rows[:max_jobs]

    groups: dict[str, list[sqlite3.Row]] = defaultdict(list)
    for r in rows:
        groups[r["category"]].append(r)

    parts = [f"<h2>{len(rows)} new jobs at UK visa sponsors</h2>"]
    for cat, items in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        parts.append(f"<h3>{html.escape(cat)} ({len(items)})</h3><ul>")
        for r in items:
            emails = json.loads(r["emails"] or "[]")
            summary = r["ai_summary"] or (r["description"] or "")[:280] + "…"
            parts.append(
                "<li style='margin-bottom:12px'>"
                f"<b><a href='{html.escape(r['url'] or '')}'>{html.escape(r['title'])}</a></b>"
                f" — {html.escape(r['company'])} · {html.escape(r['location'] or '')}"
                f" · <i>{html.escape(r['job_type'])}</i>"
                + (f" · {html.escape(r['salary'])}" if r["salary"] else "")
                + f"<br><small>Sponsor: {html.escape(r['sponsor_name'])} ({html.escape(r['sponsor_routes'] or '')})"
                f" · Advert: {html.escape(r['sponsorship_signal'])}</small>"
                + (f"<br><small>Apply by email: {', '.join(html.escape(e) for e in emails)}</small>" if emails else "")
                + f"<br><small>{html.escape(summary)}</small></li>"
            )
        parts.append("</ul>")

    msg = EmailMessage()
    msg["Subject"] = f"[UK Sponsor Jobs] {len(rows)} new jobs"
    msg["From"] = os.getenv("EMAIL_FROM") or os.environ["SMTP_USER"]
    msg["To"] = os.environ["EMAIL_TO"]
    msg.set_content("Open this email in an HTML-capable client to see the job list.")
    msg.add_alternative("".join(parts), subtype="html")

    port = int(os.getenv("SMTP_PORT", "587"))
    with smtplib.SMTP(os.environ["SMTP_HOST"], port, timeout=60) as s:
        s.starttls()
        s.login(os.environ["SMTP_USER"], os.environ["SMTP_PASSWORD"])
        s.send_message(msg)

    con.executemany("UPDATE jobs SET notified=1 WHERE id=?", [(r["id"],) for r in rows])
    con.commit()
    log.info("Emailed digest with %d jobs to %s", len(rows), os.environ["EMAIL_TO"])
    return len(rows)
