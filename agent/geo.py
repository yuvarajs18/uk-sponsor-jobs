"""Where is a job? Turns location text ("London, UK; Remote") into a place, region and coordinates.

Major UK cities are built in. Other towns are looked up once on postcodes.io
(free open data from ONS/Ordnance Survey, no key) and cached in data/places.json.
"""
from __future__ import annotations

import json
import logging
import re
import threading
from pathlib import Path

import requests

log = logging.getLogger(__name__)

# name: (lat, lon, region)
CITIES: dict[str, tuple[float, float, str]] = {
    "london": (51.5072, -0.1276, "London"),
    "manchester": (53.4808, -2.2426, "North West"),
    "birmingham": (52.4862, -1.8904, "West Midlands"),
    "leeds": (53.8008, -1.5491, "Yorkshire and the Humber"),
    "glasgow": (55.8642, -4.2518, "Scotland"),
    "edinburgh": (55.9533, -3.1883, "Scotland"),
    "bristol": (51.4545, -2.5879, "South West"),
    "cambridge": (52.2053, 0.1218, "East of England"),
    "oxford": (51.752, -1.2577, "South East"),
    "liverpool": (53.4084, -2.9916, "North West"),
    "newcastle": (54.9783, -1.6178, "North East"),
    "newcastle upon tyne": (54.9783, -1.6178, "North East"),
    "sheffield": (53.3811, -1.4701, "Yorkshire and the Humber"),
    "nottingham": (52.9548, -1.1581, "East Midlands"),
    "leicester": (52.6369, -1.1398, "East Midlands"),
    "cardiff": (51.4816, -3.1791, "Wales"),
    "belfast": (54.5973, -5.9301, "Northern Ireland"),
    "reading": (51.4543, -0.9781, "South East"),
    "brighton": (50.8225, -0.1372, "South East"),
    "southampton": (50.9097, -1.4044, "South East"),
    "milton keynes": (52.0406, -0.7594, "South East"),
    "aberdeen": (57.1497, -2.0943, "Scotland"),
    "dundee": (56.462, -2.9707, "Scotland"),
    "coventry": (52.4068, -1.5197, "West Midlands"),
    "york": (53.96, -1.0873, "Yorkshire and the Humber"),
    "bath": (51.3758, -2.3599, "South West"),
    "exeter": (50.7184, -3.5339, "South West"),
    "guildford": (51.2362, -0.5704, "South East"),
    "swindon": (51.5558, -1.7797, "South West"),
    "slough": (51.5105, -0.5950, "South East"),
    "watford": (51.6565, -0.3903, "East of England"),
    "norwich": (52.6309, 1.2974, "East of England"),
    "plymouth": (50.3755, -4.1427, "South West"),
    "derby": (52.9225, -1.4746, "East Midlands"),
    "stoke-on-trent": (53.0027, -2.1794, "West Midlands"),
    "portsmouth": (50.8198, -1.088, "South East"),
    "bournemouth": (50.7192, -1.8808, "South West"),
    "ipswich": (52.0567, 1.1482, "East of England"),
    "peterborough": (52.5695, -0.2405, "East of England"),
    "swansea": (51.6214, -3.9436, "Wales"),
    "inverness": (57.4778, -4.2247, "Scotland"),
    "stirling": (56.1165, -3.9369, "Scotland"),
    "crawley": (51.1091, -0.1872, "South East"),
    "basingstoke": (51.2665, -1.0924, "South East"),
    "warrington": (53.39, -2.597, "North West"),
    "bracknell": (51.4136, -0.7505, "South East"),
    "farnborough": (51.2869, -0.7526, "South East"),
    "hull": (53.7676, -0.3274, "Yorkshire and the Humber"),
    "bradford": (53.7960, -1.7594, "Yorkshire and the Humber"),
    "wolverhampton": (52.5870, -2.1288, "West Midlands"),
    "sunderland": (54.9069, -1.3838, "North East"),
    "middlesbrough": (54.5742, -1.2350, "North East"),
    "lincoln": (53.2307, -0.5406, "East Midlands"),
    "chelmsford": (51.7356, 0.4685, "East of England"),
    "worcester": (52.1920, -2.2200, "West Midlands"),
    "harwell": (51.5760, -1.3080, "South East"),
    "canary wharf": (51.5054, -0.0235, "London"),
    "city of london": (51.5155, -0.0922, "London"),
}
ALIASES = {"greater london": "london", "central london": "london", "london city": "city of london",
           "newcastle-upon-tyne": "newcastle upon tyne", "stoke on trent": "stoke-on-trent"}
REMOTE = re.compile(r"\b(remote|anywhere|work from home|wfh|home[- ]based)\b", re.I)
NOT_PLACES = {"uk", "united kingdom", "england", "scotland", "wales", "northern ireland", "great britain", "gb",
              "hybrid", "remote", "europe", "emea", "eu", "office", "on-site", "onsite", "in office"}
COUNTRIES = {"ireland", "united states", "usa", "us", "canada", "mexico", "brazil", "argentina", "france", "germany",
             "spain", "portugal", "italy", "netherlands", "belgium", "luxembourg", "switzerland", "austria", "poland",
             "czech republic", "czechia", "hungary", "romania", "bulgaria", "croatia", "serbia", "greece", "turkey",
             "denmark", "sweden", "norway", "finland", "iceland", "estonia", "latvia", "lithuania", "ukraine",
             "india", "pakistan", "china", "japan", "korea", "south korea", "singapore", "australia", "new zealand",
             "uae", "united arab emirates", "israel", "south africa", "nigeria", "kenya", "egypt", "saudi arabia",
             "philippines", "indonesia", "malaysia", "vietnam", "thailand", "hong kong", "taiwan", "apac", "americas",
             "north america", "latam", "remote - uk", "remote uk", "uk remote"}
_TYPE_RANK = {"City": 0, "Town": 1, "Suburban Area": 2, "Other Settlement": 3, "Village": 4, "Hamlet": 5}


class Geocoder:
    def __init__(self, cache_path: Path, session: requests.Session | None = None, online: bool = True):
        self.cache_path = cache_path
        self.session = session or requests.Session()
        self.online = online
        self.lock = threading.Lock()
        try:
            self.cache: dict[str, list | None] = json.loads(cache_path.read_text())
        except (FileNotFoundError, ValueError):
            self.cache = {}

    def save(self) -> None:
        with self.lock:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)
            self.cache_path.write_text(json.dumps(self.cache))

    def _lookup(self, name: str) -> tuple[float, float, str] | None:
        key = ALIASES.get(name, name)
        if key in CITIES:
            return CITIES[key]
        if key in self.cache:
            hit = self.cache[key]
            return tuple(hit) if hit else None  # type: ignore[return-value]
        if not self.online or len(key) < 3:
            return None
        try:
            r = self.session.get("https://api.postcodes.io/places", params={"q": key, "limit": 15}, timeout=10)
            results = r.json().get("result") or [] if r.ok else []
        except (requests.RequestException, ValueError):
            return None  # don't cache network failures
        exact = [p for p in results if (p.get("name_1") or "").lower() == key]
        exact.sort(key=lambda p: _TYPE_RANK.get(p.get("local_type"), 9))
        hit = [exact[0]["latitude"], exact[0]["longitude"], exact[0].get("region") or ""] if exact else None
        with self.lock:
            self.cache[key] = hit
        return tuple(hit) if hit else None  # type: ignore[return-value]

    def locate(self, location: str, fallback_town: str = "") -> dict:
        """{'place', 'region', 'lat', 'lon', 'remote'} for the first UK place found in the text."""
        text = location or ""
        remote = bool(REMOTE.search(text))
        parts = [p.strip().lower() for p in re.split(r"[;,/|()•·\-–]+|\bor\b|\band\b", text) if p.strip()]
        candidates = [p for p in parts if p not in NOT_PLACES and p not in COUNTRIES
                  and not REMOTE.search(p) and not p.isdigit()]
        # known cities anywhere in the text first ("Hybrid - London Office")
        low = text.lower()
        found = []
        for city in CITIES:
            m = re.search(rf"\b{re.escape(city)}\b", low)
            if m:
                found.append((m.start(), -len(city), city))  # first named wins; longer name on a tie
        if found:
            city = min(found)[2]
            lat, lon, region = CITIES[city]
            return {"place": city.title(), "region": region, "lat": lat, "lon": lon, "remote": remote}
        for c in candidates[:3]:
            hit = self._lookup(c)
            if hit:
                return {"place": c.title(), "region": hit[2], "lat": hit[0], "lon": hit[1], "remote": remote}
        if fallback_town and not remote:  # no UK town in the advert: use the employer's registered town
            hit = self._lookup(fallback_town.strip().lower())
            if hit:
                return {"place": f"{fallback_town.strip().title()} (employer's office)", "region": hit[2],
                        "lat": hit[0], "lon": hit[1], "remote": False, "approximate": True}
        return {"place": "Remote (UK)" if remote else "", "region": "Remote" if remote else "", "lat": None,
                "lon": None, "remote": remote}


# ---------------------------------------------------------------- distance search
_CENTRES: dict[str, tuple[float, float] | None] = {}


def centre(name: str, cache_path: Path | None = None, online: bool = True) -> tuple[float, float] | None:
    """Coordinates of a UK town the user typed ("sheffield"), for "near ..." searches."""
    key = name.strip().lower()
    if key not in _CENTRES:
        path = cache_path or Path(__file__).resolve().parent.parent / "data" / "places.json"
        g = Geocoder(path, online=online)
        hit = g._lookup(key)
        if hit and key not in CITIES:
            g.save()
        _CENTRES[key] = (hit[0], hit[1]) if hit else None
    return _CENTRES[key]


def km_between(a: tuple[float, float], b: tuple[float, float]) -> float:
    from math import asin, cos, radians, sin, sqrt
    (la1, lo1), (la2, lo2) = a, b
    h = sin(radians(la2 - la1) / 2) ** 2 + cos(radians(la1)) * cos(radians(la2)) * sin(radians(lo2 - lo1) / 2) ** 2
    return 2 * 6371 * asin(sqrt(h))
