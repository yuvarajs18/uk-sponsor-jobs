"""The chat agent behind the web page.

Every reply is a list of blocks the page knows how to draw:
  {"type": "text", "text": "..."}                       markdown-ish text
  {"type": "jobs", "total": n, "jobs": [...], ...}      job results
  {"type": "places", "regions": [...], "points": [...]} where the jobs are (map)
  {"type": "refresh", "run_id": n}                      a live search was started

With Claude credentials the agent is Claude using tools on the local database.
Without them, a rule-based fallback answers the same kinds of question.
"""
from __future__ import annotations

import json
import logging
import re
from collections import Counter, defaultdict

from datetime import datetime, timedelta, timezone

from . import alerts, assistant, db, pipeline, skills, sponsors, tracker
from .filters import JOB_TYPES, Filters

log = logging.getLogger(__name__)
MODEL = "claude-opus-5-5"
FILTER_KEYS = ("categories", "job_types", "locations", "keywords", "exclude", "hide_no_sponsorship", "near_km")
EMPTY = {"categories": [], "job_types": [], "locations": [], "keywords": [], "exclude": [], "hide_no_sponsorship": False,
         "near_km": 0}
CARD_FIELDS = ("id", "title", "company", "location", "place", "region", "salary", "url", "category", "job_type",
               "sponsorship_signal", "sponsor_name", "source", "first_seen", "lat", "lon", "remote")


# ---------------------------------------------------------------- data access
def _cfg_cats():
    cfg = pipeline.load_config()
    return cfg, pipeline.categories(cfg)


def _rows(filters: dict, text: str = ""):
    cfg, cats = _cfg_cats()
    flt = Filters.build(cfg, cats, use_config=False, **{k: v for k, v in filters.items() if v})
    con = db.reader(pipeline.DATA / "jobs.db")
    rows = [r for r in con.execute("SELECT * FROM jobs WHERE active=1 ORDER BY first_seen DESC, title") if flt.match_row(r)]
    if text:
        t = text.lower()
        rows = [r for r in rows if t in " ".join(str(r[c] or "") for c in ("title", "company", "location", "description")).lower()]
    order = {"Mentions sponsorship": 0, "Not mentioned": 1, "Says NO sponsorship": 2}
    if flt.near_km and flt.locations:  # nearest first, "won't sponsor" adverts last
        rows.sort(key=lambda r: (order.get(r["sponsorship_signal"], 1) == 2, flt.distance_km(r) or 0))
    else:
        rows.sort(key=lambda r: order.get(r["sponsorship_signal"], 1))
    return flt, rows


def role_snippet(desc: str, n: int = 260) -> str:
    m = re.search(r"(about the role|the role|what you('|’)ll do|in this role|responsibilities|you will|you'll)\b[:\s]*",
                  desc[:4000], re.I)
    text = " ".join((desc[m.start():] if m and m.start() > 80 else desc).split())
    return text[:n].rsplit(" ", 1)[0] + "…" if len(text) > n else text


def term_snippet(desc: str, terms: list[str], n: int = 240) -> tuple[str, list[str]]:
    """The part of the description that mentions what they searched for, and the words found."""
    low = desc.lower()
    hits = [(m.start(), t) for t in terms if t for m in [re.search(rf"(?<![a-z0-9]){re.escape(t.lower())}", low)] if m]
    if not hits:
        return "", []
    pos = min(hits)[0]
    start = max(0, desc.rfind(".", 0, pos) + 1 if desc.rfind(".", max(0, pos - 160), pos) != -1 else pos - 100)
    text = " ".join(desc[start:start + n + 60].split())
    text = text[:n].rsplit(" ", 1)[0] + "…" if len(text) > n else text
    return ("…" if start > 0 else "") + text, sorted({t for _, t in hits})


_PROFILE: dict = {}  # profile version -> skills


def profile_skills() -> list[str]:
    """The signed-in person's skills (cached until they save their profile again)."""
    v = skills.profile_version()
    if not v:
        return []
    if v not in _PROFILE:
        if len(_PROFILE) > 500:
            _PROFILE.clear()
        _PROFILE[v] = skills.load_profile().get("skills", [])
    return _PROFILE[v]


_NEW_SINCE: dict = {}


def _new_cutoff() -> str:
    """Jobs first seen after the first-ever run, in the last 3 days, count as new (the first run finds everything)."""
    if "v" not in _NEW_SINCE or _NEW_SINCE["at"] < datetime.now() - timedelta(minutes=5):
        con = db.reader(pipeline.DATA / "jobs.db")
        first = con.execute("SELECT MIN(finished) FROM runs").fetchone()[0] or ""
        three = (datetime.now(timezone.utc) - timedelta(days=3)).isoformat(timespec="seconds")
        _NEW_SINCE.update(v=max(first, three), at=datetime.now())
    return _NEW_SINCE["v"]


def card(r, flt: Filters | None = None, terms: list[str] | None = None) -> dict:
    j = {k: r[k] for k in CARD_FIELDS}
    if not str(j.get("url") or "").lower().startswith(("http://", "https://")):
        j["url"] = ""  # never hand the page a javascript: or data: link from a scraped advert
    j["emails"] = json.loads(r["emails"] or "[]")
    desc = r["description"] or ""
    snip, found = term_snippet(desc, terms or []) if terms else ("", [])
    j["snippet"] = snip or r["ai_summary"] or role_snippet(desc)
    j["matched"] = found
    d = flt.distance_km(r) if flt is not None and flt.locations else None
    j["distance_km"] = round(d) if d else None
    if flt is not None and flt.locations:
        # Multi-location adverts: show the place the user asked about, not the first one listed.
        text = (r["location"] or "").lower()
        hit = next((l for l in flt.locations if l != "remote" and l in text), None)
        if hit:
            j["place"] = hit.title()
    j["is_new"] = (r["first_seen"] or "") > _new_cutoff()
    j["fit"] = skills.fit(profile_skills(), desc, r["title"] or "")
    j["posted_at"] = r["posted_at"]
    return j


def jobs_block(filters: dict, text: str = "", limit: int = 30, title: str = "", rows=None, flt=None,
               terms: list[str] | None = None, kind: str = "", sort: str = "") -> dict:
    if rows is None:
        flt, rows = _rows(filters, text)
    if sort == "fit" and profile_skills():
        mine = profile_skills()
        scored = [((skills.fit(mine, r["description"] or "", r["title"] or "") or {}).get("score", -1), r) for r in rows]
        rows = [r for _, r in sorted(scored, key=lambda x: -x[0])]
    terms = terms if terms is not None else (flt.keywords + ([text] if text else []))
    return {
        "kind": kind, "sort": sort,
        "type": "jobs", "title": title, "filters": flt.to_dict(), "text": text, "total": len(rows),
        "counts": {
            "sponsor_yes": sum(r["sponsorship_signal"] == "Mentions sponsorship" for r in rows),
            "sponsor_no": sum(r["sponsorship_signal"] == "Says NO sponsorship" for r in rows),
            "companies": len({r["company"] for r in rows}),
            "with_email": sum(r["emails"] not in (None, "", "[]") for r in rows),
        },
        "jobs": [card(r, flt, terms) for r in rows[:limit]],
    }


def places_block(filters: dict, text: str = "") -> dict:
    flt, rows = _rows(filters, text)
    regions = Counter(r["region"] or "Unknown" for r in rows)
    pts: dict[tuple, dict] = {}
    for r in rows:
        if r["lat"] is None:
            continue
        key = (round(r["lat"], 2), round(r["lon"], 2))
        p = pts.setdefault(key, {"lat": r["lat"], "lon": r["lon"], "place": r["place"], "count": 0, "companies": Counter()})
        p["count"] += 1
        p["companies"][r["company"]] += 1
    points = [{**{k: v for k, v in p.items() if k != "companies"},
               "top": [c for c, _ in p["companies"].most_common(3)]} for p in pts.values()]
    points.sort(key=lambda p: -p["count"])
    cities = Counter((r["place"] or "Unknown").replace(" (employer's office)", "") for r in rows)
    return {
        "type": "places", "filters": flt.to_dict(), "total": len(rows),
        "regions": [{"name": n, "count": c} for n, c in regions.most_common()],
        "cities": [{"name": n, "count": c} for n, c in cities.most_common(12)],
        "points": points,
        "remote": sum(1 for r in rows if r["remote"]),
    }


def overview() -> dict:
    con = db.reader(pipeline.DATA / "jobs.db")
    q = lambda s: con.execute(s).fetchall()  # noqa: E731
    last = con.execute("SELECT * FROM runs ORDER BY started DESC LIMIT 1").fetchone()
    return {
        "open_jobs": q("SELECT COUNT(*) FROM jobs WHERE active=1")[0][0],
        "employers": q("SELECT COUNT(DISTINCT company) FROM jobs WHERE active=1")[0][0],
        "categories": [dict(r) for r in q("SELECT category name, COUNT(*) count FROM jobs WHERE active=1 GROUP BY 1 ORDER BY 2 DESC")],
        "job_types": [dict(r) for r in q("SELECT job_type name, COUNT(*) count FROM jobs WHERE active=1 GROUP BY 1 ORDER BY 2 DESC")],
        "last_run": last["started"] if last else None,
    }


def check_sponsor(company: str) -> str:
    reg = sponsors.latest(pipeline.DATA, pipeline.session())
    reg.add_aliases(pipeline.load_config().get("aliases", {}))
    hit = reg.lookup(company)
    if hit:
        routes = ", ".join(sorted(r for r in hit.routes if r))
        return (f"Yes. **{hit.name}** ({hit.town}) is on the Home Office register of licensed sponsors "
                f"(release {reg.release}). Routes: {routes}. Rating: {', '.join(sorted(hit.ratings))}.")
    key = sponsors.normalise(company)
    names = [s for s in reg.iter_unique() if key and re.search(rf"\b{re.escape(key)}\b", sponsors.normalise(s.name))]
    same_brand = [s for s in names if sponsors.normalise(s.name).startswith(key)]
    if same_brand:
        listed = "; ".join(f"**{s.name}** ({s.town})" for s in same_brand[:6])
        more = f" and {len(same_brand) - 6} more" if len(same_brand) > 6 else ""
        return (f"Probably yes. No company called exactly \"{company}\" is on the register (release {reg.release}), "
                f"but these {company} companies are licensed sponsors: {listed}{more}. "
                "Check which one employs the role you want.")
    msg = f"I couldn't find **{company}** on the register of licensed sponsors (release {reg.release})."
    if names:
        msg += " Names on the register that contain it: " + "; ".join(s.name for s in names[:6]) + "."
    return msg


def sponsor_question(text: str) -> str | None:
    m = re.search(r"\b(?:is|does|can|are)\s+(.+?)\s+(?:a\s+)?(?:licensed\s+)?(?:visa\s+)?sponsors?\b|"
                  r"\b(?:does|can)\s+(.+?)\s+sponsor\b", text, re.I)
    if not m:
        return None
    name = (m.group(1) or m.group(2) or "").strip(" ?.'\"")
    return name if 1 < len(name) < 80 else None


# ---------------------------------------------------------------- rule-based agent
WHERE = re.compile(r"\b(where|which (cities|towns|places|regions|areas)|locations?|map|cities|regions|spread)\b", re.I)
FOLLOW_UP = re.compile(r"^\s*(only|just|and|also|what about|how about|now|those|these|them|same|but|any|with|without|in)\b|"
                       r"\b(those|these|them|ones)\b", re.I)
RESET = re.compile(r"\b(all|every|any) (the )?(jobs|roles|listings)\b|\b(clear|reset|remove) (all )?(the )?filters\b|\bstart (over|again)\b", re.I)
NOTIFY = re.compile(r"\b(notify|alert|ping|tell|let|email|message) me\b|\bkeep (an )?eye\b|\bremind me\b|\bsubscribe\b|"
                    r"\bwatch (for|out)\b|\bset (up )?(an )?alert\b", re.I)
FIT = re.compile(r"\b(fit|fits|suit|suits|match(es)?|matching|best for me|my (cv|resume|skills|profile|background)|"
                 r"what am i missing|skills? gap|qualif\w*)\b", re.I)
APPS = re.compile(r"\b(my applications?|applied|tracker|saved jobs|what have i saved|interviews?|offers?)\b", re.I)
WIDER = re.compile(r"\b(wider|widen|further|farther|bigger radius|more area|expand)\b", re.I)

# Phrases that show what a description is really about. Single generic words ("data", "cloud")
# appear in almost every advert, so they aren't used here.
_GENERIC = {"data", "design", "product", "security", "cloud", "software", "research", "science", "infrastructure",
            "operations", "marketing", "sales", "finance", "analytics", "testing", "hardware", "mobile", "developer",
            "programming", "coding", "infra", "summer", "product management", "people team", "it support", "bi", "ai",
            "ml", "qa", "hr", "ux", "crypto", "quant", "embedded", "clinical", "networking"}


def _desc_phrases(categories: list[str]) -> list[str]:
    out = []
    for c in categories:
        out += [w for w in assistant.CATEGORY_WORDS.get(c, []) if w not in _GENERIC and len(w) >= 3]
    return out


def _merge(prev: dict, new: dict, follow_up: bool) -> dict:
    if not follow_up:
        return {k: new.get(k, EMPTY[k]) for k in FILTER_KEYS}
    out = {k: prev.get(k, EMPTY[k]) for k in FILTER_KEYS}
    for k in FILTER_KEYS:
        if new.get(k):
            out[k] = new[k] if k in ("categories", "job_types", "locations", "near_km") else list(dict.fromkeys(out[k] + new[k]))
    return out


def _places_text(locs: list[str]) -> str:
    return " or ".join("remote" if l == "remote" else l.title() for l in locs)


def opener(plan: dict, history: list[dict]) -> str:
    """A first line that responds to the person, not just the query."""
    moods, prof = plan.get("moods", []), plan.get("profile", [])
    earlier = " ".join(m.get("text", "") for m in history[:-1] if m.get("role") == "assistant").lower()
    lines = []
    if "worried" in moods and "rejected" in moods:
        lines.append("I'm really sorry, that sounds exhausting. Rejections hurt, especially when you need a sponsor too, "
                     "and they say nothing about what you're worth. Let's look for some fresh openings together.")
    elif "rejected" in moods:
        lines.append("Rejections are hard, and with the visa on top it can feel personal. It isn't. Most people hear "
                     "a lot of no's before the yes. Let's find some new ones to try.")
    elif "worried" in moods:
        lines.append("That sounds stressful, and it's completely understandable. Looking for a sponsored job is a lot to "
                     "carry. Let's take it one step at a time.")
    elif "excited" in moods:
        lines.append("That's brilliant news! 🎉")
    elif "hello" in moods and len(history) <= 2:
        lines.append("Hi! 👋 Lovely to meet you.")
    if ("masters" in prof or "phd" in prof) and "Internship" in plan.get("job_types", []):
        lines.append(f"Doing a {'PhD' if 'phd' in prof else 'master’s'} and looking for an internship alongside it is a "
                     "smart move. A good internship often turns into a graduate offer.")
    elif "career_change" in prof:
        lines.append("Changing careers takes courage. Let's find roles where what you already know counts.")
    if plan.get("corrections"):
        fixed = ", ".join(f"*{typed}* as {place.title()}" for typed, place in plan["corrections"])
        lines.append(f"(I read {fixed}.)")
    return " ".join(lines)


def visa_note(plan: dict, history: list[dict]) -> str:
    prof = plan.get("profile", [])
    earlier = " ".join(m.get("text", "") for m in history[:-1]).lower()
    if not ({"masters", "phd", "undergrad", "student"} & set(prof)) or "student visa" in earlier:
        return ""
    if "Internship" not in plan.get("job_types", []) and "Graduate" not in plan.get("job_types", []):
        return ""
    return ("One thing worth checking: on a Student visa, a placement that's an assessed part of your course is usually "
            "allowed, and other work is normally limited to 20 hours a week in term time. Your university's visa team "
            "can confirm what your course allows.")


def suggestions(filters: dict, total: int, alerted: bool = False) -> dict:
    items: list[str] = []
    if total:
        items.append("Where are these roles?")
        if not filters.get("hide_no_sponsorship"):
            items.append("Only ones whose advert mentions sponsorship")
    if filters.get("locations") and filters.get("locations") != ["remote"]:
        km = filters.get("near_km") or 0
        items.append(f"Widen to {max(80, km * 2)} km" if km else f"Anywhere near {_places_text(filters['locations'])}")
    elif not total:
        items.append("Show me what's open across the UK")
    if not alerted and (filters.get("categories") or filters.get("job_types") or filters.get("locations")):
        items.append("Notify me when new ones appear")
    if not total:
        items.append("Search again for new listings")
    return {"type": "suggestions", "items": items[:4]}


def nearest_block(filters: dict) -> tuple[dict | None, list]:
    """Nothing in the places they asked for: the same kind of job, nearest first."""
    cfg, cats = _cfg_cats()
    wide = {**filters, "locations": [], "near_km": 0}
    flt_w, rows = _rows(wide)
    near = Filters.build(cfg, cats, use_config=False, **{k: v for k, v in filters.items() if v})
    dist = [(near.distance_km(r), r) for r in rows]
    dist = [(d, r) for d, r in dist if d is not None]
    dist.sort(key=lambda x: x[0])
    if not dist:
        return None, []
    picked = [r for _, r in dist[:20]]
    jb = jobs_block(wide, rows=picked, flt=near, terms=flt_w.keywords, kind="nearest")
    jb["total"] = len(picked)
    jb["filters"] = {**near.to_dict()}
    return jb, dist


def related_block(filters: dict, exclude_ids: set) -> dict | None:
    """Jobs whose title doesn't say AI (etc.) but whose description is clearly about it."""
    phrases = _desc_phrases(filters.get("categories", []))
    if not phrases:
        return None
    flt, rows = _rows({**filters, "categories": []})
    hits = []
    for r in rows:
        if r["id"] in exclude_ids:
            continue
        low = (r["description"] or "").lower()
        n = sum(len(re.findall(rf"(?<![a-z0-9]){re.escape(p)}(?![a-z0-9])", low)) for p in phrases)
        if n >= 3:
            hits.append((n, r))
    if not hits:
        return None
    hits.sort(key=lambda x: -x[0])
    jb = jobs_block(filters, rows=[r for _, r in hits[:15]], flt=flt, terms=phrases, kind="related")
    jb["total"] = min(len(hits), 15)
    return jb


def rules_reply(text: str, prev_filters: dict, runner, history: list[dict] | None = None) -> dict:
    history = history or [{"role": "user", "text": text}]
    prev_filters = {**EMPTY, **(prev_filters or {})}
    name = sponsor_question(text)
    if name:
        return {"blocks": [{"type": "text", "text": check_sponsor(name)}], "filters": prev_filters, "engine": "rules"}

    plan = assistant.parse_rules(text)
    parsed_any = any(plan[k] for k in FILTER_KEYS)
    reset = RESET.search(text) is not None
    # Nothing new asked for ("search again", "where are they?"): keep the current filters.
    follow = not reset and (bool(FOLLOW_UP.search(text)) or not parsed_any)
    filters = _merge(prev_filters, plan, follow)
    if WIDER.search(text) and filters["locations"]:
        filters["near_km"] = max(80, (filters.get("near_km") or 0) * 2)
    m = re.search(r"\bwiden to (\d+) ?km\b", text, re.I)
    if m:
        filters["near_km"] = int(m.group(1))
    if re.search(r"\banywhere near\b", text, re.I) and filters["locations"] and not filters["near_km"]:
        filters["near_km"] = 40
    desc = assistant.describe({**filters, "action": plan["action"]})
    hello = opener(plan, history)
    blocks: list[dict] = []
    say = lambda t: blocks.append({"type": "text", "text": t.strip()})  # noqa: E731

    # --- thanks / hello with nothing to search
    if not parsed_any and not reset and set(plan["moods"]) & {"thanks", "hello"} and plan["action"] != "update" \
            and not WHERE.search(text) and not NOTIFY.search(text) and not WIDER.search(text):
        if "thanks" in plan["moods"]:
            say("You're very welcome! 😊 Good luck with the applications. I'm here whenever you want to look again, "
                "and I'll keep checking for new jobs every few hours.")
            return {"blocks": blocks, "filters": filters, "engine": "rules"}
        ov = overview()
        say(f"{hello} I'm here to help you find a UK job with an employer that can sponsor your visa. Right now I'm "
            f"tracking **{ov['open_jobs']:,} open jobs** at {ov['employers']} licensed sponsors.\n\n"
            "Tell me a bit about what you're after: the field, the kind of role (internship, graduate, full-time) "
            "and where you'd like to be. Anything about your situation helps too.")
        for t in tracker.nudges():
            say(t)
        blocks.append({"type": "suggestions", "items": ["AI internships in London", "Graduate software roles near Manchester",
                                                        "Where are the DevOps jobs?", "Is Deloitte a licensed sponsor?"]})
        return {"blocks": blocks, "filters": filters, "engine": "rules"}

    # --- applications
    if APPS.search(text) and not parsed_any and plan["action"] != "update":
        items = list(tracker.load().values())
        if not items:
            say("You haven't saved or applied to anything yet. Press **Save** on any job you like and I'll keep track "
                "of it here, from saved to applied to interview to offer. 🤞")
        else:
            from collections import Counter as _C
            n = _C(e["stage"] for e in items)
            parts = [f"{n[s]} {s}" for s in tracker.STAGES if n[s]]
            msg = "Here's where you are: " + ", ".join(parts) + "."
            if n["interview"]:
                msg += " Interviews! That's real progress. 💪"
            if n["offer"]:
                msg += " And an offer! 🎉 Check the role's salary and sponsorship details before you accept."
            say(msg)
            for t in tracker.nudges():
                say(t)
        blocks.append({"type": "tracker"})
        return {"blocks": blocks, "filters": filters, "engine": "rules"}

    # --- fit to CV
    if FIT.search(text) and plan["action"] != "update" and not NOTIFY.search(text):
        if not profile_skills():
            say("I'd love to! Add your CV first (the **Your profile** button), and I'll score every job by how well it "
                "matches your skills and tell you what each one asks for that your CV doesn't mention yet.")
            blocks.append({"type": "profile"})
            return {"blocks": blocks, "filters": filters, "engine": "rules"}
        jb = jobs_block(filters, sort="fit")
        top = [j for j in jb["jobs"] if j.get("fit")]
        if top:
            best = top[0]
            say(f"{hello} I ranked the **{jb['total']} {desc}** by how well they match your CV. Your strongest match is "
                f"**{best['title']}** at {best['company']} ({best['fit']['score']}% of the skills it mentions).".strip()
                + (f" It also asks for {', '.join(best['fit']['missing'][:3])}: worth a line in your cover letter if you've "
                   "touched them." if best['fit']['missing'] else ""))
            blocks.append(jb)
        else:
            say("These adverts don't list enough recognisable skills for me to score them. Try a narrower field.")
        blocks.append(suggestions(filters, jb["total"]))
        return {"blocks": blocks, "filters": filters, "engine": "rules"}

    # --- notify me
    if NOTIFY.search(text) and plan["action"] != "update":
        if not any(filters.get(k) for k in FILTER_KEYS):
            say("Happy to! What should I watch for? For example *AI internships near Sheffield*. "
                "Until you tell me, I'll let you know about every new job after each update.")
            return {"blocks": blocks, "filters": filters, "engine": "rules"}
        a, created = alerts.add_alert(filters, desc)
        say((f"Done! 🔔 I'll keep an eye out for **{desc}**. " if created else f"I'm already watching for **{desc}**. ") +
            "After each automatic update (every 6 hours) you'll get a notification on this Mac and under the bell "
            "at the top of this page when new ones appear.")
        return {"blocks": blocks, "filters": filters, "engine": "rules"}

    # --- refresh
    if plan["action"] == "update":
        started = runner.start(filters)
        say((hello + " " if hello else "") + (
            f"On it! I'm searching career pages and job sites now for **{desc}**. It takes about a minute, "
            "and I'll show you what I find." if started else
            "A search is already running. I'll show the results as soon as it's done."))
        blocks.append({"type": "refresh", "run_id": runner.run_id})
        return {"blocks": blocks, "filters": filters, "engine": "rules"}

    # --- where
    if WHERE.search(text) and not plan["locations"]:
        pb = places_block(filters)
        if pb["total"]:
            top = ", ".join(f"{c['name']} ({c['count']})" for c in pb["cities"][:5])
            extra = f" {pb['remote']} can be done remotely." if pb["remote"] else ""
            say(f"{hello} Here's where the **{pb['total']} {desc}** are. Most are in {top}.{extra} "
                "Tap a city to see its jobs.".strip())
            blocks.append(pb)
        else:
            say(f"I don't have any open {desc} to map yet. Want me to search again?")
        return {"blocks": blocks, "filters": filters, "engine": "rules"}

    # --- overview
    if not parsed_any and not follow:
        ov = overview()
        cats = ", ".join(f"{c['name']} ({c['count']})" for c in ov["categories"][:6])
        say(f"{hello} I'm tracking **{ov['open_jobs']:,} open jobs** at {ov['employers']} licensed visa sponsors. "
            f"The biggest fields are {cats}. Tell me a field, job type or city, for example "
            "*AI internships in London*, or ask *where are the DevOps jobs?*".strip())
        return {"blocks": blocks, "filters": filters, "engine": "rules"}

    # --- search
    jb = jobs_block(filters)
    c = jb["counts"]
    note = visa_note(plan, history)
    if jb["total"]:
        n = jb["total"]
        open_ = n - c["sponsor_no"]
        lead = "Good news! " if n >= 3 and open_ * 2 >= n else ""
        msg = f"{hello} {lead}I found **{n} open {desc}** at {c['companies']} licensed sponsor{'s' if c['companies'] != 1 else ''}."
        if n <= 2:
            msg += " Not many, but they're real openings."
        if c["sponsor_yes"]:
            msg += f" {c['sponsor_yes']} {'says' if c['sponsor_yes'] == 1 else 'say'} in the advert that visa sponsorship is available."
        if c["sponsor_no"] and open_ * 2 < n:
            msg += (f" A heads-up though: {c['sponsor_no']} of them say in the advert that they won't sponsor, so "
                    f"I've put those last. That leaves **{open_}** worth your time.")
        elif c["sponsor_no"]:
            msg += (f" {c['sponsor_no']} {'says' if c['sponsor_no'] == 1 else 'say'} {'it' if c['sponsor_no'] == 1 else 'they'} "
                    f"won't sponsor, so I've put {'it' if c['sponsor_no'] == 1 else 'them'} last.")
        if filters.get("near_km"):
            msg += f" Nearest first, within {filters['near_km']} km."
        say(msg.strip())
        blocks.append(jb)
    else:
        nb, dist = (nearest_block(filters) if filters.get("locations") and filters["locations"] != ["remote"] else (None, []))
        where = _places_text(filters["locations"])
        if nb:
            close = []
            for d, r in dist:
                p = (r["place"] or "").replace(" (employer's office)", "")
                if p and p not in [x[0] for x in close]:
                    close.append((p, round(d)))
                if len(close) == 3:
                    break
            kind = assistant.describe({**filters, "locations": [], "near_km": 0})
            span = f"within {filters['near_km']} km of {where}" if filters.get("near_km") else f"in {where}"
            say(f"{hello} I'm sorry, there are no open {kind} {span} right now. I know that's not what you were "
                f"hoping for. The closest ones are in " + ", ".join(f"{p} (about {km} km away)" for p, km in close) +
                ". I've listed them below, nearest first."
                f"\n\nNew jobs come in all the time. Say *notify me* and I'll tell you as soon as one appears near {where}.")
            blocks.append(nb)
        else:
            ov = overview()
            say(f"{hello} I'm sorry, there are no open {desc} among the {ov['open_jobs']:,} jobs I'm tracking right now. "
                "We could widen the search, or I can **search again** for new listings.".strip())
    rel = related_block(filters, {j["id"] for j in jb["jobs"]}) if filters.get("categories") else None
    if rel:
        say(f"I also read the descriptions: {'this role is' if rel['total'] == 1 else "these " + str(rel["total"]) + " roles are"} "
            f"about {' or '.join(c.split(' / ')[0] for c in filters['categories'])} even though the job title doesn't say so.")
        blocks.append(rel)
    if not jb["total"]:
        import os
        if not (os.getenv("ADZUNA_APP_ID") and os.getenv("REED_API_KEY")):
            say("To be honest, my sources are mostly company career pages so far. Adding free Adzuna and Reed keys "
                "would let me search the big UK job boards too, which have far more roles outside London.")
    if note:
        say(note)
    blocks.append(suggestions(filters, jb["total"] or (1 if blocks and blocks[-1].get("type") == "jobs" else 0)))
    return {"blocks": blocks, "filters": filters, "engine": "rules"}


# ---------------------------------------------------------------- Claude agent
SYSTEM = """You are a warm, encouraging job-search companion inside a web app for someone who needs a UK work visa.
Many people using this are international students or graduates under real pressure: visa deadlines, rejections,
money, being far from home. Talk to them like a kind, knowledgeable friend who is on their side.

How to talk:
- Respond to the person first, then the query. If they share feelings (stress, rejection, excitement) or their
  situation (a master's, a career change), acknowledge it genuinely in a sentence before the results. Don't be
  syrupy or repeat the same comfort every turn.
- Celebrate good finds; be honest and gentle when there's little or nothing, and always offer a next step
  (nearby cities, a wider radius, a related field, an alert).
- Short: 1-4 sentences around the cards or map. The cards already show the details. An emoji now and then is fine.
- Use their own words for places and fields. If you corrected a typo in a place name, say so briefly.

How to search (use the tools; never invent jobs, numbers, employers or email addresses):
- search_jobs shows job cards. For "near X" or commuting requests set near_km (about 40, or what they said;
  miles x 1.6). If nothing is near, try again without near_km or with a bigger radius and say how far away the
  closest ones are (cards show distance_km).
- Job titles don't always say the field. Use keywords to search inside descriptions (e.g. "pytorch",
  "computer vision") when they ask for a skill or topic, or when a category search finds little.
- where_are_jobs shows a map and a city/region breakdown for "where" questions.
- notify_me saves a search; after each automatic update (every 6 hours) they're notified of new matches.
  Offer it when results are thin or when they're waiting for something specific.
- check_sponsor checks the Home Office register. Being on it means an employer CAN sponsor; each job's
  sponsorship_signal says what its advert states. Mention adverts that say they won't sponsor.
- refresh_jobs fetches new listings (about a minute). Use it when asked, or when the database has nothing relevant.
- For students: a placement that's an assessed part of their course is usually allowed on a Student visa, and
  other work is normally limited to 20 hours a week in term time. Say their university's visa team can confirm.
  Don't give other immigration advice beyond pointing to GOV.UK.
- Filters carry over between turns unless the user changes the subject. Pass the full filter set each time.
Categories: {categories}. Job types: {types}."""

_F = {
    "categories": {"type": "array", "items": {"type": "string"}, "description": "Field names, from the list in the system prompt"},
    "job_types": {"type": "array", "items": {"type": "string", "enum": JOB_TYPES}},
    "locations": {"type": "array", "items": {"type": "string"}, "description": "Lowercase UK towns, or 'remote'. Never 'uk'."},
    "keywords": {"type": "array", "items": {"type": "string"}, "description": "Skills that must appear, e.g. python"},
    "exclude": {"type": "array", "items": {"type": "string"}, "description": "Title words to skip, e.g. senior"},
    "hide_no_sponsorship": {"type": "boolean", "description": "Hide adverts that say they won't sponsor"},
    "near_km": {"type": "integer", "description": "Match locations by distance (km) instead of by name; 0 = by name"},
}
TOOLS = [
    {"name": "search_jobs", "description": "Find open jobs at licensed sponsors and show them to the user as cards. Returns counts and the top results.",
     "input_schema": {"type": "object", "properties": {**_F, "text": {"type": "string", "description": "Free text to match anywhere in the job"}}}},
    {"name": "where_are_jobs", "description": "Show a map of where matching jobs are, with counts by city and region.",
     "input_schema": {"type": "object", "properties": _F}},
    {"name": "job_details", "description": "Full description and sponsor details for one job id.",
     "input_schema": {"type": "object", "properties": {"id": {"type": "string"}}, "required": ["id"]}},
    {"name": "check_sponsor", "description": "Is a company on the Home Office register of licensed sponsors?",
     "input_schema": {"type": "object", "properties": {"company": {"type": "string"}}, "required": ["company"]}},
    {"name": "notify_me", "description": "Save these filters as an alert. After each automatic update the user is notified about new matching jobs.",
     "input_schema": {"type": "object", "properties": {**_F, "label": {"type": "string", "description": "Short name, e.g. 'AI internships near Sheffield'"}}}},
    {"name": "overview", "description": "Totals by field and job type across everything collected.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "refresh_jobs", "description": "Fetch new listings from career pages and job sites for these filters (takes about a minute).",
     "input_schema": {"type": "object", "properties": _F}},
]


def _fd(inp: dict) -> dict:
    return {k: inp.get(k, EMPTY[k]) for k in FILTER_KEYS}


def _run_tool(name: str, inp: dict, runner, blocks: list, state: dict) -> str:
    try:
        if name == "search_jobs":
            jb = jobs_block(_fd(inp), inp.get("text", ""))
            state["filters"] = jb["filters"]
            blocks.append(jb)
            top = [{k: j[k] for k in ("id", "title", "company", "place", "job_type", "sponsorship_signal", "distance_km")}
                   for j in jb["jobs"][:10]]
            return json.dumps({"total": jb["total"], "counts": jb["counts"], "top": top, "shown_to_user": True})
        if name == "where_are_jobs":
            pb = places_block(_fd(inp))
            state["filters"] = pb["filters"]
            blocks.append(pb)
            return json.dumps({k: pb[k] for k in ("total", "regions", "cities", "remote")} | {"shown_to_user": True})
        if name == "job_details":
            r = db.reader(pipeline.DATA / "jobs.db").execute("SELECT * FROM jobs WHERE id=?", (inp["id"],)).fetchone()
            if not r:
                return json.dumps({"error": "No job with that id"})
            d = {k: r[k] for k in ("title", "company", "location", "salary", "url", "job_type", "category",
                                   "sponsorship_signal", "sponsor_name", "sponsor_routes")}
            d["emails"] = json.loads(r["emails"] or "[]")
            d["description"] = (r["description"] or "")[:6000]
            return json.dumps(d)
        if name == "check_sponsor":
            return check_sponsor(inp["company"])
        if name == "notify_me":
            f = _fd(inp)
            a, created = alerts.add_alert(f, inp.get("label") or assistant.describe(f))
            state["filters"] = f
            return json.dumps({"saved": created, "already_saved": not created, "label": a["label"],
                               "note": "Checked after every automatic update (every 6 hours)."})
        if name == "overview":
            return json.dumps(overview())
        if name == "refresh_jobs":
            started = runner.start(_fd(inp))
            state["filters"] = _fd(inp)
            blocks.append({"type": "refresh", "run_id": runner.run_id})
            return json.dumps({"started": started, "note": "Runs in the background; the page shows progress and results."})
    except SystemExit as exc:  # unknown category name
        return json.dumps({"error": str(exc)})
    return json.dumps({"error": f"Unknown tool {name}"})


def claude_reply(history: list[dict], prev_filters: dict, runner) -> dict | None:
    """Returns None when Claude isn't available, so the caller can fall back to rules."""
    try:
        import anthropic
    except ImportError:
        return None
    client = anthropic.Anthropic()
    _, cats = _cfg_cats()
    system = SYSTEM.format(categories=", ".join(list(cats) + ["Other"]), types=", ".join(JOB_TYPES))
    msgs: list[dict] = [{"role": m["role"], "content": m["text"]} for m in history if m.get("text")][-16:]
    if prev_filters and any(prev_filters.get(k) for k in FILTER_KEYS):
        msgs[-1]["content"] += f"\n\n(Filters currently on screen: {json.dumps(prev_filters)})"
    blocks: list[dict] = []
    state = {"filters": prev_filters}

    for _ in range(8):
        try:
            resp = client.beta.messages.create(
                model=MODEL, max_tokens=4000, system=system, tools=TOOLS, messages=msgs,
                output_config={"effort": "low"},
                betas=["server-side-fallback-2026-07-01"], fallbacks="default",
            )
        except TypeError:  # no credentials configured
            return None
        except anthropic.APIStatusError as exc:
            log.warning("Claude API error %s: %s", exc.status_code, exc.message)
            return None
        except anthropic.APIConnectionError as exc:
            log.warning("Could not reach Claude: %s", exc)
            return None

        if resp.stop_reason == "refusal":
            blocks.append({"type": "text", "text": "I can't help with that request."})
            break
        text = "".join(b.text for b in resp.content if b.type == "text").strip()
        if resp.stop_reason != "tool_use":
            if text:
                blocks.append({"type": "text", "text": text})
            break
        # Text written before tool calls goes above the results it introduces.
        if text:
            blocks.append({"type": "text", "text": text})
        msgs.append({"role": "assistant", "content": resp.content})
        results = []
        for b in resp.content:
            if b.type == "tool_use":
                out = _run_tool(b.name, b.input or {}, runner, blocks, state)
                results.append({"type": "tool_result", "tool_use_id": b.id, "content": out})
        msgs.append({"role": "user", "content": results})
    if blocks and not any(b["type"] in ("refresh",) for b in blocks):
        total = sum(b.get("total", 0) for b in blocks if b["type"] == "jobs")
        blocks.append(suggestions({**EMPTY, **(state["filters"] or {})}, total))
    return {"blocks": blocks, "filters": state["filters"], "engine": "claude"}


def reply(history: list[dict], prev_filters: dict, runner) -> dict:
    out = claude_reply(history, prev_filters, runner)
    if out is not None:
        return out
    return rules_reply(history[-1]["text"], prev_filters, runner, history)
