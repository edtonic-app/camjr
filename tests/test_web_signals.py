"""Work that the Windows app does on a thread and reports through a Qt signal must reach the page on the website too.
(Practice paper writing sat on "0 of the first 5 questions ready" forever because the stand-in signal did nothing.)"""
import json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools" / "app_web")]
import headless  # noqa: E402


def test_a_practice_paper_job_reports_back_to_the_page(tmp_path):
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
