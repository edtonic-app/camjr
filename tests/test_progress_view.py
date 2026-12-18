"""0.62.0 - My progress, the four cards: words, never marks."""
from datetime import date, timedelta

from app.core import markhunter, progress_view as pv


def _cell(**levels):
    base = {k: {"state": "new"} for k in ("recall", "explain", "use", "work", "make")}
    base.update({k: {"state": v} for k, v in levels.items()})
    return {"tried": 3, "state": "use", "levels": base}


def test_step_is_the_highest_level_reached():
    assert pv.topic_step(_cell()) == 0
    assert pv.topic_step(_cell(recall="reached")) == 1
    assert pv.topic_step(_cell(recall="reached", explain="early")) == 2
    assert pv.topic_step(_cell(use="reached")) == 3
    assert pv.topic_step(_cell(work="reached")) == 4 and pv.topic_step(_cell(make="reached")) == 4
    assert pv.topic_step(_cell(use="again")) == 3          # slipping still counts: it needs revising, not starting over


def test_flags():
    assert pv.topic_flag(_cell(use="again"), 3, 3) == "revise"
    c = _cell(); c["state"] = "begun"
    assert pv.topic_flag(c, 0, 0) == "early"
    assert pv.topic_flag(_cell(use="reached"), 3, 1) == "up"
    assert pv.topic_flag(_cell(use="reached"), 3, 3) == "steady"
    assert pv.topic_flag(_cell(use="reached"), 3, None) == "steady"     # no earlier update to compare with


def test_frequency_is_a_word_not_a_mark():
    assert [pv.rate_level(0, 10), pv.rate_level(1, 10), pv.rate_level(2, 10), pv.rate_level(4, 10), pv.rate_level(6, 10)] == [0, 1, 2, 3, 4]
    assert pv.frequency(4)["word"] == "Most often" and pv.frequency(0)["word"] == "Not seen lately"


def test_kinds_by_share():
    out = pv.kinds([{"kind": "method", "times": 6}, {"kind": "calculation", "times": 2}, {"kind": "unsure", "times": 9}])
    assert [k["kind"] for k in out["kinds"]] == ["method", "calculation"]
    assert out["kinds"][0]["word"] == "Most often" and out["head"].startswith("Missing method steps")
    assert pv.kinds([])["head"] == ""


def test_loss_tables_group_by_length_and_topic():
    rows = [{"lo_id": 1, "available": 1, "awarded": 1, "question_id": i, "session_date": f"2025-01-0{i}"} for i in range(1, 4)]
    rows += [{"lo_id": 2, "available": 4, "awarded": 1, "question_id": 10, "session_date": "2025-01-09"}]
    out = pv.loss_tables(rows, lambda r: (r["lo_id"], f"Topic {r['lo_id']}"))
    assert out["where"] and out["where"][0]["label"] == "Topic 2"
    assert {x["label"] for x in out["lengths"]} <= {"Short questions", "Medium questions", "Longer questions"}


def test_activity_counts_days_and_the_last_one():
    today = date(2025, 3, 31)
    days = [today, today, today - timedelta(days=1), today - timedelta(days=40)]
    a = pv.activity(days, today)
    assert (a["answers"], a["days"], a["last"]) == (3, 2, "today") and len(a["weeks"]) == pv.WEEKS and a["weeks"][-1]["answers"] == 3
    assert pv.activity([], today)["last"] == ""


def test_stage_counts_and_revise_order():
    topics = [{"lo_id": 1, "title": "A", "step": 0, "flag": "early"}, {"lo_id": 2, "title": "B", "step": 3, "flag": "revise"}]
    assert pv.stage_counts(topics) == [1, 0, 0, 1, 0]
    assert [r["title"] for r in pv.revise_rows(topics, {})] == ["B", "A"]


