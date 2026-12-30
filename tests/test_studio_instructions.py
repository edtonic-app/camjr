"""Each part of what the tutor is told has its own Publish (14 Dec 2026)."""
import re
from pathlib import Path

import pytest

from app.premium import lesson
from app.premium.client import PremiumError
from app.studio import api, instructions, notes
from tests.test_studio_content import lib  # noqa: F401
from tests.test_studio_flow import Host, Settings

SERVER = Path(__file__).resolve().parents[1] / "server" / "src" / "instructions.js"


class Server:
    """The server's side of the separate publishes, in memory."""

    def __init__(self, error=""):
        self.parts, self.topics, self.error, self.sent, self.images = {}, {}, error, [], set()

    def instructions(self):
        if self.error:
            raise PremiumError(self.error, "nope")
        return {**{p: ({"body": v[-1], "version": len(v), "published_at": 1, "kept": len(v)} if v else None)
                   for p, v in ((p, self.parts.get(p)) for p in ("rules", "persona", "pictures", "papers"))},
                "topics": {k: {"mark": m, "published_at": 1} for k, m in self.topics.items()}, "layout": "LAYOUT",
                "topics_undo": bool(self.sent), "picture_files": sorted(self.images)}

    def publish_part(self, part, body):
        self.parts.setdefault(part, []).append(dict(body))
        return {"version": len(self.parts[part])}

    def publish_topics(self, topics, progress=None):
        self.sent.append([t["lo_code"] for t in topics])
        self.topics.update({t["lo_code"]: t["mark"] for t in topics})
        return len(topics)

    def publish_visuals(self, index, files, progress=None):
        self.sent_images = sorted(files)
        self.images.update(files)
        return self.publish_part("pictures", index)


@pytest.fixture
def studio(lib, tmp_path):
    a = api.StudioApi(Settings({}), None, Server(), Host())
    a.lib = lib
    return a


def test_studio_and_server_name_the_same_fields():
    listed = re.search(r"RULE_FIELDS = \[(.*?)\];", SERVER.read_text(encoding="utf-8"), re.S)[1]
    own = re.search(r"OWN_FIELDS = \[(.*?)\];", SERVER.read_text(encoding="utf-8"), re.S)[1]
    assert set(re.findall(r"'(\w+)'", listed + own)) == {k for k, _, _ in instructions.FIELDS} == set(instructions.DEFAULTS)
    assert instructions.problem({**instructions.DEFAULTS, "check_wrong": False}) == ""


def test_publishing_the_instructions_asks_about_the_safety_rules_and_refuses_empty_ones(studio):
    first = studio.do_publish_instructions()
    assert first["first"] and "You are the tutor" in first["confirm_safety"] and not studio.client.parts
    assert studio.do_publish_instructions(safety_confirmed=True) == {"version": 1}
    assert studio.do_publish_instructions() == {"version": 2}, "unchanged safety rules are not asked about again"
    studio.do_save_instructions({"safety": studio.do_instructions()["draft"]["safety"] + "\n- One more.", "check_wrong": True})
    again = studio.do_publish_instructions()
    assert not again["first"] and "One more." in again["confirm_safety"]
    studio.do_save_instructions({"safety": ""})
    assert studio.do_instructions()["draft"]["safety"] == "", "an emptied box stays empty, it does not refill"
    with pytest.raises(api.ApiError, match="Safety rules"):
        studio.do_publish_instructions(safety_confirmed=True)
    assert len(studio.client.parts["rules"]) == 2 and "persona" not in studio.client.parts and not studio.client.sent


def test_the_voice_publishes_on_its_own(studio):
    assert "sharp older cousin" in studio.do_voice()["text"]
    studio.do_save_voice("CALM VOICE")
    assert studio.do_voice()["changed"]
    assert studio.do_publish_voice() == {"version": 1}
    assert studio.client.parts["persona"] == [{"text": "CALM VOICE"}] and "rules" not in studio.client.parts
    assert not studio.do_voice()["changed"]


def test_only_changed_topics_are_sent_with_the_owners_level_and_additions(studio, lib):
    code = lib.curriculum()["objectives"][0]["lo_code"]
    assert studio.do_notes_status()["waiting"] == 0 and studio.do_notes_status()["without_notes"] > 0
    lib.store.write("notes", code, {"text": "THE NOTES", "top": "Analyse"}, action="built")
    assert studio.do_notes_status()["waiting"] == 1
    assert instructions.topic_body(lib, code)["top"] == "Analyse"
    studio.do_save_topic(code, "Apply", "MY ADDITION")
    body = instructions.topic_body(lib, code)
    assert body["top"] == "Apply" and body["add"] == "MY ADDITION" and "THE NOTES" in body["notes"]
    studio.do_publish_notes()
    assert studio.client.sent == [[code]] and studio.do_notes_status()["waiting"] == 0
    with pytest.raises(api.ApiError, match="up to date"):
        studio.do_publish_notes()
    with pytest.raises(instructions.InstructionsError):
        studio.do_save_topic(code, "Genius", "")


def test_lesson_visuals_publish_on_their_own_and_only_new_images_are_sent(studio, lib):
    code = lib.curriculum()["objectives"][0]["lo_code"]
    assert not studio.do_visuals_status()["changed"], "nothing to publish yet"
    lib.add_picture(code, b"one", "A shop")
    assert studio.do_visuals_status()["changed"]
    studio.do_publish_visuals()
    first = studio.client.sent_images
    assert len(first) == 1 and studio.job["error"] == "" and not studio.do_visuals_status()["changed"]
    lib.set_about(code, "About square numbers")
    lib.add_picture(code, b"two", "A park")
    studio.do_publish_visuals()
    assert len(studio.client.sent_images) == 1 and studio.client.sent_images != first
    index = studio.client.parts["pictures"][-1]
    assert len(index["chapters"][code]) == 2 and index["about"] == {code: "About square numbers"}
    assert "rules" not in studio.client.parts and not studio.client.sent, "nothing else was published"
    with pytest.raises(api.ApiError, match="up to date"):
        studio.do_publish_visuals()


def test_a_server_that_is_not_updated_yet_is_said_plainly(studio):
    studio.client.error = "not_found"
    assert "Deploy credits server" in studio.do_instructions()["offline"]
    with pytest.raises(api.ApiError, match="Deploy credits server"):
        studio.do_publish_voice()


def test_the_notes_writer_gives_the_highest_level_as_its_own_field():
    assert notes.split_top("What to teach\nROOTS\nFrom my own knowledge\nNothing\nHighest level: Evaluate") == (
        "What to teach\nROOTS\nFrom my own knowledge\nNothing", "Evaluate")
    assert notes.split_top("TEXT\n**Highest level:** apply.") == ("TEXT", "Apply")
    assert notes.split_top("No level here") == ("No level here", "")


def test_the_childs_record_is_fixed_when_the_lesson_starts(monkeypatch):
    made = []
    monkeypatch.setattr(lesson, "snapshot", lambda db, sid: made.append(sid) or {"evidence": {"n": len(made)}})
    monkeypatch.setattr(lesson.sessions, "get_draft", lambda db, sid: None)
    monkeypatch.setattr(lesson.sessions, "get_session", lambda db, sid: {
        "subject_code": "MATH", "objectives": [{"lo_code": "9Ni.01"}], "session_type": "tutoring", "session_ref": "R", "plan": []})
    chat = lesson.LessonChat(None, None, None, 7)
    first, second = chat.prepare("hello"), chat.prepare("again")
    assert first["snapshot"] == second["snapshot"] == {"evidence": {"n": 1}} and made == [7]


def test_all_new_prompts_publish_and_undo_together(studio):
    from app.studio import prompts
    server, sent = studio.client, []
    with pytest.raises(api.ApiError, match="has not been updated"):
        studio.do_publish_prompts()
    old = server.instructions
    server.instructions = lambda: {**old(), "prompts_all": None, **{k: {"body": v, "version": 1, "published_at": 1, "kept": 1} for s in sent for k, v in s.items()}}
    server.publish_prompts = lambda parts: sent.append(parts) or len(parts)
    server.undo_prompts = lambda: len(sent.pop())
    prompts.save(studio.lib, "page_judge", {"job": ""})
    with pytest.raises(api.ApiError, match="Nothing was published. Judge"):
        studio.do_publish_prompts()
    assert not sent
    studio.do_forget_prompts()
    assert studio.do_publish_prompts() == {"published": 33}
    with pytest.raises(api.ApiError, match="already up to date"):
        studio.do_publish_prompts()
    assert studio.do_undo_prompts() == {"undone": 33} and studio.do_prompts()["to_publish"]
