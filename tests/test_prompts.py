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
                         capture_output=True, text=True, encoding="utf-8", check=True)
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


def _sent(task):
    """Everything one paper job is told: its ticked pieces and its page."""
    return "\n".join([*(PIECES[k][1] for k in prompts.TICKS if k != "buttons" and task in prompts.TICKS[k]), *PAGES[task].values()])


def test_rules_that_were_said_twice_are_still_said_once():
    """30 Dec 2026: the repeats went; each rule must stay in every job that needs it, and only there once."""
    once = {
        "writer": ["no parts (a), (b)", "exactly one string per mark", "full correct final answer",
                   "always comes with a mark scheme"],
        "reading": ["asking for one thing", "no parts (a), (b)", "exactly one string per mark",
                    "a full-mark answer", "always comes with a mark scheme"],
        "marker": ["Cambridge Checkpoint examiner", "what would have earned the mark", "Subject: {subject}", "never mock",
                   "exactly the marks the work earns", "method marks that are visible"],
        "essay": ["Cambridge Checkpoint examiner", "exactly the marks the work earns", "one or two real strengths", "the two changes that would gain the most marks",
                  "Never rewrite their piece", "never mock"],
    }
    for task, rules in once.items():
        for rule in rules:
            assert _sent(task).count(rule) == 1, (task, rule)
    for task in ("task",):
        assert "always comes with a mark scheme" in _sent(task)


def test_the_teacher_is_for_lessons_and_markers_are_cold():
    """Owner, 30 Dec 2026: a practice paper needs no patient teacher, and an evaluator can be cold."""
    for task in list(PAGES):
        if task not in ("lesson", "powerup"):
            assert not re.search(r"patient teacher|cousin|Socratic", _sent(task)), task
    for task in ("solver", "judge", "marker", "essay"):
        assert not re.search(r"\bkind and\b|generous|encouraging", _sent(task)), task
    for task in ("lesson", "powerup"):
        assert "personal details" in PIECES["csafe"][1] and task in prompts.TICKS["csafe"]


def test_all_new_prompts_can_go_together():
    """What "Publish all new prompts" sends passes the server's own checks, the repeat check included."""
    Lib.store.data.clear()
    send = prompts.to_publish(Lib, {})
    code = """
const p = await import("./server/src/pieces.js");
let t = ""; for await (const c of process.stdin) t += c;
const parts = JSON.parse(t), out = [];
for (const [id, body] of Object.entries(parts)) { const why = p.problem(id, body) || p.repeatProblem(parts, id, body); if (why) out.push(id + ": " + why); }
const live = Object.fromEntries(Object.entries(parts).map(([id, b]) => [id, p.clean(id, b)]));
console.log(JSON.stringify({ out, ready: p.TASKS.filter((x) => p.assemble(live, x)), live }));
"""
    run = subprocess.run(["node", "--input-type=module", "-e", code], cwd=ROOT, input=json.dumps(send), capture_output=True, text=True, encoding="utf-8", check=True)
    got = json.loads(run.stdout)
    assert got["out"] == []
    assert got["ready"] == list(prompts.SERVER_TASKS)
    live = {k: {"body": v, "version": 1, "published_at": 1, "kept": 1} for k, v in got["live"].items()}
    assert prompts.to_publish(Lib, live) == {}
    assert not any(prompts.waiting(live, x) for x in prompts.SERVER_TASKS)
    assert len(send) == 33


def test_wording_saved_here_is_shown_and_can_be_dropped():
    Lib.store.data.clear()
    assert prompts.own(Lib) == []
    prompts.save(Lib, "piece_age", {"text": "Mine"})
    assert prompts.own(Lib) == ["piece_age"] and prompts.to_publish(Lib, {})["piece_age"]["text"] == "Mine"
    assert prompts.forget(Lib) == 1 and prompts.own(Lib) == []
    assert prompts.to_publish(Lib, {})["piece_age"]["text"] == PIECES["age"][1]
