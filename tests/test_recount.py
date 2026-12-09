"""0.32.1 - answers in lessons inside CamJr count towards progress, and the ones missed earlier are counted once."""
from __future__ import annotations

import json
import re

import pytest

from app.core import demo, recount, scoring, sessions
from app.premium.lesson import LessonChat
from test_lessons import FakeServer, _new_session


def _report(db, sid, **item):
    text = demo.sample_report(db, sid, "good")
    m = re.search(r"\{.*\}", text, re.S)
    data = json.loads(m.group(0))
    for i in data["items"]:
        i["tutor_mark_scheme"] = "M1 method, A1 answer"
        i.update(item)
    return text[:m.start()] + json.dumps(data) + text[m.end():]


def _lesson(db, settings, code="DEMO-M1.1", subject="MATH", **item):
    sid = _new_session(db, subject, code)
    srv = FakeServer(db, sid)
    srv.reports = [_report(db, sid, **item)]
    chat = LessonChat(db, settings, srv, sid)
    chat.begin()
    assert chat.finish().accepted
    return sid


def _rows(db, sid, subject="MATH"):
    return scoring.evidence_rows(db, subject, session_id=sid)


def _as_before_the_fix(db, settings, monkeypatch, **kw):
    with monkeypatch.context() as m:
        m.setattr(sessions, "note_lesson_brief", lambda *a: None)
        return _lesson(db, settings, **kw)


@pytest.mark.parametrize("subject,code", [("MATH", "DEMO-M1.1"), ("ENG", "DEMO-E1.1"), ("SCI", "DEMO-S1.1")])
def test_a_lesson_in_the_app_counts(env, subject, code):
    db, _, settings = env
    rows = _rows(db, _lesson(db, settings, code, subject), subject)
    assert rows and all(r["item_authoritative"] for r in rows)
    assert any(r["eligible"] for r in rows)


def test_the_usual_checks_still_apply(env):
    db, _, settings = env
    assert not any(r["eligible"] for r in _rows(db, _lesson(db, settings, tutor_mark_scheme="")))
    assert not any(r["eligible"] for r in _rows(db, _lesson(db, settings, "DEMO-M1.2", uncertain=True,
                                                            uncertainty_reason="not sure")))


@pytest.mark.parametrize("subject,code", [("ENG", "DEMO-E1.1"), ("SCI", "DEMO-S1.1")])
def test_earlier_english_and_science_lessons_are_counted_too(env, monkeypatch, subject, code):
    db, paths, settings = env
    sid = _as_before_the_fix(db, settings, monkeypatch, code=code, subject=subject)
    assert not any(r["eligible"] for r in _rows(db, sid, subject))
    monkeypatch.setenv("CAMJR_LESSONS", "1")
    db.demo = False
    assert recount.run(db, paths, settings) > 0
    db.demo = True
    assert any(r["eligible"] for r in _rows(db, sid, subject))


def test_lessons_missed_earlier_are_counted_once_after_a_backup(env, monkeypatch):
    db, paths, settings = env
    sid = _as_before_the_fix(db, settings, monkeypatch)
    no_scheme = _as_before_the_fix(db, settings, monkeypatch, code="DEMO-M1.2", tutor_mark_scheme="")
    before = [dict(r) for r in _rows(db, sid)]
    assert before and not any(r["item_authoritative"] for r in before)
    score = lambda: db.student.execute(
        "SELECT latest_score_pct FROM student_lo_progress WHERE lo_id=?", (before[0]["lo_id"],)).fetchone()[0]
    assert score() is None

    monkeypatch.setenv("CAMJR_LESSONS", "1")
    assert recount.run(db, paths, settings) == 0                      # demo data is never touched
    db.demo = False
    n = recount.run(db, paths, settings)
    assert n == len([r for r in before if r["review_status"] == "accepted"]) and n > 0
    after = _rows(db, sid)
    assert any(r["eligible"] for r in after) and score() is not None
    assert [(r["awarded"], r["available"], r["review_status"]) for r in after] == \
           [(r["awarded"], r["available"], r["review_status"]) for r in before]     # marks never change
    assert not any(r["item_authoritative"] for r in _rows(db, no_scheme))
    assert len(list(paths.backups.glob("*pre-recount*.zip"))) == 1
    assert recount.run(db, paths, settings) == 0                      # a second start does nothing
    assert len(list(paths.backups.glob("*pre-recount*.zip"))) == 1
    db.demo = True


def test_the_studio_and_copy_paste_sessions_are_left_alone(env, monkeypatch):
    db, paths, settings = env
    _as_before_the_fix(db, settings, monkeypatch)
    monkeypatch.delenv("CAMJR_LESSONS", raising=False)
    db.demo = False
    assert recount.run(db, paths, settings) == 0
    db.demo = True
