"""Turns a typed request ("AI and devops internships in London, no senior roles")
into an action plus search filters.

Uses Claude when credentials are available, and a built-in rule parser otherwise,
so the web page works either way.
"""
from __future__ import annotations

import difflib
import json
import logging
import re

from .filters import JOB_TYPES
from .sources import UK_PLACES

log = logging.getLogger(__name__)
MODEL = "claude-opus-5-5"

# phrase -> category; longer phrases are checked first
CATEGORY_WORDS = {
    "AI / Machine Learning": ["artificial intelligence", "machine learning", "data science", "data scientist",
                              "deep learning", "computer vision", "genai", "llm", "nlp", "ml", "ai"],
    "DevOps / Cloud / SRE": ["site reliability", "devops", "devsecops", "sre", "cloud", "platform engineering",
                             "infrastructure", "kubernetes", "infra"],
    "Data Engineering / Analytics": ["data engineering", "data engineer", "data analyst", "analytics", "bi", "data"],
    "Cyber Security": ["cyber security", "cybersecurity", "security", "cyber", "infosec"],
    "Mobile": ["mobile", "ios", "android"],
    "Frontend": ["front end", "front-end", "frontend"],
    "Backend": ["back end", "back-end", "backend"],
    "Full Stack": ["full stack", "full-stack", "fullstack"],
    "Software Engineering": ["software", "developer", "swe", "programming", "coding"],
    "QA / Test": ["quality assurance", "qa", "testing", "tester"],
    "Embedded / Hardware": ["embedded", "firmware", "hardware", "robotics", "silicon"],
    "Blockchain / Web3": ["blockchain", "web3", "crypto"],
    "Networking / IT": ["networking", "it support", "sysadmin"],
    "Quant / FinTech": ["quant", "quantitative"],
    "Product / Design": ["product management", "product manager", "product", "ux", "design"],
    "Science / Research": ["research", "science", "biology", "chemistry"],
    "Finance / Accounting": ["finance", "accounting", "accountant"],
    "Sales / Marketing": ["sales", "marketing"],
    "Healthcare": ["healthcare", "nursing", "nurse", "clinical"],
    "People / HR / Recruiting": ["hr", "recruiting", "recruiter", "people team"],
    "Operations / Programme": ["operations", "programme management", "project management"],
}
TYPE_WORDS = {
    "Internship": ["internships", "internship", "interns", "intern", "placement", "placements", "summer"],
    "Graduate": ["graduate", "graduates", "grad", "new grad", "entry level", "entry-level", "early careers"],
    "Apprenticeship": ["apprenticeship", "apprenticeships", "apprentice"],
    "Contract": ["contract", "contracts", "contractor", "freelance"],
    "Part-time": ["part time", "part-time"],
    "Full-time": ["full time", "full-time", "permanent"],
}
TECH_WORDS = ["python", "java", "javascript", "typescript", "golang", "rust", "c++", "c#", "scala", "kotlin",
              "swift", "react", "node", "sql", "spark", "pytorch", "tensorflow", "aws", "azure", "gcp",
              "terraform", "docker", "kubernetes", "ansible", "linux", "kafka", "snowflake", "databricks"]
UPDATE_WORDS = re.compile(r"\b(refresh|update|fetch|re-?run|(search|look|check) (again|anew)|search (the )?(web|sites|job sites|internet)|find (new|more|latest|fresh)|new listings|scan)\b", re.I)
SPONSOR_WORDS = re.compile(r"\b(sponsor|sponsorship|sponsors|visa)\b", re.I)
# The whole register is UK, so country words aren't a location filter.
_COUNTRY = {"united kingdom", "uk", "england", "great britain", "remote uk", "remote - uk"}
PLACES = sorted([p for p in UK_PLACES if p not in _COUNTRY] + ["remote"], key=len, reverse=True)


# How the person feels or who they are, so replies can meet them where they are.
MOODS = {
    "worried": r"\b(worr(y|ied|ying)|stress(ed|ful)?|anxious|nervous|scared|panic\w*|overwhelm\w*|struggl\w*|hard time|"
               r"desperate|hopeless|losing hope|give up|tough|difficult|depress\w*|frustrat\w*|lost|confus\w*)\b",
    "rejected": r"\b(reject\w*|no luck|nothing works|ghosted|turned down|no replies|no response|unsuccessful|didn'?t get)\b",
    "excited": r"\b(excited|can'?t wait|great news|got (an|the) (interview|offer)|offer!|yay|amazing)\b",
    "thanks": r"\b(thanks?|thank you|thx|cheers|appreciate\w*|helpful|perfect|awesome|love (it|this))\b",
    "hello": r"^\s*(hi+|hello|hey+|hiya|good (morning|afternoon|evening)|yo)\b",
}
PROFILE = {
    "masters": r"\b(master'?s|masters|msc|ma|mba|postgrad\w*|post-?graduate)\b",
    "phd": r"\b(phd|doctoral|doctorate)\b",
    "undergrad": r"\b(undergrad\w*|bachelor'?s|bsc|ba|first year|second year|third year|final year|uni student)\b",
    "student": r"\b(student|studying|study|course|university|uni|college|dissertation|semester|term)\b",
    "graduate_visa": r"\b(graduate visa|graduate route|psw|post[- ]study)\b",
    "career_change": r"\b(career change|switch(ing)? careers?|new to (tech|the field)|changing careers?)\b",
}
NEAR = re.compile(r"\b(near|nearby|around|close to|closest to|commut\w*|surrounding|local to|in and around|outskirts)\b", re.I)
WITHIN = re.compile(r"\bwithin\s+(\d{1,3})\s*(km|kms|kilomet\w*|mi|miles?)\b", re.I)
# "mentioning kubernetes", "that use pytorch", "working on robotics": search inside the description.
DESC_TERMS = re.compile(r"\b(?:mention(?:s|ing)?|involv(?:es|ing)|us(?:es|ing)|working (?:on|with)|about|with experience in|"
                        r"related to|focused on|in the field of)\s+([a-z0-9+#./ -]{2,40}?)(?=[,.;!?]|\s+(?:and|or|in|near|for|at|that|which|within|around|close|of|from|with|please|jobs?|roles?|internships?|positions?)\b|$)", re.I)
_STOP = {"the", "a", "an", "it", "this", "that", "me", "my", "visa", "visas", "sponsorship", "jobs", "job", "roles", "role",
         "work", "uk", "london", "remote", "them", "those", "these", "you", "something", "anything"}


def _fuzzy_places(t: str, exact: list[str]) -> list[tuple[str, str]]:
    """Typos in town names ("mancheter" -> manchester). Returns (typed, place) pairs."""
    single = [p for p in PLACES if " " not in p and len(p) >= 5]
    out = []
    for w in set(re.findall(r"[a-z]{5,}", t)):
        if w in PLACES or any(w in e for e in exact):
            continue
        hit = difflib.get_close_matches(w, single, n=1, cutoff=0.84)
        if hit and hit[0][0] == w[0] and hit[0] not in exact:
            out.append((w, hit[0]))
    return out


def _find(text: str, phrase: str) -> bool:
    return re.search(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])", text) is not None


def parse_rules(text: str) -> dict:
    t = text.lower()
    used: list[str] = []

    def take(table: dict[str, list[str]]) -> list[str]:
        out = []
        for name, words in table.items():
            for w in sorted(words, key=len, reverse=True):
                if _find(t, w) and not any(w in u for u in used):
                    used.append(w)
                    if name not in out:
                        out.append(name)
                    break
        return out

    job_types = take(TYPE_WORDS)
    categories = take(CATEGORY_WORDS)
    # "frontend developer": the specific category is enough, "developer" shouldn't widen it
    if "Software Engineering" in categories and {"Frontend", "Backend", "Full Stack", "Mobile"} & set(categories):
        categories.remove("Software Engineering")
    # "AI internships" shouldn't also mean "Full-time" because the word "permanent" never came up, etc.
    locations = [p for p in PLACES if _find(t, p)]
    locations = [p for p in locations if not any(p != q and p in q for q in locations)]
    corrections = _fuzzy_places(t, locations)
    locations += [p for _, p in corrections]
    near_km = 0
    m = WITHIN.search(t)
    if m:
        n = int(m.group(1))
        near_km = round(n * 1.609) if m.group(2).startswith("mi") else n
    elif NEAR.search(t) and locations:
        near_km = 40
    keywords = [w for w in TECH_WORDS if _find(t, w) and w not in used]
    for m in DESC_TERMS.finditer(t):
        term = " ".join(m.group(1).strip(" -/").split()[:3])
        if term and term not in _STOP and term not in keywords and not any(term == w for ws in CATEGORY_WORDS.values() for w in ws) \
                and not any(term == w for ws in TYPE_WORDS.values() for w in ws) and term not in PLACES:
            keywords.append(term)
    exclude = re.findall(r"\b(?:no|not|without|exclude|excluding|except)\s+(senior|lead|principal|staff|director|manager|head)s?\b", t)
    hide_no = bool(SPONSOR_WORDS.search(t)) and not re.search(r"\b(any|all|regardless)\b.{0,20}sponsor", t)
    return {
        "action": "update" if UPDATE_WORDS.search(t) else "search",
        "categories": categories,
        "job_types": job_types,
        "locations": locations,
        "keywords": [k for k in keywords if k not in ("kubernetes",) or "DevOps / Cloud / SRE" not in categories],
        "exclude": exclude,
        "hide_no_sponsorship": hide_no,
        "near_km": near_km,
        # not filters: how to talk to them
        "corrections": corrections,
        "moods": [k for k, rx in MOODS.items() if re.search(rx, t)],
        "profile": [k for k, rx in PROFILE.items() if re.search(rx, t)],
    }


def _schema(categories: list[str]) -> dict:
    arr = lambda items: {"type": "array", "items": items}  # noqa: E731
    return {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["search", "update"],
                       "description": "update = fetch fresh jobs from the internet first; search = look at jobs already collected"},
            "categories": arr({"type": "string", "enum": categories}),
            "job_types": arr({"type": "string", "enum": JOB_TYPES}),
            "locations": arr({"type": "string"}),
            "keywords": arr({"type": "string"}),
            "exclude": arr({"type": "string"}),
            "hide_no_sponsorship": {"type": "boolean"},
        },
        "required": ["action", "categories", "job_types", "locations", "keywords", "exclude", "hide_no_sponsorship"],
        "additionalProperties": False,
    }


_SYSTEM = """You turn a job seeker's request into search filters for a database of UK jobs at
employers licensed to sponsor visas. Rules:
- categories / job_types: pick only from the allowed values; empty means "any".
- locations: lowercase UK towns or "remote" the user named. Never "uk" or "england" (every job is in the UK).
- keywords: specific skills or technologies the user requires (e.g. "python"); not category words.
- exclude: title words the user wants to avoid (e.g. "senior").
- hide_no_sponsorship: true if the user cares about visa sponsorship.
- action: "update" only if the user asks to refresh, fetch new jobs or search the internet again."""


def parse_with_claude(text: str, categories: list[str]) -> dict | None:
    try:
        import anthropic
        client = anthropic.Anthropic()
        resp = client.beta.messages.create(
            model=MODEL,
            max_tokens=1500,
            system=_SYSTEM,
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": _schema(categories)}},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": text}],
        )
    except TypeError:  # no credentials configured
        return None
    except ImportError:
        return None
    except anthropic.APIStatusError as exc:
        log.warning("Claude API error %s: %s", exc.status_code, exc.message)
        return None
    except anthropic.APIConnectionError as exc:
        log.warning("Could not reach Claude: %s", exc)
        return None
    if resp.stop_reason != "end_turn":
        return None
    try:
        return json.loads(next(b.text for b in resp.content if b.type == "text"))
    except (StopIteration, json.JSONDecodeError):
        return None


def understand(text: str, categories: list[str]) -> tuple[dict, str]:
    """Returns (plan, engine) where engine is 'claude' or 'rules'."""
    plan = parse_with_claude(text, categories)
    if plan is not None:
        return plan, "claude"
    return parse_rules(text), "rules"


def describe(plan: dict) -> str:
    """Plain-English version of the filters, for the agent's reply."""
    plural = {"Internship": "internships", "Graduate": "graduate roles", "Apprenticeship": "apprenticeships",
              "Contract": "contract roles", "Part-time": "part-time roles", "Full-time": "full-time roles"}
    what = " or ".join(c.split(" / ")[0] for c in plan["categories"])
    kinds = " and ".join(plural.get(t, t) for t in plan["job_types"]) or "jobs"
    s = f"{what} {kinds}".strip() if what else kinds
    places = [("remote" if l == "remote" else l.title()) for l in plan["locations"]]
    if places:
        s += (" near " if plan.get("near_km") else " in ") + " or ".join(places)
    if plan["keywords"]:
        s += " mentioning " + " or ".join(plan["keywords"])
    if plan["exclude"]:
        s += ", skipping " + ", ".join(plan["exclude"]) + " roles"
    return s
