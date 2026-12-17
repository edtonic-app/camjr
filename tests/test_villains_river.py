"""0.55.0: the seventh villain game, across the river (science only)."""
import json
from types import SimpleNamespace

import pytest

from app.core import villains as V


def reply(n=7, **change):
    r = {"kind": "float", "ask": "Which floats to the key?", "answer": 1, "why": "It is light for its size.",
         "things": [{"name": "Anchor", "icon": "⚓", "detail": "9000 g"}, {"name": "Log", "icon": "🪵", "detail": "6000 g"}, {"name": "Key", "icon": "🔑", "detail": "30 g"}]}
    return json.dumps({"game": "river", "data": {"rounds": [r | change for _ in range(n)]}})


def villain(subject, game=""):
    return {"subject": subject, "game": game, "trap": "Heavy things sink", "topic": "Density", "note": "Compare mass with volume."}


def test_a_science_villain_can_come_back_as_the_river_game():
    game, content = V.read_game(reply(), "escape")
    assert game == "river" and len(content["rounds"]) == 7


@pytest.mark.parametrize("text", [reply(6), reply(kind="magic"), reply(answer=3), reply(why=""), reply(things=[])])
def test_a_river_game_that_could_not_be_played_is_refused(text):
    with pytest.raises(V.BadContent):
        V.read_game(text, "escape")


def test_only_science_is_offered_the_river():
    assert "GAME B" in V.messages(villain("SCI", "escape"))[0]["content"]
    assert "river" not in V.messages(villain("MATH", "boss"))[0]["content"]
    assert '"river"' in V.messages(villain("SCI"))[0]["content"]
    assert '"river"' not in V.messages(villain("ENG"))[0]["content"]


def test_another_subject_cannot_end_up_in_the_river():
    client = SimpleNamespace(send=lambda *a, **k: SimpleNamespace(text=reply()))
    with pytest.raises(V.BadContent):
        V.write_battle(client, villain("MATH", "boss"), "standard")


def test_the_question_a_life_was_lost_on_is_remembered(tmp_path, monkeypatch):
    paths = SimpleNamespace(root=tmp_path)
    monkeypatch.setattr(V, "all_villains", lambda p: {"v1": {"id": "v1"}})
    V.state(paths)
    V.keep_battle(paths, "v1", "river", {})
    V.lose_life(paths, "v1", at=3)
    b = V.battle_for(paths, "v1")
    assert b["at"] == 3 and b["lives"] == 2
