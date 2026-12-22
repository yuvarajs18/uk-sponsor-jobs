"""Rule-based tagging: job category, job type (internship etc.), sponsorship wording, emails."""
from __future__ import annotations

import html
import re

# Order matters: the first category whose keywords appear in the *title* wins.
# Keywords match at a word start ("account" matches "accounting"); 2-3 letter
# keywords like "ai" must be whole words.
DEFAULT_CATEGORIES: dict[str, list[str]] = {
    "AI / Machine Learning": [
        "machine learning", "ml", "mlops", "deep learning", "artificial intelligence", "ai", "llm",
        "nlp", "computer vision", "generative", "genai", "data scientist", "research scientist",
        "research engineer", "applied scientist", "member of technical staff", "prompt engineer",
    ],
    "Data Engineering / Analytics": [
        "data engineer", "data analyst", "analytics", "business intelligence", "bi", "data architect",
        "big data", "etl", "data platform", "databricks", "snowflake", "data science",
    ],
    "DevOps / Cloud / SRE": [
        "devops", "devsecops", "site reliability", "sre", "platform engineer", "cloud", "infrastructure",
        "kubernetes", "aws", "azure", "gcp", "terraform", "release engineer", "build engineer",
    ],
    "Cyber Security": ["security", "cyber", "penetration", "soc", "appsec", "threat", "fincrime", "fraud engineer"],
    "Mobile": ["ios", "android", "mobile", "react native", "flutter"],
    "Frontend": ["frontend", "front-end", "front end", "react developer", "ui engineer", "web developer"],
    "Backend": ["backend", "back-end", "back end", "java", "python developer", ".net", "golang", "node.js"],
    "Full Stack": ["full stack", "full-stack", "fullstack"],
    "Software Engineering": ["software", "developer", "programmer", "forward deployed", "solutions architect", "software architect"],
    "QA / Test": ["qa", "quality assurance", "test engineer", "tester", "sdet", "automation test"],
    "Embedded / Hardware": ["embedded", "firmware", "fpga", "hardware", "silicon", "electronics", "robotics", "asic", "verification"],
    "Blockchain / Web3": ["blockchain", "web3", "solidity", "crypto"],
    "Networking / IT": ["network engineer", "it support", "systems administrator", "sysadmin", "service desk", "it engineer"],
    "Quant / FinTech": ["quant", "quantitative", "algorithmic trading", "trading systems"],
    "Engineering (Other)": ["engineer", "engineering"],
    "Product / Design": ["product manager", "product owner", "product director", "head of product", "ux", "ui designer", "designer", "design"],
    "Science / Research": ["scientist", "research", "biology", "chemist", "pharmacolog", "characterisation", "formulation"],
    "Healthcare": ["nurse", "doctor", "physician", "pharmacist", "care assistant", "healthcare", "clinical"],
    "Finance / Accounting": ["accountant", "accounting", "accounts payable", "accounts receivable", "finance", "financial", "audit", "tax", "actuar", "revenue", "treasury", "payroll", "fp&a", "credit", "controller"],
    "Risk / Legal / Compliance": ["risk", "compliance", "legal", "counsel", "lawyer", "regulatory", "governance", "controls", "complaints"],
    "Sales / Marketing": ["sales", "marketing", "account executive", "account manager", "business development",
                          "partnerships", "growth", "media", "brand", "rvp", "customer director", "commercial"],
    "Customer Success / Support": ["customer success", "customer support", "onboarding", "support specialist", "customer experience"],
    "People / HR / Recruiting": ["recruit", "talent", "people", "hr", "employee relations", "learning", "workplace"],
    "Operations / Programme": ["operations", "programme", "program manager", "project manager", "delivery", "change", "supplier", "strategy", "chief of staff"],
}


def _pattern(words: list[str]) -> re.Pattern:
    alts = [rf"\b{re.escape(w)}\b" if len(w) <= 3 else rf"\b{re.escape(w)}" for w in words]
    return re.compile("|".join(alts), re.I)


_PATTERN_CACHE: dict[int, dict[str, re.Pattern]] = {}


def _compiled(cats: dict[str, list[str]]) -> dict[str, re.Pattern]:
    key = id(cats)
    if key not in _PATTERN_CACHE:
        _PATTERN_CACHE[key] = {c: _pattern(kw) for c, kw in cats.items()}
    return _PATTERN_CACHE[key]


_JOB_TYPES = [
    ("Internship", r"\bintern(ship)?s?\b|\bplacement\b|summer (analyst|associate|programme)|work experience|industrial year|year in industry"),
    ("Graduate", r"\bgraduate\b|\bgrad\b|early careers?|entry[- ]level|new grad"),
    ("Apprenticeship", r"\bapprentice(ship)?\b"),
    ("Contract", r"\bcontract(or)?\b|\bfixed[- ]term\b|\bftc\b|\bfreelance\b|\b\d+ ?(m|months?)\b"),
    ("Part-time", r"\bpart[- ]time\b"),
]

_SPONSOR_NO = re.compile(
    r"(unable|not able|cannot|can ?not|can't|do not|don't|does not|doesn't|will not|won't|are not|aren't|not in a position)"
    r"( to)?( currently)?( be)?( able to)? (offer|provide|support|sponsor)[a-z ]{0,30}(sponsor|visa)"
    r"|no (visa )?sponsorship|sponsorship (is )?not (available|offered|provided|possible)"
    r"|without (the need for |requiring )?(visa )?sponsorship|not eligible for sponsorship",
    re.I,
)
_SPONSOR_YES = re.compile(
    r"(visa )?sponsorship (is |can be |will be )?(available|offered|provided|considered)"
    r"|(we|can|will) (can |will |are able to |do )?(offer |provide )?(visa )?sponsor(ship)?"
    r"|skilled worker (visa|route)|tier ?2|sponsor (your |a )?visa|global talent",
    re.I,
)

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_EMAIL_SKIP = re.compile(r"noreply|no-reply|donotreply|example\.|\.(png|jpe?g|gif|svg)$|privacy|gdpr|dpo@|dataprotection", re.I)


def html_to_text(raw: str | None) -> str:
    if not raw:
        return ""
    text = html.unescape(raw)  # Greenhouse double-escapes its HTML
    text = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</h\d>", "\n", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = html.unescape(text)
    text = re.sub(r"[ \t\xa0]+", " ", text)
    return re.sub(r"\n\s*\n+", "\n\n", text).strip()


def categorise(title: str, description: str = "", categories: dict[str, list[str]] | None = None) -> tuple[str, list[str]]:
    pats = _compiled(categories or DEFAULT_CATEGORIES)
    in_title = [c for c, p in pats.items() if p.search(title)]
    if in_title:
        return in_title[0], in_title
    # Title gives no clue ("Member of Staff", "Transcription Specialist"). Descriptions
    # are dominated by company boilerplate, so don't guess from them; Claude
    # enrichment (if enabled) assigns a category from the full text instead.
    return "Other", []


def job_type(title: str, description: str, contract_hint: str = "") -> str:
    t = title.lower()
    for label, pattern in _JOB_TYPES:
        if re.search(pattern, t):
            return label
    # The source's own contract field is reliable; the body only for unambiguous phrases
    # ("12 months" in a body is usually about onboarding, not contract length).
    hint = contract_hint.lower()
    for label, pattern in _JOB_TYPES:
        if re.search(pattern, hint):
            return label
    body = description[:1500].lower()
    if re.search(r"\bapprenticeship\b", body):
        return "Apprenticeship"
    if re.search(r"fixed[- ]term contract|\bftc\b|this is a contract (role|position)|\bcontract role\b", body):
        return "Contract"
    if re.search(r"\bpart[- ]time (role|position)\b", body):
        return "Part-time"
    return "Full-time"


def sponsorship_signal(description: str) -> str:
    if _SPONSOR_NO.search(description):
        return "Says NO sponsorship"
    if _SPONSOR_YES.search(description):
        return "Mentions sponsorship"
    return "Not mentioned"


def extract_emails(*texts: str) -> list[str]:
    found: list[str] = []
    for text in texts:
        for e in _EMAIL.findall(text or ""):
            e = e.strip(".").lower()
            if not _EMAIL_SKIP.search(e) and e not in found:
                found.append(e)
    return found
