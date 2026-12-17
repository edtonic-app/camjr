"""Mind maps for the learner's curriculum map (0.60.0): made in Studio from the lesson notes, published with lesson visuals."""
import json
from types import SimpleNamespace

import pytest

from app.core import chapter_pictures as cp
from app.studio import mindmaps, visuals
from tests.test_studio_content import lib  # noqa: F401

GOOD = {"ideas": ["Same base"], "methods": ["Add the powers"], "asked": ["Simplify"], "marks": ["Show the rule"],
        "villains": ["Multiplies the powers"]}


def _lo(lib):
    return next(o for o in lib.curriculum()["objectives"] if o["subject"] == "MATH")["lo_code"]


def _ai(*replies):
    calls, left = [], list(replies)

    def ai(task, messages, **kw):
        calls.append((task, messages, kw))
        return {"text": left.pop(0), "cost_inr": 0.5}
    ai.calls = calls
    return ai


def _notes(lib, lo, text="What to teach: powers add."):
    lib.store.write("notes", lo, {"text": text, "deleted": False}, action="notes written")


def test_made_from_the_notes_and_published(lib):
    lo = _lo(lib)
    _notes(lib, lo)
    assert lo in mindmaps.plan(lib)["ready"]
    ai = _ai(json.dumps(GOOD))
    mindmaps.make(lib, lo, ai)
    task, messages, _ = ai.calls[0]
    assert task == "plain_words" and "powers add" in messages[0]["content"]
    assert lo not in mindmaps.plan(lib)["ready"]
    found = visuals.pictures_for(lib, {lo})["index"]
    assert found["mindmaps"] == {lo: GOOD} and not visuals.is_empty(found)
    assert visuals.changed(found, {"chapters": {}, "topics": {}})


def test_new_notes_put_the_topic_back_on_the_list(lib):
    lo = _lo(lib)
    _notes(lib, lo)
    mindmaps.make(lib, lo, _ai(json.dumps(GOOD)))
    _notes(lib, lo, "Rewritten notes.")
    assert lo in mindmaps.plan(lib)["ready"]


def test_no_notes_no_call(lib):
    ai = _ai()
    with pytest.raises(mindmaps.MindMapError):
        mindmaps.make(lib, _lo(lib), ai)
    assert not ai.calls


def test_an_unreadable_reply_is_asked_again_and_then_keeps_the_old_map(lib):
    lo = _lo(lib)
    _notes(lib, lo)
    ai = _ai("sorry", json.dumps(GOOD))
    mindmaps.make(lib, lo, ai)
    assert len(ai.calls) == 2
    with pytest.raises(mindmaps.MindMapError):
        mindmaps.make(lib, lo, _ai("no", json.dumps({"ideas": ["only one branch"]})))
    assert mindmaps.get(lib, lo) == GOOD


def test_remove(lib):
    lo = _lo(lib)
    _notes(lib, lo)
    mindmaps.make(lib, lo, _ai(json.dumps(GOOD)))
    mindmaps.remove(lib, lo)
    assert mindmaps.get(lib, lo) == {} and lo not in mindmaps.all_maps(lib)
    mindmaps.make(lib, lo, _ai(json.dumps(GOOD)))
    assert mindmaps.get(lib, lo) == GOOD


def test_the_learner_keeps_only_what_is_usable(tmp_path):
    index = {"chapters": {}, "topics": {}, "mindmaps": {"9Ni.01": {**GOOD, "junk": ["x"], "ideas": ["a", 3, "a", "  b  "]}, "bad": "no"}}
    client = SimpleNamespace(pictures=lambda: {"version": 3, "index": index})
    paths = SimpleNamespace(root=tmp_path)
    assert cp.sync(client, paths)
    got = cp.mindmap(paths, "9Ni.01")
    assert [b["key"] for b in got] == ["ideas", "methods", "asked", "marks", "villains"]
    assert got[0]["leaves"] == ["a", "b"]
    assert cp.mindmap(paths, "bad") == [] and cp.mindmap(paths, "none") == []
    assert not cp.has_infograph(paths, "9Ni.01")
