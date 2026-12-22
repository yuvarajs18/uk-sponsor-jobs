"""Company career boards hosted on Greenhouse, Lever and Ashby.

These publish open, key-less JSON feeds with full descriptions, so they are the
richest source. Boards come from config.toml and from `run.py discover`.
"""
from __future__ import annotations

import logging
from typing import Iterator

import requests

from ..classify import html_to_text
from . import Job, is_uk

log = logging.getLogger(__name__)

ENDPOINTS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true",
    "lever": "https://api.lever.co/v0/postings/{slug}?mode=json",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{slug}",
    # UK postings only; the list has no descriptions, see smartrecruiters_description()
    "smartrecruiters": "https://api.smartrecruiters.com/v1/companies/{slug}/postings?country=gb&limit=100",
    "workable": "https://apply.workable.com/api/v1/widget/accounts/{slug}?details=true",
}
SR_DETAIL = "https://api.smartrecruiters.com/v1/companies/{slug}/postings/{id}"


def _greenhouse(slug: str, company: str, data) -> Iterator[Job]:
    for j in data.get("jobs", []):
        yield Job(
            source="greenhouse", source_id=f"{slug}:{j['id']}", title=j.get("title", ""),
            company=company or j.get("company_name") or slug,
            location=(j.get("location") or {}).get("name", ""),
            description=html_to_text(j.get("content", "")), url=j.get("absolute_url", ""),
            posted_at=j.get("first_published") or j.get("updated_at", ""),
        )


def _lever(slug: str, company: str, data) -> Iterator[Job]:
    for j in data:
        cats = j.get("categories") or {}
        locs = [cats.get("location") or ""] + list(cats.get("allLocations") or [])
        body = "\n\n".join(filter(None, [j.get("descriptionPlain"), *(
            f"{l.get('text', '')}\n{html_to_text(l.get('content', ''))}" for l in j.get("lists") or []
        ), j.get("additionalPlain")]))
        yield Job(
            source="lever", source_id=f"{slug}:{j['id']}", title=j.get("text", ""),
            company=company or slug, location=", ".join(dict.fromkeys(filter(None, locs))),
            description=body, url=j.get("hostedUrl") or j.get("applyUrl", ""),
            contract=cats.get("commitment", ""), posted_at=str(j.get("createdAt", "")),
        )


def _ashby(slug: str, company: str, data) -> Iterator[Job]:
    for j in data.get("jobs", []):
        if not j.get("isListed", True):
            continue
        locs = [j.get("location") or ""] + [s.get("location", "") for s in j.get("secondaryLocations") or []]
        yield Job(
            source="ashby", source_id=f"{slug}:{j['id']}", title=j.get("title", ""),
            company=company or slug, location=", ".join(filter(None, locs)),
            description=j.get("descriptionPlain") or html_to_text(j.get("descriptionHtml", "")),
            url=j.get("jobUrl") or j.get("applyUrl", ""), contract=j.get("employmentType", ""),
            posted_at=j.get("publishedAt", ""),
        )


def _smartrecruiters(slug: str, company: str, data) -> Iterator[Job]:
    for j in data.get("content", []):
        loc = j.get("location") or {}
        yield Job(
            source="smartrecruiters", source_id=f"{slug}:{j['id']}", title=j.get("name", ""),
            company=company or (j.get("company") or {}).get("name") or slug,
            location=loc.get("fullLocation") or ", ".join(filter(None, [loc.get("city"), "United Kingdom"])),
            description="",  # filled in later for jobs we keep
            url=f"https://jobs.smartrecruiters.com/{slug}/{j['id']}",
            contract=" ".join(filter(None, [(j.get("typeOfEmployment") or {}).get("label"),
                                            (j.get("experienceLevel") or {}).get("label")])),
            posted_at=j.get("releasedDate", ""),
            lat=_num(loc.get("latitude")), lon=_num(loc.get("longitude")),
        )


def _workable(slug: str, company: str, data) -> Iterator[Job]:
    for j in data.get("jobs", []):
        locs = j.get("locations") or [{"city": j.get("city"), "country": j.get("country")}]
        loc = "; ".join(", ".join(filter(None, [l.get("city"), l.get("region"), l.get("country")])) for l in locs)
        if j.get("telecommuting"):
            loc += " (Remote)"
        yield Job(
            source="workable", source_id=f"{slug}:{j['shortcode']}", title=j.get("title", ""),
            company=company or data.get("name") or slug, location=loc,
            description=html_to_text(j.get("description", "")), url=j.get("url") or j.get("shortlink", ""),
            contract=j.get("employment_type", ""), posted_at=j.get("published_on", ""),
        )


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


PARSERS = {"greenhouse": _greenhouse, "lever": _lever, "ashby": _ashby,
           "smartrecruiters": _smartrecruiters, "workable": _workable}


def smartrecruiters_description(session: requests.Session, source_id: str) -> str:
    slug, jid = source_id.split(":", 1)
    r = session.get(SR_DETAIL.format(slug=slug, id=jid), timeout=30)
    r.raise_for_status()
    sections = (r.json().get("jobAd") or {}).get("sections") or {}
    order = ("jobDescription", "qualifications", "additionalInformation", "companyDescription")
    return "\n\n".join(html_to_text((sections.get(k) or {}).get("text", "")) for k in order if sections.get(k))


def fetch_board(session: requests.Session, platform: str, slug: str, company: str = "") -> list[Job]:
    r = session.get(ENDPOINTS[platform].format(slug=slug), timeout=30)
    r.raise_for_status()
    jobs = list(PARSERS[platform](slug, company, r.json()))
    return [j for j in jobs if is_uk(j.get("location", ""))]


NAME_ENDPOINTS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{slug}",
    "workable": "https://apply.workable.com/api/v1/widget/accounts/{slug}",
}


def board_name(session: requests.Session, platform: str, slug: str) -> str | None:
    """The employer name a board shows, where the platform publishes one."""
    try:
        if platform in NAME_ENDPOINTS:
            r = session.get(NAME_ENDPOINTS[platform].format(slug=slug), timeout=15)
            return (r.json().get("name") or None) if r.status_code == 200 else None
        if platform == "smartrecruiters":
            r = session.get(ENDPOINTS[platform].format(slug=slug), timeout=15)
            content = r.json().get("content") or [] if r.status_code == 200 else []
            return (content[0].get("company") or {}).get("name") if content else None
    except (requests.RequestException, ValueError, AttributeError):
        return None
    return None


def probe(session: requests.Session, platform: str, slug: str) -> int:
    """Number of open jobs on a board, or 0 if the board doesn't exist."""
    try:
        r = session.get(ENDPOINTS[platform].format(slug=slug), timeout=15)
        if r.status_code != 200 or "json" not in r.headers.get("content-type", ""):
            return 0  # missing board, or throttled (Workable answers 429 to unknown names)
        data = r.json()
        if platform == "smartrecruiters":
            return int(data.get("totalFound") or 0)
        return len(data if isinstance(data, list) else data.get("jobs", []))
    except (requests.RequestException, ValueError):
        return 0
