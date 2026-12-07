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
check(js("document.querySelectorAll('#side .nav').length") >= 5, "sidebar has the main sections")
check(until(lambda: js("!!document.querySelector('.subj-row')")), "Dashboard shows the syllabus card")
shot("01-today-dark")

js("document.querySelector('[data-nav=learn]').click()")
check(until(lambda: js("!!document.querySelector('.strands .strand')")), "Learn shows strand cards")
shot("02-learn-dark")
js("document.querySelector('.strands .strand').click()")
check(until(lambda: js("document.querySelectorAll('.cpill').length > 0")), "a strand opens its chapters")
js("var p=document.querySelector('.cpill'); p && p.click()")
check(until(lambda: js("document.querySelectorAll('.node').length > 0")), "a chapter shows its objectives")
js("var n=document.querySelector('.node'); n && n.click()")
check(until(lambda: js("!!document.querySelector('.detail .stats3')")), "an objective shows its detail")
shot("03-objective-dark")

# Switching to a classic page and back
js("document.querySelector('[data-nav=progress]').click()")
check(until(lambda: win._right.isVisible() and win.current == "progress"), "Progress opens beside the new sidebar")
shot("04-progress-dark")
js("document.querySelector('[data-nav=today]').click()")
check(until(lambda: not win._right.isVisible()), "back to Today hides the classic page")

# Tutor level in the sidebar, and the credit cards (sample figures; the test never calls the server)
js("document.querySelector('[data-level=premium]').click()")
check(until(lambda: settings.get("tutor_level") == "premium" and js("!!document.querySelector('.tier.on[data-level=premium]')")),
      "the sidebar level is saved and shown")
check(until(lambda: js("!!document.querySelector('.subj-row')")), "Dashboard is back")
from app.premium import client as premium_client  # noqa: E402


class _FakeCredits:
    def is_linked(self):
        return True

    def account(self):
        n = int(time.time())
        rows = [{"at": n - a, "kind": k, "amount": m, "level": lv} for a, k, m, lv in (
            (600, "chat", -1450, "premium/MATH"), (4000, "chat", -600, "standard/ENG"), (9000, "chat", -100, "lite/SCI"),
            (90000, "topup", 50000, None))]
        return premium_client.Account("S-TEST", 51200, recent=rows, topup=premium_client.Topup(True))


premium_client.client_for = lambda ctx: _FakeCredits()
js("loadWallet()")                           # the real path: background thread, then the "wallet" event
check(until(lambda: js("document.querySelectorAll('.ledger tbody tr').length === 4 && !!document.querySelector('.balance')")),
      "credit wallet and usage are shown")
check(js("[...document.querySelectorAll('.swatch.t-premium')][0].parentElement.querySelector('b').textContent") == "14.5",
      "usage by level reads the server's level/subject form")
shot("04b-dashboard-credits-dark")
js("document.querySelector('#view').scrollTop = 9999")
shot("04c-dashboard-credits-dark-lower")
js("document.querySelector('#view').scrollTop = 0")

# Many paused sessions on a short window (seen on a learner's computer): the Dashboard and sidebar must stay in view
win.resize(1313, 650)
wait(500)
js("S.today.unfinished = Array.from({length: 8}, (_, i) => ({session_id: 9000 + i, subject_name: 'Mathematics', codes: '9Gg.10'})); showWallet(S.wallet)")
check(until(lambda: js("document.querySelectorAll('.paused [data-act=resume]').length === 3")), "only three paused sessions are listed")
check(js("document.querySelectorAll('#view .banner').length === 0"), "no full-width paused banners")
check(js("document.querySelector('.paused').offsetWidth < document.querySelector('#view').clientWidth / 2"), "the paused card is narrow")
check(js("document.querySelector('.subj-row').getBoundingClientRect().top < innerHeight"), "the syllabus card is on the first screen")
check(js("var s=document.querySelector('#side'); s.scrollHeight <= s.clientHeight + 1"), "the whole sidebar fits")
shot("04d-short-window")
js("document.querySelector('.paused').scrollIntoView({block: 'center'})")
shot("04e-paused-card")
win.resize(1440, 920)

# Light theme
js("document.querySelector('[data-act=theme]').click()")
check(until(lambda: settings.get("ui_theme") == "light"), "theme switch is saved")
check(until(lambda: js("document.body.classList.contains('t-light')")), "page switched to light")
shot("05-today-light")
js("document.querySelector('[data-nav=learn]').click()")
until(lambda: js("!!document.querySelector('.strands .strand')"))
js("document.querySelector('.strands .strand').click()")
until(lambda: js("document.querySelectorAll('.node').length > 0"))
js("var n=document.querySelector('.node'); n && n.click()")
until(lambda: js("!!document.querySelector('.detail .stats3')"))
shot("06-learn-light")

# Starting a session goes straight to the plan in the session page
js("var b=document.querySelector('.detail [data-start]'); b && b.click()")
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

# The lesson conversation, in both themes (sample words; the tutor is not called)
from app.ui.lesson_view import ChatView  # noqa: E402

sample = [{"role": "assistant", "content": "What do we call the model with the Earth at the centre?"},
          {"role": "user", "content": "geocentric <b>x</b>"},
          {"role": "assistant", "content": "Yes, that is right.\n---\nNow the next one: what is the **Sun-centred** model called?"}]
for theme in ("dark", "light"):
    settings.set("ui_theme", theme)
    view = ChatView(settings)
    view.resize(900, 460)
    view.show()
    box = {}


    def run_js(code):
        box.clear()
        view.web.page().runJavaScript(code, 0, lambda v: box.setdefault("v", v))
        until(lambda: "v" in box, 10)
        return box.get("v")


    view.show_chat(sample, animate=True)
    check(until(lambda: run_js("!!document.querySelector('.verdict')")), theme + ": the verdict is typed first")
    check(until(lambda: run_js("!document.querySelector('.verdict') && document.body.innerText.includes('model called?')")),
          theme + ": it fades and the next question is typed")
    check(run_js("document.querySelectorAll('.you b').length === 0 && !!document.querySelector('.said strong')"),
          theme + ": the learner's text stays plain, the tutor's bold shows")
    wait(500)
    view.grab().save(str(out / f"08-lesson-{theme}.png"))
    view.show_chat(sample[:2], waiting=True)
    check(until(lambda: run_js("!!document.querySelector('.dots')")), theme + ": thinking dots while waiting")
    errs2 = getattr(view.web.page(), "errors", [])
    check(not errs2, theme + ": no lesson script errors " + "; ".join(errs2[:3]))
    view.close()

errs = getattr(win.web.page(), "errors", [])
check(not errs, "no script errors" + (": " + "; ".join(errs[:3]) if errs else ""))
print(json.dumps({"failures": failures}), flush=True)
win.shutdown()
db.close()
os._exit(1 if failures else 0)
