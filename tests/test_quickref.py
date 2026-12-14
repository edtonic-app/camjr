import base64
import json

from app.studio import quickref
from app.studio.visuals import pictures_for
from tests.test_studio_content import lib  # noqa: F401

PNG = "data:image/png;base64," + base64.b64encode(b"picture").decode()


def _lo(lib):
    return next(o for o in lib.curriculum()["objectives"] if o["subject"] == "MATH")["lo_code"]


def _with_source(monkeypatch):
    monkeypatch.setattr(quickref.infograph, "sources", lambda *a: {"items": [({"title": "Book"}, {"type": "explanation", "text": "x"})], "reason": ""})


def _ai(verdict):
    calls = []

    def ai(task, messages, **kw):
        calls.append((task, messages, kw))
        if task == "quick_ref":
            return {"images": [PNG], "text": ""}
        return {"text": verdict if task == "quick_ref_check" else "Plain words here."}
    ai.calls = calls
    return ai


def test_a_passed_sheet_is_saved_and_published(lib, monkeypatch):
    _with_source(monkeypatch)
    lo, ai = _lo(lib), _ai(json.dumps({"ok": True, "problems": []}))
    assert quickref.make(lib, lo, ai, lambda url: b"jpeg") == []
    assert lib.infograph(lo)["made"] == "ai" and lib.held(lo) is None
    assert "ask me ONE" not in ai.calls[0][1][0]["content"]
    assert lo in pictures_for(lib, {lo})["index"]["infographs"]


def test_a_doubted_sheet_is_held_and_your_upload_stays(lib, monkeypatch):
    _with_source(monkeypatch)
    lo = _lo(lib)
    mine = lib.add_infograph(lo, b"mine")
    assert mine["made"] == "uploaded"
    for verdict in (json.dumps({"ok": False, "problems": ["Wrong label"]}), "not json"):
        assert quickref.make(lib, lo, _ai(verdict), lambda url: b"jpeg")
        assert lib.infograph(lo)["image"] == mine["image"] and lib.held(lo)
    assert pictures_for(lib, {lo})["index"]["infographs"][lo] == mine["image"]
    lib.discard_held(lo)
    assert lib.held(lo) is None and lo not in quickref.missing(lib, "MATH")["ready"]


def test_words_a_person_wrote_are_kept(lib):
    lo, ai = _lo(lib), _ai("")
    lib.set_about(lo, "Mine")
    quickref.words(lib, lo, ai)
    assert lib.about(lo) == "Mine" and not ai.calls


def test_the_list_goes_through_the_library_once(lib, monkeypatch):
    calls = []
    real = quickref.mapping.usable_by_outcome
    monkeypatch.setattr(quickref.mapping, "usable_by_outcome", lambda x: calls.append(1) or real(x))
    lib.store.write("resource", "B1", {"type": "textbook", "subject": "MATH", "title": "Book", "files": {}})
    lo = _lo(lib)
    lib.store.write("item", "I1", {"resource": "B1", "type": "explanation", "text": "Powers.", "status": "approved"})
    lib.store.write("mapping", "I1", {"resource": "B1", "outcomes": [lo], "status": "approved"})
    plan = quickref.missing(lib, "MATH")
    assert [r["lo_code"] for r in plan["ready"]] == [lo] and len(calls) == 1
