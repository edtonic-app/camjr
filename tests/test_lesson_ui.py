"""0.18.0 - the lesson screen in CamJr (offscreen Qt): chat, credit, the sign-in gate and the end of a session."""
from __future__ import annotations

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["CAMJR_LESSONS"] = "1"

from PySide6.QtWidgets import QApplication  # noqa: E402

from app.core import curriculum, demo, sessions  # noqa: E402
from app.core.prompts import default_plan  # noqa: E402
from app.premium.client import Account, Level, PremiumError, Topup  # noqa: E402
from app.ui import lesson_ui, lesson_view, pages_learn  # noqa: E402
from app.ui.widgets import AppContext  # noqa: E402
from test_lessons import FakeServer  # noqa: E402


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


class FakeClient(FakeServer):
    def __init__(self, db, sid, balance=5000, topup=False):
        super().__init__(db, sid)
        self.balance = balance
        self.linked = True
        self.topup = topup

    def account(self):
        return Account("S9-TEST", self.balance, [Level("lite", "Lite", False, 50, True, ("MATH",)),
                                                 Level("standard", "Standard", True, 500, True, ("MATH", "ENG", "SCI"))],
                       topup=Topup(enabled=self.topup) if self.topup else Topup(), student="Asha")

    def is_linked(self):
        return self.linked

    def lesson(self, body, max_tokens=None):
        r = super().lesson(body, max_tokens)
        self.balance = max(0, self.balance - r.charge_paise)
        return type(r)(r.text, r.charge_paise, self.balance, r.finish)


def _page(env, qapp, monkeypatch, **client_kw):
    db, paths, settings = env
    o = curriculum.objective(db, lo_code="DEMO-M1.1")
    sid = sessions.create_session(db, "MATH", "tutoring", [o["lo_id"]], "claude", default_plan("MATH", "tutoring"))
    ctx = AppContext(paths, settings, db)
    page = pages_learn.SessionPage(ctx)
    page.session_id = sid
    fake = FakeClient(db, sid, **client_kw)
    monkeypatch.setattr(lesson_ui, "client_for", lambda c: fake)
    monkeypatch.setattr(lesson_ui, "ask", lambda *a, **k: True)
    monkeypatch.setattr(lesson_ui, "toast", lambda *a, **k: None)
    monkeypatch.setattr(lesson_ui, "warn", lambda *a, **k: None)
    return page, fake, sid, ctx


def test_camjr_has_a_lesson_screen_instead_of_the_copy_paste_prompt(env, qapp, monkeypatch):
    page, fake, sid, _ = _page(env, qapp, monkeypatch)
    assert page.lessons and [l.text() for l in page.step_labels][2].endswith("Lesson")
    assert not page.provider.isVisibleTo(page) or page.provider.isHidden()
    page._open_lesson()
    assert page.stack.currentIndex() == pages_learn.LESSON_PAGE
    p = page.lesson
    assert p.level.currentData() == "lite" and p.level.count() == 2              # 0.32.3: the lesson starts at Lite, the default level
    assert "Tutor reply" in p.view.toPlainText() and "Hello, I am ready" not in p.view.toPlainText()
    assert "Credit left" in p.balance.text() and p.input.isEnabled() and p.end_btn.isEnabled()


def test_sending_a_message_shows_the_reply_and_the_new_balance(env, qapp, monkeypatch):
    page, fake, sid, _ = _page(env, qapp, monkeypatch)
    page._open_lesson()
    p = page.lesson
    p.input.setPlainText("What is 2^3 x 2^4?")
    p._send_clicked()
    text = p.view.toPlainText()
    assert "What is 2^3 x 2^4?" in text and text.count("Tutor") >= 2
    assert p.input.toPlainText() == "" and "cost" in p.balance.text()
    assert fake.bodies[-1]["lo_codes"] == ["DEMO-M1.1"] and fake.bodies[-1]["snapshot"]["evidence"]
    # a failed message keeps what was typed
    fake.fail = PremiumError("offline", "Can't reach the tutor right now.")
    p.input.setPlainText("again")
    p._send_clicked()
    assert p.input.toPlainText() == "again" and p.input.isEnabled()


def test_markup_in_the_chat_is_shown_as_plain_text(env, qapp, monkeypatch):
    page, fake, sid, _ = _page(env, qapp, monkeypatch)
    page._open_lesson()
    page.lesson.input.setPlainText("<b>bold</b> <script>x</script>")
    page.lesson._send_clicked()
    assert "<b>bold</b> <script>x</script>" in page.lesson.view.toPlainText()


def test_the_gate_opens_when_the_server_says_sign_in_and_the_message_is_sent_again(env, qapp, monkeypatch):
    page, fake, sid, _ = _page(env, qapp, monkeypatch)
    page._open_lesson()
    opened = []
    import app.ui.account_ui as account_ui
    monkeypatch.setattr(account_ui, "open_gate", lambda win, ctx: opened.append(1))
    fake.fail = PremiumError("consent_needed", "A parent needs to finish the consent step first.", 403)
    orig = fake.lesson

    def once(body, max_tokens=None):
        if fake.fail:
            err, fake.fail = fake.fail, None          # the parent finishes consent in the gate; the second try works
            raise err
        return orig(body, max_tokens)
    fake.lesson = once
    page.lesson.input.setPlainText("hello again")
    page.lesson._send_clicked()
    assert opened == [1]
    assert "hello again" in page.lesson.view.toPlainText() and page.lesson.input.toPlainText() == ""


def test_no_credit_means_no_lesson_until_credit_is_added(env, qapp, monkeypatch):
    page, fake, sid, _ = _page(env, qapp, monkeypatch, balance=0, topup=True)
    page._open_lesson()
    p = page.lesson
    assert not p.input.isEnabled() and not p.send_btn.isEnabled() and not p.chat.started
    assert not p.topup_btn.isHidden() and "no credit" in p.note_box.itemAt(0).widget().findChild(lesson_ui.QLabel).text().lower()
    assert fake.bodies == []                                                         # nothing was sent, nothing charged


def test_ending_the_session_records_the_progress_and_shows_the_summary(env, qapp, monkeypatch):
    page, fake, sid, ctx = _page(env, qapp, monkeypatch)
    page._open_lesson()
    page.lesson.input.setPlainText("I think the answer is 128")
    page.lesson._send_clicked()
    page.lesson._end()
    assert page.stack.currentIndex() == 4                                            # the summary
    assert db_status(ctx, sid) in ("completed", "partial")
    assert sessions.has_accepted_report(ctx.db, sid)


def test_a_report_that_cannot_be_fixed_is_filed_and_the_student_is_never_shown_the_report_step(env, qapp, monkeypatch):
    page, fake, sid, ctx = _page(env, qapp, monkeypatch)
    fake.reports = ["<session_report>{bad</session_report>"] * 10
    page._open_lesson()
    page.lesson._end()
    assert page.stack.currentIndex() == 4                                            # not 3, the copy-and-paste step
    assert db_status(ctx, sid) == "partial"
    assert ctx.db.student.execute("SELECT COUNT(*) FROM report_issues WHERE session_id=?", (sid,)).fetchone()[0] == 1
    assert not page.report_text.toPlainText()


def test_stopping_early_asks_first_and_keep_learning_keeps_the_lesson(env, qapp, monkeypatch):
    page, fake, sid, ctx = _page(env, qapp, monkeypatch)
    page._open_lesson()
    asked = []
    monkeypatch.setattr(lesson_ui, "ask", lambda *a, **k: asked.append(a[1]) and False)
    sent = len(fake.bodies)
    page.lesson._end()
    assert asked == ["Finish the lesson now?"] and len(fake.bodies) == sent and page.in_lesson()


def test_a_connection_problem_at_the_end_keeps_the_lesson_open(env, qapp, monkeypatch):
    page, fake, sid, ctx = _page(env, qapp, monkeypatch)
    page._open_lesson()
    said = []
    monkeypatch.setattr(lesson_ui, "warn", lambda *a, **k: said.append(a[2]))
    fake.fail = PremiumError("offline", "Can't reach the tutor right now.")
    page.lesson._end()
    assert "Nothing was lost" in said[0] and page.in_lesson() and not page.lesson.busy
    assert db_status(ctx, sid) in sessions.OPEN_STATUSES


def test_the_end_screens_never_show_the_report():
    from app.premium import ending
    done = ending.done({"objectives": [{"awarded": 6, "available": 8, "pending": 1}], "minutes": 20,
                        "strengths": "Squaring", "gaps": "disengaged later", "student_well": "You squared well (T2).",
                        "student_next": ""}, "Maths")
    assert done["good"] == "You squared well." and done["practise"] == "" and "disengaged" not in str(done)
    assert done["title"] == "Nice work." and done["score"] == "6 / 8" and "doesn't count" in done["note"]
    assert ending.done({"objectives": []}, "Maths")["score"] == ""
    assert "hasn't counted" in ending.pending(True)["note"] and "Home" in ending.pending(False)["note"]


def test_a_cut_off_report_is_not_paid_for_again(env, qapp, monkeypatch):
    page, fake, sid, ctx = _page(env, qapp, monkeypatch)
    page._open_lesson()
    fake.reports = ['<session_report>\n{"items": [\n    {\n      "a": 1\n    }'] * 5
    sent = len(fake.bodies)
    page.lesson._end()
    assert len(fake.bodies) == sent + 1 and fake.bodies[-1]["report"] is True
    assert db_status(ctx, sid) == "partial" and page.stack.currentIndex() == 4


def test_an_open_lesson_comes_back_with_its_chat(env, qapp, monkeypatch):
    page, fake, sid, ctx = _page(env, qapp, monkeypatch)
    page._open_lesson()
    page.lesson.input.setPlainText("first question")
    page.lesson._send_clicked()
    again = pages_learn.SessionPage(ctx)
    again.resume(sid)
    assert again.stack.currentIndex() == pages_learn.LESSON_PAGE
    assert "first question" in again.lesson.view.toPlainText()


def test_there_are_no_tabs_over_a_lesson(env, qapp, monkeypatch):
    page, fake, sid, _ = _page(env, qapp, monkeypatch)
    assert not page.in_lesson()
    page._open_lesson()
    assert page.in_lesson()
    page.go(0)
    assert not page.in_lesson()


def db_status(ctx, sid):
    return ctx.db.student.execute("SELECT status FROM learning_sessions WHERE session_id=?", (sid,)).fetchone()[0]


# ------------------------------------------------------------------ CamJr Studio: "Lessons on the server"
class FakeAdmin:
    def __init__(self):
        self.published = None
        self.server_state = {"ready": True, "pictures_store": False, "published": None}

    def lessons_status(self):
        return self.server_state

    def publish_lessons(self, ch, objectives, counts, progress=None, menu=None):
        self.published = (ch, objectives, counts)
        self.menu = menu
        if progress:
            progress("Sent")
        return {"version": 3, "objectives": len(objectives), "menu_sent": menu is not None}

    def lessons_preview(self, body):
        return {"text": "BRIEF TEXT", "chars": 10, "examples": 1, "scope": 0}


def test_studio_creates_the_charter_then_publishes_to_the_server(env, qapp, monkeypatch, tmp_path):
    from app.core import content
    from app.ui import premium_ui
    db, paths, settings = env
    content.save(settings, role="studio", folder=str(tmp_path))
    ctx = AppContext(paths, settings, db)
    said = []
    for name in ("info", "warn"):
        monkeypatch.setattr(premium_ui, name, lambda parent, title, text, _n=name: said.append((_n, text)))
    monkeypatch.setattr(premium_ui, "ask", lambda *a, **k: True)
    admin = FakeAdmin()
    d = premium_ui.LessonsDialog(None, ctx, admin)
    assert "no charter.json" in d.state.toPlainText().lower() or "charter.json" in d.state.toPlainText()
    d._publish()                                                    # no charter yet: says what to do, sends nothing
    assert admin.published is None and said[-1][0] == "warn" and "Create the charter" in said[-1][1]
    d._create()
    assert (tmp_path / "charter.json").exists() and "complete" in d.state.toPlainText()
    d._create()                                                     # a second time never overwrites
    assert said[-1][0] == "warn" and "already exists" in said[-1][1]
    d._publish()
    ch, objectives, counts = admin.published
    assert admin.menu["subjects"] and "prerequisites" in admin.menu and "NOT sent" not in said[-1][1]
    assert ch["rules"]["common"] and len(objectives) == len(curriculum.objectives(db)) and counts["objectives"] == len(objectives)
    assert (settings.data["premium"]["lessons"]["version"]) == 3 and said[-1][0] == "info" and "v3" in said[-1][1]
    d.refresh()
    assert "Pictures store" in d.state.toPlainText() and "not switched on" in d.state.toPlainText()


def test_the_learner_does_not_see_the_report_or_the_apps_own_requests():
    chat = [{"role": "assistant", "content": "Question?"}, {"role": "user", "content": "END SESSION"},
            {"role": "assistant", "content": "<session_report>{}</session_report>"},
            {"role": "user", "content": "<correction_request session=\"x\">fix</correction_request>"},
            {"role": "assistant", "content": "Well done.\n<session_report>{}</session_report>"}]
    assert [m["content"] for m in lesson_view.readable(chat)] == ["Question?", "Well done."]


def test_the_lesson_names_the_topic_not_codes_and_hides_level_and_credit(env, qapp, monkeypatch):
    page, fake, sid, _ = _page(env, qapp, monkeypatch)
    page._open_lesson()
    p = page.lesson
    assert "DEMO-M1.1" not in p.head.text() and "(" not in p.head.text().split(":")[0]
    assert p.level.isHidden() and p.balance.isHidden()


def test_start_goes_straight_to_the_lesson_with_the_plan_from_settings(env, qapp, monkeypatch):
    from app.core import session_plan
    page, fake, sid, ctx = _page(env, qapp, monkeypatch)
    sessions.abandon_session(ctx.db, sid)
    page.session_id = None
    rows = session_plan.get_plan(ctx.settings, "MATH", "tutoring")
    rows[0], rows[1] = rows[1], rows[0]
    rows[0]["minutes"] = 11
    session_plan.save_plan(ctx.settings, "MATH", "tutoring", rows)
    o = curriculum.objective(ctx.db, lo_code="DEMO-M1.1")
    monkeypatch.setattr(pages_learn, "ask", lambda *a, **k: True)
    monkeypatch.setattr(lesson_ui.LessonPanel, "open", lambda self, session_id: None)
    page.open_with({"subject": "MATH", "lo_id": o["lo_id"], "session_type": "tutoring", "auto_create": True})
    assert page.stack.currentIndex() == pages_learn.LESSON_PAGE
    plan = sessions.get_session(ctx.db, page.session_id)["plan"]
    assert [a["id"] for a in plan][:2] == ["A2", "A1"] and plan[0]["minutes"] == 11
    assert sessions.get_session(ctx.db, page.session_id)["status"] == "in_progress"


def test_the_loading_screen_goes_through_its_steps_and_always_closes(env, qapp, monkeypatch):
    page, fake, sid, _ = _page(env, qapp, monkeypatch)
    seen = []
    monkeypatch.setattr(page.lesson.view, "loading", lambda s: seen.append(s and s["step"]))
    page._open_lesson()
    assert seen == [0, 1, 2, 3, None]                 # opening, connecting, first question, all ticked, lesson shown
    seen.clear()
    fake.account = lambda: (_ for _ in ()).throw(PremiumError("offline", "Can't reach the tutor right now."))
    page.lesson.open(sid)
    assert seen == [0, 1, None]                       # no connection: the screen closes and the lesson says why
