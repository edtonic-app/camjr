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
    assert (done["score"], done["total"]) == (0, 0) and done["timed_out"]     # neither gained nor lost
    assert all(q["skipped"] for q in done["questions"])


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


# ---------------------------------------------------------------- 0.58.0: drawings, English, Power Up
from app.core import paper_drawings as drawings  # noqa: E402


@pytest.fixture(autouse=True)
def only_written_questions(request, monkeypatch):
    """The tests above are about questions the AI writes; drawing questions have their own tests."""
    if "drawing" not in request.node.name:
        monkeypatch.setattr(drawings, "MOST", 0)


@pytest.mark.parametrize("make", drawings.MAKERS, ids=lambda f: f.__name__)
def test_drawing_model_answer_earns_full_marks_and_nothing_earns_none(make):
    for seed in range(200):
        q = make(random.Random(seed))
        item = {"draw": {"check": q["check"]}}
        assert drawings.mark(item, q["model"])[0] == q["marks"] == len(q["scheme"]), (seed, q["text"])
        assert drawings.mark(item, [])[0] == 0
        lo, hi = q["board"]["x"]
        for it in q["model"]:
            if it["t"] == "point":
                assert lo <= it["a"][0] <= hi


def test_drawing_by_eye_without_compasses_earns_nothing():
    q = drawings.perpendicular(random.Random(1))
    line_only = [x for x in q["model"] if x["t"] == "line"]
    earned, why = drawings.mark({"draw": {"check": q["check"]}}, line_only)
    assert earned == 0 and "circles" in why


def test_drawing_circles_alone_earn_the_method_mark():
    q = drawings.perpendicular(random.Random(1))
    assert drawings.mark({"draw": {"check": q["check"]}}, [x for x in q["model"] if x["t"] == "circle"])[0] == 1


def test_drawing_questions_keep_the_shape_of_the_paper_and_hide_their_answers(paths):
    found = 0
    for seed in range(30):
        p = papers.create(paths, BP, "standard", random.Random(seed))
        drawn = [i for i, q in enumerate(p["questions"]) if q]
        found += len(drawn)
        assert len(drawn) <= 3 and sum(s["marks"] for s in p["slots"]) == 50
        got = {}
        for s in p["slots"]:
            got[s["strand"]] = got.get(s["strand"], 0) + s["marks"]
        assert got == {st: sum(row.values()) for st, row in BP["grid"].items()}
        for q in papers.public(p)["questions"]:
            if q:
                assert set(q["draw"]) == {"board", "given"}
    assert found > 30


def test_drawing_is_saved_and_marked_by_code_without_asking_the_ai(paths):
    p = papers.create(paths, BP, "standard", random.Random(3))
    i = next(i for i, q in enumerate(p["questions"]) if q)
    papers.keep(paths, "MATH-2", p["id"], {"draw": {str(i): p["questions"][i]["draw"]["model"] + [{"t": "nonsense"}]}})
    papers.hand_in(paths, "MATH-2", p["id"], False)
    ai = FakeAI()
    papers.mark_paper(ai, paths, "MATH-2")
    done = papers.public(papers.load(paths, "MATH-2"))
    assert done["questions"][i]["awarded"] == done["questions"][i]["marks"] and not ai.asked
    with pytest.raises(ValueError):
        papers.remark(ai, paths, "MATH-2", p["id"], i, "")


ENG_BP = {"key": "ENG-2", "subject": "ENG", "paper": "2", "minutes": 70, "calculator": False, "marks": 50, "credits": 100,
          "grid": {"Finding information": {"Recall": 6, "Explain": 0, "Use": 2, "Work it out": 0},
                   "Inference": {"Recall": 0, "Explain": 5, "Use": 2, "Work it out": 2},
                   "Language and effect": {"Recall": 0, "Explain": 3, "Use": 2, "Work it out": 1},
                   "Structure and purpose": {"Recall": 0, "Explain": 1, "Use": 1, "Work it out": 0},
                   "Writing": {"Recall": 0, "Explain": 0, "Use": 3, "Work it out": 22}},
          "sizes": {"1": 8, "2": 5, "3": 2}, "topics": {}, "thinking": {}, "diagrams": 0, "traps": []}
STORY = "[1] " + "The ferry had not run for three days and Mara had stopped asking why. " * 30


class FakeEnglish:
    def __init__(self):
        self.asked = []

    def __call__(self, level, subject, messages):
        t = messages[0]["content"]
        assert subject == "ENG"
        self.asked.append(t)
        if t.startswith("Write the reading text"):
            out = {"passage": STORY}
        elif t.startswith("Write the extended writing task"):
            out = {"text": "Write the next part of a story about a crossing.", "scheme": ["ideas 10", "organisation 7", "language 5", "accuracy 3"]}
        elif t.startswith("Write "):
            assert STORY.strip() in t
            marks = [int(m) for m in re.findall(r"^\d+\. (\d+) marks?\.", t, re.M)]
            out = {"questions": [{"text": f"How long had the ferry not run? ({len(self.asked)}.{k})", "answer": "three days",
                                  "scheme": [f"mark {j + 1}" for j in range(m)]} for k, m in enumerate(marks)]}
        elif t.startswith("Answer these"):
            assert STORY.strip() in t
            out = {"answers": [{"answer": "three days", "problem": ""}] * t.count("How long had the ferry")}
        elif "extended writing task of an English" in t:
            out = {"marks": [{"awarded": 18, "bad": 0, "why": "Your opening works."}]}
        else:
            assert STORY.strip() in t
            out = {"marks": [{"awarded": 1, "bad": 0, "why": "Look again at paragraph 1."} for _ in range(t.count("QUESTION "))]}
        return SimpleNamespace(text=json.dumps(out), charge_paise=25)


def test_an_english_paper_has_a_text_reading_questions_and_one_writing_task(paths):
    ai = FakeEnglish()
    p = papers.create(paths, ENG_BP, "premium", random.Random(9))
    writing = [s for s in p["slots"] if s["strand"] == "Writing"]
    assert len(writing) == 1 and p["slots"][-1] is not None and writing[0]["marks"] == 25 and p["slots"][-1]["strand"] == "Writing"
    papers.write_paper(ai, paths, "ENG-2")
    p = papers.load(paths, "ENG-2")
    assert ai.asked[0].startswith("Write the reading text") and papers.ready(p) == len(p["slots"])
    assert papers.public(p)["passage"] == STORY.strip() and papers.public(p)["questions"][-1]["writing"]
    n = len(p["slots"])
    papers.keep(paths, "ENG-2", p["id"], {"work": {"0": "three days", str(n - 1): "The water was black. " * 400}})
    papers.hand_in(paths, "ENG-2", p["id"], False)
    papers.mark_paper(ai, paths, "ENG-2")
    done = papers.public(papers.load(paths, "ENG-2"))
    assert done["status"] == "done" and done["score"] == 19 and done["total"] == 50


def test_studio_reads_an_english_writing_task_as_one_long_part(monkeypatch):
    items = [{"text": "Write a story", "marks": 25, "status": "auto"}, {"text": "Find a word", "marks": 1, "status": "auto"}]
    monkeypatch.setattr(bp_mod.extract, "items_of", lambda l, rid: items)
    assert [x["marks"] for x in bp_mod.parts_of(None, "x", most=40)] == [25, 1]
    assert [x["marks"] for x in bp_mod.parts_of(None, "x")] == [1]


def test_a_mistake_from_a_paper_lands_in_power_up(env, paths):
    from app.core import curriculum, mistakes
    db, *_ = env
    p = _marked(paths, 0)
    p = papers.load(paths, "MATH-2")
    points = [(o["lo_code"], o.get("lo_text") or "") for o in curriculum.objectives(db, "MATH")]

    def filer(level, subject, messages):
        assert points[0][0] in messages[0]["content"]
        return SimpleNamespace(text=json.dumps({"code": points[0][0], "kind": "method", "mistake": "Stops after the first step"}), charge_paise=5)
    found = papers.mistake_of(filer, paths, p, 0, points)
    lo = curriculum.objective(db, lo_code=found["code"])
    mistakes.seen(db, curriculum.get_student(db)["student_id"], lo["lo_id"], None,
                  {"error_type": found["description"].lower(), "kind": found["kind"], "description": found["description"]},
                  "2026-12-17T10:00:00+00:00", where="a practice paper", example=(found["question"], found["answer"]))
    m = next(m for m in mistakes.every(db) if m["description"] == "Stops after the first step")
    assert (m["kind"], m["stage"]) == ("method", "spotted")
    assert m["history"][0]["text"] == "Spotted in a practice paper." and m["example_question"].startswith("What is six times seven")


def test_a_mistake_filed_under_an_invented_syllabus_point_is_refused(paths):
    _marked(paths, 0)
    p = papers.load(paths, "MATH-2")
    bad = lambda *a: SimpleNamespace(text=json.dumps({"code": "MADE-UP", "kind": "method", "mistake": "x"}), charge_paise=1)  # noqa: E731
    with pytest.raises(papers.BadReply):
        papers.mistake_of(bad, paths, p, 0, [("M1", "Number")])


# ---------------------------------------------------------------- 0.59.0: science drawings, papers kept
@pytest.mark.parametrize("make", drawings.SCIENCE_MAKERS, ids=lambda f: f.__name__)
def test_science_drawing_model_answer_earns_full_marks_and_nothing_earns_none(make):
    import xml.etree.ElementTree as ET
    for seed in range(100):
        q = make(random.Random(seed))
        item = {"draw": {"check": q["check"]}}
        assert drawings.mark(item, q["model"])[0] == q["marks"] == len(q["scheme"]) == 2
        assert drawings.mark(item, [])[0] == 0
        if q["board"]["kind"] == "label":
            ET.fromstring(q["board"]["art"])
            assert set(q["check"]["want"]) <= set(q["board"]["options"])


def test_science_drawing_part_marks():
    q = drawings.plot_cooling(random.Random(1))
    item = {"draw": {"check": q["check"]}}
    assert drawings.mark(item, q["model"][:-1])[0] == 1
    assert drawings.mark(item, q["model"][:2])[0] == 0
    q = drawings.label_cell(random.Random(1))
    item = {"draw": {"check": q["check"]}}
    assert drawings.mark(item, q["model"][:2])[0] == 1
    assert drawings.mark(item, q["model"][:1])[0] == 0


def test_science_drawing_questions_go_into_science_papers(paths):
    bp = dict(BP, key="SCI-1", subject="SCI", paper="1", diagrams=0,
              grid={s: {"Recall": 6, "Explain": 0, "Use": 6, "Work it out": 0} for s in ["Biology", "Chemistry", "Physics", "Earth and space"]},
              sizes={"2": 100}, topics={}, thinking={}, traps=[])
    p = papers.create(paths, bp, "standard", random.Random(4))
    assert sum(1 for q in p["questions"] if q and q.get("draw")) == 3


def test_a_finished_paper_is_kept_when_she_does_another(paths):
    first = _marked(paths, 1)
    score = papers.public(papers.load(paths, "MATH-2"))["score"]
    assert [r["id"] for r in papers.results(paths)] == [first["id"]]
    papers.discard(paths, "MATH-2")
    second = _marked(paths, 0)
    rows = papers.results(paths)
    assert {r["id"] for r in rows} == {first["id"], second["id"]}
    kept = papers.public(papers.past(paths, "MATH-2", first["id"]))
    assert kept["score"] == score and kept["questions"][0]["scheme"]
    assert papers.past(paths, "MATH-2", "../../secrets") is None


def test_an_unfinished_paper_that_is_thrown_away_is_not_a_result(paths):
    papers.create(paths, BP, "standard", random.Random(2))
    papers.discard(paths, "MATH-2")
    assert papers.results(paths) == []


def test_an_english_paper_does_not_stall_when_the_checker_cannot_be_read(paths):
    bp = {"key": "ENG-1", "subject": "ENG", "paper": "1", "minutes": 70, "calculator": False, "marks": 2, "credits": 100,
          "grid": {"Inference": {"Explain": 2}}, "sizes": {"1": 2}, "topics": {}, "thinking": {}, "diagrams": 0, "traps": []}
    ai = FakeAI()

    def send(level, subject, messages):
        t = messages[0]["content"]
        if t.startswith("Write the reading text"):
            return SimpleNamespace(text=json.dumps({"passage": "[1] The sea. " * 150}), charge_paise=1)
        if t.startswith("Answer these"):
            return SimpleNamespace(text="I cannot answer this.", charge_paise=1)
        return ai(level, subject, messages)

    papers.create(paths, bp, "lite", random.Random(1))
    papers.write_paper(send, paths, "ENG-1")
    p = papers.load(paths, "ENG-1")
    assert all(p["questions"]) and any("I cannot answer this." in w for w in p["why"])


def test_one_question_that_will_not_come_out_does_not_stop_the_rest(paths):
    ai = FakeAI()
    papers.create(paths, BP, "lite", random.Random(3))
    calls = []

    def send(level, subject, messages):
        t = messages[0]["content"]
        calls.append(t)
        if t.startswith("Write ") and len(calls) <= 3 * 1:       # the first question fails all its tries
            return SimpleNamespace(text="", charge_paise=1)
        return ai(level, subject, messages)

    with pytest.raises(papers.BadReply):
        papers.write_paper(send, paths, "MATH-2")
    q = papers.load(paths, "MATH-2")["questions"]
    assert q[0] is None and all(q[1:])


def test_an_english_scheme_is_fitted_to_the_marks():
    spec = [{"marks": 2}]
    for lines in (["a"], ["a", "b", "c"]):
        raw = {"questions": [{"text": "t", "answer": "a", "scheme": lines}]}
        assert len(papers._written(raw, spec, True)[0]["scheme"]) == 2
        assert papers._written(raw, spec)[0] is None


def test_a_different_unit_or_letter_is_left_to_the_judge():
    from app.core.papers import agrees
    for a, b in (("12", "12.0"), ("5", "5 cm"), ("5cm", "5 cm."), ("-4", "\u22124"), ("30 cm\u00b2", "30 CM\u00b2"), ("1,200", "1200"),
                 ("x = 3", "x=3"), ("$5", "5")):
        assert agrees(a, b), (a, b)
    for a, b in (("5 cm", "5 m"), ("30 cm\u00b2", "30 cm"), ("x = 3", "y = 3"), ("5 cm", "6 cm"), ("1/2", "2")):
        assert not agrees(a, b), (a, b)


CUT = SimpleNamespace(text="", charge_paise=100, finish="length")


def test_a_cut_off_question_is_asked_again_in_words_and_then_left_alone(paths):
    ai = FakeAI()

    def once(*a):
        if not ai.asked:
            ai(*a)
            return CUT
        return ai(*a)
    p = papers.create(paths, BP, "lite", random.Random(8))
    papers.write_some(once, paths, p, [0])
    writers = [t for t in ai.asked if t.startswith("Write ")]
    assert len(writers) == 2 and "No diagram: say everything in words" in writers[1] and papers.TOO_LONG in writers[1]
    assert p["questions"][0]

    calls = []
    with pytest.raises(papers.CutShort):
        papers.write_some(lambda *a: calls.append(1) or CUT, paths, p, [1])
    assert len(calls) == 2                      # never a third time


def test_marking_that_is_cut_off_is_split_instead_of_repeated(paths):
    ai = FakeAI()
    p = papers.create(paths, BP, "standard", random.Random(8))
    papers.write_some(ai, paths, p, [0, 1, 2])
    papers.change(paths, "MATH-2", p["id"], lambda x: (x["ans"].update({"0": "42", "1": "42", "2": "42"}), x.update(status="marking")))
    sizes = []

    def cut_when_many(level, subject, messages):
        n = messages[0]["content"].count("QUESTION ")
        sizes.append(n)
        return CUT if n > 1 else ai(level, subject, messages)
    papers.mark_paper(cut_when_many, paths, "MATH-2")
    assert sizes == [3, 1, 1, 1] and papers.load(paths, "MATH-2")["status"] == "done"
