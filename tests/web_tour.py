"""Opens every screen of the app on the website with demo data and reports errors (run by hand: python3 tests/web_tour.py DIR)."""
import json, os, shutil, subprocess, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
ROOT = Path(__file__).resolve().parent.parent
SHOTS = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/tour"); SHOTS.mkdir(parents=True, exist_ok=True)
srv = subprocess.Popen(["node", "test/dev_server.mjs"], cwd=ROOT / "server", env={**os.environ, "S9_SEED_LESSONS": "1"}, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
try:
    base = json.loads(srv.stdout.readline())["url"]
    with sync_playwright() as pw:
        b = pw.chromium.launch(executable_path=os.environ.get("CHROME") or shutil.which("google-chrome") or shutil.which("chromium"), args=["--no-sandbox"])
        page = b.new_context(viewport={"width": 1280, "height": 800}).new_page()
        log = []
        page.on("console", lambda m: m.type == "error" and log.append("console: " + m.text[:200]))
        page.on("pageerror", lambda e: log.append("pageerror: " + str(e)[:200]))
        page.on("response", lambda r: r.status >= 400 and log.append(f"http {r.status} {r.url[-80:]}"))
        page.goto(base + "/app/?demo=1"); page.wait_for_selector("body[data-ready='1']", timeout=120000)
        items = [t.strip() for t in page.locator("#side a, #side button").all_inner_texts() if t.strip()]
        print("sidebar:", items)
        for name in ["Home", "Study", "Power Up", "Practice papers", "My progress", "For parents", "Settings", "Help"]:
            log.clear()
            page.locator("#side").get_by_text(name, exact=True).first.click()
            page.wait_for_timeout(2500)
            toasts = page.locator(".toast").all_inner_texts()
            text = page.locator("#page").inner_text()[:160].replace("\n", " | ")
            page.screenshot(path=str(SHOTS / (name.replace(" ", "_") + ".png")))
            print(f"== {name}: toasts={toasts} log={log[:4]}\n   {text}")
        # the heavier actions: a practice paper, a Power Up session, updating progress, the parents' page
        for name, click in [("Practice papers", "Make a new paper"), ("Power Up", "Start"), ("My progress", "Update now")]:
            log.clear()
            page.locator("#side").get_by_text(name, exact=True).first.click(); page.wait_for_timeout(1500)
            btn = page.get_by_role("button", name=click).first
            if btn.count() == 0:
                print(f"-- {name}: no '{click}' button; buttons:", [t.strip() for t in page.locator("#page button").all_inner_texts() if t.strip()][:12]); continue
            btn.click(); page.wait_for_timeout(4000)
            print(f"-- {name} / {click}: url={page.url[-40:]} toasts={page.locator('.toast').all_inner_texts()} log={log[:4]}")
            page.screenshot(path=str(SHOTS / ("act_" + name.replace(" ", "_") + ".png")))
            if "/app/" not in page.url: page.go_back(); page.wait_for_selector("body[data-ready='1']", timeout=120000)
        b.close()
finally:
    srv.terminate()
