"""0.61.0: Mark Hunter - the answers Studio makes and the game on the learner's computer."""
import json
import random
from types import SimpleNamespace

import pytest

from app.core import markhunter as M
from app.core import markhunter_bank as B
from app.studio import markhunter as S


def answer(n):
    return {"who": f"S{n}", "lines": [{"text": f"6² + 8² = 100 ({n})", "mark": "M1", "reason": "", "why": "Squared and added."},
                                      {"text": "10 cm", "mark": "A1", "reason": "", "why": "Right answer."},
                                      {"text": "Area = 24", "mark": "", "reason": "Correct but not asked for", "why": "Not the question."}]}


def topic(answers=6):
    return {"subject": "MATH", "questions": [{"id": "q1", "text": "Work out the hypotenuse.",
            "points": [{"label": "M1", "text": "Squares and adds"}, {"label": "A1", "text": "10 cm"}],
            "answers": [answer(n) for n in range(answers)]}]}


@pytest.fixture
def paths(tmp_path):
    p = SimpleNamespace(root=tmp_path)
    client = SimpleNamespace(markhunter=lambda: {"version": "1.0.0", "topics": {"9Gg.1": topic(), "bad": {"subject": "MATH"}}})
    assert M.sync(client, p)
    return p


DAY = "2026-12-17"


def open_round(paths, level):
    M.card(paths, {"9Gg.1"}, {}, DAY)
    f = M.folder(paths) / "state.json"
    s = json.loads(f.read_text())
    s["next"] = {"lo": "9Gg.1", "level": level}
    f.write_text(json.dumps(s))
    return M.start(paths, DAY)


RIGHT = {1: [{"mark": "A mark"}, {"mark": "A mark"}, {"mark": "Nothing"}],
         2: [{"mark": "M1"}, {"mark": "A1"}, {"mark": "Nothing"}],
         3: [{}, {}, {"reason": "Correct but not asked for"}],
         4: [{"mark": "M1"}, {"mark": "A1"}, {"mark": "Nothing", "reason": "Correct but not asked for"}]}
WRONG = {1: [{"mark": "Nothing"}] * 3, 2: [{"mark": "A1"}] * 3, 3: [{}] * 3,
         4: [{"mark": "M1"}, {"mark": "A1"}, {"mark": "Nothing", "reason": "Too vague"}]}


def test_only_playable_topics_are_kept(paths):
    assert list(M.topics(paths)) == ["9Gg.1"]
    assert B.clean_topic(topic(4)) is None


def test_locked_until_analyse_is_reached(paths):
    assert M.card(paths, set(), {}, DAY)["state"] == "locked"
    assert M.card(paths, {"9Ni.2"}, {}, DAY)["state"] == "empty"
    assert M.unlocked({"a": {"levels": {"work": {"state": "reached"}}}, "b": {"levels": {"work": {"state": "working"}}}, "c": {}}) == {"a"}


def test_the_card_shows_the_round_that_will_be_played(paths):
    c = M.card(paths, {"9Gg.1"}, {"9Gg.1": "Pythagoras"}, DAY)
    assert c["state"] == "ready" and c["topic"] == "Pythagoras"
    assert M.card(paths, {"9Gg.1"}, {}, DAY, rng=random.Random(99))["level"] == c["level"]
    assert M.start(paths, DAY)["level_name"] == c["level"]


@pytest.mark.parametrize("level", [1, 2, 3, 4])
def test_each_level_can_be_won(paths, level):
    r = open_round(paths, level)
    for n in range(5):
        r = M.mark(paths, RIGHT[level], DAY)
        assert r["marked"]["right"]
        r = M.next_answer(paths, DAY)
    assert r["over"] == {"won": True, "pens": 3, "xp": 10 + 20 + 30 * 3, "more": True}
    assert M.xp(paths) == 120


@pytest.mark.parametrize("level", [1, 2, 4])
def test_three_wrong_answers_lose_the_round(paths, level):
    open_round(paths, level)
    for left in (2, 1, 0):
        r = M.mark(paths, WRONG[level], DAY)
        assert not r["marked"]["right"] and r["pens"] == left
        r = M.next_answer(paths, DAY)
    assert r["over"]["won"] is False and M.xp(paths) == 0


def test_a_wrong_reason_costs_a_pen(paths):
    open_round(paths, 3)
    assert M.mark(paths, WRONG[3], DAY)["pens"] == 2


@pytest.mark.parametrize("level", [1, 2, 3, 4])
def test_the_key_is_not_on_screen_before_she_sends(paths, level):
    r = open_round(paths, level)
    assert r["marked"] is None
    for line in r["lines"]:
        assert set(line) <= {"text", "given", "reasons"}
        assert "Right answer." not in json.dumps(line)


def test_leaving_does_not_give_pens_back_or_allow_a_second_try(paths):
    open_round(paths, 2)
    M.mark(paths, WRONG[2], DAY)
    again = M.start(paths, DAY)
    assert again["pens"] == 2 and again["marked"]
    assert M.mark(paths, RIGHT[2], DAY)["marked"]["right"] is False


def test_next_does_nothing_until_the_answer_is_marked(paths):
    open_round(paths, 2)
    assert M.next_answer(paths, DAY)["n"] == 1


def test_ten_rounds_a_day_then_a_fresh_day(paths):
    for _ in range(10):
        open_round(paths, 2)
        for _ in range(3):
            M.mark(paths, WRONG[2], DAY)
            M.next_answer(paths, DAY)
    assert M.card(paths, {"9Gg.1"}, {}, DAY)["state"] == "done"
    assert M.start(paths, DAY) is None
    assert M.card(paths, {"9Gg.1"}, {}, "2026-12-18")["state"] == "ready"


def test_wins_count_towards_the_hunter_rank(paths):
    from app.core import villains
    f = M.folder(paths) / "state.json"
    f.write_text(json.dumps({"xp": 600}))
    assert villains.standing(paths)["rank"] == "Tracker"


# ------------------------------------------------------------------ Studio
def ai_saying(written, checked):
    replies = [json.dumps(written), json.dumps(checked)]
    return lambda task, messages, **kw: {"text": replies.pop(0)}


PART = {"id": "p1", "text": "Work out the hypotenuse.", "scheme": "M1 squares and adds; A1 10", "marks": 2}


def test_studio_keeps_only_answers_the_second_marker_agrees_with():
    t = topic(3)["questions"][0]
    q = S.one_question("MATH", PART, ai_saying({"points": t["points"], "answers": t["answers"]},
                                               {"marks": [["M1", "A1", ""], ["M1", "", ""], ["M1", "A1", ""]]}), "9Gg.1")
    assert [a["who"] for a in q["answers"]] == ["S0", "S2"]


def test_studio_drops_a_part_the_ai_skips_or_splits_wrongly():
    assert S.one_question("MATH", PART, lambda *a, **k: {"text": '{"skip": "needs a diagram"}'}, "x") is None
    one = {"points": [{"label": "M1", "text": "only one"}], "answers": [answer(0)]}
    assert S.one_question("MATH", PART, lambda *a, **k: {"text": json.dumps(one)}, "x") is None


def test_answers_that_break_the_rules_are_dropped():
    labels = ["M1", "A1"]
    ok = answer(0)
    assert B.clean_answer(ok, labels)
    twice = {"who": "x", "lines": [ok["lines"][0], ok["lines"][0], ok["lines"][2]]}
    assert B.clean_answer(twice, labels) is None
    assert B.clean_answer({"who": "x", "lines": ok["lines"][:2]}, labels) is None
    odd = {"who": "x", "lines": [ok["lines"][0], {**ok["lines"][2], "reason": "Because"}]}
    assert B.clean_answer(odd, labels) is None


def test_rounds_played_and_won_are_counted_by_subject(paths):
    """0.62.0: My progress shows rounds played and won; counting starts with this version."""
    assert M.played(paths) == {}
    open_round(paths, 2)
    for _ in range(5):
        M.mark(paths, RIGHT[2], DAY)
        M.next_answer(paths, DAY)
    open_round(paths, 2)
    for _ in range(3):
        M.mark(paths, WRONG[2], DAY)
        M.next_answer(paths, DAY)
    assert M.played(paths) == {"MATH": {"rounds": 2, "won": 1}}
