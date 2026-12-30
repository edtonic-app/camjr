"""Headless check of the new screens (v0.8.0): starts the real window with the web engine, waits for the
page, exercises Today and Learn through the bridge, and saves screenshots in both themes.
Run: python tests/web_smoke.py OUTDIR   (exit code 0 = passed; skipped if the web engine is missing)"""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.pop("CAMJR_CLASSIC_UI", None)
os.environ["CAMJR_WEB_FLAGS"] = os.environ.get("CAMJR_WEB_FLAGS", "--disable-gpu" + (" --no-sandbox" if sys.platform != "win32" else ""))
tmp = tempfile.mkdtemp()
os.environ["CAMJR_DATA_DIR"] = tmp

from app.main import _prepare_web_engine  # noqa: E402

_prepare_web_engine()
from PySide6.QtCore import QEventLoop, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox  # noqa: E402

from app.config import Paths, Settings  # noqa: E402
from app.core import demo  # noqa: E402
from app.db.connection import Database  # noqa: E402
from app.ui import webshell  # noqa: E402

if not webshell.AVAILABLE:
    print("SKIP: Qt WebEngine is not installed")
    sys.exit(0)

out = Path(sys.argv[1] if len(sys.argv) > 1 else "web_shots")
out.mkdir(parents=True, exist_ok=True)
QMessageBox.information = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.warning = staticmethod(lambda *a, **k: QMessageBox.Ok)
QMessageBox.exec = lambda self: 0
QDialog.exec = lambda self: 0

app = QApplication(sys.argv)
app.setStyle("Fusion")
paths = Paths(Path(tmp))
paths.ensure()
settings = Settings(paths.settings)
settings.set("demo_mode", True)
settings.set("display_name", "Aarav")
settings.set("wellbeing", {"enabled": False, "rest_day": 6, "curfew": "21:00", "break_minutes": 15})
db = Database(paths, demo=True)
db.open()
demo.load_demo(db, settings)
# some mistakes for Power Up to hold, as a lesson report would record them
from app.core import curriculum, mistakes, sessions  # noqa: E402
from app.core.prompts import default_plan  # noqa: E402

_me = curriculum.get_student(db)["student_id"]
for _code, _kind, _what, _when in (
        ("DEMO-M1.1", "misconception", "Multiplies the powers when multiplying terms", "2026-11-20T10:00:00+00:00"),
        ("DEMO-M1.1", "calculation", "Sign slip when subtracting a negative", "2026-11-22T10:00:00+00:00"),
        ("DEMO-M1.1", "reading", "Gives the area when the perimeter is asked", "2026-11-24T10:00:00+00:00"),
        ("DEMO-M1.1", "method", "Adds before multiplying in a two-step sum", "2026-11-25T10:00:00+00:00")):
    _lo = curriculum.objective(db, lo_code=_code)["lo_id"]
    _sid = sessions.create_session(db, "MATH", "tutoring", [_lo], "claude", default_plan("MATH", "tutoring"))
    sessions.abandon_session(db, _sid) if hasattr(sessions, "abandon_session") else None
    mistakes.seen(db, _me, _lo, _sid, {"error_type": _what.lower(), "kind": _kind, "description": _what}, _when)

from app.ui.main_window import MainWindow, apply_theme  # noqa: E402
from app.ui.widgets import AppContext  # noqa: E402

apply_theme(app, settings)
ctx = AppContext(paths, settings, db)
# v0.9.3: building the window must not put anything on screen (a parentless holder used to flash up as an
# empty "CamJr" window during start-up). Watch every window that is shown while it is built.
from PySide6.QtCore import QEvent, QObject  # noqa: E402
from PySide6.QtWidgets import QWidget  # noqa: E402


class _ShowWatch(QObject):
    seen: list = []

    def eventFilter(self, obj, ev):  # noqa: N802 - Qt name
        if ev.type() == QEvent.Show and isinstance(obj, QWidget) and obj.isWindow():
            self.seen.append(type(obj).__name__)
        return False


_watch = _ShowWatch()
app.installEventFilter(_watch)
win = MainWindow(ctx)
app.removeEventFilter(_watch)
early = _watch.seen
win.resize(1440, 920)
win.show()
failures = []
if early:
    print("FAIL windows shown while the main window was being built: " + ", ".join(early))
    failures.append("no windows flash during start-up")
else:
    print("ok   no windows flash during start-up")


def wait(ms):
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def until(cond, secs=30):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        if cond():
            return True
        wait(100)
    return False


def js(code):
    box = {}
    win.web.page().runJavaScript(code, 0, lambda v: box.setdefault("v", v))
    until(lambda: "v" in box, 10)
    return box.get("v")


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        failures.append(what)


def shot(name):
    wait(700)                                 # let the entrance animation finish
    win.grab().save(str(out / f"{name}.png"))


check(win.web is not None, "web screens are in use")
if win.web is None:
    sys.exit(1)
check(until(lambda: win.web_ready, 45), "page loaded and bridge connected")
navs = js("[...document.querySelectorAll('#side .nav')].map(b => b.dataset.nav).join()")
check(navs.startswith("today,curriculum,practice,genqp,preparation,family,help,settings"), f"the eight destinations, once each ({navs})")
if os.environ.get("CAMJR_EDITION") == "student":
    check(js("!document.querySelector('#side [data-nav=review]')"), "no Review in the learner's sidebar")
check(until(lambda: js("S.active === 'today' && !!document.querySelector('#page .card') && !document.querySelector('.stat-card') && !document.querySelector('.crumb, #page h1')")),
      "Home shows what to do, with no number boxes")
shot("01-home-dark")

# 0.40.0: the one update line, then My progress
js("S.over.started=true; S.over.update={answers:7,auto:15}; S.over.lesson=true; put(renderToday(S.today,S.over))")
check(js("document.querySelectorAll('[data-act=update-progress]').length === 0"), "Home does not repeat Update now: it lives on My progress")
js("applyTheme('light', false)"); shot("01-home-light")
# 0.64.0: Today's pick (one thing, with Swap) and the calendar of school tests
check(js("!!document.querySelector('.hm-pick [data-start], .hm-pick [data-nav]')"), "Today's pick offers one thing to begin")
first = js("document.querySelector('.hm-pick h2').textContent")
js("document.querySelector('[data-home=swap]').click()")
check(js("document.querySelector('.hm-pick h2').textContent") != first, "Swap shows the next best, not a list")
check(js("!document.querySelector('.cal, .cal-day')"), "Home has no calendar")
shot("01-home-test-light")
js("go('genqp')")
check(until(lambda: js("!!document.querySelector('.qp-cols .qp-setup')")), "Practice papers: making a paper is apart from the papers")
check(js("/Practice papers/.test(document.querySelector('#page .page-header').textContent)"), "the screen is called Practice papers")
shot("06z-practice-papers-light")
js("go('today')")
js("applyTheme('dark', false)")
js("go('preparation')")
check(until(lambda: js("!!document.querySelector('.pv-card') || !!document.querySelector('#page .card')")), "My progress is shown")
check(js("var v=document.querySelector('#view'); v.scrollWidth <= v.clientWidth + 1"), "My progress does not scroll sideways")
shot("01b-progress-dark")
js("applyTheme('light', false)"); shot("01c-progress-light")
SAMPLE = """(function(){
  const blk = (label, go) => ({label, total: 41, started: 21, stages: [3, 6, 5, 4, 3], solve: 7, moved: 2,
    topics: [{title: "Pythagoras' theorem", tag: "Maths", word: "Solve questions", step: 3, flag: "revise"}, {title: "Fractions", tag: "Maths", word: "Know the facts", step: 1, flag: "up"}],
    revise: [{lo_id: 1, title: "Pythagoras' theorem", tag: "Maths", flag: "revise", text: "You reached this step before."}, {lo_id: 2, title: "Fractions", tag: "Maths", flag: "early", text: "Too few answers so far to say."}],
    revise_count: 1, next: "Pythagoras' theorem",
    kinds: [{kind: "method", label: "Missing method steps", n: 4, word: "Most often"}, {kind: "calculation", label: "Small calculation slips", n: 2, word: "Sometimes"}],
    slip_head: "Missing method steps cost you the most marks.",
    lengths: [{label: "Short questions", n: 1, word: "Rarely"}, {label: "Longer questions", n: 4, word: "Most often"}],
    where: [{label: "Fractions", n: 3, word: "Often"}],
    act: {answers: 62, days: 9, weeks: [{answers: 10, days: 2}, {answers: 20, days: 3}, {answers: 12, days: 2}, {answers: 20, days: 2}], last: "yesterday", villains: 6, caught: 4, rounds: 0, won: 0, papers: 1},
    by_subject: [{label: "Maths", started: 9, total: 15, solve: 3, moved: 1}, {label: "English", started: 6, total: 13, solve: 2, moved: 1}, {label: "Science", started: 6, total: 13, solve: 2, moved: 0}],
    go: go ? {lo_id: 1, subject: "MATH", label: "Revise Pythagoras' theorem", session_type: "retrieval"} : null});
  S.prep = {order: ["all", "MATH", "ENG", "SCI"], names: {all: "All subjects", MATH: "Maths", ENG: "English", SCI: "Science"},
    blocks: {all: blk("All subjects", true), MATH: blk("Maths", true), ENG: blk("English", true), SCI: blk("Science", false)},
    rank: "Rookie", has: true, update: {answers: 7, auto: 15}, lesson: true};
  S.pSubject = "all"; S.pCard = ""; renderPreparation();
})()"""
js(SAMPLE)
check(js("document.querySelectorAll('.pv-card').length === 4"), "My progress draws four cards")
check(js("document.querySelectorAll('[data-psubject]').length === 4"), "My progress has All subjects, Maths, English, Science")
check(js("!document.querySelector('#page [data-nav], #page [data-preview], #page [data-act=resume]')"), "My progress links to no other screen")
check(js("document.querySelectorAll('#page [data-start]').length === 1 && !!document.querySelector('.pv-go')"), "one go-to button")
check(js("var l=document.querySelector('.pv').lastElementChild; l.classList.contains('pv-go')"), "the go-to button is the last thing on the page")
check(js("document.querySelector('.pv-update [data-act=update-progress]') !== null && !/[%]|!/.test(document.querySelector('#page').textContent)"), "an Update now line, and no percentages or exclamation marks")
check(js("var v=document.querySelector('#view'); v.scrollWidth <= v.clientWidth + 1"), "My progress does not scroll sideways")
shot("01b-progress-dark"); js("applyTheme('light', false)"); shot("01c-progress-light")
for k in ("far", "revise", "marks", "activity"):
    js(f"document.querySelector('[data-pcard={k}]').click()")
    check(until(lambda: js("document.querySelectorAll('.pv-card.open').length === 1 && !!document.querySelector('.pv-card.open .pv-body')")), f"the {k} card opens in place")
    check(js("!document.querySelector('.pv-body [data-nav], .pv-body [data-start]')"), f"the {k} card has no links out")
    shot(f"01e-progress-{k}")
js("document.querySelector('[data-psubject=SCI]').click()")
check(until(lambda: js("document.querySelector('[data-psubject=SCI]').getAttribute('aria-pressed') === 'true' && !document.querySelector('.pv-go')")), "a subject tab changes the cards")
js("applyTheme('dark', false)")
js("showProgress({state:'busy'})"); shot("01d-updating"); js("showProgress({state:'failed',message:'x'}); applyTheme('dark', false)")

for screen, ready, name in (
        ("curriculum", "document.querySelectorAll('#mapTable tbody tr').length > 0", "02-curriculum"),
        ("practice", "!!document.querySelector('.pu-next') && !!document.querySelector('.pu-meter')", "03-power-up"),
        ("history", "!!document.querySelector('#histList')", "04-history"),
        ("family", "document.querySelector('#page').textContent.includes('What your credit bought')", "05-family")):
    js(f"go('{screen}')" if screen == "history" else f"document.querySelector('#side [data-nav={screen}]').click()")
    check(until(lambda: js(ready)), f"{screen} is shown")
    check(not win._right.isVisible(), f"{screen} is drawn by the new screens")
    moves = {"curriculum": "document.querySelectorAll('[data-map-unit]').length > 3",
             "practice": "!!document.querySelector('[data-pu-start]') && !!document.querySelector('[data-pu-manage]')", "history": "!!document.getElementById('timeRoad')",
             "family": "!!document.querySelector('#famShowLevel') && !document.querySelector('#page [data-start], #page [data-preview]')"}
    check(until(lambda: js(moves[screen])), f"{screen} can be explored")
    check(js("var v=document.querySelector('#view'); v.scrollWidth <= v.clientWidth + 1"), f"{screen} does not scroll sideways")
    shot(name)

js("document.querySelector('#side [data-nav=practice]').click()")
until(lambda: js("!!document.querySelector('[data-pu-start]')"))
js("document.querySelector('[data-pu-manage]').click()")
until(lambda: js("!!document.querySelector('[data-pu-kind]') && !!document.querySelector('[data-power]')"))
shot("03a2-power-up-manage")
js("document.querySelector('[data-pu-kind=misconception]').click()")
check(until(lambda: js("!!document.querySelector('[data-pu-back]') && !!document.querySelector('[data-pu-record]')")), "a kind of mistake opens its list")
shot("03b-power-up-kind")
js("document.querySelector('[data-pu-record]').click()")
check(until(lambda: js("document.querySelectorAll('.pu-strip li').length === 6 && document.querySelectorAll('.pu-history li').length >= 1")),
      "each one has a record: where it is, what next, history")
shot("03c-power-up-record")
js("applyTheme('light', false)"); shot("03d-power-up-record-light")
js("document.querySelector('#side [data-nav=practice]').click()")
until(lambda: js("!!document.querySelector('.pu-next')")); shot("03e-power-up-light"); js("applyTheme('dark', false)")
from test_recount import _lesson  # noqa: E402 - a finished lesson, so there is a session to open

_lesson(db, settings)
js("go('history')")
until(lambda: js("!!document.querySelector('[data-session]')"))
js("document.querySelector('[data-session]').click()")
check(until(lambda: js("!!document.querySelector('.recap [data-act=session-open]')")), "a session opens in the list")
shot("04b-history-open")
js("document.querySelector('[data-hist-view=road]').click()")
check(until(lambda: js("!!document.querySelector('#timeRoad .ex-road') && document.querySelector('#listCard').hidden")),
      "the time road is the second view")
js("document.querySelector('[data-hist-view=list]').click()")

js("go('curriculum')")
until(lambda: js("!!document.querySelector('#mapSearch')"))
total = js("document.querySelectorAll('#mapTable tbody tr').length")
js("var f=document.querySelector('#mapSearch'); f.value='zzzz'; f.dispatchEvent(new Event('input', {bubbles: true}))")
check(js("document.querySelector('#mapTable').textContent.includes('No topic matches')"), "the search filters objectives")
js("var f=document.querySelector('#mapSearch'); f.value=''; f.dispatchEvent(new Event('input', {bubbles: true}))")
check(js("document.querySelectorAll('#mapTable tbody tr').length") == total, "clearing the search brings them back")
js("document.querySelector('#mapTable [data-preview]').click()")
check(until(lambda: js("!!document.querySelector('.modal-card [data-start]')")), "Practise opens the window with Start")
shot("06-practise-window")
js("document.querySelector('.modal-card [data-act=close]').click()")

# Curriculum map (0.60.0): subject, strand, objective, mind map; the infographic opens from the objective
import base64, json as _json  # noqa: E401,E402
from PySide6.QtCore import QBuffer, QByteArray, QIODevice  # noqa: E402
from PySide6.QtGui import QColor, QImage  # noqa: E402
_img = QImage(400, 600, QImage.Format_RGB32)
_img.fill(QColor("#dbe9ff"))
_ba = QByteArray(); _buf = QBuffer(_ba); _buf.open(QIODevice.WriteOnly); _img.save(_buf, "JPG"); _buf.close()
_dir = paths.root / "chapter_pictures"; _dir.mkdir(exist_ok=True)
(_dir / "abcdef012345.jpg").write_bytes(bytes(_ba))
_codes = [r[0] for r in db.curriculum.execute("SELECT lo_code FROM learning_objectives")] if hasattr(db, "curriculum") else [o["lo_code"] for o in curriculum.objectives(db)]
_mm = {"ideas": ["Same base", "Powers add"], "methods": ["Add the powers", "Subtract to divide"], "asked": ["Simplify this", "Find the missing power"],
       "marks": ["Show the rule", "Write the final power"], "villains": ["Multiplies the powers", "Adds the bases"]}
(_dir / "index.json").write_text(_json.dumps({"version": 1, "chapters": {}, "topics": {}, "about": {},
    "infographs": {c: "abcdef012345" for c in _codes}, "mindmaps": {c: _mm for c in _codes}}), encoding="utf-8")
js("go('curriculum')")
until(lambda: js("!!document.querySelector('[data-map-view=map]')"))
js("document.querySelector('[data-map-view=map]').click()")
until(lambda: js("!!document.getElementById('map3d')"))
js("""window.tap = (i, onName) => { const c = document.getElementById('map3d'), r = c.getBoundingClientRect(), d = Explore.seen().drawn[i];
  const o = { clientX: r.left + (onName ? d.box[0] + 2 : d.x), clientY: r.top + (onName ? (d.box[1] + d.box[3]) / 2 : d.y), pointerId: 1, bubbles: true };
  c.setPointerCapture = () => {}; c.dispatchEvent(new PointerEvent('pointerdown', o)); c.dispatchEvent(new PointerEvent('pointerup', o)); };
  window.first = (kind) => Explore.seen().nodes.findIndex((n) => n.kind === kind && !n.hub);""")
settled = lambda what: until(lambda: js(f"Explore.seen().state.open === 1 && Explore.seen().drawn.length > 0 && ({what})"))
check(settled("Explore.seen().nodes.every((n) => n.kind === 'subject')"), "the map opens on the subjects alone")
shot("07a-map-subjects")
js("tap(first('subject'))")
check(settled("Explore.seen().nodes.some((n) => n.kind === 'strand') && Explore.seen().nodes.filter((n) => n.kind === 'subject').length === 1"), "a subject opens into its strands and the others step aside")
shot("07b-map-strands")
js("tap(first('strand'))")
check(settled("Explore.seen().nodes.some((n) => n.kind === 'lo') && Explore.seen().nodes.filter((n) => n.kind === 'strand').length === 1"), "a strand opens into its objectives")
shot("07c-map-objectives")
js("tap(first('lo'))")
check(settled("!!Explore.seen().state.at.lo && Explore.seen().nodes.some((n) => n.kind === 'leaf')"), "an objective opens into its mind map")
check(until(lambda: js("!!document.querySelector('#mapDetail [data-infograph]')")), "the objective offers View infographic")
check(js("Explore.seen().nodes.filter((n) => n.kind === 'leaf' && n.bad).length") == 2, "the villains are red leaves")
shot("07d-map-mindmap")
js("Explore.pick(Explore.seen().nodes.findIndex((n) => n.kind === 'leaf' && n.bad))")
check(js("!!document.querySelector('#mapLeaf .ex-leaf.bad [data-preview]')"), "a leaf shows in the panel with a way to practise")
js("document.querySelector('#mapDetail [data-infograph]').click()")
check(until(lambda: js("!!document.querySelector('.ex-sheet img') && document.querySelector('.ex-sheet img').naturalWidth === 400")), "View infographic opens the sheet")
shot("07e-map-infographic")
js("document.querySelector('.ex-sheet [data-sheet=zoom]').click()")
check(js("document.querySelector('.ex-sheet').classList.contains('big')"), "Zoom in makes the sheet larger")
js("document.querySelector('.ex-sheet [data-sheet=close]').click()")
check(js("!document.querySelector('.ex-sheet')"), "Back to mind map closes the sheet")
js("tap(0)")
check(settled("!Explore.seen().state.at.lo && !!Explore.seen().state.at.strand"), "tapping the middle goes back a level")
js("document.querySelector('#mapPath button').click()")
check(settled("!Explore.seen().state.at.code"), "the path at the top goes back to the subjects")
# a topic with nothing published: no button, and the panel says the mind map is not ready
(_dir / "index.json").write_text(_json.dumps({"version": 2, "chapters": {}, "topics": {}}), encoding="utf-8")
js("tap(first('subject'))")
settled("Explore.seen().nodes.some((n) => n.kind === 'strand')")
js("tap(first('strand'))")
settled("Explore.seen().nodes.some((n) => n.kind === 'lo')")
js("tap(first('lo'))")
check(until(lambda: js("document.querySelector('#mapDetail').textContent.includes('not ready yet')")), "a topic with no mind map says so")
check(js("!document.querySelector('#mapDetail [data-infograph]')"), "a topic with no sheet has no infographic button")

# Settings: the update text and button show only when an update has been released
js("go('settings')")
until(lambda: js("!!document.querySelector('#updateBox')"))
check(js("document.querySelector('#updateBox').textContent.trim()") == "", "no update text when nothing has been released")
js("S.shell = Object.assign({}, S.shell, {update: '9.9.9'}); showUpdateBox()")
check(js("document.querySelector('#updateBox [data-act=update-install]') !== null && document.querySelector('#updateBox').textContent.includes('9.9.9')"),
      "an update released: the text and its button are in the card")
js("S.shell = Object.assign({}, S.shell, {update: null}); showUpdateBox()")

# Settings: the session plan is gone (13 Dec 2026): a lesson is led by its goal
os.environ["CAMJR_LESSONS"] = "1"
js("go('settings')")
check(until(lambda: js("!!document.querySelector('#updateBox')")), "Settings opens")
check(js("!document.querySelector('#planCard') && !document.getElementById('view').textContent.includes('Session plan')"), "no session plan card")
js("document.querySelector('#view').scrollTop = 0")
shot("08-settings-top")
os.environ.pop("CAMJR_LESSONS", None)

# Tutor level in the sidebar, and Credit usage (sample figures; the test never calls the server)
js("document.querySelector('#side [data-level=premium]').click()")
check(until(lambda: settings.get("tutor_level") == "premium"), "the sidebar level is saved")
from app.premium import client as premium_client  # noqa: E402


class _FakeCredits:
    def is_linked(self):
        return True

    def account(self):
        n = int(time.time())
        rows = [{"at": n - a, "kind": k, "amount": m, "level": lv} for a, k, m, lv in (
            (60, "chat", -1450, "premium/MATH"), (70, "chat", -600, "standard/ENG"), (80, "chat", -100, "lite/SCI"),
            (90, "topup", 50000, None))]
        return premium_client.Account("S-TEST", 51200, recent=rows, topup=premium_client.Topup(True, (50000, 100000), 50000, 500000))

    paid = False

    def start_topup(self, amount_paise):
        return {"id": "tp_1", "url": "https://rzp.example/pay", "amount_paise": amount_paise, "upi": "upi://pay?pa=edtonic@bank&am=500.00", "status": "created"}

    def topup_status(self, topup_id):
        if _FakeCredits.paid:
            return {"id": topup_id, "status": "paid", "amount_paise": 50000, "balance_paise": 101200, "payment_id": "pay_ABC123", "paid_at": int(time.time())}
        return {"id": topup_id, "status": "created"}


premium_client.client_for = lambda ctx: _FakeCredits()
js("go('credits')")                           # the real path: background thread, then the "wallet" event
check(until(lambda: js("document.querySelectorAll('#page tbody tr').length === 3 && !!document.querySelector('.balance')")),
      "credit balance and usage are shown on Credit usage")
check(js("document.querySelector('.swatch.t-premium').parentElement.querySelector('b').textContent") == "14.5",
      "usage by level reads the server's level/subject form")
check(until(lambda: js("!!document.querySelector('.side-credits')")), "the sidebar shows My credits")
check(js("var b=document.querySelector('.recharge [data-act=topup]'); !!b && !b.disabled && b.getBoundingClientRect().bottom < innerHeight"),
      "Recharge now is at the top of Credit usage, in view and usable")
shot("09-credits")

# Top up: a page in the app (0.66.0), not a Qt window. Choose, scan and wait, then the receipt.
js("document.querySelector('.recharge [data-act=topup]').click()")
check(until(lambda: js("!!document.querySelector('.tp-card .tp-amt')")), "Recharge now opens the top-up page")
check(js("document.querySelectorAll('.tp-amt').length") == 2 and js("document.querySelector('.tp-amt.on').textContent") == "₹500",
      "the top-up page offers the server's amounts, the first chosen")
check("₹1,012" in js("document.querySelector('.tp-after').textContent"), "it shows the balance after the top-up")
js("document.querySelector('.tp-amt:nth-child(2)').click()")
check(js("document.querySelector('.tp-main').textContent") == "Pay ₹1,000 with UPI", "choosing an amount changes the pay button")
shot("09a-topup-choose")
js("document.querySelector('.tp-amt:nth-child(1)').click(); document.querySelector('[data-act=tp-pay]').click()")
check(until(lambda: js("!!document.querySelector('.tp-qr img') && document.querySelector('.tp-qr img').src.startsWith('data:image/svg')")),
      "a QR code appears")
check("Waiting for your payment" in js("document.querySelector('.tp-status').textContent") and "60:00" in js("document.querySelector('#tpClock').textContent"),
      "it says it is waiting, with a one-hour countdown")
shot("09b-topup-pay")
js("document.querySelector('[data-act=tp-check]').click()")
check(until(lambda: "Not received yet" in js("document.querySelector('#tpNote').textContent"), 15), "checking before paying gives a calm note")
_FakeCredits.paid = True
js("document.querySelector('[data-act=tp-check]').click()")
check(until(lambda: js("!!document.querySelector('.tp-receipt')"), 20), "the receipt appears once the payment arrives")
check("pay_ABC123" in js("document.querySelector('.tp-receipt').textContent") and "₹500 added" in js("document.querySelector('#tpTitle').textContent"),
      "the receipt shows the reference and the amount")
shot("09c-topup-done")
js("document.querySelector('[data-act=tp-done]').click()")
check(js("!document.querySelector('.tp-backdrop')"), "Done closes the top-up page")
_FakeCredits.paid = False
js("var f=document.querySelector('[data-range=to]'); f.value='2000-01-01'; f.dispatchEvent(new Event('change', {bubbles: true}))")
check(until(lambda: js("document.querySelector('#page tbody').textContent.includes('No sessions in these dates')")),
      "a date range filters the sessions")
check(win.current == "credits", "the app knows Credit usage is on show")

# Many paused sessions on a short window (seen on a learner's computer): the screen and sidebar must stay in view
win.resize(1313, 650)
js("go('today')")
check(until(lambda: js("S.active === 'today' && !!document.querySelector('#page .card')")), "Home is back")
js("S.over.started=true; S.over.lessons = Array.from({length: 8}, (_, i) => ({session_id: 9000 + i, subject_code: 'MATH', subject_name: 'Mathematics', title: 'Angles ' + i})); put(renderToday(S.today, S.over))")
check(until(lambda: js("document.querySelectorAll('.lesson-row [data-act=resume]').length === 3 && !!document.querySelector('[data-act=home-all]')")), "Home lists three lessons and offers the rest")
check(js("var s=document.querySelector('#side'); s.scrollHeight <= s.clientHeight + 1"), "the whole sidebar fits")
shot("10-short-window")
win.resize(1440, 920)

# 0.38.0: Help, and a learner's computer that is still waiting for its topics
js("go('help')")
check(until(lambda: js("document.querySelectorAll('.help-card').length === 6 && document.querySelectorAll('[data-video]').length === 2")), "Help lists its six cards and two videos")
shot("08a-help")
win.resize(1366, 700)
js("S.shell.role='student'; S.today={curriculum:false, greeting:'Good morning', name:'Aarav', date:'12 Dec'}; S.active='today'; renderSide(); renderTop(); put(renderToday(S.today, null))")
check(js("!!document.querySelector('.topics-wait') && !document.querySelector('#topbar [data-act=suggested]')"), "waiting for topics: nothing to press")
check(js("var s=document.querySelector('#side'); s.scrollHeight <= s.clientHeight + 1"), "the menu fits at 700 high")
shot("08b-topics")
win.resize(1440, 920)

# The support tools open the classic Settings page, and the sidebar leads back
js("go('settings')")
until(lambda: js("!!document.querySelector('.settings-footer')"))
win.web.bridge.api_open_legacy("settings", "content")
check(until(lambda: win._right.isVisible() and win.current == "settings"), "support tools open the classic Settings page")
js("document.querySelector('#side [data-nav=settings]').click()")
check(until(lambda: not win._right.isVisible()), "Settings in the sidebar returns to the new page")

# Theme: light is the default (0.32.3), so the first switch goes to dark and the second back to light
js("document.querySelector('#side [data-theme-pick=dark]').click()")
check(until(lambda: settings.get("ui_theme") == "dark"), "dark theme switch is saved")
check(until(lambda: js("document.body.classList.contains('t-dark')")), "page switched to dark")
js("document.querySelector('#side [data-theme-pick=light]').click()")
check(until(lambda: settings.get("ui_theme") == "light"), "theme switch is saved")
check(until(lambda: js("document.body.classList.contains('t-light')")), "page switched to light")
shot("11-overview-light")

# Starting from the Curriculum map opens the session page
js("S.map.view='list'; S.map.query=''; go('curriculum')")
until(lambda: js("!!document.querySelector('#mapTable [data-preview]')"))
js("document.querySelector('#mapTable [data-preview]').click()")
until(lambda: js("!!document.querySelector('.modal-card [data-start]')"))
js("document.querySelector('.modal-card [data-start]').click()")
check(until(lambda: win.current == "session" and win._right.isVisible()), "Start opens the session")
sp = win.pages["session"]
check(getattr(sp, "session_id", None) is not None, "the session was created")
first_sid = sp.session_id
args = (db.student.execute("SELECT lo_id FROM session_objectives WHERE session_id=?", (first_sid,)).fetchone()[0],)
count = lambda: db.student.execute("SELECT COUNT(*) FROM learning_sessions").fetchone()[0]
before = count()
win.show_web("today")
win.start_session(sp.subj.currentData(), args[0], None)
check(until(lambda: sp.session_id == first_sid and win._right.isVisible()) and count() == before,
      "Start on the same objective carries on the paused session")
shot("07-session-light")

# The lesson screen: spoken line, notebook, answer box (sample words; the tutor is not called)
from app.ui.lesson_view import ChatView  # noqa: E402

PASSAGE = "\n".join(f"The old clock in the hall kept its slow time, line {n}." for n in range(1, 19))
EVIL = '<svg viewBox="0 0 200 100" onload="window.pwned=1"><script>window.pwned=1</script>' \
       '<polygon points="20,10 20,90 170,90" fill="none" stroke="#8bd8f5"/><text x="90" y="45" fill="#f0b663">x</text></svg>'
first = [{"role": "user", "content": "Hello, I am ready to start."}, {"role": "assistant", "content":
         "<say>Here is our first triangle. Look at the two sides you know.</say>\n<notebook action=\"new\">\n"
         "# Right-angled triangles\n" + EVIL + "\n? Find the length of x. The other sides are 6 cm and 8 cm.\n</notebook>\n"
         "<state>open</state>"}]
solved = first + [{"role": "user", "content": "10"}, {"role": "assistant", "content":
                  "<say>Yes, ten.</say><notebook action=\"add\">\n1. 6² + 8² = 100\n2. x = √100\n= x = 10 cm <b>t</b>\n"
                  "</notebook><state>solved</state>"}]
reading = [{"role": "assistant", "content": "<say>Read this first.</say><notebook action=\"new\">\n# Reading\n"
            f"[passage]\n{PASSAGE}\n[/passage]\n? Which word shows the clock is slow?\n</notebook><state>open</state>"}]
view = ChatView(settings)
view.title = "Maths · Pythagoras"
view.subject = "MATH"
view.resize(1090, 600)
view.show()
box, sent = {}, []
view.send.connect(sent.append)


def run_js(code):
    box.clear()
    view.web.page().runJavaScript(code, 0, lambda v: box.setdefault("v", v))
    until(lambda: "v" in box, 10)
    return box.get("v")


def lesson_shot(name):
    wait(900)
    view.grab().save(str(out / f"{name}.png"))


check(until(lambda: view._ready), "the lesson page loads")
view.show_chat([], "Hello, I am ready to start.", waiting=True)
check(until(lambda: run_js("document.getElementById('app').classList.contains('opening')")), "lesson opens with no notebook")
wait(1500)
lesson_shot("08-lesson-opening")
view.show_chat(first, animate=True)
view.set_controls(True, True)
check(until(lambda: run_js("!!document.querySelector('.b-question') && !document.getElementById('send').disabled")),
      "the notebook appears with the question")
check(run_js("!document.getElementById('change').hidden"), "a question can be changed")
check(until(lambda: run_js("document.querySelectorAll('.voice-text span.shown').length > 3")), "the spoken line is typed")
check(run_js("!document.querySelector('.b-question').innerText.includes('Here is our first')"), "talk is not in the notebook")
wait(3000)
lesson_shot("09-lesson-question")
check(run_js("window.pwned === undefined && !document.querySelector('#board script, #board svg')"),
      "a drawing is only a picture")
check(until(lambda: run_js("document.querySelector('.b-diagram img').naturalWidth > 0"), 10), "the drawing shows")
# the voice is off here, so the words run at reading pace; the line then stays until the tutor says something new (0.32.4)
check(until(lambda: run_js("document.querySelectorAll('.voice-text span:not(.shown)').length === 0"), 70), "the whole spoken line shows")
wait(4000)
check(run_js("!document.getElementById('voice').classList.contains('drifting') && document.querySelectorAll('.voice-text span.shown').length > 3"), "the spoken line stays")
check(run_js("!!document.querySelector('.b-question')"), "the question stays")
# a long line starts at its beginning, follows the word being said, and can be scrolled back
ZONE = "document.querySelector('.voice-zone')"
long_line = "FIRSTWORD " + "and then we move each digit one column to the right. " * 30 + "What is it?"
view.show_chat(first[:-1] + [{**first[-1], "content": f"<say>{long_line}</say><state>open</state>"},
                             {"role": "user", "content": "ok"},
                             {"role": "assistant", "content": f"<say>{long_line}</say><state>open</state>"}], animate=True)
check(until(lambda: run_js("document.querySelectorAll('.voice-text span.shown').length > 3")), "a long line starts")
check(run_js(f"{ZONE}.scrollHeight > {ZONE}.clientHeight && {ZONE}.scrollTop === 0"), "and shows its beginning")
check(until(lambda: run_js(f"{ZONE}.scrollTop > 0"), 180), "it follows the words down")
check(run_js(f"getComputedStyle({ZONE}).overflowY === 'auto'"), "and the learner can scroll back to the start")
run_js("var a=document.getElementById('answer'); a.value='10'; document.getElementById('send').click()")
check(until(lambda: sent == ["10"]), "what is typed reaches the app")
check(run_js("document.getElementById('answer').value === ''"), "the answer box clears")
view.show_chat(solved, animate=True)
view.set_controls(True, True)
check(until(lambda: run_js("!!document.querySelector('.b-result') && !document.getElementById('next').hidden")),
      "working is added and Next shows")
check(run_js("document.getElementById('change').hidden"), "nothing to change once it is solved")
check(run_js("!document.querySelector('#board b')"), "markup from the tutor stays text")
check(until(lambda: run_js("document.querySelector('.b-result').getBoundingClientRect().bottom <= "
                           "document.getElementById('board').getBoundingClientRect().bottom + 1"), 10), "the new working is in view")
lesson_shot("10-lesson-solved")
view.show_chat(solved, "why?", waiting=True)
check(until(lambda: run_js("document.getElementById('ringLabel').textContent === 'Thinking' && !!document.querySelector('.b-result')")),
      "thinking keeps the notebook")
lesson_shot("11-lesson-thinking")
view.show_chat(reading, animate=True)
view.set_controls(True, True)
check(until(lambda: run_js("document.querySelectorAll('.b-passage .line').length === 18")), "the passage has numbered lines")
lesson_shot("12-lesson-reading")
# the reader's place in the text stays when an answer goes in and when the tutor replies (it jumped to the top, 30 Dec 2026)
run_js("document.querySelector('.col-text').style.maxHeight = '120px'; document.querySelector('.col-text').scrollTop = 60")
moved = run_js("document.querySelector('.col-text').scrollTop")
later = reading + [{"role": "user", "content": "the word slow"},
                   {"role": "assistant", "content": '<heard>right</heard><say>Yes.</say><notebook action="next">\n? And the next one?\n</notebook><state>open</state>'}]
view.show_chat(later, animate=False)
check(until(lambda: "And the next one" in (run_js("document.getElementById('board').innerText") or "")), "the next question on the text shows")
check(moved and moved > 0 and run_js("document.querySelector('.col-text').scrollTop") > 0, "the reader's place in the text is kept")
# Power Up uses the same lesson screen, with the session's timeline on top
view.title, view.levels = "Mathematics · Power Up: Index laws", None
view.power = True
view.show_chat(first, animate=False)
view.set_controls(True, True)
check(until(lambda: run_js("!document.getElementById('toLesson').hidden && ['hint','dunno','change'].every((i) => document.getElementById(i).hidden) && document.getElementById('parts').hidden")),
      "Power Up: answer or go to the lesson, and one mistake alone has no timeline")
lesson_shot("12b-power-up-lesson")
view.plan = {"parts": [{"label": "Science · Mix-up", "done": True}, {"label": "Mathematics · Method step", "done": False}],
             "at": 0, "offer": False, "next": 2}
view.show_chat(first, animate=False)
check(until(lambda: run_js("document.querySelectorAll('#parts li').length === 2 && !document.getElementById('parts').hidden")),
      "a session of two parts shows its timeline")
check(run_js("document.getElementById('moreTools').hidden"), "the maths tools start closed")
lesson_shot("12b2-power-up-timeline")
view.plan = None
chosen = []
view.chosen.connect(chosen.append)
run_js("document.getElementById('toLesson').click()")
check(until(lambda: chosen == ["lesson"]), "Go to the lesson asks for the whole lesson")
view.power = False
view.show_chat(first, animate=False)
check(until(lambda: run_js("document.getElementById('toLesson').hidden && !document.getElementById('hint').hidden && document.getElementById('parts').hidden")), "an ordinary lesson has no Power Up controls")
check(run_js("document.getElementById('send').getBoundingClientRect().bottom <= innerHeight"), "the answer box is on screen")
view.handle({"type": "ready"})
run_js("Lesson.set({title: 'n', turns: 9, speak: true, waiting: false, say: 'It is 1.25 metres. Good.'})")
check(until(lambda: run_js("document.getElementById('voice').innerText.includes('1.25 metres')"), 15), "a decimal stays whole")
# 0.23.0: board, answer box, writing tools, calculator, themes
view.show_chat(solved)
view.set_controls(True, True)
check(until(lambda: run_js("document.querySelectorAll('#learned li').length === 1")), "the learning board has a line")
check(run_js("var a=document.getElementById('answer'); a.value=''; "
             "var e=new KeyboardEvent('keydown',{key:'Enter',shiftKey:true,cancelable:true}); a.dispatchEvent(e); !e.defaultPrevented"),
      "Shift+Enter is a new line")
sent.clear()
run_js("var a=document.getElementById('answer'); a.value='one\\ntwo\\nthree'; a.dispatchEvent(new Event('input')); "
       "window.tall=a.offsetHeight; a.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',cancelable:true}))")
check(until(lambda: sent == ["one\ntwo\nthree"]) and run_js("window.tall > 55"), "the box grows and Enter sends every line")
DRAW = ("var c=document.getElementById('ink'), r=c.getBoundingClientRect(); "
        "document.querySelector('[data-tool=pen]').click(); "
        "[['pointerdown',320,60],['pointermove',360,90],['pointermove',400,70],['pointerup',400,70]].forEach(([t,x,y])=>"
        "c.dispatchEvent(new PointerEvent(t,{pointerId:1,pointerType:'pen',pressure:0.7,button:0,buttons:1,"
        "clientX:r.left+x,clientY:r.top+y,bubbles:true,cancelable:true})))")
run_js("HTMLCanvasElement.prototype.setPointerCapture=function(){}")
run_js(DRAW)
check(until(lambda: view.marks.get("1") and view.marks["1"][0]["tool"] == "pen"), "writing is saved with the lesson")
run_js("document.querySelector('[data-tool=type]').click(); document.getElementById('sheet').dispatchEvent("
       "new PointerEvent('pointerdown',{button:0,clientX:700,clientY:200,bubbles:true,cancelable:true})); "
       "var n=document.querySelector('.note'); n.textContent='note'; n.dispatchEvent(new Event('input'))")
check(until(lambda: len(view.marks.get("1", [])) == 2), "typing on the notebook is saved")
for sum_, want in (("√(13²−5²)", 12), ("2+3×4", 14), ("sin(30)", 0.5), ("2π", 6.283185307), ("−2²", -4)):
    check(run_js(f"Tools.evaluate({json.dumps(sum_)})") == want, f"calculator: {ascii(sum_)}")
run_js("document.getElementById('calcBtn').click(); document.getElementById('expr').value='√144'; "
       "document.querySelector('.keys .eq').click()")
check(until(lambda: run_js("document.getElementById('value').textContent === '12'")), "the calculator shows the answer")
# 0.24.0: the end of a lesson - saving, summary, results pending - and the app's own cards
from app.premium import ending  # noqa: E402
from app.ui.widgets import CardBox  # noqa: E402

picked = []
view.chosen.connect(picked.append)
view.resize(1280, 720)
view.ending(ending.saving(1))
check(until(lambda: run_js("!document.getElementById('ending').hidden && document.querySelectorAll('#endSteps li.done').length === 1")),
      "saving shows where it is up to")
lesson_shot("13-end-saving")
view.ending(ending.done({"objectives": [{"awarded": 6, "available": 8}], "minutes": 20,
                         "student_well": "You spotted the longest side and squared correctly. <b>x</b>",
                         "student_next": "Next, find a shorter side, where you subtract."}, "Maths · Pythagoras"))
check(until(lambda: run_js("document.querySelector('#endScore b').textContent === '' && !/\\d+ ?\\/ ?\\d+/.test(document.querySelector('#ending').innerText) && !/marks/i.test(document.querySelector('#ending').innerText) && !document.querySelector('#endCards b')")),
      "the summary shows no marks, and the tutor's words stay text")
lesson_shot("14-end-summary")
run_js("document.querySelector('#endButtons .primary').click()")
check(until(lambda: picked == ["again"]), "a button on the summary reaches the app")
view.ending(ending.pending(True))
check(until(lambda: run_js("document.getElementById('endNote').textContent.includes(\"hasn't counted\")")), "results pending")
lesson_shot("15-end-pending")
view.ending(None)
check(until(lambda: run_js("document.getElementById('ending').hidden")), "the end screen goes away")
card = CardBox(view, "Shall I read the lesson aloud?", "I need to download my voice once. The lesson also works in text.")
card.choice("Download voice", card.ButtonRole.AcceptRole, True)
card.addButton("Not now", card.ButtonRole.RejectRole)
card.show()
wait(500)
card.grab().save(str(out / "16-card.png"))
card.close()
view.resize(1366, 700)
settings.set("ui_theme", "dark")
view.retheme()
wait(600)
check(run_js("var k=document.querySelector('.keys').getBoundingClientRect(), d=document.querySelector('.dock').getBoundingClientRect(); k.bottom <= d.top + 1"),
      "the whole calculator is above the answer box")
lesson_shot("13-lesson-tools-dark")
view.show_chat(solved + [{"role": "user", "content": "I subtract\nthen root"}, {"role": "assistant", "content":
               '<say>Next.</say><notebook action="next">\n? Another one?\n</notebook><state>open</state>'}])
view.set_controls(True, True)
check(until(lambda: run_js("!document.getElementById('earlier').hidden && !document.querySelector('.b-answer')")), "a new page")
run_js("document.getElementById('earlierBtn').click(); document.querySelector('#earlierList button').click()")
check(until(lambda: run_js("[...document.querySelectorAll('.b-answer')].some(d => d.innerText.includes('then root')) "
                           "&& !document.getElementById('backNow').hidden")), "an earlier question opens with my answers")
lesson_shot("13b-earlier-question")
run_js("document.getElementById('backNow').click()")
check(until(lambda: run_js("document.querySelector('.b-question').innerText.includes('Another one')")), "back to the current one")
settings.set("ui_theme", "light")
view.retheme()
check(until(lambda: run_js("document.body.classList.contains('light')")), "the lesson follows the light theme")
lesson_shot("14-lesson-tools-light")
settings.set("ui_theme", "dark")
# 0.29.0: the maths answer box, the drawing tools and the subject helps, in the real web engine
view.subject = "MATH"
view.show_chat(solved)
view.set_controls(True, True)
check(until(lambda: run_js("!document.getElementById('geoTools').hidden")), "maths has drawing tools")
check(run_js("var a=document.getElementById('answer'); a.value=''; a.focus(); MathBox.template('frac'); "
             "var f=a.querySelectorAll('.mf'); f[0].textContent='3'; f[1].textContent='4'; a.value") == "3/4", "a fraction is read as 3/4")
check(run_js("var n=Tools.list().length; Tools.add({tool:'geo', k:'line', points:[[10,10],[90,10]], width:600}); "
             "var m=Tools.list().length; document.getElementById('undo').click(); [m-n, Tools.list().length-n].join()") == "1,0",
      "a drawn line can be undone")
check(run_js("document.querySelector('[data-geo=compass]').click(); !!document.querySelector('#geo .g-pencil')"), "the compasses appear")
# 0.30.0: paper, a table, and the notebook as a picture, in the real web engine
check(run_js("Tools.setPaper('graph'); document.getElementById('addTable').click(); document.querySelectorAll('.mytable').length") == 1,
      "graph paper and a table")
check(str(run_js("Picture.make().slice(0, 22)")).startswith("data:image/"), "the notebook becomes a picture")
check(run_js("Picture.make().length") > 3000, "the picture is not empty")
# 0.41.0: the quick reference sits beside the work, and can be floated, moved, resized and filled out
from urllib.parse import quote as _quote  # noqa: E402

view.set_quick("data:image/svg+xml," + _quote('<svg xmlns="http://www.w3.org/2000/svg" width="600" height="900"><rect width="600" height="900" fill="#dbe9ff"/><text x="40" y="90" font-size="44">Quick reference</text></svg>'))
view.show_chat(solved)
check(until(lambda: run_js("!document.querySelector('[data-drawer=quick]').hidden")), "the quick reference is offered")
run_js("localStorage.removeItem('camjr.panel'); document.querySelector('[data-drawer=quick]').click()")
rects = "var d=document.getElementById('drawer').getBoundingClientRect(), w=document.querySelector('.work').getBoundingClientRect(); "
check(until(lambda: run_js(rects + "d.width > 300 && w.right <= d.left + 1")), "it sits beside the work, covering nothing")
check(not run_js("document.getElementById('drawerBody').innerText.trim()"), "no words above the sheet")
lesson_shot("17-quick-docked")
drag = ("var t=document.getElementById('%s'); t.setPointerCapture=()=>{}; var r=t.getBoundingClientRect(), x=r.left+5, y=r.top+5; "
        "var o=(k,dx,dy)=>t.dispatchEvent(new PointerEvent(k,{clientX:x+dx,clientY:y+dy,button:0,pointerId:1,bubbles:true})); "
        "o('pointerdown',0,0); o('pointermove',%d,%d); o('pointerup',%d,%d); 1")
wide = run_js(rects + "d.width")
run_js(drag % ("dEdge", -60, 0, -60, 0))
check(abs(run_js(rects + "d.width") - wide - 60) < 8, "dragging its edge makes it wider")
run_js(drag % ("drawerTop", -200, 40, -200, 40))
check(run_js("document.getElementById('drawer').classList.contains('float')"), "dragging the title floats it")
left = run_js(rects + "d.left")
run_js(drag % ("drawerTop", -50, 0, -50, 0))
check(abs(run_js(rects + "d.left") - (left - 50)) < 3, "it moves where it is dragged")
size = run_js(rects + "d.width")
run_js(drag % ("dCorner", 40, 0, 40, 0))
check(abs(run_js(rects + "d.width") - size - 40) < 3, "the corner resizes it")
lesson_shot("18-quick-floating")
run_js("document.getElementById('dIn').click()")
check(run_js("document.querySelector('.d-quick').style.width") == "140%", "zoom in")
run_js("document.getElementById('dFull').click()")
check(run_js(rects + "d.width") > 600, "full screen")
run_js("document.getElementById('dFull').click(); document.getElementById('dFloat').click()")
check(run_js("!document.getElementById('drawer').classList.contains('float')"), "it goes back beside the work")
run_js("document.getElementById('drawerClose').click()")
check(run_js("document.getElementById('drawer').hidden && !document.getElementById('shell').style.paddingRight"), "closing gives the room back")
view.subject = "ENG"
view.show_chat(solved)
check(until(lambda: run_js("!document.querySelector('[data-drawer=terms]').hidden && document.querySelector('[data-geo=compass]').hidden && !document.querySelector('[data-tool=pen]').hidden")),
      "English offers literary terms, not compasses")
check(run_js("document.querySelector('[data-drawer=terms]').click(); document.querySelectorAll('#drawer .term').length") > 15, "the terms are listed")
errs2 = getattr(view.web.page(), "errors", [])
check(not errs2, "no lesson script errors " + "; ".join(errs2[:3]))
view.close()

errs = getattr(win.web.page(), "errors", [])
check(not errs, "no script errors" + (": " + "; ".join(errs[:3]) if errs else ""))
print(json.dumps({"failures": failures}), flush=True)
win.shutdown()
db.close()
os._exit(1 if failures else 0)
