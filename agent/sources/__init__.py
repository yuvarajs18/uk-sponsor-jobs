"""Job sources. Each source yields plain dicts with the keys in `Job`."""
from __future__ import annotations

import re
from typing import TypedDict


class Job(TypedDict, total=False):
    source: str
    source_id: str
    title: str
    company: str
    location: str
    description: str
    url: str          # page to read / apply on
    salary: str
    contract: str     # raw contract/employment type text from the source
    posted_at: str
    lat: float | None  # when the source gives coordinates
    lon: float | None


UK_PLACES = (
    "united kingdom", "uk", "england", "scotland", "wales", "northern ireland", "great britain",
    "london", "manchester", "birmingham", "edinburgh", "glasgow", "leeds", "bristol", "cambridge",
    "oxford", "belfast", "cardiff", "liverpool", "newcastle", "sheffield", "nottingham", "reading",
    "brighton", "southampton", "milton keynes", "leicester", "aberdeen", "dundee", "coventry",
    "bath", "exeter", "guildford", "swindon", "slough", "watford", "remote - uk", "remote uk",
)


_UK_RE = re.compile(r"\b(" + "|".join(re.escape(p) for p in UK_PLACES) + r")\b", re.I)


# Same-named places elsewhere (Cambridge MA, London Ontario, New York...)
_NOT_UK_RE = re.compile(r"\b(usa|united states|massachusetts|ontario|canada|new york|, ma)\b", re.I)


def is_uk(location: str) -> bool:
    loc = location or ""
    if not _UK_RE.search(loc):
        return False
    # a multi-location string like "London, UK; Boston, USA" still counts as UK
    return not _NOT_UK_RE.search(loc) or bool(re.search(r"\b(uk|united kingdom|england|scotland|london)\b", loc, re.I) and not re.search(r"london,? ontario", loc, re.I))
