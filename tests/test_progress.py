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
    mine = [t for s in web_pages.preparation_map(ctx)["subjects"] for u in s["units"] for t in u["topics"] if t["session_id"]]
    assert mine and mine[0]["session_id"] == new
    view = web_pages.progress_view_data(ctx)                      # 0.62.0: the four cards, for all subjects and for each
    assert view["order"] == ["all", "MATH", "ENG", "SCI"] and view["has"] and view["blocks"]["all"]["started"] >= 1
    assert sum(view["blocks"]["all"]["stages"]) == view["blocks"]["all"]["started"]
    assert set(view["blocks"]["all"]["act"]) >= {"answers", "days", "weeks", "villains", "caught", "rounds", "won", "papers"}
    web_pages.remember_steps(ctx)                                 # an update keeps the steps, so the next one can say what moved
    assert ctx.settings.get("steps_before")
    home = web_pages.overview(ctx)
    assert home["update"] == {"answers": 2, "auto": 15} and home["lessons"][0]["session_id"] == new


def test_reports_and_their_requests_are_removed():
    chat = [{"role": "user", "content": "a"}, {"role": "assistant", "content": "b"},
            {"role": "user", "content": END_TEXT}, {"role": "assistant", "content": "<session_report>{}</session_report>"}]
    assert strip_reports(chat) == chat[:2]


TODAY = date(2026, 12, 12)


def _row(days_ago=0, marks=2, support="independent", bloom="apply", **more):
    return {"awarded": marks, "available": 2, "support_level": support, "bloom_level": bloom,
            "session_date": (TODAY - timedelta(days=days_ago)).isoformat(), **more}


def _use(*rows, **rules):
    return preparation.topic_state(list(rows), TODAY, rules or None)["levels"]["use"]["state"]


def test_a_level_needs_enough_answers_without_help():
    assert _use() == "new" and _use(_row()) == "begun" and _use(_row(), _row()) == "begun"
    assert _use(_row(), _row(), _row()) == "early"                       # three on one day: shown, marked early
    assert _use(_row(5), _row(1), _row(1)) == "reached"                  # good on two days
    assert _use(_row(), _row(), _row(marks=0)) == "working"              # 3 of 5 is under the pass score
    assert _use(*[_row(support="scaffold") for _ in range(8)]) == "working"   # help alone never reaches a level
    assert _use(_row(), _row(), level_min=2) == "early"


def test_a_level_is_three_complete_answers_without_help_until_the_last_two_are_not():
    good = [_row(12), _row(11), _row(10)]
    assert _use(*good) == "reached"
    assert _use(*good[:2]) != "reached"
    assert _use(*good, _row(marks=0)) == "reached"                       # one slip changes nothing
    assert _use(*good, _row(marks=0), _row(marks=0)) == "again"
    assert _use(*good, _row(marks=0), _row(marks=0), _row()) == "reached"
    assert _use(_row(300), _row(298), _row(297)) == "reached"            # time alone never takes a level away


def test_a_higher_level_counts_below_and_a_question_counts_once():
    cell = preparation.topic_state([_row(5, bloom="analyse"), _row(bloom="analyse"), _row(bloom="evaluate")], TODAY)
    assert cell["state"] == "strong" and not cell["early"]
    assert all(cell["levels"][k]["state"] == "reached" for k in ("recall", "explain", "use", "work"))
    assert cell["levels"]["make"]["state"] == "new"
    same = [_row(qid="q1", question_text="2+2") for _ in range(4)]
    assert preparation.topic_state(same, TODAY)["tried"] == 1
    made = preparation.topic_state([_row(bloom="create")], TODAY)
    assert made["levels"]["make"]["state"] == "early" and made["state"] == "strong"
    assert preparation.kind_of({"proposed_bloom": "understand"}) == "explain"
    assert preparation.kind_of({"bloom_level": "analyse", "proposed_bloom": "remember"}) == "work"
    assert preparation.kind_of({}) == "use"


def test_an_exam_tip_has_its_own_box():
    b = notebook.blocks("? What is 3/4?\nExam tip: show the step 3/4 = 6/8.")
    assert b[1] == {"type": "tip", "text": "show the step 3/4 = 6/8."}
    assert "Exam tip: show it." in notebook.as_text("<say>Yes.</say><notebook action=\"add\">**Exam tip:** show it.</notebook>")


def test_the_two_numbers_come_from_the_server(env):
    _, _, settings = env
    assert progress.rules(settings) == {"suggest": 5, "auto": 15, **preparation.RULES}
    progress.keep_rules(settings, {"suggest": 3, "auto": 0, "level_pass": 75})
    assert progress.rules(settings) == {**preparation.RULES, "suggest": 3, "auto": 0, "level_pass": 75}


def test_exit_leaves_without_asking(env, qapp, monkeypatch):
    page, fake, sid, ctx = _page(env, qapp, monkeypatch)
    page._open_lesson()
    went = []
    ctx.navigate.connect(lambda k, a: went.append(k))
    before = len(fake.bodies)
    page.lesson._later()
    assert went == ["home"] and len(fake.bodies) == before
    assert sessions.get_session(ctx.db, sid)["status"] in sessions.OPEN_STATUSES


def test_one_press_updates_every_waiting_lesson_and_small_ones_wait_when_automatic(env, qapp, monkeypatch):
    from PySide6.QtWidgets import QWidget
    from app.premium import client
    from app.ui.webshell import Bridge

    page, fake, sid, ctx = _page(env, qapp, monkeypatch)
    page._open_lesson()
    _answer(page, "I think the answer is 128")
    monkeypatch.setattr(client, "client_for", lambda c: fake)
    sent, started = [], []

    class Stub:
        window = QWidget()
        send = staticmethod(lambda name, payload: sent.append(payload))
        api_update_progress = Bridge.api_update_progress
        _start_update = lambda self, ids, quiet, then=None: started.append((ids, quiet))

    Stub.ctx = ctx
    stub = Stub()
    stub.api_update_progress(quiet=True)
    stub.api_update_progress()
    assert started == [([], True), ([sid], False)]                   # one answer is too small to count unasked
    Bridge.auto_progress(stub)
    assert len(started) == 2                                         # and too few in all
    progress.keep_rules(ctx.settings, {"auto": 1})
    Bridge.auto_progress(stub)
    assert len(started) == 2
    Bridge._update_progress(stub, [sid], False, None)
    assert sent[-1]["state"] == "done" and progress.waiting(ctx.db) == []
