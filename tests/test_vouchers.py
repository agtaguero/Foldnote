import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from fastapi.testclient import TestClient

from kit.app import app
from kit.config import validate
from kit.storage import db, init, now, DAY, ROOT
from manage import backup, provision, set_role


class VoucherTests(unittest.TestCase):
    def setUp(self):
        self.tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.dict(os.environ, DB_PATH=self.tmp+"/app.db", DEPLOYMENT="local",
                          APP_ORIGIN="", AI_URL="", REGISTRATION_MODE="open",
                          BILLING_MODE="sandbox", SANDBOX_WEBHOOK_SECRET=""))
        self.admin = self.client()
        self.member = self.client()
        self.owner = {"email":"owner@example.org", "password":"example-Test-Owner"}
        self.personal = {"email":"member@example.org", "password":"example-Test-Member"}
        self.sign(self.admin, self.owner)
        set_role(self.owner["email"], "admin")
        self.sign(self.admin, self.owner, "login")
        self.sign(self.member, self.personal)

    def client(self, base_url="http://testserver"):
        return self.enterContext(TestClient(app, base_url=base_url, headers={"X-App-Request":"foldnote"}))

    def sign(self, client, profile, endpoint="register"):
        result = client.post("/api/"+endpoint,json=profile)
        result.raise_for_status()
        client.headers["X-CSRF-Token"] = result.json()["csrf"]

    def me(self, client=None):
        return (client or self.member).get("/api/me").json()["user"]

    def issue(self, **kwargs):
        params = dict(request_id="request-id-test-01",kind="credits",amount=25,
                      quantity=3,valid_days=30,label="春季体验")
        params.update(kwargs)
        return self.admin.post("/api/admin/voucher-batches",json=params)

    def redeem(self, code, client=None, preview=False):
        path = "/api/billing/vouchers/"+("preview" if preview else "redeem")
        return (client or self.member).post(path,json={"code":code})

    def test_issue_once_and_privacy(self):
        first = self.issue()
        self.assertEqual(first.headers["cache-control"],"no-store")
        data = first.json()
        self.assertEqual(len(data["codes"]),3)
        self.assertFalse(data["replayed"])
        repeat = self.issue().json()
        self.assertTrue(repeat["replayed"])
        self.assertEqual(repeat["codes"],[])
        self.assertEqual(self.issue(quantity=2).status_code,409)
        self.assertEqual(self.issue(quantity=101).status_code,422)
        self.assertEqual(self.issue(label="=123+456").status_code,422)
        self.assertEqual(self.issue(kind="pro",amount=2).status_code,422)
        code = data["codes"][0]["code"]
        self.assertEqual(len(set(row["code"] for row in data["codes"])),3)
        url = "/api/admin/voucher-batches/"+data["batch"]["id"]
        full = self.admin.get(url)
        self.assertEqual(full.status_code,200)
        self.assertNotIn(code,full.text)
        self.assertNotIn("code_digest",full.text)
        self.assertIn(code[-5:],full.text)
        self.assertEqual(self.member.get(url).status_code,403)
        self.assertEqual(self.member.get(url+"/report.csv").status_code,403)
        self.assertEqual(self.member.post(url+"/revoke",json={}).status_code,403)
        with db() as conn:
            dumped = "\n".join(conn.iterdump())
            for entry in data["codes"]:
                self.assertNotIn(entry["code"],dumped)
                self.assertNotIn(entry["code"].replace("-",""),dumped)

    def test_credits_preview_replay_and_report(self):
        data = self.issue().json()
        code = data["codes"][0]["code"]
        self.assertEqual(self.redeem(code,preview=True).json()["record"]["status"],"ready")
        self.assertEqual(self.me()["balance"],10)
        result = self.redeem(code.lower().replace("-"," ")).json()
        self.assertEqual(result["user"]["balance"],35)
        self.assertFalse(result["replayed"])
        self.assertTrue(self.redeem(code).json()["replayed"])
        self.assertEqual(self.me()["bonus"],25)
        self.assertEqual(self.redeem(code,self.admin).status_code,409)
        history = self.member.get("/api/billing/redemptions")
        self.assertEqual(len(history.json()),1)
        self.assertNotIn(code,history.text)
        self.assertEqual(self.admin.get("/api/billing/redemptions").json(),[])
        csv = self.admin.get("/api/admin/voucher-batches/"+data["batch"]["id"]+"/report.csv")
        self.assertIn("attachment",csv.headers["content-disposition"])
        self.assertIn("已兑换",csv.text)
        self.assertNotIn(code,csv.text)
        self.assertNotIn(self.personal["email"],csv.text)
        self.assertNotIn(data["batch"]["label"],csv.text)
        with db(write=True) as conn:
            conn.execute("UPDATE users SET period_end=?", (now()-1,))
        self.assertEqual(self.me()["balance"],35)

    def test_concurrent_submissions(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            batches = list(pool.map(lambda _:self.issue().json(),range(4)))
        self.assertEqual(sum(len(batch["codes"]) for batch in batches),3)
        code = next(batch for batch in batches if batch["codes"])["codes"][0]["code"]
        with ThreadPoolExecutor(max_workers=4) as pool:
            attempts = list(pool.map(lambda _:self.redeem(code).json(),range(4)))
        self.assertEqual(sum(1 for x in attempts if not x["replayed"]),1)
        self.assertEqual(self.me()["balance"],35)

    def test_two_users_race_to_redeem(self):
        code = self.issue().json()["codes"][0]["code"]
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda c:self.redeem(code,c).status_code,[self.member,self.admin]))
        self.assertEqual(sorted(results),[200,409])
        self.assertEqual(self.me()["bonus"]+self.me(self.admin)["bonus"],25)

    def test_revoke_individual_and_unused_batch(self):
        data = self.issue().json()
        first,second,third = data["codes"]
        self.redeem(first["code"]).raise_for_status()
        def revoke(ticket):
            return self.admin.post("/api/admin/vouchers/"+ticket["id"]+"/revoke",json={})
        self.assertEqual(revoke(first).status_code,409)
        self.assertEqual(revoke(second).json()["revoked"],1)
        self.assertEqual(revoke(second).json()["revoked"],0)
        self.assertEqual(self.redeem(second["code"]).status_code,409)
        url = "/api/admin/voucher-batches/"+data["batch"]["id"]+"/revoke"
        self.assertEqual(self.admin.post(url,json={}).json()["revoked"],1)
        self.assertEqual(self.admin.post(url,json={}).json()["revoked"],0)
        self.assertEqual(self.redeem(third["code"]).status_code,409)
        self.assertEqual(self.me()["bonus"],25)
        result = self.admin.get("/api/admin/voucher-batches?search=春季").json()
        self.assertEqual(result["counts"],dict(issued=3,used=1,revoked=2,expired=0))
        self.assertEqual(result["items"][0]["ready"],0)

    def test_pro_activation_preserves_bonus_and_cancels_order(self):
        credit = self.issue().json()["codes"][0]["code"]
        self.redeem(credit).raise_for_status()
        order = self.member.post("/api/billing/orders",json={}).json()
        a,b = self.issue(kind="pro",quantity=2,amount=1,request_id="request-id-test-02").json()["codes"]
        self.redeem(a["code"]).raise_for_status()
        self.assertEqual(self.me()["plan"],"pro")
        self.assertEqual(self.me()["balance"],325)
        self.assertEqual(self.member.get("/api/billing/orders").json()[0]["status"],"cancelled")
        self.assertEqual(self.member.post("/api/billing/orders/"+order["id"]+"/confirm",json={}).status_code,409)
        self.assertEqual(self.redeem(b["code"]).status_code,409)
        self.assertEqual(self.admin.get("/api/admin/summary").json()["counts"]["cents"],0)
        with db(write=True) as conn:
            conn.execute("UPDATE users SET period_end=?", (now()-1,))
        self.assertTrue(self.redeem(a["code"]).json()["replayed"])
        self.assertEqual(self.me()["plan"],"free")
        self.redeem(b["code"]).raise_for_status()
        self.assertEqual(self.me()["plan"],"pro")

    def test_order_and_voucher_race(self):
        order = self.member.post("/api/billing/orders",json={}).json()
        code = self.issue(kind="pro",amount=1).json()["codes"][0]["code"]
        with ThreadPoolExecutor(max_workers=2) as pool:
            a = pool.submit(self.redeem,code)
            b = pool.submit(self.member.post,"/api/billing/orders/"+order["id"]+"/confirm",json={})
            self.assertEqual(sorted([a.result().status_code,b.result().status_code]),[200,409])
        self.assertEqual(self.me()["balance"],300)
        paid = self.admin.get("/api/admin/summary").json()["counts"]["paid"]
        used = self.admin.get("/api/admin/voucher-batches").json()["counts"]["used"]
        self.assertEqual(paid+used,1)

    def test_expiry_and_rate_limit(self):
        data = self.issue().json()
        with patch("kit.vouchers.now",return_value=now()+31*DAY):
            self.assertEqual(self.redeem(data["codes"][0]["code"]).status_code,409)
            self.assertEqual(self.admin.get("/api/admin/voucher-batches").json()["counts"]["expired"],3)
        for _ in range(19):
            self.assertEqual(self.redeem("invalid").status_code,409)
        self.assertEqual(self.redeem("invalid").status_code,429)
        self.assertEqual(self.me()["balance"],10)

    def test_password_rotation_and_revoke(self):
        extra = self.client()
        self.sign(extra,self.personal,"login")
        self.assertEqual(self.member.get("/api/account/security").json()["sessions"],2)
        self.assertEqual(self.member.post("/api/account/revoke-others",json={}).json()["revoked"],1)
        self.assertEqual(extra.get("/api/me").status_code,401)
        self.sign(extra,self.personal,"login")
        params = dict(current_password="bad-password",new_password="changed-password")
        self.assertEqual(self.member.post("/api/account/password",json=params).status_code,403)
        params["current_password"]=self.personal["password"]
        response = self.member.post("/api/account/password",json=params)
        response.raise_for_status()
        self.assertNotEqual(self.member.headers["X-CSRF-Token"],response.json()["csrf"])
        self.assertEqual(extra.get("/api/me").status_code,401)
        self.assertEqual(extra.post("/api/login",json=self.personal).status_code,401)
        self.sign(extra,dict(self.personal,password=params["new_password"]),"login")

    def test_public_guards(self):
        with patch.dict(os.environ,DEPLOYMENT="public",REGISTRATION_MODE="closed"):
            with self.assertRaises(RuntimeError):
                validate()
            with patch.dict(os.environ,APP_ORIGIN="https://fold.example.org"):
                with self.assertRaises(RuntimeError):
                    validate()
                with patch.dict(os.environ,BILLING_MODE="disabled"):
                    client = self.client("https://fold.example.org")
                    self.assertEqual(client.get("/api/config",headers={"Host":"localhost"}).status_code,400)
                    cfg = client.get("/api/config")
                    self.assertIn("strict-transport-security",cfg.headers)
                    self.assertFalse(cfg.json()["registration"])
                    self.assertFalse(cfg.json()["sandbox"])
                    self.assertEqual(client.post("/api/register",json=self.personal).status_code,403)
                    self.sign(client,self.personal,"login")
                    self.assertTrue(next(iter(client.cookies.jar)).secure)
                    self.assertEqual(client.post("/api/billing/orders",json={}).status_code,403)
                    self.sign(client,self.owner,"login")
                    code = client.post("/api/admin/voucher-batches",json={
                        "request_id":"public-request-0001","kind":"credits","amount":5,
                        "quantity":1,"valid_days":30}).json()["codes"][0]["code"]
                    self.sign(client,self.personal,"login")
                    self.assertEqual(self.redeem(code,client).json()["user"]["bonus"],5)

    def test_legacy_database_and_backup(self):
        target = self.tmp+"/legacy.db"
        with patch.dict(os.environ,DB_PATH=target):
            old_schema = (ROOT/"kit/schema.sql").read_text().split("-- v2")[0]
            old_schema = old_schema.replace("period_end INTEGER NOT NULL, plan TEXT NOT NULL, source",
                                           "period_end INTEGER NOT NULL, source")
            conn=sqlite3.connect(target)
            conn.executescript(old_schema)
            conn.execute("""INSERT INTO users(email,password,period_end,remaining,bonus,created)
                         VALUES('old@example.org','opaque',?,6,21,?)""",(now()+DAY,now()))
            conn.commit()
            conn.close()
            original = self.tmp+"/before.db"
            backup(original)
            self.assertEqual(Path(original).stat().st_mode & 0o777,0o600)
            with self.assertRaises(SystemExit):
                backup(original)
            init()
            init()
            with db() as conn:
                self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],2)
                self.assertIn("plan",{c[1] for c in conn.execute("PRAGMA table_info(jobs)")})
                self.assertEqual(conn.execute("SELECT bonus FROM users").fetchone()[0],21)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM vouchers").fetchone()[0],0)

    def test_local_provisioning(self):
        with patch("getpass.getpass",return_value="local-only-test"):
            provision("cli@example.org","create-user")
            with self.assertRaises(SystemExit):
                provision("cli@example.org","create-admin")
        self.sign(self.member,dict(email="cli@example.org",password="local-only-test"),"login")
        self.assertEqual(self.me()["role"],"user")
        with patch("getpass.getpass",return_value="replacement-password"):
            provision("cli@example.org","password")
        self.assertEqual(self.member.get("/api/me").status_code,401)


if __name__=="__main__":
    unittest.main()
