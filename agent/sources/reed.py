"""Reed.co.uk job search API (free key: https://www.reed.co.uk/developers/jobseeker)."""
from __future__ import annotations

import logging
import os
import time
from typing import Iterator

import requests

from ..classify import html_to_text
from . import Job

log = logging.getLogger(__name__)
SEARCH = "https://www.reed.co.uk/api/1.0/search"
DETAIL = "https://www.reed.co.uk/api/1.0/jobs/{id}"


def enabled() -> bool:
    return bool(os.getenv("REED_API_KEY"))


def _auth():
    return (os.environ["REED_API_KEY"], "")


def fetch(session: requests.Session, terms: list[str], pages: int = 3, where: str = "") -> Iterator[Job]:
    for term in terms:
        for page in range(pages):
            params = {"keywords": term, "resultsToTake": 100, "resultsToSkip": page * 100}
            if where:
                params["locationName"] = where
            r = session.get(SEARCH, params=params, auth=_auth(), timeout=30)
            if r.status_code in (401, 403):
                log.error("Reed rejected the API key (HTTP %s)", r.status_code)
                return
            r.raise_for_status()
            results = r.json().get("results", [])
            for j in results:
                sal = ""
                if j.get("minimumSalary"):
                    sal = f"£{int(j['minimumSalary']):,}" + (f" - £{int(j['maximumSalary']):,}" if j.get("maximumSalary") else "")
                yield Job(
                    source="reed",
                    source_id=str(j["jobId"]),
                    title=j.get("jobTitle", ""),
                    company=j.get("employerName", ""),
                    location=j.get("locationName", ""),
                    description=html_to_text(j.get("jobDescription", "")),
                    url=j.get("jobUrl", ""),
                    salary=sal,
                    contract="",
                    posted_at=j.get("date", ""),
                )
            if len(results) < 100:
                break
            time.sleep(0.5)


def full_description(session: requests.Session, source_id: str) -> tuple[str, str]:
    """Search results only carry a snippet; fetch the full text + contract type for one job."""
    r = session.get(DETAIL.format(id=source_id), auth=_auth(), timeout=30)
    r.raise_for_status()
    d = r.json()
    contract = " ".join(
        label for key, label in (("fullTime", "full time"), ("partTime", "part time"),
                                 ("contractType", d.get("contractType") or ""))
        if d.get(key)
    )
    return html_to_text(d.get("jobDescription", "")), contract
