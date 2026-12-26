"""Run one test case of the website's headless shell in its own process.

headless.py replaces Qt, app.ui.widgets and threading.Thread for the whole process (right in the browser, wrong here:
imported into the test run it froze later tests until the Windows build timed out)."""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def alone(case, tmp_path) -> None:
    code = ("import sys\nfrom pathlib import Path\n"
            f"sys.path[:0] = [{str(ROOT)!r}, {str(ROOT / 'tools' / 'app_web')!r}, {str(ROOT / 'tests')!r}]\n"
            f"import headless, {case.__module__.split('.')[-1]} as t\n"
            f"t.headless = headless\nt.{case.__name__}(Path({str(tmp_path)!r}))\n")
    run = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=os.environ.copy(), capture_output=True,
                         text=True, encoding="utf-8", errors="replace", timeout=180)
    assert run.returncode == 0, run.stdout + run.stderr
