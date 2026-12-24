"""The website's first pages (Sign in, Who is studying?, a child's page), in a real browser against the real Worker code
(server/test/dev_server.mjs, with its fake Google). Run by hand:  python tests/web_site_smoke.py
Needs: node and `npm ci` in server/, python playwright, and Chrome (set CHROME if it is not google-chrome).
Prints PASS/FAIL lines; screenshots go to the folder given as the first argument (default /tmp/web-site-shots)."""
import json, os, re, shutil, subprocess, sys, time
import urllib.request as urllib_request
from pathlib import Path
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
SHOTS = Path(sys.argv[1] if len(sys.argv) > 1 else "/tmp/web-site-shots"); SHOTS.mkdir(parents=True, exist_ok=True)
failed = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name + (f"  [{extra}]" if (extra and not ok) else ""), flush=True)
    if not ok: failed.append(name)

srv = subprocess.Popen(["node", "test/dev_server.mjs"], cwd=ROOT / "server", env={**os.environ, "S9_FAKE_GOOGLE_AUTH": "1", "S9_SEED_LESSONS": "1"}, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
try:
    info = json.loads(srv.stdout.readline()); base, admin, fake = info["url"], info["admin_key"], info["fake"]
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.environ.get("CHROME") or shutil.which("google-chrome") or shutil.which("chromium"),
                                     args=["--no-sandbox"])
        ctx = browser.new_context(viewport={"width": 1280, "height": 800}); page = ctx.new_page()
        problems = []
        page.on("console", lambda m: m.type in ("error", "warning") and problems.append(m.text))
        page.on("pageerror", lambda e: problems.append(str(e)))
        H = {"x-camjr-web": "1", "content-type": "application/json"}
        def api(method, path, body=None):   # from inside the page, so the browser sends its own cookies
            return page.evaluate("""async ([m, p, b]) => { const r = await fetch(p, { method: m, credentials: "same-origin",
                headers: { "x-camjr-web": "1", "content-type": "application/json" }, body: b ? JSON.stringify(b) : undefined });
                return { status: r.status, data: await r.json().catch(() => null) }; }""", [method, path, body])
        h1 = lambda: page.locator("h1").inner_text()
        def parent_in():   # a parent signs in (the fake Google answers at once)
            page.goto(base + "/v1/web/parent/begin")
            page.locator("h1", has_text="Who is studying?").wait_for()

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
        check("switch off: no Add a child button, and it says to use the app", page.get_by_role("button", name="Add a child").count() == 0
              and "done in the CamJr app for now" in page.locator("#view").inner_text())
        off = api("POST", "/v1/parent/students", {"first_name": "Nope", "birth_year": 2012})
        check("switch off: the server refuses a child from the website", off["status"] == 403 and off["data"]["error"] == "web_consent_off", str(off))
        ASET = {"x-admin-key": admin, "content-type": "application/json"}
        def switch(on):
            cur = ctx.request.get(base + "/v1/admin/settings", headers=ASET).json()
            ctx.request.put(base + "/v1/admin/settings", headers=ASET, data=json.dumps({**cur, "web_consent_enabled": on}))
        switch(True)
        page.reload(); page.get_by_role("button", name="Add a child").wait_for()
        check("switch on: the Add a child button appears", page.get_by_role("button", name="Add a child").is_visible())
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
        notice = api("GET", "/v1/consent-notice")["data"]["version"]   # the website is shown its own notice (while the switch is on)
        mira, ravi, odd = mk("Mira"), mk("Ravi"), mk("A&amp;B")
        for acct in (mira, odd):
            api("POST", "/v1/parent/consent", {"student": acct, "agree": True, "notice_version": notice})
            ctx.request.post(base + "/v1/admin/consent", headers={"x-admin-key": admin, "content-type": "application/json"}, data=json.dumps({"account": acct}))
        page.reload(); page.locator("li.kid").first.wait_for()
        kids = page.locator("li.kid")
        check("three children are listed", kids.count() == 3)
        check("a child without consent has a Give consent button, not a Study button",
              kids.filter(has_text="Ravi").get_by_role("button", name="Give consent").count() == 1
              and kids.filter(has_text="Ravi").get_by_role("button", name="Study on this browser").count() == 0)
        check("a name with markup characters is shown as typed, not turned into markup", "A&amp;B" in kids.nth(2).inner_text())
        check("no stray 'null' or 'undefined' text on the page", "null" not in page.locator("#view").inner_text() and "undefined" not in page.locator("#view").inner_text())
        page.screenshot(path=str(SHOTS / "2-who.png"))

        # the lessons the Windows app installs, published to the website the way Studio does it
        import base64, hashlib, tempfile
        sys.path.insert(0, str(ROOT / "tests")); import demo_pack
        pack_bytes = demo_pack.build(Path(tempfile.mkdtemp()) / "pack.zip").read_bytes()
        text = base64.b64encode(pack_bytes).decode()
        up = ctx.request.post(base + "/v1/admin/pack/begin", headers=ASET, data="{}").json()["upload"]
        pieces = [text[i:i + 600000] for i in range(0, len(text), 600000)]
        for n, piece in enumerate(pieces):
            ctx.request.put(base + "/v1/admin/pack/chunk", headers=ASET, data=json.dumps({"upload": up, "seq": n, "data": piece}))
        ctx.request.post(base + "/v1/admin/pack/commit", headers=ASET, data=json.dumps({"upload": up, "chunks": len(pieces), "size": len(pack_bytes), "sha256": hashlib.sha256(pack_bytes).hexdigest()}))

        kids.filter(has_text="Mira").get_by_role("button", name="Study on this browser").click()
        page.wait_for_url("**/app/**")
        check("picking Mira links this browser (the server knows it)", api("GET", "/v1/web/hello")["data"]["state"] == "linked")
        try:
            page.wait_for_selector("body[data-ready='1']", timeout=60000)
        except Exception:
            print("APP DID NOT START:", page.locator("#boot-note").inner_text() if page.locator("#boot-note").count() else "(no boot note)")
            print("\n".join(problems[-12:]))
            raise
        ctx.request.post(base + "/v1/admin/credit", headers=ASET, data=json.dumps({"account": mira, "paise": 20000, "reason": "test"}))
        page.reload(); page.wait_for_selector("body[data-ready='1']", timeout=120000)
        side = page.locator("#side").inner_text()
        check("the app opens with the Windows app's sidebar", all(w in side for w in ("Home", "Study", "Power Up", "Practice papers", "My progress", "For parents", "Settings")), side)
        check("the app greets Mira by name", page.evaluate("S.shell.name") == "Mira", page.evaluate("S.shell.name"))
        check("the Studio-only items are not shown to a learner", "Library" not in side and "Standalone" not in side, side)
        cookies = {c["name"]: c for c in ctx.cookies()}
        check("the child's cookie is HttpOnly, Secure, 90 days",
              cookies.get("camjr_session", {}).get("httpOnly") is True and cookies["camjr_session"]["secure"] is True
              and 89 * 86400 < cookies["camjr_session"]["expires"] - time.time() <= 90 * 86400 + 60, str(cookies.get("camjr_session")))
        page.screenshot(path=str(SHOTS / "3-app-home.png"))
        bal = api("GET", "/v1/me")["data"]["balance_paise"]
        try:
            page.locator("#side", has_text="available").wait_for(timeout=15000)
        except Exception:
            print("WALLET:", page.evaluate("JSON.stringify(S.wallet)"), "\n".join(problems[-8:]), page.locator("#side").inner_text()[-300:])
            raise
        check("the sidebar shows the child's real credit", f"{bal / 100:,.2f}".rstrip("0").rstrip(".") in page.locator("#side").inner_text(), page.locator("#side").inner_text())

        # Study: the topics of the pack
        page.get_by_text("Study", exact=True).first.click()
        page.get_by_text("Mathematics", exact=True).first.click()
        page.locator("tr", has_text="Index laws").first.wait_for()
        check("Study lists the pack's topics", page.locator("tr", has_text="Index laws").count() == 1)
        page.screenshot(path=str(SHOTS / "3b-app-study.png"))
        check("no stray 'null' or 'undefined' text in the app", "null" not in page.locator("#page").inner_text() and "undefined" not in page.locator("#page").inner_text())

        # records follow the child: with the server's records switch on, the browser sends a copy; an emptied browser gets it back
        cur = ctx.request.get(base + "/v1/admin/settings", headers=ASET).json()
        ctx.request.put(base + "/v1/admin/settings", headers=ASET, data=json.dumps({**cur, "records_enabled": True}))
        try:
            page.reload(); page.wait_for_selector("body[data-ready='1']", timeout=120000)
            page.wait_for_timeout(9000)           # the copy goes up a few seconds after the app opens
            sent = api("GET", "/v1/records/snapshot/info")["data"]
            check("the browser sent a copy of the child's records to the server", sent.get("exists") is True and sent.get("size", 0) > 500, sent)
            fetched = []
            page.on("request", lambda r: "/v1/records/snapshot" in r.url and r.method == "GET" and fetched.append(r.url))
            page.evaluate("""async () => { for (const d of await indexedDB.databases()) indexedDB.deleteDatabase(d.name); }""")
            page.reload(); page.wait_for_selector("body[data-ready='1']", timeout=120000)
            check("an emptied browser gets the saved copy back", any(u.endswith("/v1/records/snapshot") for u in fetched), fetched)
            check("the app still shows the child's name after getting the copy", page.evaluate("S.shell.name") == "Mira")
        finally:
            ctx.request.put(base + "/v1/admin/settings", headers=ASET, data=json.dumps({**cur, "records_enabled": False}))

        # screens that ask the server through the app's own code (a signed-in child)
        bad = []
        page.on("response", lambda r: r.status >= 400 and "/v1/" in r.url and "/records/" not in r.url and bad.append(f"{r.status} {r.url[-40:]}"))
        for screen in ("Practice papers", "My progress", "For parents", "Power Up"):
            page.locator("#side").get_by_text(screen, exact=True).first.click(); page.wait_for_timeout(2500)
            check(f"{screen} opens for a signed-in child with no server error", not bad and not page.locator(".toast").count(), f"{bad} {page.locator('.toast').all_inner_texts()}")
            bad.clear()
        page.screenshot(path=str(SHOTS / "3b2-app-parents.png"))
        page.locator("#side").get_by_text("Practice papers", exact=True).first.click(); page.wait_for_timeout(2000)
        page.get_by_role("button", name="English").first.click(); page.get_by_role("button", name="Paper 1").first.click()
        page.screenshot(path=str(SHOTS / "3b3-papers.png"))

        # a lesson: the real lesson page, driven by the website's adapter
        lesson_errors, missing = [], []
        page.on("console", lambda m: m.type == "error" and lesson_errors.append(m.text))
        page.on("response", lambda r: r.status == 404 and missing.append(r.url))
        paid_balance = api("GET", "/v1/me")["data"]["balance_paise"]
        page.locator("#side").get_by_text("Study", exact=True).first.click()
        page.get_by_text("Mathematics", exact=True).first.click()
        page.locator("tr", has_text="Index laws").first.wait_for()
        page.locator("tr", has_text="Index laws").get_by_role("button", name="Open").click()
        page.wait_for_timeout(1500); page.screenshot(path=str(SHOTS / "3c-topic.png"))
        page.get_by_role("button", name="Start learning →").click()
        try:
            page.wait_for_url("**/study/**", timeout=15000)
        except Exception:
            print("START FAILED. toast:", page.locator(".toast").all_inner_texts())
            raise
        page.locator("#voice", has_text="Hello. Let us add.").wait_for(timeout=30000)
        check("the lesson page opens and the tutor's first words appear", True)
        page.locator("#sheet", has_text="What is 3 + 4?").wait_for(timeout=10000)
        check("the question is on the notebook page", True)
        page.screenshot(path=str(SHOTS / "12-lesson.png"))
        check("the lesson page's security rules held (no blocked-by-policy errors)", not [e for e in lesson_errors if "Content Security Policy" in e and "meta" not in e], str(lesson_errors))
        check("the lesson page found every file it asked for", not missing, str(missing))
        check("the lesson charged the child's credit", 0 <= api("GET", "/v1/me")["data"]["balance_paise"] < paid_balance)
        page.locator("#answer").fill("7"); page.locator("#send").click()
        page.wait_for_timeout(5000)
        before = api("GET", "/v1/me")["data"]["balance_paise"]
        page.reload(); page.locator("#sheet", has_text="What is 3 + 4?").wait_for(timeout=30000); page.wait_for_timeout(1500)
        check("reloading the lesson keeps the chat and charges nothing", api("GET", "/v1/me")["data"]["balance_paise"] == before
              and page.evaluate("window.lessonState.messages.length") >= 4)
        page.locator("#later").click()   # the lesson's Exit
        page.wait_for_url("**/app/**")
        page.wait_for_selector("body[data-ready='1']", timeout=120000)
        check("leaving a lesson opens the child's app, not the parent's page", page.locator("#side").is_visible() and page.evaluate("S.shell.name") == "Mira")
        page.wait_for_timeout(2000)
        check("the lesson was saved into the child's records", page.evaluate("Object.keys(localStorage).filter(k => k.startsWith('camjr_saved_')).length") == 0)
        page.locator("#side").get_by_text("My progress", exact=True).first.click(); page.wait_for_timeout(2500)
        check("My progress shows the answer waiting to be checked", "waiting to be checked" in page.locator("#page").inner_text(), page.locator("#page").inner_text()[:200])
        page.screenshot(path=str(SHOTS / "4b-progress-waiting.png"))
        check("no parent sign-in or sign-out links float over the app", page.locator("#web-account").count() == 0)
        page.locator("#side").get_by_text("For parents", exact=True).first.click(); page.wait_for_timeout(2500)
        t = page.locator("#page").inner_text()
        check("For parents uses the child's own name", "Mira's menu" in t and "Asha" not in t, t[:400])
        check("For parents does not push taking back consent", "consent" not in t.lower(), t[:400])
        page.screenshot(path=str(SHOTS / "4c-parents.png"))
        page.locator("#side").get_by_text("Help", exact=True).first.click(); page.wait_for_timeout(1500)
        page.locator("[data-video=student]").click(); page.locator("video").wait_for()
        page.wait_for_timeout(4000)
        check("the help video loads in the page", page.evaluate("document.querySelector('video').readyState") >= 1 and not page.locator(".toast").count(), page.evaluate("[document.querySelector('video').readyState, String(document.querySelector('video').error && document.querySelector('video').error.code)]"))
        page.screenshot(path=str(SHOTS / "4d-video.png"))
        page.get_by_role("button", name="Close").click()
        check("the parent's sign-in ended when the child was linked", "camjr_parent" not in {c["name"] for c in ctx.cookies() if c["value"]})
        page.screenshot(path=str(SHOTS / "4-app-after-lesson.png"))

        # a parent can sign in again on that browser, and sign out again
        parent_in()
        page.get_by_role("button", name="Sign out").click()
        page.wait_for_url("**/app/**")
        page.wait_for_selector("body[data-ready='1']", timeout=120000)
        check("after the parent signs out, the child's browser opens Mira's app", page.locator("#side").is_visible() and page.evaluate("S.shell.name") == "Mira")

        # a new browser has neither
        other = browser.new_context(); op = other.new_page(); op.goto(base + "/"); op.locator("h1", has_text="Sign in").wait_for()
        check("a different browser is signed out", op.locator("h1").inner_text() == "Sign in")
        # the parent removes the browser: the child is signed out at once
        parent_in()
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

        # add a child and give consent, all on the website (desktop width: phone comes later)
        page.set_viewport_size({"width": 1280, "height": 800})
        page.get_by_role("link", name="Sign in with Google").click()
        page.get_by_role("button", name="Add a child").click()
        page.locator("h1", has_text="Add a child").wait_for()
        page.get_by_role("button", name="Add child").click()
        check("an empty name is asked for, not sent", "first name" in page.locator("[role=alert]").inner_text().lower())
        page.locator("#kidName").fill("Kavya")
        page.get_by_role("button", name="Add child").click()
        check("a missing year of birth is asked for", "year" in page.locator("[role=alert]").inner_text().lower())
        page.screenshot(path=str(SHOTS / "6-add-child.png"))
        page.locator("#kidYear").select_option("2013")
        page.get_by_role("button", name="Add child").click()
        page.locator("h1", has_text="Parent or guardian consent").wait_for()
        pay_btn = page.get_by_role("button", name=re.compile(r"^Agree and pay"))
        check("the consent notice is shown with its points", page.locator("ul.points li").count() >= 5)
        check("the agree button is off until the box is ticked", pay_btn.is_disabled())
        bb = pay_btn.bounding_box()
        check("on a 1280 x 800 screen the Agree button is in view without scrolling", bb is not None and 0 <= bb["y"] and bb["y"] + bb["height"] <= 800, str(bb))
        nb, ab = page.locator(".notice").bounding_box(), page.locator(".agree-panel").bounding_box()
        check("desktop layout: the Agree panel sits beside the notice, not under it", ab["x"] >= nb["x"] + nb["width"] and abs(ab["y"] - nb["y"]) < 80, f"{nb} {ab}")
        page.screenshot(path=str(SHOTS / "7a-consent-screen.png"))
        page.screenshot(path=str(SHOTS / "7-consent.png"), full_page=True)
        check("the notice does not scroll sideways", page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"))
        page.get_by_label("I am Kavya's parent or guardian").check()
        check("ticking the box turns it on", pay_btn.is_enabled())
        pay_btn.click()
        page.locator("h1", has_text="by UPI").wait_for()
        pl = page.get_by_role("link", name="Open the payment page")
        check("the payment page opens in a new tab, safely", pl.get_attribute("target") == "_blank" and "noopener" in pl.get_attribute("rel")
              and pl.get_attribute("href").startswith("https://rzp.io/"), str(pl.get_attribute("href")))
        check("it says it is waiting", "Waiting for your payment" in page.locator("#view").inner_text())
        page.screenshot(path=str(SHOTS / "8-pay.png"))
        urllib_request = __import__("urllib.request").request
        urllib_request.urlopen(fake + "/control/pay/" + pl.get_attribute("href").rsplit("/", 1)[1], timeout=10).read()
        page.locator("h1", has_text="Consent is given for Kavya").wait_for(timeout=20000)
        check("after the payment arrives the page moves on by itself", True)
        page.screenshot(path=str(SHOTS / "9-consent-done.png"))
        page.get_by_role("button", name="Study on this browser").click()
        page.wait_for_url("**/app/**")
        check("then Kavya's browser is linked", api("GET", "/v1/web/hello")["data"]["state"] == "linked")
        try:
            page.wait_for_selector("body[data-ready='1']", timeout=60000)
        except Exception:
            print("APP DID NOT START:", page.locator("#boot-note").inner_text() if page.locator("#boot-note").count() else "(no boot note)")
            print("\n".join(problems[-12:]))
            raise
        side = page.locator("#side").inner_text()
        check("the app shows Kavya, not the child who used this browser before", page.evaluate("S.shell.name") == "Kavya", page.evaluate("S.shell.name"))
        page.locator("#side").get_by_text("For parents", exact=True).first.click()
        page.locator("[data-setting=web_signout]").click()
        page.locator("h1", has_text="Sign in").wait_for(timeout=10000)   # the parent was signed out when the child was linked
        check("the child signs out of this browser: it is no longer linked", api("GET", "/v1/web/hello")["data"]["state"] != "linked")
        parent_in()
        page.locator(".kid", has_text="Kavya").get_by_role("button", name="Study on this browser").click()
        page.wait_for_url("**/app/**")
        switch(False)

        # withdrawing consent: possible, but only inside Account settings
        parent_in()
        kt = page.locator("ul.kids").inner_text().lower()
        check("the child list does not offer to take back consent", "take back" not in kt and "withdraw" not in kt, kt)
        page.screenshot(path=str(SHOTS / "9b-who.png"))
        page.get_by_role("button", name="Account settings").click()
        kav = page.locator(".kid", has_text="Kavya")
        check("Account settings offers it for a child with consent", kav.get_by_role("button", name="Delete profile and withdraw consent").count() == 1)
        check("and not for a child without", page.locator(".kid", has_text="Ravi").count() == 0)
        page.screenshot(path=str(SHOTS / "10a-settings.png"))
        kav.get_by_role("button", name="Delete profile and withdraw consent").click()
        page.locator("h1", has_text="Take back consent for Kavya?").wait_for()
        text = page.locator("#view").inner_text()
        check("it says what is deleted and what is kept", "profile" in text and "payment and credit records" in text and "cannot be undone" in text)
        page.get_by_role("button", name="Take back consent for Kavya").click()
        page.locator("h1", has_text="Consent taken back").wait_for()
        check("the browser Kavya was studying on is signed out", api("GET", "/v1/web/hello")["data"]["state"] != "linked")
        page.get_by_role("button", name="Back").click()
        page.locator("h1", has_text="Who is studying?").wait_for()
        check("Kavya is gone from the list", page.locator(".kid", has_text="Kavya").count() == 0)

        noise = [p for p in problems if "status of 401" not in p and "status of 403" not in p]   # the two refusals this test makes on purpose
        check("no console errors or policy violations", not noise, "; ".join(noise)[:300] + " 404s: " + str(missing))
        browser.close()
finally:
    try: srv.stdin.close(); srv.wait(timeout=10)
    except Exception: srv.kill()
print("\n" + ("ALL PASS" if not failed else f"{len(failed)} FAILED: {failed}"))
sys.exit(1 if failed else 0)
