"""Shared pieces and task pages: Studio's tabs and the server must agree, and the starting wording must be complete."""
import re
import subprocess
import json
from pathlib import Path

from app.studio import instructions, prompts
from app.studio.prompt_pages import BUTTONS, PAGES, PIECES

ROOT = Path(__file__).resolve().parent.parent

# publishes every starting text into the server's own checks, in order, and returns what was refused
_CHECK = """
import * as p from './server/src/pieces.js';
import * as i from './server/src/instructions.js';
const all = JSON.parse(await new Promise((done) => { let s = ''; process.stdin.on('data', (d) => { s += d; }).on('end', () => done(s)); }));
const have = {}, bad = [];
for (const [part, body] of all) {
  const why = p.problem(part, body) || p.repeatProblem(have, part, body);
  if (why) bad.push([part, why]); else have[part] = p.clean(part, body);
}
const ticks = Object.fromEntries(Object.entries(p.PIECES).map(([k, v]) => [k, [...v.tasks]]));
const locked = Object.fromEntries(Object.entries(p.PIECES).filter(([, v]) => v.locked).map(([k, v]) => [k, v.locked]));
const inUse = p.TASKS.slice(0, 13).filter((t) => p.assemble(have, t));
console.log(JSON.stringify({ bad, ticks, locked, tasks: p.TASKS, inUse }));
"""


class Lib:
    class store:
        data = {}

        @classmethod
        def get(cls, *_):
            return cls.data.get(_)

        @classmethod
        def write(cls, a, b, value, **_):
            cls.data[(a, b)] = value


def test_server_accepts_every_starting_text_and_agrees_on_the_ticks():
    bodies = [(part, prompts.default(Lib, part)) for part in prompts.parts()]
    run = subprocess.run(["node", "--input-type=module", "-e", _CHECK], cwd=ROOT, input=json.dumps(bodies),
                         capture_output=True, text=True, check=True)
    got = json.loads(run.stdout)
    assert got["bad"] == []
    assert got["tasks"] == list(prompts.TASKS)
    assert got["ticks"] == prompts.TICKS
    assert got["locked"] == prompts.LOCKED
    assert got["inUse"] == prompts.SERVER_TASKS


def test_every_placeholder_of_todays_jobs_is_kept():
    today = instructions._paper_defaults()
    for task, boxes in PAGES.items():
        if "job" in boxes:
            found = lambda text: set(re.findall(r"\{[a-z_0-9]+\}", text))        # noqa: E731
            assert found(today[task]) <= found(boxes["who"] + boxes["job"]), task


def test_save_keeps_edits_and_refuses_to_drop_a_locked_task():
    Lib.store.data.clear()
    prompts.save(Lib, "piece_age", {"text": "New words"})
    assert prompts.draft(Lib, "piece_age")["text"] == "New words"
    try:
        prompts.save(Lib, "piece_csafe", {"tasks": ["lesson"]})
    except instructions.InstructionsError as exc:
        assert "Power Up" in str(exc)
    else:
        raise AssertionError("a safety piece was taken off a lesson")


def test_nothing_changes_until_all_of_a_tasks_parts_are_published():
    live = {"page_solver": {"body": {}}}
    assert "piece_age" in prompts.waiting(live, "solver")
    assert PIECES and BUTTONS
