"""0.36.0 - Overview, Practice studio and Session history."""
import json

from app.core import sessions
from app.ui import web_pages
from app.ui.widgets import AppContext
from test_recount import _lesson


def _ctx(env):
    db, paths, settings = env
    return AppContext(paths, settings, db)


def test_a_finished_lesson_keeps_its_chat_and_shows_it_without_the_report(env):
    db, _, settings = env
    sid = _lesson(db, settings)
    assert sessions.kept_chat(db, sid) and not sessions.get_draft(db, sid)["report_text"]
    d = web_pages.session_detail(_ctx(env), sid)
    shown = json.dumps(d["chat"])
    assert d["chat"] and "session_report" not in shown and "tutor_mark_scheme" not in shown
    assert "END SESSION" not in shown and "Hello, I am ready to start." not in shown
    assert d["ref"] and d["objectives"]
    sessions.delete_session(db, sid)
    assert sessions.get_draft(db, sid) is None


def test_notes_written_for_the_adult_are_not_shown_to_the_learner(env):
    db, _, settings = env
    sid = _lesson(db, settings)
    db.student.execute("UPDATE learning_sessions SET summary_json=? WHERE session_id=?",
                       (json.dumps({"strengths": "ADULT-ONLY", "gaps": "ADULT-ONLY", "student_well": "You set it out well (T2)."}), sid))
    d = web_pages.session_detail(_ctx(env), sid)
    assert "ADULT-ONLY" not in json.dumps(d) and d["well"] == "You set it out well."


def test_nothing_is_called_mastered():
    cell = {1: {"state": "strong"}}
    assert web_pages._status({"lo_id": 1, "mastery_stage": "confirmed"}, cell) == ("Can work it out", "mastered")
    assert web_pages._status({"lo_id": 2, "mastery_stage": "confirmed", "status": "demonstrated_understanding"}, cell) == ("In progress", "learning")
    assert web_pages._status({"lo_id": 1, "status": "needs_review"}, cell) == ("Check again", "missing")


def test_overview_and_practice_data(env):
    ctx = _ctx(env)
    o = web_pages.overview(ctx)
    assert o["mistakes"] == len(web_pages._open_errors(ctx.db)) and o["due"] >= 0 and set(o["update"]) == {"answers", "auto"}
    family = web_pages.family(ctx)
    assert set(family["week"]) == {"answers", "topics", "strongest", "needs"}
    p = web_pages.practice(ctx)
    open_ = [i for i in p["items"] if i["stage"] != "cracked"]
    assert len(open_) == len(web_pages._open_errors(ctx.db)) and all(i["text"] and i["topic"] for i in open_)
    json.dumps([o, p, web_pages.history(ctx)])
