"""One update run: refresh sponsors -> fetch jobs -> keep sponsor jobs -> tag -> store -> enrich -> export -> email."""
from __future__ import annotations

import json
import logging
import tomllib
from datetime import datetime, timezone
import os
from pathlib import Path

import requests

from . import ai, classify, db, discover, export, geo, notify, sponsors
from .filters import Filters
from .sources import adzuna, ats, reed

log = logging.getLogger(__name__)
ROOT = Path(__file__).resolve().parent.parent
DATA = Path(os.getenv("DATA_DIR") or ROOT / "data")  # DATA_DIR: used by the cloud updater and tests
OUT = ROOT / "output"


def load_config() -> dict:
    with (ROOT / "config.toml").open("rb") as fh:
        return tomllib.load(fh)


def load_env(path: Path = ROOT / ".env") -> None:
    """Tiny .env loader so secrets stay out of config.toml."""
    import os
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def session() -> requests.Session:
    s = requests.Session()
    s.headers["User-Agent"] = "uk-sponsor-jobs-agent/1.0 (personal job search)"
    return s


def categories(cfg: dict) -> dict[str, list[str]]:
    return cfg.get("categories") or classify.DEFAULT_CATEGORIES


def _where(geocoder: "geo.Geocoder", job: dict, sponsor_town: str) -> dict:
    w = geocoder.locate(job.get("location", ""), sponsor_town)
    if job.get("lat") is not None and job.get("lon") is not None:  # source gave exact coordinates
        w["lat"], w["lon"] = job["lat"], job["lon"]
    return {"place": w["place"], "region": w["region"], "lat": w["lat"], "lon": w["lon"], "remote": int(w["remote"])}


def run_update(use_ai: bool = True, email: bool = True, use_config_filters: bool = True, desktop_notify: bool = False,
               **filter_overrides) -> dict:
    cfg = load_config()
    http = session()
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    con = db.connect(DATA / "jobs.db")
    errors: list[str] = []
    geocoder = geo.Geocoder(DATA / "places.json", http)

    register = sponsors.latest(DATA, http)
    register.add_aliases(cfg.get("aliases", {}))
    cats = categories(cfg)
    flt = Filters.build(cfg, cats, use_config=use_config_filters, **filter_overrides)
    terms = flt.search_terms(cfg["search"]["terms"], cats)
    where = flt.api_location()
    pages = cfg["search"].get("pages_per_term", 2)
    log.info("Filters: %s", flt.describe())
    if adzuna.enabled() or reed.enabled():
        log.info("Searching job sites for %d terms%s: %s", len(terms), f" in {where}" if where else "",
                 ", ".join(terms[:8]) + (" ..." if len(terms) > 8 else ""))

    # ---- collect --------------------------------------------------------
    def collect():
        if adzuna.enabled():
            yield "adzuna", lambda: adzuna.fetch(http, terms, pages, cfg["search"].get("max_days_old", 30), where)
        else:
            log.info("Adzuna disabled (no ADZUNA_APP_ID / ADZUNA_APP_KEY)")
        if reed.enabled():
            yield "reed", lambda: reed.fetch(http, terms, pages, where)
        else:
            log.info("Reed disabled (no REED_API_KEY)")
        boards = cfg.get("boards", []) + discover.load_boards(DATA / "boards.json")
        seen = set()
        for b in boards:
            key = (b["platform"], b["slug"])
            if key in seen:
                continue
            seen.add(key)
            yield f"{b['platform']}:{b['slug']}", (lambda b=b: ats.fetch_board(http, b["platform"], b["slug"], b.get("company", "")))

    fetched = matched = new = skipped = 0
    still_listed: list[str] = []  # every job id a career board returned, matching the filters or not
    sources_ok: set[str] = set()
    sources_failed: set[str] = set()
    for name, fn in collect():
        platform = name.split(":")[0]
        try:
            batch = list(fn())
        except Exception as exc:
            log.warning("Source %s failed: %s", name, exc)
            errors.append(f"{name}: {exc}")
            sources_failed.add(platform)
            continue
        sources_ok.add(platform)
        fetched += len(batch)
        still_listed += [f"{j['source']}:{j['source_id']}" for j in batch]
        for job in batch:
            if not flt.pre_match(job):  # location / keywords: before any further work
                skipped += 1
                continue
            sponsor = register.lookup(job.get("company", ""))
            if not sponsor:
                continue
            if flt.skilled_worker_only and not (
                sponsor.routes & {"Skilled Worker", "Global Business Mobility: Senior or Specialist Worker",
                                  "Global Business Mobility: Graduate Trainee", "Government Authorised Exchange"}
            ):
                continue
            # Decide from the title first, so unwanted jobs never cost a Reed detail request.
            # (Category comes only from the title; a "Full-time" title can still turn out
            # to be a contract / apprenticeship / part-time once the description is read.)
            cat, all_cats = classify.categorise(job["title"], "", cats)
            title_type = classify.job_type(job["title"], "", job.get("contract", ""))
            possible = {title_type} if title_type != "Full-time" else {"Full-time", "Apprenticeship", "Contract", "Part-time"}
            if (flt.categories and cat not in flt.categories) or (flt.job_types and not possible & set(flt.job_types)):
                skipped += 1
                continue
            if job["source"] == "smartrecruiters" and not job.get("description"):
                try:
                    job["description"] = ats.smartrecruiters_description(http, job["source_id"])
                except requests.RequestException:
                    pass
            if job["source"] == "reed" and cfg["search"].get("reed_full_descriptions", True):
                try:
                    job["description"], job["contract"] = reed.full_description(http, job["source_id"])
                except requests.RequestException:
                    pass
            desc = job.get("description", "")
            jtype = classify.job_type(job["title"], desc, job.get("contract", ""))
            signal = classify.sponsorship_signal(desc)
            if not flt.match(cat, jtype, signal):
                skipped += 1
                continue
            row = {
                "id": f"{job['source']}:{job['source_id']}",
                **{k: job.get(k, "") for k in ("source", "title", "company", "location", "description",
                                                "url", "salary", "contract", "posted_at")},
                "category": cat,
                "categories": all_cats,
                "job_type": jtype,
                "sponsor_name": sponsor.name,
                "sponsor_town": sponsor.town,
                "sponsor_routes": ", ".join(sorted(r for r in sponsor.routes if r)),
                "sponsor_rating": ", ".join(sorted(r for r in sponsor.ratings if r)),
                "sponsorship_signal": signal,
                "emails": classify.extract_emails(desc),
                **_where(geocoder, job, sponsor.town),
            }
            matched += 1
            new += db.upsert(con, row, started)
        con.commit()
    geocoder.save()

    # Career boards are complete feeds: a job missing from one has been taken down.
    # (Skip a platform if any of its boards failed, so one outage doesn't close everything.)
    complete = sorted((sources_ok - sources_failed) & set(ats.ENDPOINTS))
    # Jobs outside today's filters are still listed, so they aren't "closed".
    con.executemany("UPDATE jobs SET last_seen=? WHERE id=?", [(started, i) for i in still_listed])
    closed = db.close_missing(con, complete, started)
    # Keyword searches only show a slice of the market, so close those jobs by age instead.
    closed += con.execute(
        "UPDATE jobs SET active=0 WHERE active=1 AND source IN ('adzuna','reed') AND julianday(?) - julianday(last_seen) > ?",
        (started, cfg["search"].get("stale_after_days", 10)),
    ).rowcount
    con.commit()

    enriched = 0
    if use_ai and cfg.get("ai", {}).get("enabled", True):
        enriched = ai.enrich(con, list(cats), limit=cfg.get("ai", {}).get("max_jobs_per_run", 200))

    # Outputs show only jobs that match the current filters (older, wider runs stay in the DB).
    keep = flt.match_row if flt.active else None
    n_csv = export.to_csv(con, OUT / "jobs.csv", keep=keep)
    export.to_html(con, OUT / "jobs.html", register.release, keep=keep, filters_text=flt.describe())

    emailed = 0
    if email:
        try:
            emailed = notify.send_digest(con, cfg.get("email", {}).get("categories"), keep=keep)
        except Exception as exc:
            log.warning("Email failed: %s", exc)
            errors.append(f"email: {exc}")

    con.execute(
        "INSERT INTO runs VALUES (?,?,?,?,?,?,?)",
        (started, datetime.now(timezone.utc).isoformat(timespec="seconds"), register.release,
         fetched, matched, new, json.dumps(errors)),
    )
    con.commit()
    notified = 0
    try:
        from . import alerts, assistant
        notified = len(alerts.after_run(con, started, cfg, cats, assistant.describe, show_desktop=desktop_notify))
    except Exception as exc:  # notifications must never break an update
        log.warning("Notifications failed: %s", exc)
    summary = dict(register=register.release, sponsors=register.count, fetched=fetched, filtered_out=skipped,
                   at_sponsors=matched,
                   new=new, closed=closed, ai_enriched=enriched, open_jobs=n_csv, emailed=emailed, notified=notified,
                   errors=len(errors))
    log.info("Run complete: %s", summary)
    return summary
