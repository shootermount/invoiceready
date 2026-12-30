"""Browser check of the demo scenario (optional, needs `pip install playwright` and Chrome).

    python scripts/e2e.py [screenshot folder]

Starts its own server on a free port with a temporary database.
"""
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parent.parent


def main() -> None:
    shots = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    url = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        env = os.environ | {"PORT": str(port), "INVOICEREADY_DB": str(Path(tmp) / "e2e.db"), "INVOICEREADY_LLM": "off"}
        server = subprocess.Popen([sys.executable, str(ROOT / "app.py")], cwd=ROOT, env=env, stdout=subprocess.DEVNULL)
        try:
            for _ in range(240):
                try:
                    urllib.request.urlopen(f"{url}/api/summary", timeout=2)
                    break
                except OSError:
                    time.sleep(0.25)
            scenario(url, shots)
        finally:
            server.terminate()
            server.wait()
    print("Browser scenario passed")


def scenario(url: str, shots: Path | None) -> None:
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome")
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        page.set_default_timeout(15_000)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("dialog", lambda d: d.accept())

        def shot(name):
            if shots:
                page.screenshot(path=shots / f"{name}.png", full_page=True)

        page.goto(url)
        shot("0-empty")
        page.set_input_files("input[name=customers]", ROOT / "data/sample/customers.csv")
        page.set_input_files("input[name=invoices]", ROOT / "data/sample/invoices.csv")
        page.get_by_role("button", name="Upload and check").click()
        expect(page.get_by_text("Loaded 100 customers")).to_be_visible(timeout=60_000)
        expect(page.get_by_text("80 of 100 customers ready")).to_have_count(2)
        shot("1-before")

        page.get_by_role("button", name="Run agent").click()
        expect(page.get_by_text("Agent processed 20 customers")).to_be_visible(timeout=60_000)
        page.get_by_role("link", name="Review 17 proposal(s)").click()
        page.locator("tbody a").first.click()
        expect(page.get_by_text("Before and after")).to_be_visible()
        shot("2-card")
        page.get_by_role("button", name="ar", exact=True).first.click()
        for i in range(17):
            before = page.url
            page.get_by_role("button", name="Approve and open next").click()
            page.wait_for_function("u => location.href !== u", arg=before)
        expect(page.get_by_text("97 of 100 customers ready")).to_be_visible()
        shot("3-after")

        # A person fixes one of the customers the agent could not finish.
        page.goto(f"{url}/#/customers")
        page.get_by_label("Status").select_option("needs_human")
        page.locator("tbody a").first.click()
        expect(page.get_by_text("Fix manually")).to_be_visible()
        shot("4-needs-human")

        page.goto(f"{url}/#/duplicates")
        merge = page.get_by_role("button", name="Merge C")
        expect(merge.first).to_be_visible()
        expect(page.get_by_text("Metrics on synthetic distortions")).to_be_visible()
        shot("5-duplicates")
        merge.first.click()
        expect(page.get_by_text("was merged into")).to_be_visible()
        page.get_by_role("button", name="Different companies").last.click()
        expect(page.get_by_text("Kept as different companies.")).to_be_visible()

        page.goto(f"{url}/#/issues")
        expect(page.locator("tbody tr").first).to_be_visible()
        shot("6-issues")
        page.goto(f"{url}/#/journal")
        expect(page.locator("tbody tr").first).to_be_visible()
        page.goto(f"{url}/#/export")
        with page.expect_download() as download:
            page.get_by_role("link", name="invoiceready.xlsx").click()
        assert Path(download.value.path()).stat().st_size > 10_000
        shot("7-export")

        page.set_viewport_size({"width": 390, "height": 800})
        for route in ("", "customers", "duplicates", "journal", "customer/C001"):
            page.goto(f"{url}/#/{route}")
            page.wait_for_timeout(400)
            wide = page.evaluate("document.documentElement.scrollWidth - innerWidth")
            assert wide <= 0, f"/{route} overflows by {wide}px on a phone"
        page.goto(f"{url}/#/")
        shot("8-phone")

        page.get_by_role("button", name="Reset").click()
        expect(page.get_by_text("All data was deleted.")).to_be_visible()
        page.get_by_role("button", name="Load demo data").first.click()
        expect(page.get_by_text("Demo data loaded: 100 customers")).to_be_visible(timeout=30_000)
        assert not errors, errors
        browser.close()


if __name__ == "__main__":
    main()
