"""The website's first pages (Sign in, Who is studying?, a child's page), in a real browser against the real Worker code
(server/test/dev_server.mjs, with its fake Google). Run by hand:  python tests/web_site_smoke.py
Needs: node and `npm ci` in server/, python playwright, and Chrome (set CHROME if it is not google-chrome).
Prints PASS/FAIL lines; screenshots go to the folder given as the first argument (default /tmp/web-site-shots)."""
import json, os, shutil, subprocess, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOTS = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/web-site-shots"); SHOTS.mkdir(parents=True, exist_ok=True)
failed = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if (extra and not ok) else ""), flush=True)
    if not ok: failed.append(name)

srv = subprocess.Popen(["node", "test/dev_server.mjs"], cwd=ROOT / "server", env={**os.environ, "S9_FAKE_GOOGLE_AUTH": "1"}, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
try:
    info = json.loads(srv.stdout.readline()); base, admin, fake = info["url"], info["admin_key"], info["fake"]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROME") or shutil.which("google-chrome") or shutil.which("chromium"),
                                     args=["--no-sandbox"])
        ctx = browser.new_context(viewport={"width": 1100, "height": 760}); page = ctx.new_page()
        problems = []
        page.on("console", lambda m: m.type in ("error", "warning") and problems.append(m.text))
        page.on("pageerror", lambda e: problems.append(str(e)))
        H = {"x-camjr-web": "1", "content-type": "application/json"}
        def api(method, path, body=None):   # from inside the page, so the browser sends its own cookies
            return page.evaluate("""async ([m, p, b]) => { const r = await fetch(p, { method: m, credentials: "same-origin",
                headers: { "x-camjr-web": "1", "content-type": "application/json" }, body: b ? JSON.stringify(b) : undefined });
                return { status: r.status, data: await r.json().catch(() => null) }; }""", [method, path, body])
        h1 = lambda: page.locator("h1").inner_text()

        page.goto(base + "/")
        page.locator("h1", has_text="Sign in").wait_for()
        check("signed out: the sign-in page with a Google button", page.get_by_role("link", name="Sign in with Google").is_visible())
        check("the logo is there", page.locator("img.logo").is_visible())
        page.screenshot(path=str(SHOTS / "1-sign-in.png"))

        page.get_by_role("link", name="Sign in with Google").click()
        page.locator("h1", has_text="Who is studying?").wait_for()
        check("after Google the parent lands on Who is studying?", h1() == "Who is studying?")
        check("no child yet: it says so and points to the app", "No child has been added yet" in page.locator("#view").inner_text())
        check("the parent's email is shown", "web.parent@example.com" in page.locator("#view").inner_text())
        cookies = {c["name"]: c for c in ctx.cookies()}
        check("the parent cookie is HttpOnly, Secure, SameSite=Lax", cookies.get("camjr_parent", {}).get("httpOnly") is True
              and cookies["camjr_parent"]["secure"] is True and cookies["camjr_parent"]["sameSite"] == "Lax", str(cookies.get("camjr_parent")))
        check("the page's script cannot read the cookies", page.evaluate("document.cookie") == "")
        check("the short sign-in cookie is gone", "camjr_signin" not in cookies or cookies["camjr_signin"]["value"] == "")

        # a child with consent, one without, and one whose name has markup characters (the server refuses < and >)
        def mk(name):
            r = api("POST", "/v1/parent/students", {"first_name": name, "birth_year": 2012})
            assert "students" in (r["data"] or {}), (name, r)
            return r["data"]["students"][-1]["account"]
        notice = ctx.request.get(base + "/v1/consent-notice").json()["version"]
        mira, ravi, odd = mk("Mira"), mk("Ravi"), mk("A&amp;B")
        for acct in (mira, odd):
            api("POST", "/v1/parent/consent", {"student": acct, "agree": True, "notice_version": notice})
            ctx.request.post(base + "/v1/admin/consent", headers={"x-admin-key": admin, "content-type": "application/json"}, data=json.dumps({"account": acct}))
        page.reload(); page.locator("li.kid").first.wait_for()
        kids = page.locator("li.kid")
        check("three children are listed", kids.count() == 3)
        check("a child without consent has no Study button", kids.filter(has_text="Ravi").get_by_role("button").count() == 0
              and "Consent is needed first" in kids.filter(has_text="Ravi").inner_text())
        check("a name with markup characters is shown as typed, not turned into markup", "A&amp;B" in kids.nth(2).inner_text())
        check("no stray 'null' or 'undefined' text on the page", "null" not in page.locator("#view").inner_text() and "undefined" not in page.locator("#view").inner_text())
        page.screenshot(path=str(SHOTS / "2-who.png"))

        kids.filter(has_text="Mira").get_by_role("button", name="Study on this browser").click()
        page.locator("h1", has_text="Mira can study on this browser now").wait_for()
        check("picking Mira links this browser (the server knows it)", api("GET", "/v1/web/hello")["data"]["state"] == "linked")
        txt = page.locator("#view").inner_text()
        check("the page shows the credit and says lessons are not here yet", "Credit: ₹" in txt and "not on the website yet" in txt, txt)
        cookies = {c["name"]: c for c in ctx.cookies()}
        check("the child's cookie is HttpOnly, Secure, 90 days",
              cookies.get("camjr_session", {}).get("httpOnly") is True and cookies["camjr_session"]["secure"] is True
              and 89 * 86400 < cookies["camjr_session"]["expires"] - time.time() <= 90 * 86400 + 60, str(cookies.get("camjr_session")))
        check("no stray 'null' or 'undefined' text on the child's page", "null" not in txt and "undefined" not in txt, txt)
        page.screenshot(path=str(SHOTS / "3-child-linked.png"))

        # the parent signs out; the child's browser stays signed in
        page.reload(); page.locator("h1", has_text="Who is studying?").wait_for()
        page.get_by_role("button", name="Sign out").click()
        page.locator("h1", has_text="Hello, Mira").wait_for()
        check("after the parent signs out, the child's browser opens Mira's page", h1() == "Hello, Mira")
        check("the parent cookie is gone", "camjr_parent" not in {c["name"] for c in ctx.cookies() if c["value"]})
        page.screenshot(path=str(SHOTS / "4-child-home.png"))

        # a new browser has neither
        other = browser.new_context(); op = other.new_page(); op.goto(base + "/"); op.locator("h1", has_text="Sign in").wait_for()
        check("a different browser is signed out", op.locator("h1").inner_text() == "Sign in")
        # the parent removes the browser: the child is signed out at once
        page.get_by_role("button", name="A parent: sign in to change this").click()
        page.locator("h1", has_text="Who is studying?").wait_for()
        me = api("GET", "/v1/parent/me")["data"]
        mine = next(s for s in me["students"] if s["account"] == mira)["computers"]
        check("the parent's list shows the browser", any(c["label"] == "Web browser" for c in mine))
        api("POST", "/v1/parent/unlink", {"link": mine[0]["id"]})
        page.get_by_role("button", name="Sign out").click()
        page.locator("h1", has_text="Sign in").wait_for()
        check("after the parent removes the browser, the child is signed out", h1() == "Sign in")

        # a phone-sized window is fine too
        page.set_viewport_size({"width": 390, "height": 800}); page.reload(); page.locator("h1", has_text="Sign in").wait_for()
        check("at 390 px wide nothing scrolls sideways", page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"))
        page.screenshot(path=str(SHOTS / "5-phone-width.png"))

        noise = [p for p in problems if "401" not in p and "Failed to load resource: the server responded with a status of 401" not in p]
        check("no console errors or policy violations", not noise, "; ".join(noise)[:300])
        browser.close()
finally:
    try: srv.stdin.close(); srv.wait(timeout=10)
    except Exception: srv.kill()
print("\n" + ("ALL PASS" if not failed else f"{len(failed)} FAILED: {failed}"))
sys.exit(1 if failed else 0)
