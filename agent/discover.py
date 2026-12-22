"""Find Greenhouse / Lever / Ashby career boards for licensed sponsors by guessing slugs.

The register has 120k+ sponsors, so by default only names that look tech-related
are probed. Found boards are saved to data/boards.json and used by every update.
"""
from __future__ import annotations

import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

from .sources import ats
from .sponsors import SponsorRegister, loose, normalise

log = logging.getLogger(__name__)

TECH_HINTS = re.compile(
    r"\b(tech|technolog\w*|software|digital|data|ai|labs?|analytics|cloud|cyber|systems|solutions|"
    r"computing|robotics|bio\w*|fintech|bank|capital|ventures|app|apps|io|ai|games|studio|security|platform)\b",
    re.I,
)


def _slugs(name: str) -> list[str]:
    n = normalise(name)
    if not n:
        return []
    words = n.split()
    core = loose(name).split()
    # Full name, then without descriptive words ("Darktrace Holdings" -> "darktrace").
    # Never just the first word: "global" or "first" would find other companies' boards.
    out = ["".join(words), "-".join(words), "".join(core), "-".join(core)]
    return list(dict.fromkeys(s for s in out if len(s) >= 3))


def _squash(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


def _uk_jobs(session: requests.Session, platform: str, slug: str) -> int:
    try:
        return len(ats.fetch_board(session, platform, slug))
    except (requests.RequestException, ValueError, KeyError, TypeError):
        return 0


def belongs(session: requests.Session, platform: str, slug: str, company: str) -> bool:
    """Is this board really the sponsor's? Short or common-word slugs ("air", "build", "asm")
    often belong to a different company with the same word in its name."""
    core = _squash(loose(company)) or _squash(normalise(company))
    full = _squash(normalise(company))
    shown = ats.board_name(session, platform, slug)
    if shown:
        b = _squash(loose(shown)) or _squash(shown)
        if b == full or _squash(shown) == full:
            return True                                   # whole name matches
        if not b or not (b == core or (min(len(b), len(core)) >= 5 and (b.startswith(core) or core.startswith(b)))):
            return False
        # Name matches on a short word only ("Air", "ASM"): it must at least hire in the UK.
        return len(b) >= 6 or _uk_jobs(session, platform, slug) > 0
    if platform in ats.NAME_ENDPOINTS:
        return False      # the platform publishes names; none came back (missing or throttled)
    # Lever and Ashby publish no name: the slug must be the sponsor's distinctive name
    # and the board must have UK jobs.
    sq = _squash(slug)
    return sq in (core, full) and len(sq) >= 6 and _uk_jobs(session, platform, slug) > 0


def prune(session: requests.Session, path: Path) -> tuple[int, int]:
    """Re-check saved boards; drop those that don't belong to their sponsor."""
    boards = load_boards(path)
    keep = [b for b in boards if belongs(session, b["platform"], b["slug"], b["company"])]
    # One board claimed by two different sponsors ("allied" for Allied Digital and Allied Software):
    # we can't tell whose it is, so use neither.
    owners: dict[tuple, set] = {}
    for b in keep:
        owners.setdefault((b["platform"], b["slug"]), set()).add(b["company"])
    keep = [b for b in keep if len(owners[(b["platform"], b["slug"])]) == 1]
    for b in keep:
        b["verified"] = True
    path.write_text(json.dumps(keep, indent=2))
    return len(keep), len(boards) - len(keep)


def load_boards(path: Path) -> list[dict]:
    return json.loads(path.read_text()) if path.exists() else []


def discover(register: SponsorRegister, session: requests.Session, path: Path,
             limit: int = 500, name_filter: str | None = None, workers: int = 8) -> int:
    boards = load_boards(path)
    known = {(b["platform"], b["slug"]) for b in boards}
    pattern = re.compile(name_filter, re.I) if name_filter else TECH_HINTS

    candidates = [s for s in register.iter_unique() if pattern.search(s.name)][:limit]
    log.info("Probing career boards for %d sponsors", len(candidates))

    def check(sponsor):
        hits = []
        for slug in _slugs(sponsor.name):
            for platform in ats.ENDPOINTS:
                if (platform, slug) in known:
                    continue
                n = ats.probe(session, platform, slug)
                if n and belongs(session, platform, slug, sponsor.name):
                    hits.append({"platform": platform, "slug": slug, "company": sponsor.name, "open_jobs": n,
                                 "verified": True})
            if hits:
                break  # first slug that works is enough
        return hits

    found = 0
    with ThreadPoolExecutor(workers) as pool:
        for hits in pool.map(check, candidates):
            for h in hits:
                log.info("Found %s board '%s' for %s (%d jobs)", h["platform"], h["slug"], h["company"], h["open_jobs"])
                boards.append(h)
                known.add((h["platform"], h["slug"]))
                found += 1
    path.write_text(json.dumps(boards, indent=2))
    prune(session, path)
    return found
