"""Attack and abuse tests for the web server.

    .venv/bin/python -m unittest tests.test_security -v

Starts a private copy of the server on a random port with a throwaway app database
(the real data/app.db is never touched; jobs are read from data/jobs.db).
"""
from __future__ import annotations

import concurrent.futures as cf
import http.client
import json
import os
import random
import secrets
import shutil
import string
import sys
import tempfile
import threading
import unittest
import urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
TMP = Path(tempfile.mkdtemp(prefix="sj-test-"))
os.environ["APP_DB"] = str(TMP / "app.db")

from agent import store, web  # noqa: E402

store.DATA = TMP          # backups, legacy imports and migrations happen in the temp folder only
store.BACKUPS = TMP / "backups"


def pw() -> str:
    return "Test-" + secrets.token_urlsafe(12)


class Client:
    """A tiny HTTP client that keeps its own session cookie."""

    def __init__(self, port: int):
        self.port, self.cookie = port, None

    def req(self, method: str, path: str, body=None, headers: dict | None = None, raw: bytes | None = None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        h = {"Host": f"127.0.0.1:{self.port}"}
        if body is not None or raw is not None:
            h["Content-Type"] = "application/json"
        if self.cookie:
            h["Cookie"] = self.cookie
        h.update(headers or {})
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        c.request(method, path, body=data, headers=h)
        r = c.getresponse()
        text = r.read()
        sc = r.getheader("Set-Cookie")
        if sc and sc.startswith("sid="):
            val = sc.split(";")[0]
            self.cookie = None if val == "sid=" else val
        c.close()
        try:
            js = json.loads(text)
        except ValueError:
            js = None
        return r.status, js, dict(r.getheaders()), text

    def get(self, path, **kw):
        return self.req("GET", path, **kw)

    def post(self, path, body=None, **kw):
        return self.req("POST", path, body if body is not None else {}, **kw)

    def signup(self, email=None, password=None, name="Tess"):
        email = email or f"t{secrets.token_hex(4)}@example.test"
        password = password or pw()
        s, js, h, _ = self.post("/api/auth/signup", {"email": email, "password": password, "name": name})
        return s, js, h, email, password


class SecurityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        store.con()
        cls.httpd = web.Server(("127.0.0.1", 0), web.Handler, web.allowed_hosts(0))
        cls.port = cls.httpd.server_address[1]
        cls.httpd.hosts = web.allowed_hosts(cls.port)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()
        shutil.rmtree(TMP, ignore_errors=True)

    def client(self) -> Client:
        return Client(self.port)

    def setUp(self):
        web.LIMITS.hits.clear()
        store.con().execute("DELETE FROM attempts")

    # ---------------------------------------------------------------- access control
    def test_private_api_needs_sign_in(self):
        c = self.client()
        for path in ("/api/home", "/api/profile", "/api/tracker", "/api/alerts", "/api/job?id=x", "/api/status"):
            self.assertEqual(c.get(path)[0], 401, path)
        for path in ("/api/chat", "/api/jobs", "/api/profile", "/api/tracker", "/api/alerts", "/api/update", "/api/account/delete"):
            self.assertEqual(c.post(path, {})[0], 401, path)

    def test_public_endpoints_open(self):
        c = self.client()
        for path in ("/", "/login", "/signup", "/api/overview", "/api/preview", "/api/auth/me"):
            self.assertEqual(c.get(path)[0], 200, path)

    def test_accounts_are_isolated(self):
        a, b = self.client(), self.client()
        a.signup(); b.signup()
        s, js, *_ = a.post("/api/alerts", {"filters": {"job_types": ["Internship"]}, "label": "A's alert"})
        self.assertEqual(s, 200)
        alert_id = js["alert"]["id"]
        a.post("/api/tracker", {"job": {"id": "job-a", "title": "T", "company": "C", "url": "https://x.test"}, "stage": "saved"})
        a.post("/api/profile", {"cv": "Python SQL Docker", "name": "A"})
        self.assertEqual(b.get("/api/alerts")[1]["alerts"], [])
        self.assertEqual(b.get("/api/tracker")[1]["items"], [])
        self.assertNotIn("Python", b.get("/api/profile")[1].get("skills", []))
        self.assertFalse(b.post("/api/alerts/delete", {"id": alert_id})[1]["removed"], "B removed A's alert")
        self.assertEqual(len(a.get("/api/alerts")[1]["alerts"]), 1)

    # ---------------------------------------------------------------- sign up / sign in
    def test_signup_validation(self):
        c = self.client()
        cases = [({"email": "nope", "password": pw()}, "email"),
                 ({"email": "a@b.test", "password": "short"}, "password"),
                 ({"email": "a@b.test", "password": "password123"}, "password"),
                 ({"email": "a@b.test", "password": "aaaaaaaaaaaa"}, "password"),
                 ({"email": "a@b.test", "password": "x" * 500}, "password")]
        for body, field in cases:
            s, js, *_ = c.post("/api/auth/signup", body)
            self.assertEqual((s, js.get("field")), (400, field), body)

    def test_cookie_flags_and_session_lifecycle(self):
        c = self.client()
        s, js, h, email, password = c.signup()
        self.assertEqual(s, 200)
        sc = h.get("Set-Cookie", "")
        self.assertIn("HttpOnly", sc); self.assertIn("SameSite=Lax", sc)
        self.assertNotIn(c.cookie.split("=", 1)[1], store.con().execute("SELECT group_concat(token) FROM sessions").fetchone()[0],
                         "raw session token stored in the database")
        self.assertEqual(c.get("/api/auth/me")[1]["user"]["email"], email)
        old = c.cookie
        c.post("/api/auth/logout")
        c.cookie = old
        self.assertIsNone(c.get("/api/auth/me")[1]["user"], "session still valid after sign-out")
        # duplicate email
        self.assertEqual(self.client().post("/api/auth/signup", {"email": email.upper(), "password": pw()})[0], 409)

    def test_password_never_stored(self):
        c = self.client()
        _, _, _, email, password = c.signup()
        row = store.con().execute("SELECT pw FROM users WHERE email=?", (email,)).fetchone()
        self.assertNotIn(password, row["pw"]); self.assertTrue(row["pw"].startswith("scrypt$"))

    def test_brute_force_is_slowed(self):
        c = self.client()
        _, _, _, email, password = c.signup()
        statuses = [self.client().post("/api/auth/login", {"email": email, "password": "wrong-" + str(i)})[0] for i in range(7)]
        self.assertEqual(statuses[:5], [401] * 5)
        self.assertEqual(statuses[5], 429)
        # even the right password waits out the lock
        self.assertEqual(self.client().post("/api/auth/login", {"email": email, "password": password})[0], 429)

    def test_unknown_email_looks_the_same(self):
        s, js, *_ = self.client().post("/api/auth/login", {"email": "nobody@example.test", "password": pw()})
        self.assertEqual((s, js["field"]), (401, "password"))

    def test_delete_account_removes_everything(self):
        c = self.client()
        _, js, _, email, password = c.signup()
        uid = js["user"]["id"]
        c.post("/api/alerts", {"filters": {"job_types": ["Internship"]}})
        c.post("/api/tracker", {"job": {"id": "j1", "title": "T", "company": "C"}, "stage": "applied"})
        c.post("/api/profile", {"cv": "Python"})
        c.post("/api/chats/save", {"chat": {"id": "del12345", "title": "t", "updated": 1, "messages": [{"role": "user", "text": "hi"}]}})
        self.assertEqual(c.post("/api/account/delete", {"password": "wrong-wrong"})[0], 401)
        self.assertEqual(c.post("/api/account/delete", {"password": password})[0], 200)
        con = store.con()
        for table in ("users", "sessions", "profiles", "applications", "alerts", "notifications", "chats"):
            col = "id" if table == "users" else "user_id"
            self.assertEqual(con.execute(f"SELECT COUNT(*) FROM {table} WHERE {col}=?", (uid,)).fetchone()[0], 0, table)
        self.assertEqual(self.client().post("/api/auth/login", {"email": email, "password": password})[0], 401)

    # ---------------------------------------------------------------- cross-site and transport
    def test_cross_site_posts_refused(self):
        c = self.client(); c.signup()
        self.assertEqual(c.post("/api/alerts", {"filters": {"job_types": ["Internship"]}}, headers={"Origin": "https://evil.example"})[0], 403)
        self.assertEqual(c.post("/api/alerts", {"filters": {"job_types": ["Internship"]}}, headers={"Sec-Fetch-Site": "cross-site"})[0], 403)
        # an HTML form can only send form/text content types
        self.assertEqual(c.req("POST", "/api/alerts", raw=b"filters=x", headers={"Content-Type": "application/x-www-form-urlencoded"})[0], 415)
        self.assertEqual(c.req("POST", "/api/auth/login", raw=b'{"email":"a"}', headers={"Content-Type": "text/plain"})[0], 415)

    def test_dns_rebinding_host_refused(self):
        c = self.client()
        self.assertEqual(c.get("/api/overview", headers={"Host": "evil.example"})[0], 421)
        self.assertEqual(c.post("/api/auth/login", {"email": "a@b.test", "password": "x"}, headers={"Host": "evil.example"})[0], 421)

    def test_security_headers(self):
        _, _, h, _ = self.client().get("/")
        self.assertIn("frame-ancestors 'none'", h.get("Content-Security-Policy", ""))
        self.assertIn("script-src 'self'", h.get("Content-Security-Policy", ""))
        self.assertEqual(h.get("X-Frame-Options"), "DENY")
        self.assertEqual(h.get("X-Content-Type-Options"), "nosniff")
        self.assertNotIn("Python", h.get("Server", ""))

    def test_path_traversal(self):
        c = self.client()
        for p in ("/assets/../../agent/auth.py", "/assets/%2e%2e/%2e%2e/agent/auth.py", "/assets/..%2f..%2fdata%2fapp.db",
                  "/assets//etc/passwd", "/../../etc/passwd", "/data/app.db", "/agent/auth.py", "/.env"):
            s, _, _, body = c.get(p)
            self.assertIn(s, (400, 404), p)
            self.assertNotIn(b"scrypt", body); self.assertNotIn(b"import ", body)

    # ---------------------------------------------------------------- bad input
    def test_oversized_and_malformed_bodies(self):
        c = self.client(); c.signup()
        try:  # refused: a 413 reply, or the connection closed before the upload finishes
            self.assertEqual(c.req("POST", "/api/profile", raw=b"{" + b'"cv":"' + b"a" * 400_000 + b'"}')[0], 413)
        except (ConnectionResetError, BrokenPipeError):
            pass
        self.assertEqual(c.req("POST", "/api/profile", raw=b"{not json")[0], 400)
        self.assertEqual(c.req("POST", "/api/profile", raw=b"[1,2,3]")[0], 400)
        self.assertEqual(c.req("POST", "/api/profile", raw=b"\xff\xfe\x00")[0], 400)
        self.assertIn(c.req("POST", "/api/profile", raw=b"{}", headers={"Content-Length": "-5"})[0], (400, 413))

    def test_sql_injection_attempts_are_inert(self):
        c = self.client(); c.signup()
        evil = ["' OR 1=1 --", "\"; DROP TABLE users; --", "x') UNION SELECT pw FROM users --", "%' AND 1=0 --"]
        before = store.con().execute("SELECT COUNT(*) FROM users").fetchone()[0]
        for e in evil:
            for s in (c.post("/api/jobs", {"filters": {"keywords": [e], "locations": [e]}, "text": e})[0],
                      c.get("/api/job?id=" + urllib.parse.quote(e))[0],
                      c.post("/api/auth/login", {"email": e, "password": e})[0],
                      c.post("/api/chat", {"history": [{"role": "user", "text": e}], "filters": {}})[0]):
                self.assertIn(s, (200, 400, 401, 404), e)
        self.assertEqual(store.con().execute("SELECT COUNT(*) FROM users").fetchone()[0], before)

    def test_dangerous_links_are_stripped(self):
        c = self.client(); c.signup()
        _, js, *_ = c.post("/api/tracker", {"job": {"id": "x1", "title": "<img src=x onerror=alert(1)>", "company": "C",
                                                    "url": "javascript:alert(document.cookie)"}, "stage": "saved"})
        self.assertEqual(js["item"]["url"], "")
        for u in ("data:text/html,<script>alert(1)</script>", "JaVaScRiPt:alert(1)", " javascript:alert(1)", "vbscript:x"):
            self.assertEqual(web.safe_url(u), "", u)
        self.assertEqual(web.safe_url("https://jobs.example/1"), "https://jobs.example/1")

    def test_wrong_types_never_crash(self):
        c = self.client(); c.signup()
        junk = [None, 1, -1, 1e308, "x", [], {}, [None], {"a": {"b": [1]}}, True, "\x00\x01", "😀" * 50]
        endpoints = ["/api/jobs", "/api/places", "/api/chat", "/api/ask", "/api/alerts", "/api/profile", "/api/chats/save", "/api/chats/delete",
                     "/api/tracker", "/api/alerts/delete", "/api/notifications/read"]
        keys = ["filters", "text", "limit", "sort", "history", "label", "cv", "extra_skills", "visa", "job", "stage", "note", "id", "name", "chat"]
        rnd = random.Random(7)
        for _ in range(250):
            body = {k: rnd.choice(junk) for k in rnd.sample(keys, rnd.randint(0, 6))}
            ep = rnd.choice(endpoints)
            s, js, *_ = c.post(ep, body)
            self.assertNotEqual(s, 500, f"{ep} {body!r} -> {js}")
        web.LIMITS.hits.clear()
        for v in ("", "a" * 5000, "%00", "../../x"):
            self.assertNotEqual(c.get("/api/job?id=" + v)[0], 500)
        self.assertNotEqual(c.get("/api/job?" + "&".join(f"k{i}=1" for i in range(500)))[0], 500)

    def test_malformed_cookie_header(self):
        c = self.client()
        for bad in ('sid="unterminated', "sid=" + "a" * 5000, ";;;===", "sid=\x00"):
            s, js, *_ = c.get("/api/auth/me", headers={"Cookie": bad})
            self.assertEqual(s, 200); self.assertIsNone(js["user"])

    def test_random_garbage_requests(self):
        rnd = random.Random(11)
        import socket
        for _ in range(60):
            junk = "".join(rnd.choice(string.printable) for _ in range(rnd.randint(1, 400))).encode()
            with socket.create_connection(("127.0.0.1", self.port), timeout=5) as s:
                try:
                    s.sendall(junk + b"\r\n\r\n")
                    s.recv(1024)
                except OSError:
                    pass
        self.assertEqual(self.client().get("/api/overview")[0], 200, "server died after garbage")

    # ---------------------------------------------------------------- load
    def test_rate_limit_on_chat(self):
        c = self.client(); c.signup()
        codes = [c.post("/api/ask", {"text": "x"})[0] for _ in range(35)]
        self.assertIn(429, codes)

    def test_parallel_load_stays_up(self):
        c = self.client(); c.signup()
        def hit(i):
            return Client(self.port).get("/api/overview")[0] if i % 2 else c.get("/api/home")[0]
        with cf.ThreadPoolExecutor(40) as ex:
            codes = list(ex.map(hit, range(120)))
        self.assertTrue(all(code in (200, 429, 503) for code in codes), set(codes))
        self.assertGreater(codes.count(200), 60)
        self.assertEqual(self.client().get("/api/overview")[0], 200)

    def test_home_works(self):
        c = self.client(); c.signup()
        s, js, *_ = c.get("/api/home")
        self.assertEqual(s, 200)
        for k in ("new_jobs", "best_matches", "stages", "alerts", "stats"):
            self.assertIn(k, js)
        c.post("/api/profile", {"cv": "Python SQL PyTorch Docker AWS machine learning"})
        s, js, *_ = c.get("/api/home")
        self.assertTrue(js["has_profile"])
        self.assertTrue(all(0 <= j["fit"]["score"] <= 100 for j in js["best_matches"]))

    def test_chats_saved_per_account(self):
        a, b = self.client(), self.client()
        a.signup(); b.signup()
        chat = {"id": "abc12345", "title": "Internships near Leeds", "updated": 1700000000000,
                "filters": {"job_types": ["Internship"]},
                "messages": [{"id": "m1", "role": "user", "text": "internships near Leeds"},
                             {"id": "m2", "role": "assistant", "text": "Here they are", "blocks": [{"type": "text", "text": "Here they are"}]}]}
        self.assertEqual(a.post("/api/chats/save", {"chat": chat})[0], 200)
        got = a.get("/api/chats")[1]["chats"]
        self.assertEqual([c["title"] for c in got], ["Internships near Leeds"])
        self.assertEqual(got[0]["messages"][1]["blocks"][0]["text"], "Here they are")
        # B can't see it, can't delete it, and saving the same id only creates B's own copy
        self.assertEqual(b.get("/api/chats")[1]["chats"], [])
        self.assertFalse(b.post("/api/chats/delete", {"id": "abc12345"})[1]["removed"])
        b.post("/api/chats/save", {"chat": {**chat, "title": "hijacked"}})
        self.assertEqual(a.get("/api/chats")[1]["chats"][0]["title"], "Internships near Leeds")
        # updating replaces; deleting removes
        a.post("/api/chats/save", {"chat": {**chat, "title": "Renamed", "updated": 1700000000001}})
        self.assertEqual([c["title"] for c in a.get("/api/chats")[1]["chats"]], ["Renamed"])
        self.assertTrue(a.post("/api/chats/delete", {"id": "abc12345"})[1]["removed"])
        self.assertEqual(a.get("/api/chats")[1]["chats"], [])

    def test_chat_input_limits(self):
        c = self.client(); c.signup()
        ok = {"id": "zz99zz99", "title": "t", "updated": 1, "messages": [{"role": "user", "text": "hi"}]}
        for bad in ({**ok, "id": "../../etc"}, {**ok, "id": "x"}, {**ok, "messages": []}, {**ok, "messages": "nope"},
                    {**ok, "messages": [{"role": "user", "text": "x" * 7000}] * 220}):
            s, js, *_ = c.post("/api/chats/save", {"chat": bad})
            self.assertEqual(s, 400, (str(bad)[:80], js))
        try:  # refused: either a 413 reply or the connection is closed before the upload finishes
            self.assertEqual(c.req("POST", "/api/chats/save", raw=b'{"chat":{"id":"' + b"a" * 2_000_000 + b'"}}')[0], 413)
        except (ConnectionResetError, BrokenPipeError):
            pass
        for junk in (None, 1, "x", [], {"id": None}):
            self.assertIn(c.post("/api/chats/save", {"chat": junk})[0], (400,))
        # at most 50 kept per person
        for i in range(55):
            c.post("/api/chats/save", {"chat": {**ok, "id": f"chat{i:04d}", "updated": i}})
        web.LIMITS.hits.clear()
        self.assertEqual(len(c.get("/api/chats")[1]["chats"]), 50)

    def test_backup(self):
        p = store.backup()
        self.assertTrue(p and p.exists())


if __name__ == "__main__":
    unittest.main()
