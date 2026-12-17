"""Optional UI smoke test. Run against a blank local test database only."""
from pathlib import Path
import secrets
import shutil
from playwright.sync_api import sync_playwright, expect


def run(url="http://127.0.0.1:13002/"):
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=shutil.which("chromium"), headless=True)
        page = browser.new_page(viewport={"width":1440,"height":960})
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_default_timeout(5000)
        page.goto(url)
        expect(page.locator(".hero h1")).to_contain_text("会议碎片")
        assert page.locator("body").evaluate("b => b.scrollWidth <= innerWidth")
        Path("data").mkdir(exist_ok=True)
        page.screenshot(path="data/landing.png")
        page.locator('[data-act="theme"]').click()
        expect(page.locator('body')).to_have_attribute("data-theme","night")
        expect(page.locator(".hero h1")).to_contain_text("会议碎片")
        page.evaluate("window.scrollTo({top: 0, behavior:'instant'})")
        page.screenshot(path="data/night.png")
        page.locator('[data-act="language"]').click()
        expect(page.locator(".hero h1")).to_contain_text("From notes")
        expect(page.locator('body')).to_have_attribute("data-theme","night")
        page.locator('[data-act="theme"]').click()
        expect(page.locator('body')).to_have_attribute("data-theme","paper")
        page.locator('[data-act="language"]').click()
        expect(page.locator(".hero h1")).to_contain_text("会议碎片")
        page.set_viewport_size({"width":390,"height":844})
        page.screenshot(path="data/mobile.png")
        assert page.locator("body").evaluate("b => b.scrollWidth <= innerWidth")
        page.locator('.hero [data-act="register"]').click()
        email = secrets.token_hex(5)+"@example.org"
        page.locator('[name=email]').fill(email)
        page.locator('[name=password]').fill("random"+secrets.token_hex(12))
        page.locator('#auth button').click()
        page.locator('[data-act="sample"]').click()
        page.locator('[data-act="generate"]').click()
        expect(page.locator('#output')).to_contain_text("行动清单")
        assert page.locator("body").evaluate("b => b.scrollWidth <= innerWidth")
        page.set_viewport_size({"width":1360,"height":850})
        page.screenshot(path="data/workspace.png")
        page.locator('[data-act="history"]').click()
        page.locator('[data-act="open-job"]').click()
        expect(page.locator('dialog #output')).to_contain_text("小林")
        page.locator('[data-act="close"]').click()
        page.locator('[data-act="delete-job"]').click()
        page.locator('[data-act="delete-confirm"]').click()
        expect(page.locator('.empty')).to_contain_text('还没有记录')
        page.locator('[data-act="billing"]').click()
        page.locator('[data-act="checkout"]').click()
        page.locator('[data-act="pay"]').click()
        expect(page.locator('.order-list')).to_contain_text("模拟成功")
        expect(page.locator('.balance')).to_contain_text("300")
        page.locator('[data-act="logout"]').click()
        expect(page.locator(".hero h1")).to_contain_text("会议碎片")
        assert not errors, errors
        print("UI smoke passed")
        browser.close()


if __name__ == "__main__":
    run()
