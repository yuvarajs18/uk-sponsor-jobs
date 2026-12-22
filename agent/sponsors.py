"""UK Home Office register of licensed sponsors (Worker and Temporary Worker routes).

The register is published on GOV.UK as a CSV that changes every working day.
The CSV link changes with each release, so we find it through the GOV.UK
content API instead of hard-coding it.
"""
from __future__ import annotations

import csv
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

import requests

log = logging.getLogger(__name__)

GOVUK_CONTENT_API = (
    "https://www.gov.uk/api/content/government/publications/"
    "register-of-licensed-sponsors-workers"
)

# Legal-form words: always dropped ("Monzo Bank Ltd" -> "monzo bank").
_LEGAL = {
    "limited", "ltd", "plc", "llp", "llc", "lp", "inc", "incorporated", "corp", "corporation",
    "company", "co", "the", "gmbh", "sa", "bv",
}
# Descriptive words that job ads often leave out ("Monzo Bank" -> "Monzo",
# "Wayve Technologies" -> "Wayve"). Matching without them is only trusted when
# exactly one sponsor has that short name.
_DESCRIPTIVE = {
    "uk", "gb", "europe", "emea", "group", "holdings", "international", "services", "service",
    "technology", "technologies", "tech", "payments", "bank", "labs", "lab", "worlds", "ai",
    "platform", "software", "solutions", "systems", "digital", "global", "operations", "trading",
    "enterprises", "ventures", "market", "com", "io",
}
_TRADING_AS = re.compile(r"\s+(?:t/a|trading as|t\\a)\s+", re.I)


def _words(name: str) -> list[str]:
    n = name.lower().replace("&", " and ")
    n = re.sub(r"\(.*?\)", " ", n)
    n = re.sub(r"[^a-z0-9 ]+", " ", n)
    return [w for w in n.split() if w not in _LEGAL]


def normalise(name: str) -> str:
    return " ".join(_words(name))


def loose(name: str) -> str:
    words = _words(name)
    core = [w for w in words if w not in _DESCRIPTIVE]
    return " ".join(core or words)


def name_keys(name: str) -> list[str]:
    """Strict aliases of a name (legal name + trading names)."""
    keys = []
    for part in _TRADING_AS.split(name):
        k = normalise(part)
        if k and k not in keys:
            keys.append(k)
    return keys


def loose_keys(name: str) -> list[str]:
    keys = []
    for part in _TRADING_AS.split(name):
        k = loose(part)
        if k and k not in keys:
            keys.append(k)
    return keys


@dataclass
class Sponsor:
    name: str
    town: str
    county: str
    ratings: set[str] = field(default_factory=set)
    routes: set[str] = field(default_factory=set)


def _squash(key: str) -> str:
    return key.replace(" ", "")


class SponsorRegister:
    """Name lookup over the register.

    Order of trust: config aliases -> exact legal name -> exact trading name ->
    looser forms ("Monzo" for "Monzo Bank Ltd", "ElevenLabs" for "Eleven Labs Ltd").
    The matched registered name is stored with every job so it can be checked.
    """

    def __init__(self, legal: dict, trading: dict, loose: dict, release: str):
        self.release = release
        self.legal: dict[str, Sponsor] = legal        # strict legal name
        self.trading: dict[str, Sponsor] = trading    # strict "t/a" name
        self.loose: dict[str, list[Sponsor]] = loose  # loose/squashed key -> candidates
        self.aliases: dict[str, Sponsor] = {}
        self.count = len({id(s) for s in legal.values()} | {id(s) for s in trading.values()})

    def add_aliases(self, aliases: dict[str, str]) -> None:
        """config.toml [aliases]: "Name in job ads" = "Exact registered name"."""
        by_name = {s.name.lower(): s for s in self.iter_unique()}
        for ad_name, reg_name in aliases.items():
            s = by_name.get(reg_name.lower())
            if s:
                self.aliases[normalise(ad_name)] = s
            else:
                log.warning("Alias target not in register: %r", reg_name)

    def lookup(self, company: str) -> Sponsor | None:
        if not company:
            return None
        strict = name_keys(company)
        for table in (self.aliases, self.legal, self.trading):
            for key in strict:
                if key in table:
                    return table[key]
        for key in loose_keys(company) + [_squash(k) for k in strict]:
            cands = self.loose.get(key) or self.loose.get(_squash(key))
            if not cands or len(key) < 3:
                continue
            if len(cands) == 1:
                return cands[0]
            # Several sponsors share the short name: keep those whose name starts with it
            # ("Palantir UK" / "Palantir Technologies UK", but not "UK Wise Group" for "Wise").
            first = key.split()[0]
            same_brand = [c for c in cands if normalise(c.name).startswith(first)]
            if same_brand:
                same_brand.sort(key=lambda c: "Skilled Worker" not in c.routes)
                return same_brand[0]
        return None

    def iter_unique(self):
        return iter(self.legal.values())


def download_latest(data_dir: Path, session: requests.Session) -> Path:
    """Download today's register CSV if we don't already have it. Returns its path."""
    meta = session.get(GOVUK_CONTENT_API, timeout=30)
    meta.raise_for_status()
    attachments = meta.json()["details"].get("attachments", [])
    csv_att = next(
        (a for a in attachments if a.get("content_type") == "text/csv"), None
    )
    if not csv_att:
        raise RuntimeError("No CSV attachment found on the GOV.UK sponsor register page")

    url = csv_att["url"]
    target = data_dir / "sponsors" / url.rsplit("/", 1)[-1]
    if target.exists():
        log.info("Sponsor register already up to date: %s", target.name)
        return target

    target.parent.mkdir(parents=True, exist_ok=True)
    log.info("Downloading sponsor register %s", target.name)
    resp = session.get(url, timeout=120)
    resp.raise_for_status()
    target.write_bytes(resp.content)
    # Keep only the 3 most recent releases.
    for old in sorted(target.parent.glob("*.csv"))[:-3]:
        old.unlink()
    return target


def load(path: Path) -> SponsorRegister:
    by_name: dict[str, Sponsor] = {}
    with path.open(newline="", encoding="utf-8-sig", errors="replace") as fh:
        for row in csv.DictReader(fh):
            raw = (row.get("Organisation Name") or "").strip()
            if not raw:
                continue
            s = by_name.get(raw)
            if s is None:
                s = by_name[raw] = Sponsor(
                    name=raw,
                    town=(row.get("Town/City") or "").strip(),
                    county=(row.get("County") or "").strip(),
                )
            s.ratings.add((row.get("Type & Rating") or "").strip())
            s.routes.add((row.get("Route") or "").strip())

    legal: dict[str, Sponsor] = {}
    trading: dict[str, Sponsor] = {}
    loose: dict[str, list[Sponsor]] = {}
    for s in by_name.values():
        parts = _TRADING_AS.split(s.name)
        legal.setdefault(normalise(parts[0]) or s.name.lower(), s)
        for part in parts[1:]:
            trading.setdefault(normalise(part), s)
        for key in {*loose_keys(s.name), *(_squash(k) for k in name_keys(s.name))}:
            bucket = loose.setdefault(key, [])
            if s not in bucket:
                bucket.append(s)
    m = re.search(r"\d{4}-\d{2}-\d{2}", path.stem)
    log.info("Loaded %d licensed sponsors", len(by_name))
    return SponsorRegister(legal, trading, loose, m.group(0) if m else path.stem)


def latest(data_dir: Path, session: requests.Session) -> SponsorRegister:
    try:
        path = download_latest(data_dir, session)
    except Exception as exc:  # network down: fall back to the last copy we have
        cached = sorted((data_dir / "sponsors").glob("*.csv"))
        if not cached:
            raise
        log.warning("Could not refresh sponsor register (%s); using %s", exc, cached[-1].name)
        path = cached[-1]
    return load(path)
