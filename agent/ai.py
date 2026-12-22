"""Optional Claude enrichment: a short summary, skills, seniority, a better category,
the sponsorship stance, and any application email written in the ad.

Runs only on jobs not enriched yet, so each job is sent to the API once.
"""
from __future__ import annotations

import json
import logging
import sqlite3
from concurrent.futures import ThreadPoolExecutor

log = logging.getLogger(__name__)

MODEL = "claude-opus-5-5"

SYSTEM = (
    "You read UK job adverts for a job seeker who needs a Skilled Worker visa. "
    "Extract facts only from the advert text. Never invent an email address: "
    "apply_email is an address the advert explicitly says to send applications to, otherwise an empty string."
)


def _schema(categories: list[str]) -> dict:
    return {
        "type": "object",
        "properties": {
            "summary": {"type": "string", "description": "2-3 sentences: what the role does and what they want"},
            "skills": {"type": "array", "items": {"type": "string"}, "description": "up to 8 key skills/technologies"},
            "seniority": {"type": "string", "enum": ["Intern", "Graduate/Entry", "Junior", "Mid", "Senior", "Lead/Principal", "Manager+", "Unknown"]},
            "category": {"type": "string", "enum": categories},
            "job_type": {"type": "string", "enum": ["Internship", "Graduate", "Apprenticeship", "Full-time", "Contract", "Part-time"]},
            "sponsorship": {"type": "string", "enum": ["Says NO sponsorship", "Mentions sponsorship", "Not mentioned"]},
            "apply_email": {"type": "string"},
        },
        "required": ["summary", "skills", "seniority", "category", "job_type", "sponsorship", "apply_email"],
        "additionalProperties": False,
    }


def _enrich_one(client, row: sqlite3.Row, schema: dict) -> dict | None:
    import anthropic

    prompt = (
        f"Title: {row['title']}\nCompany: {row['company']}\nLocation: {row['location']}\n"
        f"Contract: {row['contract'] or 'n/a'}\n\nAdvert:\n{(row['description'] or '')[:12000]}"
    )
    try:
        resp = client.beta.messages.create(
            model=MODEL,
            max_tokens=2000,
            system=SYSTEM,
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": prompt}],
        )
    except anthropic.RateLimitError:
        log.warning("Rate limited on %s; will retry next run", row["id"])
        return None
    except anthropic.APIStatusError as exc:
        log.warning("Claude API error %s on %s: %s", exc.status_code, row["id"], exc.message)
        return None
    except anthropic.APIConnectionError as exc:
        log.warning("Could not reach Claude API: %s", exc)
        return None

    if resp.stop_reason != "end_turn":
        log.warning("Skipping %s: stop_reason=%s", row["id"], resp.stop_reason)
        return None
    text = next((b.text for b in resp.content if b.type == "text"), "")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def enrich(con: sqlite3.Connection, categories: list[str], limit: int = 200, workers: int = 4) -> int:
    try:
        import anthropic
        client = anthropic.Anthropic()
    except Exception as exc:  # SDK missing or no credentials
        log.warning("AI enrichment skipped: %s", exc)
        return 0

    rows = con.execute(
        "SELECT * FROM jobs WHERE active=1 AND ai_done=0 ORDER BY first_seen DESC LIMIT ?", (limit,)
    ).fetchall()
    if not rows:
        return 0
    schema = _schema(categories + ["Other"])
    log.info("Enriching %d jobs with Claude", len(rows))

    done = 0
    try:
        # One request first: with no credentials the SDK only fails when sending.
        first = _enrich_one(client, rows[0], schema)
    except TypeError as exc:
        log.warning("AI enrichment skipped: no Claude credentials (run `ant auth login` or set ANTHROPIC_API_KEY). %s", exc)
        return 0
    with ThreadPoolExecutor(workers) as pool:
        results = [first, *pool.map(lambda r: _enrich_one(client, r, schema), rows[1:])]
        for row, out in zip(rows, results):
            if not out:
                continue
            emails = json.loads(row["emails"] or "[]")
            if out["apply_email"] and out["apply_email"].lower() not in emails:
                # only keep it if it really appears in the advert text
                if out["apply_email"].lower() in (row["description"] or "").lower():
                    emails.insert(0, out["apply_email"].lower())
            con.execute(
                """UPDATE jobs SET ai_summary=?, ai_skills=?, ai_seniority=?, category=?, job_type=?,
                   sponsorship_signal=?, emails=?, ai_done=1 WHERE id=?""",
                (out["summary"], json.dumps(out["skills"]), out["seniority"], out["category"],
                 out["job_type"], out["sponsorship"], json.dumps(emails), row["id"]),
            )
            done += 1
    con.commit()
    return done
