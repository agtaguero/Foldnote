import hashlib
import hmac
import json
import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from fastapi.testclient import TestClient

from kit.app import app
from kit.storage import db, now, PERIOD
from manage import set_role


class Suite(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        env = patch.dict(os.environ, DB_PATH=tmp.name+"/test.db", APP_ORIGIN="", AI_URL="", DEPLOYMENT="local", REGISTRATION_MODE="open",
                         BILLING_MODE="sandbox", SANDBOX_WEBHOOK_SECRET="")
        env.start()
        self.addCleanup(env.stop)
        self.c = self.enterContext(TestClient(app, headers={"X-App-Request":"foldnote"}))
        self.primary = {"email":"alpha@example.org","password":"_TestOnly12345"}
        self.other = {"email":"beta@example.org","password":"_TestOnly67890"}
        self.first = self.signin(self.primary)

    def signin(self, fields, route="register"):
        result = self.c.post("/api/"+route, json=fields)
        self.assertTrue(result.is_success, result.text)
        data = result.json()
        self.c.headers["X-CSRF-Token"] = data["csrf"]
        self.assertNotIn("password", data["user"])
        return data["user"]["id"]

    def me(self):
        return self.c.get("/api/me").json()["user"]

    def process(self, key="1", mode="minutes"):
        return self.c.post("/api/generate", json={
            "mode": mode, "text":"今天敲定首批新品，小李负责准备资料。价格待定。",
            "request_id":key.zfill(20)
        })

    def order(self):
        return self.c.post("/api/billing/orders", json={}).json()["id"]

    def pay(self, order):
        return self.c.post(f"/api/billing/orders/{order}/confirm", json={})

    def test_landing_themes_and_seo(self):
        with patch.dict(os.environ, APP_ORIGIN="https://notes.example.org", LANDING_THEME="night"):
            self.assertIn('data-theme="night"', self.c.get("/").text)
            html = self.c.get("/?lang=en&theme=paper").text
            self.assertIn('data-theme="paper"', html)
            self.assertIn('lang="en"', html)
            self.assertIn('rel="canonical" href="https://notes.example.org/?lang=en"', html)
            self.assertIn("https://notes.example.org/sitemap.xml", self.c.get("/robots.txt").text)
            self.assertIn("https://notes.example.org/?lang=en", self.c.get("/sitemap.xml").text)

    def test_session_and_access(self):
        self.assertEqual(self.me()["role"], "user")
        self.assertEqual(self.c.get("/api/admin/summary").status_code, 403)
        self.assertEqual(self.c.post("/api/register", json=self.primary).status_code, 409)
        self.assertEqual(self.c.post("/api/logout", json={}, headers={"X-CSRF-Token":"bad"}).status_code, 403)
        self.assertEqual(self.c.post("/api/logout", json={}, headers={"Origin":"https://evil.invalid"}).status_code, 403)
        self.c.post("/api/logout", json={}).raise_for_status()
        self.assertEqual(self.c.get("/api/history").status_code, 401)
        wrong = dict(self.primary, password="wrongSecret")
        self.assertEqual(self.c.post("/api/login", json=wrong).status_code, 401)
        self.signin(self.primary, "login")
        self.assertEqual(self.me()["id"], self.first)

    def test_redaction_and_payload_limits(self):
        wrong = dict(self.other, password="secret")
        result = self.c.post("/api/register", json=wrong)
        self.assertEqual(result.status_code, 422)
        self.assertNotIn("secret", result.text)
        self.assertEqual(self.c.post("/api/register", json=dict(self.other, role="admin")).status_code, 422)
        self.assertEqual(self.c.post("/api/generate", json={"text":"x"*65000}).status_code, 413)
        self.assertEqual(self.c.post("/api/logout", content="{}").status_code, 415)
        with db() as conn:
            stored = conn.execute("SELECT password FROM users").fetchone()[0]
            self.assertNotIn(self.primary["password"], stored)

    def test_duplicate_and_ownership(self):
        job = self.process().json()["job"]
        self.assertIn("小李", job["result"])
        self.assertEqual(self.process().json()["job"]["id"], job["id"])
        self.assertEqual(self.me()["balance"], 9)
        order = self.order()
        self.signin(self.other)
        self.assertFalse(self.c.get("/api/history").json()["items"])
        url = "/api/history/"+job["id"]+"/delete"
        self.assertEqual(self.c.post(url,json={}).status_code,404)
        self.assertEqual(self.pay(order).status_code,404)
        self.signin(self.primary,"login")
        self.c.post(url,json={}).raise_for_status()
        self.assertFalse(self.c.get("/api/history").json()["items"])
        with db() as conn:
            row = conn.execute("SELECT title,result FROM jobs").fetchone()
            self.assertEqual(tuple(row), (None,None))

    def test_refund_and_overdue_reservation(self):
        with patch("kit.writer.compose",side_effect=TimeoutError()):
            self.assertEqual(self.process().status_code,502)
        self.assertEqual(self.me()["balance"],10)
        self.process("2","tasks").raise_for_status()
        with db(write=True) as conn:
            conn.execute("UPDATE jobs SET status='running',created=? WHERE status='done'",(now()-190,))
        self.assertEqual(self.c.get("/api/history").json()["user"]["balance"],10)
        self.assertEqual(self.me()["balance"],10)
        self.assertIn("主题",self.process("3","email").json()["job"]["result"])

    def test_concurrent_quota(self):
        with db(write=True) as conn:
            conn.execute("UPDATE users SET remaining=1")
        with ThreadPoolExecutor(max_workers=4) as pool:
            statuses = list(pool.map(lambda i:self.process(str(i)).status_code,range(4)))
        self.assertEqual(sorted(statuses),[200,402,402,402])
        self.assertEqual(self.me()["balance"],0)

    def test_remote_adapter_mock_only(self):
        with patch.dict(os.environ, AI_URL="https://model.invalid/v1/chat/completions",
                        AI_KEY="test-only", AI_MODEL="test-model"), patch("kit.writer.httpx.Client") as adapter:
            client = adapter.return_value.__enter__.return_value
            client.post.return_value.json.return_value = {"choices":[{"message":{"content":"测试输出"}}]}
            response = self.process()
            self.assertEqual(response.json()["job"]["engine"], "remote")
            self.assertEqual(response.json()["job"]["result"], "测试输出")
            self.assertEqual(client.post.call_args.kwargs["json"]["model"], "test-model")
            self.assertNotIn("test-only", response.text)

    def test_failed_job_does_not_credit_new_plan(self):
        order = self.order()
        self.process().raise_for_status()
        self.pay(order).raise_for_status()
        with db(write=True) as conn:
            conn.execute("""UPDATE jobs SET status='running',created=?,
                            period_end=(SELECT period_end FROM users WHERE id=?)""",
                         (now()-181,self.first))
        self.assertEqual(self.c.get("/api/history").json()["user"]["balance"],300)

    def test_billing_idempotency_and_expiry(self):
        order = self.order()
        self.assertEqual(self.order(),order)
        self.assertEqual(self.pay(order).json()["plan"],"pro")
        self.process()
        self.assertEqual(self.pay(order).json()["remaining"],299)
        with db(write=True) as conn:
            conn.execute("UPDATE users SET period_end=?,bonus=5",(now()-2*PERIOD,))
        refreshed = self.me()
        self.assertEqual(refreshed["plan"],"free")
        self.assertEqual(refreshed["balance"],15)
        self.assertGreater(refreshed["period_end"],now())
        self.assertEqual(self.pay(order).json()["plan"],"free")
        with patch.dict(os.environ,BILLING_MODE="disabled"):
            self.assertEqual(self.c.post("/api/billing/orders",json={}).status_code,403)
            self.assertEqual(self.pay(order).status_code,403)

    def test_cancel_order(self):
        order = self.order()
        self.c.post(f"/api/billing/orders/{order}/cancel",json={}).raise_for_status()
        self.assertEqual(self.pay(order).status_code,409)
        self.assertNotEqual(order,self.order())

    def test_private_hook(self):
        order = self.order()
        key = "x"*32
        def hook(amount=2900,age=0,secret=key):
            raw = json.dumps({"event_id":"evt-1","order_id":order,"amount":amount,
                              "currency":"CNY","status":"paid"}).encode()
            stamp = str(now()-age)
            sig = hmac.new(secret.encode(), stamp.encode()+b"."+raw, hashlib.sha256).hexdigest()
            return self.c.post("/api/billing/sandbox-hook",content=raw,headers={
                "Content-Type":"application/json","X-Timestamp":stamp,"X-Signature":sig})
        self.assertEqual(hook().status_code,403)
        with patch.dict(os.environ,SANDBOX_WEBHOOK_SECRET=key):
            self.assertEqual(hook(secret="wrong").status_code,403)
            self.assertEqual(hook(age=600).status_code,403)
            self.assertEqual(hook(amount=1).status_code,409)
            self.assertEqual(hook().status_code,200)
            self.assertEqual(hook().status_code,200)
        self.assertEqual(self.me()["balance"],300)

    def test_admin_lifecycle(self):
        set_role(self.primary["email"],"admin")
        self.assertEqual(self.c.get("/api/history").status_code,401)
        uid = self.signin(self.other)
        self.signin(self.primary,"login")
        url = "/api/admin/users/"+str(uid)
        self.c.post(url,json={"action":"grant","amount":5}).raise_for_status()
        self.c.post(url,json={"action":"disable"}).raise_for_status()
        self.assertEqual(self.c.post("/api/login",json=self.other).status_code,401)
        self.c.post(url,json={"action":"enable"}).raise_for_status()
        data = self.c.get("/api/admin/summary").json()
        self.assertEqual(data["counts"]["accounts"],2)
        self.assertEqual(data["items"][0]["balance"],15)
        self.assertEqual(len(data["audit"]),4)
        self.assertEqual(self.c.post("/api/admin/users/"+str(self.first),json={"action":"disable"}).status_code,403)


if __name__ == "__main__":
    unittest.main()
