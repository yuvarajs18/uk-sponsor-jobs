"""Search filters, applied while jobs are collected (not afterwards).

They come from config.toml [filters] and can be overridden per run from the
command line, e.g.  run.py update --category ai --category devops --type internship --location london
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from . import classify

JOB_TYPES = ["Internship", "Graduate", "Apprenticeship", "Full-time", "Contract", "Part-time"]


def _tokens(s: str) -> set[str]:
    return set(re.findall(r"[a-z0-9+#.]+", s.lower()))


def resolve(wanted: list[str], options: list[str], what: str) -> list[str]:
    """Turn short names ("ai", "devops", "intern") into the exact category / type names."""
    out: list[str] = []
    for w in wanted:
        wl = w.lower().strip()
        hits = [o for o in options if o.lower() == wl] or [
            o for o in options if any(t.startswith(wl) for t in _tokens(o))
        ] or [o for o in options if wl in o.lower()]
        if not hits:
            raise SystemExit(f"Unknown {what} '{w}'. Choose from: {', '.join(options)}")
        out += [h for h in hits if h not in out]
    return out


@dataclass
class Filters:
    categories: list[str] = field(default_factory=list)   # empty = all
    job_types: list[str] = field(default_factory=list)
    locations: list[str] = field(default_factory=list)
    keywords: list[str] = field(default_factory=list)     # any of these in title/description
    exclude: list[str] = field(default_factory=list)      # none of these in the title
    hide_no_sponsorship: bool = False
    near_km: int = 0                                      # >0: locations match by distance, not by name
    skilled_worker_only: bool = True

    @classmethod
    def build(cls, cfg: dict, cats: dict[str, list[str]], use_config: bool = True, **overrides) -> "Filters":
        """Overrides win; config.toml [filters] fills the gaps unless use_config=False (web page)."""
        f = cfg.get("filters", {}) if use_config else {"skilled_worker_only": cfg.get("filters", {}).get("skilled_worker_only", True)}
        pick = lambda key: overrides.get(key) or f.get(key) or []  # noqa: E731
        return cls(
            categories=resolve(pick("categories"), list(cats) + ["Other"], "category"),
            job_types=resolve(pick("job_types"), JOB_TYPES, "job type"),
            locations=[l.lower() for l in pick("locations")],
            keywords=[k.lower() for k in pick("keywords")],
            exclude=[k.lower() for k in pick("exclude")],
            hide_no_sponsorship=overrides.get("hide_no_sponsorship") or f.get("hide_no_sponsorship", False),
            near_km=int(overrides.get("near_km") or f.get("near_km", 0) or 0),
            skilled_worker_only=f.get("skilled_worker_only", True),
        )

    def to_dict(self) -> dict:
        return {k: getattr(self, k) for k in ("categories", "job_types", "locations", "keywords", "exclude",
                                              "hide_no_sponsorship", "near_km")}

    @property
    def active(self) -> bool:
        return any([self.categories, self.job_types, self.locations, self.keywords, self.exclude, self.hide_no_sponsorship])

    def describe(self) -> str:
        parts = [
            ("categories", ", ".join(self.categories)), ("types", ", ".join(self.job_types)),
            ("locations", ", ".join(self.locations) + (f" (within {self.near_km} km)" if self.near_km and self.locations else "")),
            ("keywords", ", ".join(self.keywords)),
            ("excluding", ", ".join(self.exclude)),
            ("hide 'no sponsorship' ads", "yes" if self.hide_no_sponsorship else ""),
        ]
        return "; ".join(f"{k}: {v}" for k, v in parts if v) or "none (all jobs)"

    # -- cheap checks on the raw job, before sponsor lookup and extra requests --
    def pre_match(self, job: dict) -> bool:
        title = (job.get("title") or "").lower()
        # "near" searches need coordinates, so they're checked in match_row / distance_km instead.
        if self.locations and not self.near_km and not any(l in (job.get("location") or "").lower() for l in self.locations):
            return False
        if self.exclude and any(re.search(rf"\b{re.escape(x)}", title) for x in self.exclude):
            return False
        if self.keywords:
            blob = f"{title} {(job.get('description') or '').lower()}"
            if not any(re.search(rf"\b{re.escape(k)}", blob) for k in self.keywords):
                return False
        return True

    # -- checks that need the tags --
    def match(self, category: str, job_type: str, sponsorship: str) -> bool:
        if self.categories and category not in self.categories:
            return False
        if self.job_types and job_type not in self.job_types:
            return False
        if self.hide_no_sponsorship and sponsorship.startswith("Says NO"):
            return False
        return True

    def distance_km(self, row) -> float | None:
        """Distance from the nearest place the user named, for "near" searches."""
        if not self.locations or row["lat"] is None:
            return None
        text = (row["location"] or "").lower()
        if any(l != "remote" and l in text for l in self.locations):
            return 0.0  # the advert names one of the user's places
        from . import geo
        best = None
        for l in self.locations:
            c = geo.centre(l)
            if c:
                d = geo.km_between(c, (row["lat"], row["lon"]))
                best = d if best is None or d < best else best
        return best

    def match_row(self, row) -> bool:
        if not (self.pre_match(dict(row)) and self.match(row["category"], row["job_type"], row["sponsorship_signal"])):
            return False
        if self.locations and self.near_km:
            if "remote" in self.locations and row["remote"]:
                return True
            if any(l in (row["location"] or "").lower() for l in self.locations):
                return True
            d = self.distance_km(row)
            return d is not None and d <= self.near_km
        return True

    # -- what to type into Adzuna / Reed --
    def search_terms(self, configured: list[str], cats: dict[str, list[str]]) -> list[str]:
        """Only search for what the filters want, instead of searching everything and discarding."""
        early = {"Internship": "internship", "Graduate": "graduate", "Apprenticeship": "apprenticeship"}
        early_types = [early[t] for t in self.job_types if t in early]

        if self.categories:
            terms = [t for t in configured if classify.categorise(t, "", cats)[0] in self.categories]
            for c in self.categories:
                terms += [kw for kw in cats.get(c, []) if len(kw) > 3][:5]
        else:
            terms = list(configured)

        if early_types:
            # "machine learning internship", "devops graduate", ...
            base = [t for t in terms if not any(e in t.lower() for e in early.values())][:12] or [""]
            terms = [f"{b} {e}".strip() for e in early_types for b in base]
        if self.keywords:
            if self.categories:
                terms = [f"{t} {k}" for t in terms[:10] for k in self.keywords]
            else:  # keywords alone are the search, e.g. "python internship"
                terms = [f"{k} {e}".strip() for k in self.keywords for e in (early_types or [""])]
        return list(dict.fromkeys(t for t in terms if t))

    def api_location(self) -> str:
        """Adzuna/Reed accept one location; pass it when exactly one is set."""
        return self.locations[0] if len(self.locations) == 1 else ""
