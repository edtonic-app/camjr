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
