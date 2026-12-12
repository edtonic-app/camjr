"""0.39.0 - Update my progress (the lesson stays open), the preparation map and exam tips."""
from __future__ import annotations

import json
from datetime import date, timedelta

import pytest

from test_lesson_ui import FakeClient, _page, qapp  # noqa: F401 - fixtures and the fake server

from app.core import preparation, sessions
from app.premium import notebook, progress
from app.premium.lesson import END_TEXT, START_TEXT, LessonChat, LessonError, strip_reports
from app.ui import web_pages


def _answer(page, text):
    page.lesson.input.setPlainText(text)
    page.lesson._send_clicked()


def test_an_update_counts_the_answers_and_the_lesson_carries_on(env, qapp, monkeypatch):
    page, fake, sid, ctx = _page(env, qapp, monkeypatch)
    db, _, settings = env
    page._open_lesson()
    chat = LessonChat(db, settings, fake, sid)
    with pytest.raises(LessonError):                      # nothing answered yet: nothing is sent or charged
        progress.update(chat)
    _answer(page, "I think the answer is 128")
    assert progress.new_answers(db, sid) == 1 and progress.waiting(db) == [{"session_id": sid, "new_answers": 1}]
    chat = LessonChat(db, settings, fake, sid)
    seen = len(chat.messages)
    new = progress.update(chat)
    assert new != sid and fake.bodies[-1]["update"] is True
    assert sessions.get_session(db, sid)["status"] == "completed" and sessions.has_accepted_report(db, sid)
    assert sessions.get_session(db, new)["status"] == "in_progress"
    carried = sessions.kept_chat(db, new)
    assert len(carried) == seen and not any("<session_report>" in m["content"] or m["content"] == END_TEXT for m in carried)
    assert progress.new_answers(db, new) == 0 and progress.reported(db, new) == seen
    # the next report is asked for the new answers only
    again = LessonChat(db, settings, fake, new)
    again.send("So it is 2^7")
    assert progress.new_answers(db, new) == 1
    again.send(END_TEXT, report=True)
    sent = fake.bodies[-1]["messages"]
    assert sent[0]["content"].startswith(START_TEXT) and "I think the answer is 128" not in json.dumps(sent)
    assert sent[-1]["content"] == END_TEXT and any(m["content"] == "So it is 2^7" for m in sent)
    # carrying on after a report that did not get through: the tutor no longer sees it
    again.send("one more")
    assert not any("<session_report>" in m["content"] for m in again.messages)
    cells = preparation.cells(db)
    assert cells and any(c["tried"] for c in cells.values())
    topics = web_pages.preparation_map(ctx)["topics"]
    assert topics and topics[0]["session_id"] == new and topics[0]["new_answers"] == 2
    assert web_pages.overview(ctx)["waiting"][0]["session_id"] == new


def test_reports_and_their_requests_are_removed():
    chat = [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"},
            {"role": "user", "content": END_TEXT}, {"role": "assistant", "content": "<session_report>{}</session_report>"}]
    assert strip_reports(chat) == chat[:2]


def test_a_square_needs_two_days_alone_and_fades():
    today = date(2026, 12, 12)

    def row(days_ago, marks=2, support="independent"):
        return {"awarded": marks, "available": 2, "support_level": support,
                "session_date": (today - timedelta(days=days_ago)).isoformat()}

    state = lambda *rows: preparation.state_of(list(rows), today)
    assert state() == "new" and state(row(1, 0)) == "starting" and state(row(1, 2, "hinted")) == "help"
    assert state(row(1)) == "own" and state(row(5), row(1)) == "strong"
    assert state(row(90), row(60)) == "own"                 # faded
    assert state(row(5), row(1, 0)) == "starting"
    assert preparation.kind_of({"proposed_bloom": "understand"}) == "know"
    assert preparation.kind_of({"bloom_level": "analyse", "proposed_bloom": "remember"}) == "explain"
    assert preparation.kind_of({}) == "use"


def test_an_exam_tip_has_its_own_box():
    b = notebook.blocks("? What is 3/4?\nExam tip: show the step 3/4 = 6/8.")
    assert b[1] == {"type": "tip", "text": "show the step 3/4 = 6/8."}
    assert "Exam tip: show it." in notebook.as_text("<say>Yes.</say><notebook action=\"add\">**Exam tip:** show it.</notebook>")


def test_the_two_numbers_come_from_the_server(env):
    _, _, settings = env
    assert progress.rules(settings) == {"suggest": 5, "auto": 15}
    progress.keep_rules(settings, {"suggest": 3, "auto": 0})
    assert progress.rules(settings) == {"suggest": 3, "auto": 0}


def test_exit_leaves_without_asking(env, qapp, monkeypatch):
    page, fake, sid, ctx = _page(env, qapp, monkeypatch)
    page._open_lesson()
    went = []
    ctx.navigate.connect(lambda k, a: went.append(k))
    before = len(fake.bodies)
    page.lesson._later()
    assert went == ["home"] and len(fake.bodies) == before
    assert sessions.get_session(ctx.db, sid)["status"] in sessions.OPEN_STATUSES
