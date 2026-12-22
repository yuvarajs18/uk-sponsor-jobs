"""Supabase mode, tested against a local Supabase (npx supabase start; settings in .env.supabase-local).

    .venv/bin/python -m unittest tests.test_cloud -v

Skipped when that local Supabase isn't running. Never point this at your real project: it creates
and deletes accounts.
"""
from __future__ import annotations

import http.client
import json
import os
import secrets
import tempfile
import threading
import unittest
from pathlib import Path

import requests

ROOT = Path(__file__).resolve().parent.parent
ENV = ROOT / ".env.supabase-local"


def _local_env() -> dict:
    if not ENV.exists():
        return {}
    env = {}
    for line in ENV.read_text().splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip().strip('"')
    url = env.get("SUPABASE_URL", "")
    if not url.startswith(("http://127.0.0.1", "http://localhost")):
        return {}  # only ever a local Supabase
    try:
        ok = requests.get(f"{url}/auth/v1/health", headers={"apikey": env.get("SUPABASE_ANON_KEY", "")}, timeout=3).ok
    except requests.RequestException:
        ok = False
    return env if ok else {}


LOCAL = _local_env()
AVAILABLE = bool(LOCAL)


@unittest.skipUnless(AVAILABLE, "local Supabase isn't running (npx supabase start)")
class CloudTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.saved_env = dict(os.environ)
        os.environ.update(LOCAL)
        os.environ["APP_DB"] = str(Path(cls.tmp.name) / "app.db")
        os.environ["SNAPSHOT_DIR"] = cls.tmp.name
        from agent import cloud, web
        cls.cloud, cls.web = cloud, web
        cls.url, cls.anon = os.environ["SUPABASE_URL"], os.environ["SUPABASE_ANON_KEY"]
        cls.httpd = web.Server(("127.0.0.1", 0), web.Handler, None)
        cls.port = cls.httpd.server_address[1]
        cls.httpd.hosts = web.allowed_hosts(cls.port)
        threading.Thread(target=cls.httpd.serve_forever, daemon=True).start()
        cls.made: list[str] = []

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        for uid in cls.made:
            try:
                cls.cloud.delete_user(uid)
            except Exception:
                pass
        cls.tmp.cleanup()
        os.environ.clear()
        os.environ.update(cls.saved_env)

    # ---------------- helpers
    def signup(self, name="Tester") -> dict:
        email = f"t-{secrets.token_hex(5)}@example.test"
        pw = "T-" + secrets.token_urlsafe(12)
        r = requests.post(f"{self.url}/auth/v1/signup", headers={"apikey": self.anon},
                          json={"email": email, "password": pw, "data": {"name": name}}, timeout=10)
        self.assertEqual(r.status_code, 200, r.text)
        d = r.json()
        self.made.append(d["user"]["id"])
        return {"id": d["user"]["id"], "email": email, "pw": pw, "token": d["access_token"]}

    def req(self, method, path, body=None, token=None, headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        h = {"Host": f"127.0.0.1:{self.port}", **(headers or {})}
        data = None
        if body is not None:
            data = json.dumps(body).encode()
            h["Content-Type"] = "application/json"
        if token:
            h["Authorization"] = f"Bearer {token}"
        c.request(method, path, body=data, headers=h)
        r = c.getresponse()
        raw = r.read()
        c.close()
        try:
            return r.status, json.loads(raw or b"null")
        except ValueError:
            return r.status, raw

    def direct(self, method, table, token, **kw):
        """Straight to Supabase's REST API with a person's token, bypassing this app entirely."""
        h = {"apikey": self.anon, "Authorization": f"Bearer {token}", "Content-Type": "application/json"}
        return requests.request(method, f"{self.url}/rest/v1/{table}", headers=h, timeout=10, **kw)

    # ---------------- tests
    def test_config_and_sign_in(self):
        s, cfg = self.req("GET", "/api/config")
        self.assertEqual((s, cfg["auth"], cfg["url"]), (200, "supabase", self.url))
        self.assertNotIn("service", json.dumps(cfg).lower())
        a = self.signup("Asha")
        self.assertEqual(self.req("GET", "/api/auth/me", token=a["token"])[1]["user"]["name"], "Asha")
        self.assertIsNone(self.req("GET", "/api/auth/me")[1]["user"])
        for bad in ("nonsense", "a.b.c", a["token"][:-4] + "abcd", "x" * 5000):
            self.assertEqual(self.req("GET", "/api/home", token=bad)[0], 401, bad[:20])
        self.assertEqual(self.req("POST", "/api/auth/login", {"email": a["email"], "password": a["pw"]})[0], 404)

    def test_everything_saves_per_person(self):
        a = self.signup()
        t = a["token"]
        self.assertEqual(self.req("POST", "/api/profile", {"name": "Asha", "cv": "Python SQL Docker AWS pandas"}, t)[0], 200)
        self.assertIn("Python", self.req("GET", "/api/profile", token=t)[1]["skills"])
        job = {"id": "job-1", "title": "Data Engineer", "company": "Acme", "url": "https://acme.test/1"}
        self.assertEqual(self.req("POST", "/api/tracker", {"job": job, "stage": "saved"}, t)[0], 200)
        self.assertEqual(self.req("POST", "/api/tracker", {"job": job, "stage": "applied", "note": "sent CV"}, t)[1]["item"]["stage"], "applied")
        items = self.req("GET", "/api/tracker", token=t)[1]["items"]
        self.assertEqual([(i["stage"], len(i["history"])) for i in items], [("applied", 2)])
        s, al = self.req("POST", "/api/alerts", {"filters": {"locations": ["Leeds"]}, "label": "jobs in Leeds"}, t)
        self.assertTrue(al["created"])
        self.assertFalse(self.req("POST", "/api/alerts", {"filters": {"locations": ["Leeds"]}}, t)[1]["created"])
        chat = {"id": "abc12345", "title": "Leeds", "updated": 1, "messages": [{"role": "user", "text": "jobs in Leeds"}]}
        self.assertEqual(self.req("POST", "/api/chats/save", {"chat": chat}, t)[0], 200)
        self.assertEqual(self.req("POST", "/api/chats/save", {"chat": {**chat, "title": "Leeds 2", "updated": 2}}, t)[0], 200)
        self.assertEqual([c["title"] for c in self.req("GET", "/api/chats", token=t)[1]["chats"]], ["Leeds 2"])
        s, home = self.req("GET", "/api/home", token=t)
        self.assertEqual((s, home["first_visit"], home["applications"]), (200, True, 1))
        self.assertTrue(self.req("POST", "/api/alerts/delete", {"id": al["alert"]["id"]}, t)[1]["removed"])

    def test_people_cannot_reach_each_other(self):
        a, b = self.signup(), self.signup()
        self.req("POST", "/api/profile", {"cv": "secret CV text"}, a["token"])
        self.req("POST", "/api/alerts", {"filters": {"locations": ["York"]}}, a["token"])
        self.req("POST", "/api/chats/save", {"chat": {"id": "aaaa1111", "title": "mine", "updated": 1,
                                                       "messages": [{"role": "user", "text": "hi"}]}}, a["token"])
        alert_id = self.req("GET", "/api/alerts", token=a["token"])[1]["alerts"][0]["id"]
        # through the app
        self.assertEqual(self.req("GET", "/api/profile", token=b["token"])[1].get("cv", ""), "")
        self.assertEqual(self.req("GET", "/api/alerts", token=b["token"])[1]["alerts"], [])
        self.assertEqual(self.req("GET", "/api/chats", token=b["token"])[1]["chats"], [])
        self.assertFalse(self.req("POST", "/api/alerts/delete", {"id": alert_id}, b["token"])[1]["removed"])
        self.assertFalse(self.req("POST", "/api/chats/delete", {"id": "aaaa1111"}, b["token"])[1]["removed"])
        # straight to the database with B's own token: row-level security
        for table in ("profiles", "alerts", "chats", "applications", "notifications", "visits"):
            r = self.direct("GET", f"{table}?select=*", b["token"])
            self.assertEqual((r.status_code, r.json()), (200, []), table)
        r = self.direct("POST", "alerts", b["token"], json={"id": "x1", "user_id": a["id"], "label": "planted",
                                                             "filters": {}, "created": "now"})
        self.assertIn(r.status_code, (401, 403), r.text)
        r = self.direct("PATCH", f"profiles?user_id=eq.{a['id']}", b["token"], json={"data": {"cv": "hacked"}},
                        params=None)
        self.assertEqual(self.req("GET", "/api/profile", token=a["token"])[1]["cv"], "secret CV text")
        r = self.direct("POST", "notifications", b["token"], json={"id": "n1", "user_id": b["id"], "at": "x", "data": {}})
        self.assertIn(r.status_code, (401, 403), "people can't write their own notifications")
        r = self.direct("POST", "rpc/rate_hit", b["token"], json={"p_key": "k", "p_limit": 1, "p_window_s": 1})
        self.assertIn(r.status_code, (401, 403, 404))
        # and with only the public key, nothing at all
        r = requests.get(f"{self.url}/rest/v1/profiles?select=*", headers={"apikey": self.anon}, timeout=10)
        self.assertTrue(r.status_code in (401, 403) or r.json() == [], r.text)
        # the job snapshot bucket is private
        r = requests.get(f"{self.url}/storage/v1/object/snapshots/meta.json",
                         headers={"apikey": self.anon, "Authorization": f"Bearer {b['token']}"}, timeout=10)
        self.assertGreaterEqual(r.status_code, 400)

    def test_database_limits(self):
        a = self.signup()
        # a huge chat straight to the database is refused by the size check
        big = {"id": "big00001", "user_id": a["id"], "title": "t", "updated": 1, "data": {"x": "a" * 1_700_000}}
        self.assertGreaterEqual(self.direct("POST", "chats", a["token"], json=big).status_code, 400)
        self.assertGreaterEqual(self.direct("POST", "chats", a["token"], json={**big, "id": "../../x", "data": {}}).status_code, 400)
        # at most 30 saved searches, even straight to the database
        rows = [{"id": f"al{i}", "user_id": a["id"], "label": "x", "filters": {}, "created": str(i)} for i in range(30)]
        self.assertLess(self.direct("POST", "alerts", a["token"], json=rows).status_code, 300)
        r = self.direct("POST", "alerts", a["token"], json={**rows[0], "id": "al31"})
        self.assertGreaterEqual(r.status_code, 400)
        s, js = self.req("POST", "/api/alerts", {"filters": {"locations": ["Bath"]}}, a["token"])
        self.assertEqual(s, 400, js)
        # only the newest 50 chats are kept
        for i in range(53):
            self.direct("POST", "chats", a["token"], json={"id": f"chat{i:04d}", "user_id": a["id"], "title": "t",
                                                            "updated": i, "data": {}})
        self.assertEqual(len(self.direct("GET", "chats?select=id", a["token"]).json()), 50)

    def test_delete_account_removes_everything(self):
        a = self.signup()
        t = a["token"]
        self.req("POST", "/api/profile", {"cv": "Python"}, t)
        self.req("POST", "/api/alerts", {"filters": {"locations": ["Hull"]}}, t)
        self.assertEqual(self.req("POST", "/api/account/delete", {"password": "wrong-password"}, t)[0], 401)
        self.assertEqual(self.req("POST", "/api/account/delete", {"password": a["pw"]}, t)[0], 200)
        for table in ("profiles", "alerts"):
            r = self.cloud.rest("GET", table, None, {"select": "user_id", "user_id": f"eq.{a['id']}"})
            self.assertEqual(r.json(), [], table)
        self.assertEqual(self.req("GET", "/api/home", token=t)[0], 401)

    def test_updater_notifies_each_person(self):
        from agent import alerts, userdata
        a = self.signup()
        self.req("POST", "/api/alerts", {"filters": {"locations": ["Leeds"]}, "label": "Leeds jobs"}, a["token"])
        with userdata.as_user(a["id"]):  # as the updater does: secret key, user named explicitly
            alerts.repo.notes_add([{"id": "n" + secrets.token_hex(4), "at": "2026-12-22T10:00:00+00:00",
                                    "title": "2 new Leeds jobs", "body": "x", "filters": {}, "count": 2, "job_ids": []}], 60)
        s, js = self.req("GET", "/api/alerts", token=a["token"])
        self.assertEqual((js["unread"], js["notifications"][0]["title"]), (1, "2 new Leeds jobs"))
        self.req("POST", "/api/notifications/read", {}, a["token"])
        self.assertEqual(self.req("GET", "/api/alerts", token=a["token"])[1]["unread"], 0)
        self.assertIn(a["id"], alerts.repo.all_user_ids())

    def test_rate_limit_shared(self):
        key = "test:" + secrets.token_hex(4)
        self.assertEqual([self.cloud.rate_hit(key, 3, 60) for _ in range(5)], [True, True, True, False, False])

    def test_job_snapshot_round_trip(self):
        from agent import pipeline
        if not (pipeline.DATA / "jobs.db").exists():
            self.skipTest("no local jobs.db to snapshot")
        meta = self.cloud.push_snapshot(pipeline.DATA)
        self.assertEqual(self.cloud.remote_version(), meta["version"])
        d = Path(self.tmp.name) / "pulled"
        self.assertEqual(self.cloud.pull_snapshot(d), meta["version"])
        self.assertTrue((d / "jobs.db").exists() and list((d / "sponsors").glob("*.csv")))
        # the hosted site reads jobs from the snapshot
        old, self.web.HOSTED = pipeline.DATA, True
        try:
            a = self.signup()
            s, js = self.req("POST", "/api/jobs", {"filters": {}, "limit": 5}, a["token"])
            self.assertEqual(s, 200)
            self.assertGreater(js["total"], 0)
            self.assertTrue(str(pipeline.DATA).startswith(self.tmp.name))
            self.assertEqual(self.req("POST", "/api/update", {}, a["token"])[0], 409)
        finally:
            self.web.HOSTED, pipeline.DATA = False, old
            self.cloud._snap.update(version=None, checked=0.0, dir=None)


if __name__ == "__main__":
    unittest.main()
