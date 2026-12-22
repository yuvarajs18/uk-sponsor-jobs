"""Adzuna job search API (free key: https://developer.adzuna.com/)."""
from __future__ import annotations

import logging
import os
import time
from typing import Iterator

import requests

from ..classify import html_to_text
from . import Job

log = logging.getLogger(__name__)
API = "https://api.adzuna.com/v1/api/jobs/gb/search/{page}"


def enabled() -> bool:
    return bool(os.getenv("ADZUNA_APP_ID") and os.getenv("ADZUNA_APP_KEY"))


def fetch(session: requests.Session, terms: list[str], pages: int = 3, max_days_old: int = 30,
          where: str = "") -> Iterator[Job]:
    for term in terms:
        for page in range(1, pages + 1):
            params = {
                "app_id": os.environ["ADZUNA_APP_ID"],
                "app_key": os.environ["ADZUNA_APP_KEY"],
                "what": term,
                "results_per_page": 50,
                "max_days_old": max_days_old,
                "content-type": "application/json",
            }
            if where:
                params["where"] = where
            r = session.get(API.format(page=page), params=params, timeout=30)
            if r.status_code == 429:
                log.warning("Adzuna rate limit hit; stopping Adzuna for this run")
                return
            r.raise_for_status()
            results = r.json().get("results", [])
            for j in results:
                sal = ""
                if j.get("salary_min"):
                    sal = f"£{int(j['salary_min']):,}" + (f" - £{int(j['salary_max']):,}" if j.get("salary_max") else "")
                yield Job(
                    source="adzuna",
                    source_id=str(j["id"]),
                    title=j.get("title", ""),
                    company=(j.get("company") or {}).get("display_name", ""),
                    location=(j.get("location") or {}).get("display_name", ""),
                    description=html_to_text(j.get("description", "")),
                    url=j.get("redirect_url", ""),
                    salary=sal,
                    contract=" ".join(filter(None, [j.get("contract_type"), j.get("contract_time")])),
                    posted_at=j.get("created", ""),
                )
            if len(results) < 50:
                break
            time.sleep(1)  # be polite: free tier is rate-limited
