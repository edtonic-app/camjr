"""A worry in an answer is shown whatever it scores (29 Dec 2026)."""
from app.core import papers


def _paper():
    return {"slots": [{"marks": 2}], "work": {"0": "x = 4"}}


def test_care_note_is_kept_on_full_marks():
    got = papers._marking({"marks": [{"awarded": 2, "bad": 0, "why": "", "care": " Please tell a trusted adult. "}]}, _paper(), [0])
    assert got["0"]["care"] == "Please tell a trusted adult."


def test_no_care_key_when_there_is_no_worry():
    got = papers._marking({"marks": [{"awarded": 2, "bad": 0, "why": ""}]}, _paper(), [0])
    assert "care" not in got["0"]
