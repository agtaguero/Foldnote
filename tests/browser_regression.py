"""Isolated end-to-end test. No use of the developer's running instance or database."""
import argparse
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

from playwright.sync_api import sync_playwright, expect
from browser_smoke import run as basic_flow

ROOT = Path(__file__).resolve().parents[1]


def test_flows(url, env, workdir, screenshots):
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=shutil.which("chromium"),headless=True)
        admin = browser.new_page(viewport={"width":1420,"height":930})
        user = browser.new_page(viewport={"width":390,"height":844})
        errors = []
        for page in (admin,user):
            page.set_default_timeout(6000)
            page.on("pageerror",lambda error:errors.append(str(error)))

        def sign(page, email, password, login=False):
            page.goto(url)
            action = '[data-act="login"]' if login else '.hero [data-act="register"]'
            page.locator(action).click()
            page.locator("#auth [name=email]").fill(email)
            page.locator("#auth [name=password]").fill(password)
            page.locator("#auth button").click()
            expect(page.locator(".work-title")).to_contain_text("整理会议")

        password = secrets.token_urlsafe(24)
        sign(admin,"owner@example.org",password)
        subprocess.run([sys.executable,"manage.py","admin","owner@example.org"],
                       cwd=ROOT,env=env,check=True)
        sign(admin,"owner@example.org",password,login=True)
        sign(user,"member@example.org",password)
        admin.locator('[data-act="admin"]').click()
        admin.locator('[data-act="batches"]').click()

        def issue(kind,label):
            admin.locator('[data-act="new-batch"]').click()
            admin.locator('#issue [name=label]').fill(label)
            admin.locator('#issue [name=kind]').select_option(kind)
            admin.locator('#issue [name=quantity]').fill("4")
            if kind=="credits":
                admin.locator('#issue [name=amount]').fill("32")
            admin.locator('#issue button').click()
            expect(admin.locator('#one-time')).to_be_visible()
            codes = admin.locator("#one-time").input_value().splitlines()
            assert len(codes)==4
            with admin.expect_download() as download:
                admin.locator('[data-act="save-codes"]').click()
            destination=workdir/(kind+".csv")
            download.value.save_as(destination)
            assert all(c in destination.read_text() for c in codes)
            admin.locator('dialog button.full.plain').click()
            expect(admin.locator('#one-time')).to_have_count(0)
            assert codes[0] not in admin.content()
            return codes

        credits=issue("credits","春季体验组")
        pro=issue("pro","专业版授权")
        user.locator('[data-act="billing"]').click()

        def redeem(code):
            user.locator('#redeem-preview input').fill(code)
            user.locator('#redeem-preview button').click()
            user.locator('dialog [data-act="redeem"]').click()
            expect(user.locator('dialog')).not_to_be_visible()
            expect(user.locator('#redeem-preview input')).to_have_value("")
            assert code not in user.content()

        redeem(credits[0])
        expect(user.locator('#balance')).to_contain_text('42')
        user.locator('[data-act="checkout"]').click()
        user.locator('dialog [data-act="close"]').click()
        redeem(pro[0])
        expect(user.locator('#balance')).to_contain_text('332')
        expect(user.locator('.order-list')).to_contain_text('已取消')
        assert user.locator("body").evaluate("b=>b.scrollWidth<=innerWidth")

        admin.locator('.batch-row').filter(has_text="春季体验组").locator('button').click()
        expect(admin.locator('.ticket-row')).to_have_count(4)
        expect(admin.locator('.ticket-row .used')).to_have_count(1)
        admin.locator('[data-act="revoke-ticket"]').first.click()
        admin.locator('[data-act="confirm-revoke"]').click()
        expect(admin.locator('.ticket-row .revoked')).to_have_count(1)
        admin.wait_for_timeout(3500)
        if screenshots:
            admin.screenshot(path=ROOT/"docs"/"vouchers.png")
        admin.locator('[data-act="revoke-batch"]').click()
        admin.locator('[data-act="confirm-revoke"]').click()
        expect(admin.locator('.ticket-row .revoked')).to_have_count(3)
        with admin.expect_download() as download:
            admin.locator('.download-link').click()
        report=workdir/"report.csv"
        download.value.save_as(report)
        content=report.read_text()
        assert "已兑换" in content and "已撤销" in content and all(code not in content for code in credits)
        assert "member@example.org" not in content

        admin.set_viewport_size({"width":390,"height":844})
        assert admin.locator("body").evaluate("b=>b.scrollWidth<=innerWidth")
        admin.locator('[data-act="batches"]').click()
        admin.locator('#batch-search input').fill("体验组")
        admin.locator('#batch-search button').click()
        expect(admin.locator('.batch-row')).to_have_count(1)
        assert admin.locator("body").evaluate("b=>b.scrollWidth<=innerWidth")
        user.locator('#redeem-preview input').fill(credits[1])
        user.locator('#redeem-preview button').click()
        expect(user.locator('#redeem-preview .form-error')).to_contain_text("无效")
        user.locator('[data-act="security"]').click()
        next_password=secrets.token_urlsafe(18)
        for key,value in (("current_password",password),("new_password",next_password),("repeat",next_password)):
            user.locator('#change-password [name='+key+']').fill(value)
        user.locator('#change-password button').click()
        expect(user.locator('#notice')).to_contain_text("密码已修改")
        user.locator('[data-act="logout"]').click()
        expect(user.locator(".hero h1")).to_contain_text("会议碎片")
        sign(user,"member@example.org",next_password,login=True)
        expect(user.locator('#balance')).to_contain_text("332")
        assert not errors,errors
        browser.close()
        print("Voucher and account end-to-end flows passed")


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--screenshots",action="store_true",help="更新 docs/vouchers.png")
    args=parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        workdir=Path(tmp)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1",0))
            port=sock.getsockname()[1]
        url=f"http://127.0.0.1:{port}"
        env={**os.environ,"HOST":"127.0.0.1","PORT":str(port),"DEPLOYMENT":"local","APP_ORIGIN":"",
             "REGISTRATION_MODE":"open","BILLING_MODE":"sandbox","AI_URL":"","SANDBOX_WEBHOOK_SECRET":"",
             "DB_PATH":str(workdir/"test.db"),"LANDING_THEME":"paper"}
        server=subprocess.Popen([sys.executable,"-m","uvicorn","kit.app:app","--port",str(port),
                                 "--host","127.0.0.1","--no-access-log"],cwd=ROOT,env=env)
        try:
            for _ in range(50):
                if server.poll() is not None:
                    raise RuntimeError("Local service startup failed")
                try:
                    with urlopen(url+"/health",timeout=1) as result:
                        if result.status==200:
                            break
                except OSError:
                    time.sleep(.1)
            else:
                raise RuntimeError("Local service timed out")
            os.chdir(workdir)
            basic_flow(url)
            test_flows(url,env,workdir,args.screenshots)
        finally:
            os.chdir(ROOT)
            server.terminate()
            server.wait(timeout=10)


if __name__=="__main__":
    main()
