"""Generate QP (0.57.0): blueprints worked out in Studio, and papers written, sat and marked on the learner's computer."""
import json
import random
import re
from types import SimpleNamespace

import pytest

from app.core import papers
from app.studio import blueprints as bp_mod


BP = {"key": "MATH-2", "subject": "MATH", "paper": "2", "minutes": 60, "calculator": True, "marks": 50, "credits": 100,
      "grid": {"Number": {"Recall": 4, "Explain": 2, "Use": 9, "Work it out": 4},
               "Algebra": {"Recall": 2, "Explain": 2, "Use": 7, "Work it out": 3},
               "Geometry and Measure": {"Recall": 3, "Explain": 1, "Use": 5, "Work it out": 2},
               "Statistics and Probability": {"Recall": 1, "Explain": 2, "Use": 2, "Work it out": 1}},
      "sizes": {"1": 20, "2": 12, "3": 4}, "topics": {"Number": [{"name": "Reverse percentages", "weight": 6}]},
      "thinking": {"Number": ["Critiquing"]}, "diagrams": 0.2,
      "traps": [{"topic": "Percentages", "trap": "Takes the percentage of the new price"}]}


class FakeAI:
    """Answers as the writer, the solver and the marker would."""

    def __init__(self, solver=lambda n: "42", award=1):
        self.solver, self.award, self.asked = solver, award, []

    def __call__(self, level, subject, messages):
        t = messages[0]["content"]
        self.asked.append(t)
        if t.startswith("Write "):
            marks = [int(m) for m in re.findall(r"^\d+\. (\d+) marks?\.", t, re.M)]
            out = {"questions": [{"text": f"What is six times seven? ({len(self.asked)}.{k})", "answer": "42", "unit": "",
                                  "scheme": [f"mark {j + 1}" for j in range(m)], "diagram": ""} for k, m in enumerate(marks)]}
        elif t.startswith("Answer these"):
            n = len(re.findall(r"What is six times seven", t))
            out = {"answers": [{"answer": self.solver(k), "problem": ""} for k in range(n)]}
        elif t.startswith("For each question below"):
            out = {"same": [False] * t.count("Question: ")}
        else:
            out = {"marks": [{"awarded": self.award, "bad": 1, "why": "You multiplied by 6 twice."} for _ in range(t.count("QUESTION "))]}
        return SimpleNamespace(text=json.dumps(out), charge_paise=25)


@pytest.fixture
def paths(tmp_path):
    return SimpleNamespace(root=tmp_path)


def test_slots_match_the_grid_exactly():
    for seed in range(40):
        s = papers.slots(BP, random.Random(seed))
        got = {}
        for q in s:
            got[q["strand"], q["level"]] = got.get((q["strand"], q["level"]), 0) + q["marks"]
        assert got == {(st, lv): v for st, row in BP["grid"].items() for lv, v in row.items()}
        assert sum(q["marks"] for q in s) == 50


def test_a_whole_paper_is_written_sat_and_marked(paths):
    ai = FakeAI()
    p = papers.create(paths, BP, "standard", random.Random(1))
    seen = []
    papers.write_paper(ai, paths, "MATH-2", lambda: seen.append(papers.ready(papers.load(paths, "MATH-2"))))
    p = papers.load(paths, "MATH-2")
    n = len(p["slots"])
    assert papers.ready(p) == n and seen == sorted(seen) and seen[0] <= 2
    shown = papers.public(p)
    assert shown["total"] == 50 and shown["score"] is None
    assert not any("answer" in q or "scheme" in q for q in shown["questions"])

    papers.keep(paths, "MATH-2", p["id"], {"work": {"0": "6 x 6\nso 36"}, "ans": {"0": "36", "1": "42"}, "left": 1800, "typing": 90, "started": True, "at": 1})
    papers.keep(paths, "MATH-2", p["id"], {"left": 3600})
    assert papers.load(paths, "MATH-2")["left"] == 1800          # the clock never goes back up
    papers.hand_in(paths, "MATH-2", p["id"], False)
    papers.keep(paths, "MATH-2", p["id"], {"ans": {"2": "late"}})
    assert "2" not in papers.load(paths, "MATH-2")["ans"]        # nothing changes after it is handed in
    papers.mark_paper(ai, paths, "MATH-2")
    done = papers.public(papers.load(paths, "MATH-2"))
    assert done["status"] == "done" and done["score"] == 2
    assert done["questions"][0]["bad"] == 0 and done["questions"][0]["scheme"]
    assert done["questions"][2]["awarded"] == 0 and done["credits_used"] > 0


def test_a_question_the_checker_disagrees_with_is_never_shown(paths):
    ai = FakeAI(solver=lambda n: "41")
    papers.create(paths, BP, "lite", random.Random(2))
    with pytest.raises(papers.BadReply):
        papers.write_paper(ai, paths, "MATH-2")
    assert papers.ready(papers.load(paths, "MATH-2")) == 0


def test_writing_carries_on_where_it_stopped(paths):
    ai, calls = FakeAI(), []

    def flaky(*a):
        calls.append(1)
        if len(calls) == 7:
            raise ConnectionError("offline")
        return ai(*a)
    papers.create(paths, BP, "standard", random.Random(3))
    with pytest.raises(ConnectionError):
        papers.write_paper(flaky, paths, "MATH-2")
    before = papers.ready(papers.load(paths, "MATH-2"))
    assert before >= 2
    papers.write_paper(ai, paths, "MATH-2")
    p = papers.load(paths, "MATH-2")
    assert papers.ready(p) == len(p["slots"])


def test_work_for_a_paper_that_was_thrown_away_is_dropped(paths):
    old = papers.create(paths, BP, "standard", random.Random(4))
    new = papers.create(paths, BP, "standard", random.Random(5))
    with pytest.raises(papers.Stopped):
        papers.write_some(FakeAI(), paths, old, [0])
    assert papers.load(paths, "MATH-2")["id"] == new["id"] and papers.ready(papers.load(paths, "MATH-2")) == 0


def test_a_question_never_written_does_not_count_against_her(paths):
    p = papers.create(paths, BP, "standard", random.Random(6))
    papers.hand_in(paths, "MATH-2", p["id"], True)
    papers.mark_paper(FakeAI(), paths, "MATH-2")
    done = papers.public(papers.load(paths, "MATH-2"))
    assert done["score"] == 50 and done["timed_out"]


def _marked(paths, award):
    ai = FakeAI(award=award)
    p = papers.create(paths, BP, "premium", random.Random(7))
    papers.write_paper(ai, paths, "MATH-2")
    n = len(p["slots"])
    papers.keep(paths, "MATH-2", p["id"], {"ans": {str(i): "7" for i in range(n)}})
    papers.hand_in(paths, "MATH-2", p["id"], False)
    papers.mark_paper(ai, paths, "MATH-2")
    return p


def test_a_re_mark_can_raise_the_score_once(paths):
    p = _marked(paths, 0)
    before = papers.public(papers.load(paths, "MATH-2"))["score"]
    ai = FakeAI(award=1)
    after = papers.remark(ai, paths, "MATH-2", p["id"], 0, "I showed my method")
    assert papers.public(after)["score"] == before + 1 and after["remarked"]["0"]["gained"] == 1
    assert "awarded" not in ai.asked[0].lower().split("reply with json")[0].split("- \"awarded\"")[0]
    with pytest.raises(ValueError):
        papers.remark(ai, paths, "MATH-2", p["id"], 0, "again")


def test_a_re_mark_never_lowers_the_score(paths):
    p = _marked(paths, 1)
    before = papers.public(papers.load(paths, "MATH-2"))["score"]
    after = papers.remark(FakeAI(award=0), paths, "MATH-2", p["id"], 0, "")
    assert papers.public(after)["score"] == before and after["remarked"]["0"]["gained"] == 0


def test_the_server_saying_slow_down_is_waited_out(paths):
    ai, waits = FakeAI(), []

    class Busy(Exception):
        code = "slow_down"
    calls = []

    def send(*a):
        calls.append(1)
        if len(calls) == 1:
            raise Busy()
        return ai(*a)
    p = papers.create(paths, BP, "standard", random.Random(8))
    papers.write_some(send, paths, p, [0], sleep=waits.append)
    assert waits == [20]


@pytest.mark.parametrize("svg", ['<svg onload="x()"></svg>', "<svg><script>1</script></svg>", '<svg><image href="http://x"/></svg>', "hello"])
def test_unsafe_diagrams_are_dropped(svg):
    assert papers.clean_svg(svg) == ""


def test_only_usable_blueprints_are_kept(paths):
    client = SimpleNamespace(blueprints=lambda: {"version": 3, "blueprints": [BP, {"key": "../../evil"}, {"key": "SCI-1"}]})
    papers.sync(client, paths)
    assert list(papers.blueprints(paths)) == ["MATH-2"]


# ---------------------------------------------------------------- Studio's side
def parts(*rows):
    return [{"marks": m, "strand": s, "level": l, "topic": "t", "thinking": "", "diagram": False} for s, l, m in rows]


def test_grid_is_scaled_to_fifty():
    a = parts(("Number", "Use", 30), ("Algebra", "Recall", 10))
    b = parts(("Number", "Use", 25), ("Algebra", "Recall", 25))
    g = bp_mod.grid_of("MATH", [a, b])
    assert sum(sum(r.values()) for r in g.values()) == 50
    assert g["Number"]["Use"] in (31, 32) and g["Algebra"]["Recall"] in (18, 19)


def test_held_back_paper_that_looks_nothing_like_the_rest_fails_the_test():
    like = parts(("Number", "Use", 25), ("Algebra", "Use", 25))
    odd = parts(("Geometry and Measure", "Use", 50))
    assert bp_mod.test_of("MATH", [like, like, like])["ok"]
    assert not bp_mod.test_of("MATH", [like, like, odd])["ok"]


class FakeStore:
    def __init__(self):
        self.d = {}

    def get(self, kind, rid):
        v = self.d.get((kind, rid))
        return {"id": rid, **v} if v is not None else None

    def write(self, kind, rid, data, action=""):
        self.d[kind, rid] = {**self.d.get((kind, rid), {}), **json.loads(json.dumps(data))}
        return self.get(kind, rid)

    def all(self, kind):
        return [{"id": r, **v} for (k, r), v in self.d.items() if k == kind]


@pytest.fixture
def lib(monkeypatch):
    store = FakeStore()
    lib = SimpleNamespace(store=store, require=lambda rid: store.get("resource", rid))
    items = [{"text": "Work out 15% of 80", "marks": 2, "mark_scheme": "12", "status": "auto"},
             {"text": "Write down a prime number", "marks": 1, "mark_scheme": "7", "status": "auto"}]
    monkeypatch.setattr(bp_mod.extract, "items_of", lambda l, rid: items)
    monkeypatch.setattr(bp_mod.extract, "document_status", lambda r, i: "auto_accepted")
    monkeypatch.setattr(bp_mod.villains, "all_villains", lambda l: [])
    for n, ms in enumerate(["ms.pdf", "ms.pdf", None]):
        store.write("resource", f"p{n}", {"type": "qp", "origin": "official", "subject": "MATH", "paper": "02", "year": 2020 + n,
                                          "title": f"Paper {n}", "session": "April", "files": {"qp": "qp.pdf", "ms": ms}})
    return lib


def reader(task, messages, **kw):
    assert task == "blueprint"
    return {"text": json.dumps({"parts": [{"n": 1, "strand": "Number", "level": "Use", "topic": "Percentages", "thinking": "Specialising"},
                                          {"n": 2, "strand": "Number", "level": "Recall", "topic": "Primes", "thinking": "Classifying"}]})}


def test_build_uses_paired_papers_and_names_the_rest(lib):
    bp = bp_mod.build(lib, "MATH-2", reader, process=lambda rid: None)
    assert bp["papers"] == ["Paper 0", "Paper 1"] and bp["unpaired"] == ["Paper 2"]
    assert sum(bp["grid"]["Number"].values()) == 50
    out = bp_mod.to_publish(lib)["blueprints"]
    assert [b["key"] for b in out] == ["MATH-2"] and "papers" not in out[0]
    assert "15%" not in json.dumps(out)                 # no question from a real paper goes to students


def test_a_paper_is_read_once(lib):
    calls = []

    def counting(*a, **kw):
        calls.append(1)
        return reader(*a, **kw)
    bp_mod.build(lib, "MATH-2", counting, process=lambda rid: None)
    bp_mod.build(lib, "MATH-2", counting, process=lambda rid: None)
    assert len(calls) == 2


def test_changing_a_cell_keeps_fifty_and_reset_goes_back(lib):
    first = bp_mod.build(lib, "MATH-2", reader, process=lambda rid: None)["grid"]
    g = bp_mod.set_cell(lib, "MATH-2", "Algebra", "Use", 10)["grid"]
    assert g["Algebra"]["Use"] == 10 and sum(sum(r.values()) for r in g.values()) == 50
    assert bp_mod.reset(lib, "MATH-2")["grid"] == first
