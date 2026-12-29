"""The practice paper wording is Studio's (27 Dec 2026): what the server builds from the published starting text is what
the app itself would have sent."""
import json
import random
import runpy
import shutil
import subprocess
from pathlib import Path

import pytest

from app.core import papers, tasks
from app.studio import instructions

ROOT = Path(__file__).resolve().parents[1]
FILL = """
import { fillPaper } from '%s';
let text = ''; for await (const c of process.stdin) text += c;
const { words, asks } = JSON.parse(text);
console.log(JSON.stringify(asks.map((a) => fillPaper(words, a)?.[0].content ?? null)));
""" % (ROOT / "server" / "src" / "papers.js").as_uri()


def _asks():
    """One request of every kind, built the way the app builds them."""
    spec = papers.Ask("spec_line", papers.SPEC_LINE, n=1, marks="2 marks", strand="S", topic="T", level="Use",
                      thinking="", diagram=" No diagram.", gap=" ", trap=papers.Ask("trap_line", papers.TRAP_LINE, trap="X"))
    avoid = papers.Ask("avoid", papers.AVOID, list="- a question")
    note = papers.Ask("remark_note", papers.REMARK_NOTE, reason='"why"')
    return [
        papers.Ask("writer", papers.WRITER, n=1, subject="Mathematics", paper="1", calc="no calculator",
                   calc_rule=papers.Ask("calc_rule", papers.CALC_RULE), specs=[spec], avoid=avoid),
        papers.Ask("passage", papers.PASSAGE, paper="1", kind="non-fiction", shape=papers.Ask("shape_1", papers.SHAPES["1"][1]),
                   ideas=papers.Ask("idea_line", papers.IDEA_LINE, ideas="food")),
        papers.Ask("reading", papers.READING, n=1, paper="1", passage="TEXT", specs=[spec], avoid=""),
        papers.Ask("task", papers.TASK, marks=25, paper="1", kind="non-fiction", passage="TEXT"),
        papers.Ask("solver", papers.SOLVER, subject="Science", calc="calculator allowed", questions="1. Q", passage=""),
        papers.Ask("judge", papers.JUDGE, items="1. Question: Q"),
        papers.Ask("marker", papers.MARKER, subject="Science", extra=note, items="QUESTION 1"),
        papers.Ask("essay", papers.ESSAY, marks=25, extra="", task="T", criteria=" - c", writing="W"),
        papers.Ask("filer", papers.FILER, script="S", points="9A: p"),
    ]


def test_every_box_has_starting_text_and_the_server_knows_the_same_boxes():
    source = (ROOT / "server" / "src" / "instructions.js").read_text(encoding="utf-8")
    listed = source.split("export const PAPER_FIELDS = [")[1].split("];")[0]
    names = {k for k, _, _ in instructions.PAPER_FIELDS}
    jobs = {x.strip(" '\n") for x in listed.split(",") if x.strip()}
    assert names == set(instructions._paper_defaults()) == jobs | {f"{k}_who" for k in tasks.WHO}


def test_every_task_has_its_own_complete_system_text_and_the_server_has_the_same():
    made = runpy.run_path(str(ROOT / "tools" / "build_tasks.py"))["built"]()
    assert (ROOT / "server" / "src" / "tasks.js").read_text(encoding="utf-8") == made
    texts = [text for _, text in tasks.WHO.values()]
    assert len(set(texts)) == len(texts) and all(len(t) >= instructions.MIN_WHO for t in texts)
    assert not any("Coach rather" in t for t in texts)
    for use in {a.paper["use"] for a in _asks()}:
        assert use in tasks.WHO, use


@pytest.mark.skipif(not shutil.which("node"), reason="needs Node")
def test_the_server_builds_the_same_request_from_the_starting_text():
    asks = _asks()
    words = {k: v.strip() for k, v in instructions._paper_defaults().items()}
    out = subprocess.run(["node", "--input-type=module", "-e", FILL],
                         input=json.dumps({"words": words, "asks": [a.paper for a in asks]}),
                         capture_output=True, encoding="utf-8", check=True, timeout=60).stdout
    tidy = lambda t: "\n".join(x.rstrip() for x in str(t).split("\n") if x.strip())     # noqa: E731
    for ask, built in zip(asks, json.loads(out)):
        assert tidy(built) == tidy(ask), ask.paper["use"]


def test_a_reading_question_is_not_asked_twice_and_follows_the_text():
    from app.core import papers
    one = "Look at paragraph 3. In the sentence 'the announcement crackled overhead: a signal failure', the colon comes after 'overhead'."
    two = "Look at paragraph 3. The colon in the sentence \u2018the announcement crackled overhead: a signal failure\u2019 separates two parts."
    assert papers.asked_before(two, [one])
    assert not papers.asked_before("The writer's words 'a tired animal at night' suggest what?", [one])
    assert not papers.asked_before("Type the colour of the scarves.", [one])
    p = {"passage": "Title\n[1] a\n[2] b\n[3] c", "slots": [{"strand": "Reading"}] * 6 + [{"strand": "Writing"}]}
    where = [papers._where(p, i) for i in range(7)]
    assert [w.split("paragraph ")[1][0] for w in where[:6]] == list("112233") and where[6] == ""


def test_a_question_whose_picture_never_comes_is_asked_for_in_words(monkeypatch):
    from app.core import papers
    asked, p = [], {"subject": "SCI", "calculator": True, "paper": "1", "id": "x", "key": "SCI-1", "passage": "", "questions": [None],
                    "slots": [{"strand": "Earth", "topic": "Layers", "level": "Recall", "marks": 1, "thinking": "", "diagram": True, "trap": ""}]}

    def ask(send, paths, paper, prompt, sleep):
        if prompt.paper["use"] != "writer":
            return {"answers": [{"answer": "crust", "problem": ""}]}
        asked.append(str(prompt))
        return {"questions": [{"text": "The diagram shows the Earth. Name the outer layer." if len(asked) < papers.TRIES else "Name the outer layer of the Earth.",
                               "answer": "crust", "unit": "", "scheme": ["crust"], "diagram": ""}]}

    monkeypatch.setattr(papers, "_ask", ask)
    monkeypatch.setattr(papers, "_note", lambda *a: None)
    monkeypatch.setattr(papers, "_keep", lambda paths, paper, good: [paper["questions"].__setitem__(i, q) for i, q in good])
    papers.write_some(None, None, p, [0])
    assert papers.NO_PICTURE in asked[1] and papers.IN_WORDS in asked[2]
    assert p["questions"][0]["text"] == "Name the outer layer of the Earth."


def test_every_task_has_its_own_page_and_power_up_starts_as_its_own_copy():
    from app.core import tasks
    from app.studio import instructions

    class Store:
        saved = None
        def get(self, kind, name):
            return self.saved if name == "rules" else None

    class Lib:
        store = Store()

    assert set(instructions.PAGE_OF) == {k for k, _, _ in instructions.FIELDS}
    assert {instructions.paper_page(k) for k, _, _ in instructions.PAPER_FIELDS} == set(tasks.WHO)
    assert instructions.general(Lib()) == tasks.GENERAL
    first = instructions.draft(Lib())
    assert first["power_safety"] == first["safety"] and first["power_layout"] == first["layout"]
    assert instructions.problem(first) == ""
    Lib.store.saved = {"draft": {**first, "safety": "CHANGED " * 40}}
    assert instructions.draft(Lib())["power_safety"] == first["safety"]      # once saved, the two are separate
    for _, text in tasks.WHO.values():                                     # nothing General says is said again
        assert not any(line in text for line in tasks.GENERAL.splitlines())
