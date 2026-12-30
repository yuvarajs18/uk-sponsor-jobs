"""Local web app for the agent: chat with it, browse and filter jobs, run fresh searches.

    python run.py serve        -> http://127.0.0.1:8765

Standard library only. Listens on 127.0.0.1, so it is reachable from this computer only.
"""
from __future__ import annotations

import json
import re
import logging
import sqlite3
import threading
import webbrowser
from collections import Counter, deque
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from http.cookies import SimpleCookie

import os

from . import alerts, assistant, auth, chat, chats, cloud, db, notify, pipeline, repo, skills, store, tracker, userdata
from .sources import adzuna, reed
from .filters import JOB_TYPES, Filters

log = logging.getLogger(__name__)
STATIC = Path(__file__).parent / "static"
APP = STATIC / "app"  # built React app (cd web && npm run build)
TYPES = {".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".png": "image/png",
         ".woff2": "font/woff2", ".json": "application/json", ".html": "text/html; charset=utf-8", ".ico": "image/x-icon", ".txt": "text/plain; charset=utf-8", ".xml": "application/xml"}
LIST_FIELDS = ("id", "title", "company", "location", "salary", "url", "category", "job_type",
               "sponsorship_signal", "sponsor_name", "sponsor_routes", "emails", "ai_summary",
               "source", "posted_at", "first_seen")


def adzuna_reed_status() -> dict:
    return {"adzuna": adzuna.enabled(), "reed": reed.enabled(),
            "boards": len(pipeline.load_config().get("boards", [])) + len(json.loads(
                (pipeline.DATA / "boards.json").read_text()) if (pipeline.DATA / "boards.json").exists() else [])}


# ---------------------------------------------------------------- update runner
class UpdateRunner:
    """Runs pipeline.run_update in a background thread and keeps its log for the page."""

    def __init__(self):
        self.lock = threading.Lock()
        self.running = False
        self.lines: deque[str] = deque(maxlen=200)
        self.result: dict | None = None
        self.error: str | None = None
        self.run_id = 0
        handler = logging.Handler()
        handler.emit = lambda rec: self.running and self.lines.append(rec.getMessage())  # type: ignore[assignment]
        handler.setLevel(logging.INFO)
        logging.getLogger("agent").addHandler(handler)

    def start(self, filters: dict, scheduled: bool = False) -> bool:
        with self.lock:
            if self.running:
                return False
            self.running, self.result, self.error = True, None, None
            self.lines.clear()
            self.run_id += 1
        threading.Thread(target=self._run, args=(filters, scheduled), daemon=True).start()
        return True

    def _run(self, filters: dict, scheduled: bool = False):
        try:
            overrides = {k: v for k, v in filters.items() if v}
            # Scheduled runs check everything and pop up a Mac notification; ones you start show in the page.
            self.result = pipeline.run_update(use_config_filters=False, desktop_notify=scheduled, **overrides)
        except BaseException as exc:  # SystemExit from a bad filter name included
            log.exception("Update failed")
            self.error = str(exc)
        finally:
            self.running = False

    def status(self) -> dict:
        return {"running": self.running, "run_id": self.run_id, "log": list(self.lines)[-30:],
                "result": self.result, "error": self.error}


RUNNER = UpdateRunner()
SCHEDULE = {"every_hours": 0, "next": None}


def _last_run_time():
    from datetime import datetime
    row = db.reader(pipeline.DATA / "jobs.db").execute("SELECT MAX(finished) FROM runs").fetchone()
    return datetime.fromisoformat(row[0]) if row and row[0] else None


def start_schedule(every_hours: float) -> None:
    """Update every N hours while the page server runs. Picks up where it left off after a restart."""
    import time
    from datetime import datetime, timedelta, timezone
    SCHEDULE["every_hours"] = every_hours

    def loop():
        while True:
            try:
                tick()
            except Exception:  # never let one bad run stop future updates
                log.exception("Scheduler problem; retrying in 10 minutes")
                time.sleep(600)

    def tick():
        while True:
            try:
                store.backup()
            except Exception:
                log.exception("Database backup failed")
            last = _last_run_time()
            due = (last + timedelta(hours=every_hours)) if last else datetime.now(timezone.utc)
            SCHEDULE["next"] = due.isoformat(timespec="minutes")
            wait = (due - datetime.now(timezone.utc)).total_seconds()
            if wait > 0:
                time.sleep(min(wait, 600))  # re-check every 10 minutes (sleep/wake, manual runs)
                continue
            log.info("Scheduled update starting")
            if not RUNNER.start({}, scheduled=True):
                time.sleep(120)
                continue
            while RUNNER.running:
                time.sleep(5)
    threading.Thread(target=loop, daemon=True, name="schedule").start()
ENGINE = {"name": "rules"}  # what answered last: "claude" or "rules"


# ---------------------------------------------------------------- data helpers
def _con() -> sqlite3.Connection:
    return db.reader(pipeline.DATA / "jobs.db")


def _filters(d: dict) -> Filters:
    cfg = pipeline.load_config()
    return Filters.build(cfg, pipeline.categories(cfg), use_config=False,
                         **{k: v for k, v in d.items() if v})


_ROLE_START = re.compile(
    r"(about the role|the role|about this role|the opportunity|what you('|’)ll do|what you will do|in this role|"
    r"responsibilities|your role|the team|about the team|you will|you'll)\b[:\s]*", re.I)


def role_snippet(desc: str, n: int = 320) -> str:
    """Preview from the part about the job, skipping the "About <company>" opening."""
    m = _ROLE_START.search(desc, 0, 4000)
    text = desc[m.start():] if m and m.start() > 80 else desc
    text = " ".join(text.split())
    return text[:n].rsplit(" ", 1)[0] + "…" if len(text) > n else text


def query_jobs(fd: dict, text: str = "", limit: int = 400) -> dict:
    flt = _filters(fd)
    con = _con()
    rows = con.execute("SELECT * FROM jobs WHERE active=1 ORDER BY first_seen DESC, title").fetchall()
    total_open = len(rows)
    rows = [r for r in rows if flt.match_row(r)]
    if text:
        t = text.lower()
        rows = [r for r in rows if t in " ".join(str(r[c] or "") for c in ("title", "company", "location", "description", "ai_skills")).lower()]

    # sponsorship wording first: say-yes, then not stated, then say-no
    order = {"Mentions sponsorship": 0, "Not mentioned": 1, "Says NO sponsorship": 2}
    rows.sort(key=lambda r: order.get(r["sponsorship_signal"], 1))
    jobs = []
    for r in rows[:limit]:
        j = {k: r[k] for k in LIST_FIELDS}
        j["emails"] = json.loads(r["emails"] or "[]")
        j["snippet"] = r["ai_summary"] or role_snippet(r["description"] or "")
        jobs.append(j)
    return {
        "filters": flt.to_dict(),
        "total": len(rows),
        "total_open": total_open,
        "counts": {
            "sponsor_yes": sum(r["sponsorship_signal"] == "Mentions sponsorship" for r in rows),
            "sponsor_no": sum(r["sponsorship_signal"] == "Says NO sponsorship" for r in rows),
            "with_email": sum(r["emails"] not in (None, "", "[]") for r in rows),
            "companies": len({r["company"] for r in rows}),
        },
        "jobs": jobs,
    }


_REG_COUNT: dict = {}


def _register_count(f: Path) -> int:
    """Organisations on the register (unique names), counted once per file."""
    if f not in _REG_COUNT:
        import csv
        with f.open(newline="", encoding="utf-8-sig", errors="replace") as fh:
            _REG_COUNT[f] = len({(r[0] or "").strip().lower() for r in csv.reader(fh) if r} ) - 1
    return _REG_COUNT[f]


def meta() -> dict:
    cfg = pipeline.load_config()
    con = _con()
    cats = Counter(r[0] for r in con.execute("SELECT category FROM jobs WHERE active=1"))
    types = Counter(r[0] for r in con.execute("SELECT job_type FROM jobs WHERE active=1"))
    last = con.execute("SELECT * FROM runs ORDER BY started DESC LIMIT 1").fetchone()
    regs = sorted((pipeline.DATA / "sponsors").glob("*.csv"))
    return {
        "categories": [{"name": c, "count": cats.get(c, 0)} for c in list(pipeline.categories(cfg)) + ["Other"]],
        "job_types": [{"name": t, "count": types.get(t, 0)} for t in JOB_TYPES],
        "last_run": dict(last) if last else None,
        "register_release": regs[-1].stem[-10:] if regs else None,
        "register_sponsors": _register_count(regs[-1]) if regs else None,
        "sources": adzuna_reed_status(),
        "email_ready": notify.configured(),
    }


def safe_url(u) -> str:
    """Only web links. Blocks javascript:, data: and other schemes from scraped adverts."""
    u = (u or "").strip() if isinstance(u, str) else ""
    return u[:2000] if urlparse(u).scheme in ("http", "https") else ""


def preview() -> dict:
    """A few real jobs for the public landing page: different employers, mostly 'sponsors', one 'silent'."""
    jb = chat.jobs_block({}, "", limit=400)
    keep = ("id", "title", "company", "place", "job_type", "category", "sponsorship_signal")
    picked, seen = [], set()
    for want, k in (("Mentions sponsorship", 3), ("Not mentioned", 1)):
        for j in jb["jobs"]:
            if sum(1 for p in picked if p["sponsorship_signal"] == want) >= k:
                break
            if j["sponsorship_signal"] == want and j["company"] not in seen and len(j["title"]) < 48:
                seen.add(j["company"])
                picked.append({x: j.get(x) for x in keep})
    return {"total": jb["total"], "jobs": picked}


def job_detail(job_id: str) -> dict | None:
    r = _con().execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
    if not r:
        return None
    d = dict(r)
    for k in ("emails", "ai_skills", "categories"):
        d[k] = json.loads(d[k] or "[]")
    d["fit"] = skills.fit(chat.profile_skills(), d.get("description") or "", d.get("title") or "")
    d["skills_wanted"] = skills.extract(f"{d.get('title')}\n{d.get('description')}")
    d["tracker"] = tracker.load().get(job_id)
    d["url"] = safe_url(d.get("url"))
    d["emails"] = [e for e in d["emails"] if isinstance(e, str) and auth.EMAIL_RX.match(e)]
    return d


def ask(text: str) -> dict:
    cfg = pipeline.load_config()
    cats = list(pipeline.categories(cfg)) + ["Other"]
    plan, engine = assistant.understand(text, cats)
    fd = {k: plan[k] for k in ("categories", "job_types", "locations", "keywords", "exclude", "hide_no_sponsorship")}
    try:
        data = query_jobs(fd)
    except SystemExit as exc:  # unknown category from a stray model value
        return {"reply": str(exc), "engine": engine}
    plan_text = assistant.describe(plan)
    n, c = data["total"], data["counts"]
    if plan["action"] == "update":
        started = RUNNER.start(fd)
        reply = (f"Searching job sites and company career pages for {plan_text}. "
                 "Results appear here when the search finishes." if started
                 else "A search is already running. I'll show its results when it finishes.")
    elif n == 0:
        reply = (f"No open {plan_text} among the {data['total_open']} jobs collected so far. "
                 "Ask me to search again to fetch new listings, or widen the filters.")
    else:
        reply = f"{n} open {plan_text}, at {c['companies']} licensed sponsor{'s' if c['companies'] != 1 else ''}."
        if c["sponsor_yes"]:
            reply += f" {c['sponsor_yes']} {'says it sponsors' if c['sponsor_yes'] == 1 else 'say they sponsor'} visas."
        if c["sponsor_no"]:
            one = c["sponsor_no"] == 1
            reply += f" {c['sponsor_no']} {'says it won' if one else 'say they won'}'t sponsor" + (
                f" and {'is' if one else 'are'} hidden." if fd["hide_no_sponsorship"] else ", marked in red.")
        if c["with_email"]:
            reply += f" {c['with_email']} {'lists' if c['with_email'] == 1 else 'list'} an email to apply to."
    return {**data, "reply": reply, "engine": engine, "action": plan["action"]}


# ---------------------------------------------------------------- safety limits
MAX_BODY = 256 * 1024          # bytes per request (a CV is at most 60,000 characters)
BIG_BODY = {"/api/chats/save": 1_600_000}  # a saved chat carries the job results it shows
MAX_THREADS = 64               # requests handled at once; more get "busy, try again"
CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
       "font-src https://fonts.gstatic.com; img-src 'self' data: https://tile.openstreetmap.org; connect-src 'self'{connect}; "
       "frame-ancestors 'none'; base-uri 'none'; form-action 'self'; object-src 'none'")


def csp() -> str:
    """With Supabase, the page also talks to Supabase Auth directly (sign-in, password reset)."""
    return CSP.format(connect=f" {cloud.url()}" if cloud.enabled() else "")


HOSTED = bool(os.getenv("VERCEL") or os.getenv("USE_SNAPSHOT"))  # jobs come from the updater's snapshot in Storage
UPDATES_ELSEWHERE = "New jobs are fetched automatically every 6 hours, so there’s nothing to start here."
GENERIC_ERROR = "Something went wrong on our side. Please try again in a moment."


class BadRequest(Exception):
    def __init__(self, message: str, status: int = 400):
        super().__init__(message)
        self.status = status


class _Limiter:
    """In-memory sliding-window limits for busy endpoints (per account or address)."""

    def __init__(self):
        self.hits: dict[str, deque] = {}
        self.lock = threading.Lock()

    def ok(self, key: str, limit: int, window_s: float) -> bool:
        import time
        now = time.monotonic()
        with self.lock:
            if len(self.hits) > 10000:
                self.hits.clear()
            q = self.hits.setdefault(key, deque())
            while q and now - q[0] > window_s:
                q.popleft()
            if len(q) >= limit:
                return False
            q.append(now)
            return True


LIMITS = _Limiter()
RATE = {"/api/chat": (30, 60), "/api/ask": (30, 60), "/api/update": (4, 3600), "/api/jobs": (120, 60),
        "/api/places": (120, 60), "/api/profile": (30, 60), "/api/tracker": (120, 60), "/api/alerts": (30, 60),
        "/api/home": (60, 60), "/api/job": (240, 60), "/api/chats/save": (120, 60), "/api/chats": (60, 60)}


def allowed_hosts(port: int) -> set[str]:
    """Host headers we answer to. Blocks DNS-rebinding (a website pointing its own name at 127.0.0.1)."""
    import os
    extra = {h.strip().lower() for h in os.getenv("ALLOWED_HOSTS", "").split(",") if h.strip()}
    return {f"127.0.0.1:{port}", f"localhost:{port}", f"[::1]:{port}"} | extra


def _int(v, default: int, lo: int, hi: int) -> int:
    try:
        return max(lo, min(int(v), hi))
    except (TypeError, ValueError):
        return default


def _str(v, n: int) -> str:
    return v[:n] if isinstance(v, str) else ""


def _flt(v) -> dict:
    return alerts.clean_filters(v if isinstance(v, dict) else {})


# ---------------------------------------------------------------- home
_FIT_CACHE: dict = {}


def home(user: dict) -> dict:
    """The signed-in Home page: what's new since last visit, best matches, applications, alerts."""
    from datetime import datetime, timedelta, timezone
    prev = repo.touch_visit()
    since = prev or (datetime.now(timezone.utc) - timedelta(days=7)).isoformat(timespec="seconds")
    con = _con()
    new_rows = con.execute("SELECT * FROM jobs WHERE active=1 AND first_seen > ? ORDER BY first_seen DESC LIMIT 2000",
                           (since,)).fetchall()
    my_alerts = alerts.list_alerts()
    flts = []
    for a in my_alerts:
        try:
            flts.append((a, _filters(a["filters"])))
        except SystemExit:
            continue
    per_alert = [{**a, "new": sum(1 for r in new_rows if f.match_row(r))} for a, f in flts]
    relevant = [r for r in new_rows if not flts or any(f.match_row(r) for _, f in flts)]
    order = {"Mentions sponsorship": 0, "Not mentioned": 1, "Says NO sponsorship": 2}
    new_cards = [chat.card(r) for r in relevant[:300]]
    new_cards.sort(key=lambda j: (-(j["fit"]["score"] if j.get("fit") else -1), order.get(j["sponsorship_signal"], 1)))

    best: list[dict] = []
    if chat.profile_skills():
        key = (skills.profile_version(), chat.overview()["last_run"])
        if key not in _FIT_CACHE:
            _FIT_CACHE.clear()
            rows = con.execute("SELECT * FROM jobs WHERE active=1 AND sponsorship_signal != 'Says NO sponsorship'").fetchall()
            scored = []
            for r in rows:
                f = skills.fit(chat.profile_skills(), r["description"] or "", r["title"] or "")
                if f and f["score"] >= 40 and len(f["have"]) >= 2:
                    # A 100% match on 2 skills says less than 80% of 6: weigh by how many skills overlap.
                    strength = f["score"] * min(len(f["have"]), 5) / 5
                    scored.append((strength, order.get(r["sponsorship_signal"], 1), r))
            scored.sort(key=lambda x: (-x[0], x[1]))
            _FIT_CACHE[key] = [chat.card(r) for _, _, r in scored[:8]]
        best = _FIT_CACHE[key]

    apps = list(tracker.load().values())
    stages = {s: sum(1 for a in apps if a.get("stage") == s) for s in tracker.STAGES}
    yes = con.execute("SELECT COUNT(*) FROM jobs WHERE active=1 AND sponsorship_signal='Mentions sponsorship'").fetchone()[0]
    ov = chat.overview()
    return {
        "since": prev, "first_visit": prev is None,
        "new_total": len(relevant), "new_all": len(new_rows), "new_jobs": new_cards[:6],
        "best_matches": best, "has_profile": bool(chat.profile_skills()),
        "alerts": per_alert, "stages": stages, "applications": len(apps), "nudges": tracker.nudges(),
        "recent_apps": sorted(apps, key=lambda a: a.get("updated", ""), reverse=True)[:4],
        "stats": {"open_jobs": ov["open_jobs"], "employers": ov["employers"], "sponsor_yes": yes,
                  "last_run": ov["last_run"], "schedule": SCHEDULE},
    }


# ---------------------------------------------------------------- HTTP
class Handler(BaseHTTPRequestHandler):
    server_version = "SponsorJobs"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    timeout = 30  # seconds a client may take to send its request (stops slow-drip connections)
    PAGES = ("/login", "/signup", "/reset", "/app")  # drawn in the browser from app.html
    PUBLIC_PAGES = re.compile(r"/(?:about|guides(?:/[a-z0-9-]+)?)?/?")  # built as HTML by web/prerender.mjs
    PUBLIC_FILES = ("/robots.txt", "/sitemap.xml", "/og.png", "/logo.png")
    PUBLIC_API = ("/api/overview", "/api/auth/me", "/api/preview", "/api/config")
    user: dict | None = None
    _set_cookie: str | None = None

    def log_message(self, fmt, *args):  # keep the terminal quiet
        log.debug(fmt, *args)

    # ---------------- helpers
    def _ip(self) -> str:
        return self.client_address[0] if self.client_address else "?"

    def _token(self) -> str | None:
        try:
            c = SimpleCookie(self.headers.get("Cookie") or "")
        except Exception:  # a malformed cookie header is treated as no cookie
            return None
        return c[auth.COOKIE].value if auth.COOKIE in c else None

    def _bearer(self) -> str | None:
        h = self.headers.get("Authorization") or ""
        return (h[7:].strip() or None) if h[:7].lower() == "bearer " else None

    def _auth(self) -> dict | None:
        """Who is making this request; per-account data is then read and written for them only."""
        if cloud.enabled():  # Supabase Auth: the page sends its access token; Supabase confirms it
            tok = self._bearer()
            self.user = cloud.user_for(tok)
            userdata.set_user(self.user["id"] if self.user else None, tok if self.user else None)
            return self.user
        self.user = auth.user_for(self._token())
        userdata.set_user(self.user["id"] if self.user else None)
        return self.user

    def _cookie(self, token: str | None):
        secure = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
        age = auth.SESSION_DAYS * 86400 if token else 0
        self._set_cookie = f"{auth.COOKIE}={token or ''}; Path=/; HttpOnly; SameSite=Lax; Max-Age={age}{secure}"

    def _send(self, body: bytes, ctype: str, status: int = 200, cache: str = "no-store"):
        self.send_response(status)
        if self._set_cookie:
            self.send_header("Set-Cookie", self._set_cookie)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")  # map tiles need the site name
        self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=(), payment=()")
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        if ctype.startswith("text/html"):
            self.send_header("Content-Security-Policy", csp())
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, obj, status: int = 200):
        self._send(json.dumps(obj, default=str).encode(), "application/json; charset=utf-8", status)

    def _body(self) -> dict:
        """The request's JSON body, or BadRequest. JSON only: plain HTML forms from other sites can't send it."""
        if (self.headers.get("Content-Type") or "").split(";")[0].strip().lower() != "application/json":
            raise BadRequest("Send JSON (Content-Type: application/json).", 415)
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise BadRequest("Bad Content-Length.")
        if n < 0 or n > BIG_BODY.get(urlparse(self.path).path, MAX_BODY):
            self.close_connection = True  # don't try to read the rest of a body we refused
            raise BadRequest("That request is too large.", 413)
        raw = self.rfile.read(n) if n else b"{}"
        try:
            body = json.loads(raw or b"{}")
        except (ValueError, UnicodeDecodeError):
            raise BadRequest("That request isn’t valid JSON.")
        if not isinstance(body, dict):
            raise BadRequest("Expected a JSON object.")
        return body

    def _host_ok(self) -> bool:
        hosts = getattr(self.server, "hosts", None)  # None when hosted: the platform routes by domain
        return hosts is None or (self.headers.get("Host") or "").lower() in hosts

    def _same_origin(self) -> bool:
        """POSTs must come from this site's own pages."""
        if self.headers.get("Sec-Fetch-Site") in ("cross-site", "same-site"):
            return False
        origin = self.headers.get("Origin")
        return not origin or urlparse(origin).netloc.lower() == (self.headers.get("Host") or "").lower()

    def _limited(self, path: str) -> bool:
        if path not in RATE:
            return False
        n, w = RATE[path]
        who = self.user["id"] if self.user else self._ip()
        if cloud.enabled():  # shared by every server instance
            return not cloud.rate_hit(f"{path}:{who}", n, w)
        return not LIMITS.ok(f"{path}:{who}", n, w)

    def _prepare(self) -> None:
        """Each request, on the hosted site: use the latest job snapshot."""
        if HOSTED and cloud.enabled():
            d = cloud.ensure_snapshot()
            if d:
                pipeline.DATA = d

    def _fail(self, exc: Exception, path: str):
        """Log the details for whoever runs the server; tell the visitor something useful but nothing internal."""
        import uuid
        ref = uuid.uuid4().hex[:8]
        log.exception("%s %s failed (ref %s)", self.command, path, ref)
        try:  # also straight to a file of its own, so a reference can always be looked up
            import traceback
            from datetime import datetime
            errlog = pipeline.ROOT / "output" / "errors.log"
            if not os.getenv("VERCEL"):
                errlog.parent.mkdir(exist_ok=True)
                with errlog.open("a") as fh:
                    fh.write(f"--- {datetime.now():%Y-%m-%d %H:%M:%S} ref {ref}: {self.command} {path}\n{traceback.format_exc()}\n")
        except OSError:
            pass
        try:
            self._json({"error": f"{GENERIC_ERROR} (Reference {ref}.)"}, 500)
        except OSError:
            pass

    # ---------------- GET
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        u = urlparse(self.path)
        try:
            if not self._host_ok():
                return self._json({"error": "Unknown host."}, 421)
            try:
                q = {k: v[0] for k, v in parse_qs(u.query, max_num_fields=20).items()}
            except ValueError:
                raise BadRequest("Too many query parameters.")
            self._prepare()
            if u.path == "/api/config":
                return self._json(cloud.public_config() if cloud.enabled() else {"auth": "local"})
            if u.path.startswith("/api/") and u.path not in self.PUBLIC_API and not self._auth():
                return self._json({"error": "Please sign in."}, 401)
            if self._limited(u.path):
                return self._json({"error": "You’re going a bit fast. Wait a minute, then try again."}, 429)
            if u.path == "/api/auth/me":
                return self._json({"user": self._auth()})
            if u.path in self.PAGES or u.path.startswith("/app/"):
                page = APP / "app.html"
                if not page.exists():
                    return self._send(b"The web app isn't built yet: cd web && npm run build", "text/plain; charset=utf-8", 503)
                return self._send(page.read_bytes(), "text/html; charset=utf-8")
            if self.PUBLIC_PAGES.fullmatch(u.path):
                page = APP / u.path.strip("/") / "index.html"
                if page.is_file():
                    return self._send(page.read_bytes(), "text/html; charset=utf-8")
                if u.path == "/":
                    return self._send(b"The web app isn't built yet: cd web && npm run build", "text/plain; charset=utf-8", 503)
            if u.path in self.PUBLIC_FILES and (APP / u.path[1:]).is_file():
                f = APP / u.path[1:]
                return self._send(f.read_bytes(), TYPES.get(f.suffix, "application/octet-stream"))
            if u.path.startswith("/assets/"):
                f = (APP / u.path.lstrip("/")).resolve()
                if APP.resolve() in f.parents and f.is_file():
                    return self._send(f.read_bytes(), TYPES.get(f.suffix, "application/octet-stream"), cache="public, max-age=31536000, immutable")
                return self._json({"error": "Not found"}, 404)
            if u.path == "/api/preview":
                return self._json(preview())
            if u.path == "/api/overview":
                ov = chat.overview()
                m = meta()
                ov.update(register_release=m["register_release"], register_sponsors=m["register_sponsors"],
                          sources=m["sources"], engine=ENGINE["name"], claude_ready=claude_ready(), schedule=SCHEDULE)
                return self._json(ov)
            if u.path == "/api/home":
                return self._json(home(self.user))
            if u.path == "/api/chats":
                return self._json({"chats": chats.list_chats()})
            if u.path == "/api/profile":
                p = skills.load_profile()
                return self._json({**p, "cv_chars": len(p.get("cv", ""))})
            if u.path == "/api/tracker":
                return self._json({"items": list(tracker.load().values()), "stages": tracker.STAGES})
            if u.path == "/api/alerts":
                notes = alerts.list_notes()
                return self._json({"alerts": alerts.list_alerts(), "notifications": notes[:30],
                                   "unread": sum(1 for n in notes if not n.get("read")), "schedule": SCHEDULE})
            if u.path == "/api/meta":
                return self._json(meta())
            if u.path == "/api/status":
                return self._json(RUNNER.status())
            if u.path == "/api/job":
                d = job_detail(_str(q.get("id"), 300))
                return self._json(d or {"error": "That job isn’t available any more."}, 200 if d else 404)
            self._json({"error": "Not found"}, 404)
        except BadRequest as e:
            self._json({"error": str(e)}, e.status)
        except cloud.CloudError as e:
            self._json({"error": str(e)}, e.status)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:
            self._fail(exc, u.path)

    # ---------------- POST
    def do_POST(self):
        u = urlparse(self.path)
        try:
            if not self._host_ok():
                return self._json({"error": "Unknown host."}, 421)
            if not self._same_origin():
                return self._json({"error": "Cross-site request refused."}, HTTPStatus.FORBIDDEN)
            body = self._body()
            self._prepare()
            if cloud.enabled() and u.path in ("/api/auth/signup", "/api/auth/login", "/api/auth/logout"):
                return self._json({"error": "Sign-in is handled by Supabase on this site."}, 404)
            if u.path in ("/api/auth/signup", "/api/auth/login"):
                try:
                    if u.path.endswith("signup"):
                        user, token = auth.signup(_str(body.get("email"), 300), _str(body.get("password"), 300),
                                                  _str(body.get("name"), 200), ip=self._ip())
                    else:
                        user, token = auth.login(_str(body.get("email"), 300), _str(body.get("password"), 300), ip=self._ip())
                except auth.AuthError as e:
                    return self._json({"error": str(e), "field": e.field}, e.status)
                self._cookie(token)
                if user.get("name"):
                    userdata.set_user(user["id"])
                    p = skills.load_profile()
                    if not p.get("name"):
                        skills.save_profile({**p, "name": user["name"].split()[0]})
                return self._json({"user": user})
            if u.path == "/api/auth/logout":
                auth.logout(self._token())
                self._cookie(None)
                return self._json({"ok": True})
            if not self._auth():
                return self._json({"error": "Please sign in."}, 401)
            if self._limited(u.path):
                return self._json({"error": "You’re going a bit fast. Wait a minute, then try again."}, 429)
            if u.path == "/api/account/delete" and cloud.enabled():
                if not cloud.rate_hit(f"delete:{self.user['id']}", 5, 900):
                    return self._json({"error": "Too many tries. Wait 15 minutes, then try again.", "field": "password"}, 429)
                if not cloud.password_ok(self.user["email"], _str(body.get("password"), 300)):
                    return self._json({"error": "That password isn’t right.", "field": "password"}, 401)
                cloud.delete_user(self.user["id"])
                cloud.forget_token(self._bearer())
                return self._json({"ok": True})
            if u.path == "/api/account/delete":
                try:
                    auth.delete_account(self.user["id"], _str(body.get("password"), 300))
                except auth.AuthError as e:
                    return self._json({"error": str(e), "field": e.field}, e.status)
                self._cookie(None)
                return self._json({"ok": True})
            if u.path == "/api/jobs":
                return self._json(chat.jobs_block(_flt(body.get("filters")), _str(body.get("text"), 500),
                                                  limit=_int(body.get("limit"), 60, 1, 400), sort=_str(body.get("sort"), 10)))
            if u.path == "/api/places":
                return self._json(chat.places_block(_flt(body.get("filters"))))
            if u.path == "/api/chat":
                raw = body.get("history") if isinstance(body.get("history"), list) else []
                history = [{"role": m["role"], "text": _str(m.get("text"), 4000)} for m in raw[-40:]
                           if isinstance(m, dict) and m.get("role") in ("user", "assistant")]
                if not history or history[-1]["role"] != "user" or not history[-1]["text"].strip():
                    return self._json({"error": "Type what you're looking for."}, 400)
                out = chat.reply(history, _flt(body.get("filters")), RUNNER)
                ENGINE["name"] = out["engine"]
                return self._json(out)
            if u.path == "/api/ask":
                text = _str(body.get("text"), 2000).strip()
                if not text:
                    return self._json({"error": "Type what you're looking for."}, 400)
                return self._json(ask(text))
            if u.path == "/api/alerts":
                f = _flt(body.get("filters"))
                if not f:
                    return self._json({"error": "Choose what to watch for first."}, 400)
                a, created = alerts.add_alert(f, _str(body.get("label"), 120) or assistant.describe({**chat.EMPTY, **f}))
                return self._json({"alert": a, "created": created})
            if u.path == "/api/profile":
                p = skills.save_profile(body)
                if p.get("name") and p["name"] != self.user.get("name"):
                    if cloud.enabled():
                        cloud.update_name(self._bearer(), p["name"])
                    else:
                        auth.update_name(self.user["id"], p["name"])
                return self._json({**p, "cv_chars": len(p.get("cv", ""))})
            if u.path == "/api/tracker":
                job = body.get("job") if isinstance(body.get("job"), dict) else {}
                if not _str(job.get("id"), 300):
                    return self._json({"error": "Which job?"}, 400)
                job = {**job, "url": safe_url(job.get("url"))}
                note = body.get("note")
                return self._json({"item": tracker.set_stage(job, _str(body.get("stage"), 20), note if isinstance(note, str) else None)})
            if u.path == "/api/chats/save":
                return self._json(chats.save_chat(body.get("chat") if isinstance(body.get("chat"), dict) else {}))
            if u.path == "/api/chats/delete":
                return self._json({"removed": chats.delete_chat(_str(body.get("id"), 40))})
            if u.path == "/api/alerts/delete":
                return self._json({"removed": alerts.remove_alert(_str(body.get("id"), 40))})
            if u.path == "/api/notifications/read":
                alerts.mark_read()
                return self._json({"ok": True})
            if u.path == "/api/update" and HOSTED:
                return self._json({"error": UPDATES_ELSEWHERE}, 409)
            if u.path == "/api/update":
                started = RUNNER.start(_flt(body.get("filters")))
                return self._json({"started": started, **RUNNER.status()})
            self._json({"error": "Not found"}, 404)
        except BadRequest as e:
            self._json({"error": str(e)}, e.status)
        except ValueError as e:  # validation messages written for people (e.g. "watch up to 30 searches")
            self._json({"error": str(e)}, 400)
        except SystemExit as e:  # an unknown category or job type in filters
            self._json({"error": str(e)}, 400)
        except cloud.CloudError as e:
            self._json({"error": str(e)}, e.status)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception as exc:
            self._fail(exc, u.path)


class Server(ThreadingHTTPServer):
    """Threads per request, but capped: past MAX_THREADS, new connections get a quick 503."""
    daemon_threads = True
    request_queue_size = 128

    def __init__(self, addr, handler, hosts: set[str]):
        super().__init__(addr, handler)
        self.hosts = hosts
        self._slots = threading.BoundedSemaphore(MAX_THREADS)

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            try:
                request.sendall(b"HTTP/1.1 503 Service Unavailable\r\nContent-Length: 0\r\nRetry-After: 5\r\nConnection: close\r\n\r\n")
            except OSError:
                pass
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()

    def handle_error(self, request, client_address):
        log.warning("Connection from %s ended with an error", client_address[0], exc_info=True)


def _warm() -> None:
    """Read every advert's skills once in the background, so match scores are instant later."""
    try:
        for r in _con().execute("SELECT title, description FROM jobs WHERE active=1"):
            skills.extract(f"{r['title']}\n{r['description']}")
            skills.extract(r["title"] or "")
    except Exception:
        log.exception("Warm-up failed")


def claude_ready() -> bool:
    """Is there a Claude credential? (An API key, or an `ant auth login` profile.)"""
    import os
    if os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN"):
        return True
    return any((Path.home() / p).exists() for p in (".config/anthropic", ".anthropic"))


def serve(port: int = 8765, open_browser: bool = True, every_hours: float = 0) -> None:
    pipeline.load_env()
    store.con()  # create or upgrade the app database before taking requests
    store.migrate_old_accounts()
    httpd = Server(("127.0.0.1", port), Handler, allowed_hosts(port))
    threading.Thread(target=_warm, daemon=True, name="warm").start()
    if every_hours:
        start_schedule(every_hours)
    url = f"http://127.0.0.1:{port}"
    print(f"Sponsor jobs agent running at {url}  (Ctrl+C to stop)")
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
