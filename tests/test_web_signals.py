"""Work that the Windows app does on a thread and reports through a Qt signal must reach the page on the website too.
(Practice paper writing sat on "0 of the first 5 questions ready" forever because the stand-in signal did nothing.)"""
import json
from pathlib import Path

from web_alone import alone

headless = None          # set in the process that runs a case (tests/web_alone.py)


def _job_reports_back(tmp_path):
    shell = headless.start(str(tmp_path), demo=True, name="Mira")
    got = []
    shell.set_push(lambda name, payload: got.append((name, json.loads(payload) if isinstance(payload, str) else payload)))

    def work():
        from app.premium.client import PremiumError
        raise PremiumError("no_credits", "none left")

    shell._qp_start("ENG-1", "write", work)
    assert got == []                      # nothing happens until the worker runs what was queued, like the Windows thread
    headless.run_deferred()
    events = [p for n, p in got if n == "qp"]
    assert events, got
    assert events[-1]["job"] == "write" and events[-1]["finished"] is True
    assert "credits are used up" in events[-1]["error"]


def _english_paper_written(tmp_path):
    import test_generate_qp as g
    from app.core import papers
    from app.premium import client as premium_client
    from app.ui import webshell
    shell = headless.start(str(tmp_path), demo=True, name="Mira")
    got = []
    shell.set_push(lambda name, payload: got.append((name, json.loads(payload) if isinstance(payload, str) else payload)))
    papers._write(papers.folder(shell.ctx.db.paths) / "blueprints.json", {"version": 1, "blueprints": [g.ENG_BP]})
    ai = g.FakeEnglish()

    class Client:
        def hold(self, paise): return ""
        def send(self, level, subject, messages, **k): return ai(level, subject, messages)
        def release(self, hold): pass

    real = premium_client.client_for
    premium_client.client_for = lambda ctx: Client()
    try:
        out = json.loads(shell.call("qp_start", json.dumps({"key": "ENG-2"})))
        assert out["ok"], out
        headless.run_deferred()
    finally:
        premium_client.client_for = real
    p = papers.load(shell.ctx.db.paths, "ENG-2")
    assert papers.ready(p) == len(p["slots"]), (papers.ready(p), len(p["slots"]))
    steps = [x for n, x in got if n == "qp"]
    assert len(steps) >= 2 and steps[-1].get("finished") is True, steps


def test_a_practice_paper_job_reports_back_to_the_page(tmp_path):
    alone(_job_reports_back, tmp_path)


def test_an_english_paper_is_written_through_the_website_shell_and_the_page_hears_every_step(tmp_path):
    alone(_english_paper_written, tmp_path)


def _go_to_the_lesson(tmp_path):
    """Power Up's "Go to the lesson" on the website: /study/ leaves a request, /app/ opens the whole lesson with it."""
    shell = headless.start(str(tmp_path), demo=True, name="Mira")
    from app.core import mistakes, sessions
    from app.core.scoring import lo_subject
    from app.premium import lesson
    db, got = shell.ctx.db, []
    shell.set_push(lambda name, payload: got.append((name, json.loads(payload) if payload else None)))
    lo = db.student.execute("SELECT lo_id FROM learning_objectives LIMIT 1").fetchone()[0]
    first = shell.new_lesson(lo_subject(db, lo), lo)
    mistakes.seen(db, sessions.get_session(db, first)["student_id"], lo, first,
                  {"error_type": "test", "kind": "method", "description": "Adds the powers", "item_id": "Q1"}, "2026-12-30T10:00:00+00:00")
    m = next(x for x in mistakes.every(db) if x["error_type"] == "test")
    power = lesson.power_up_session(db, shell.ctx.settings, m["error_id"])
    shell.open_lesson(power)
    page = got[-1][1]["lesson"]
    assert page["body"]["power_up"] and page["lo_id"] == m["lo_id"]
    out = json.loads(shell.call("start", json.dumps({"subject": page["subject"], "lo_id": page["lo_id"], "session_type": "tutoring"})))
    assert out["ok"], out
    page = got[-1][1]["lesson"]
    s = sessions.get_session(db, db.student.execute("SELECT session_id FROM learning_sessions WHERE session_ref=?",
                                                    (page["body"]["session_ref"],)).fetchone()[0])
    assert "power_up" not in page["body"] and s["session_type"] == "tutoring" and not s["power_error_id"]
    assert s["objectives"][0]["lo_id"] == m["lo_id"] and lo_subject(db, m["lo_id"]) == s["subject_code"]
    assert sessions.get_session(db, power)["status"] in sessions.OPEN_STATUSES


def test_go_to_the_lesson_opens_the_whole_lesson_on_the_website(tmp_path):
    alone(_go_to_the_lesson, tmp_path)
