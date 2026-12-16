"""0.52.0: villains on the learner's computer."""
import base64
import json
from types import SimpleNamespace

import pytest

from app.core import villains as V

ART = "ab" * 12


def publish(paths, n=15):
    class Client:
        def villains(self):
            return {"version": 7, "villains": [{"id": f"v{i:02}", "name": f"Villain {i}", "subject": "MATH", "trap": "Adds the sides", "topic": "Pythagoras",
                                               "note": "Square first.", "lurks": "Pythagoras", "rarity": "Common", "game": "", "art": {"taunting": ART}} for i in range(n)]}

        def picture(self, pid):
            return {"data": base64.b64encode(b"jpeg").decode()}
    V.sync(Client(), paths)
    return Client()


@pytest.fixture
def paths(tmp_path):
    return SimpleNamespace(root=tmp_path)


def test_nothing_shows_until_villains_are_published(paths):
    assert V.card(paths) is None


def test_the_next_villain_comes_after_each_battle_won_or_lost_up_to_ten(paths, monkeypatch):
    publish(paths)
    seen = []
    for n in range(10):
        card = V.card(paths)
        assert card["state"] == "ready" and card["done"] == n
        vid = card["villain"]["id"]
        seen.append(vid)
        V.keep_battle(paths, vid, "boss", {})
        assert V.finish(paths, vid, won=n % 2 == 0)
    assert len(set(seen)) == 10
    assert V.card(paths)["state"] == "done"
    s = V.state(paths)
    assert len(s["captured"]) == 5 and len(s["uncaptured"]) == 5


def test_a_villain_cannot_be_finished_without_a_battle_or_twice(paths):
    publish(paths)
    vid = V.card(paths)["villain"]["id"]
    assert not V.finish(paths, vid, True)
    V.keep_battle(paths, vid, "boss", {})
    assert V.finish(paths, vid, True)
    assert not V.finish(paths, vid, True)


def test_midnight_an_untouched_villain_stays_and_a_started_one_gets_away(paths):
    publish(paths)
    first = V.state(paths, "2026-12-16")["current"]
    assert V.state(paths, "2026-12-17")["current"] == first
    import app.core.villains as mod
    with mod._LOCK:
        p = V.folder(paths) / "state.json"
        s = json.loads(p.read_text())
        s["battle"] = {"id": first, "game": "boss", "content": {}}
        p.write_text(json.dumps(s))
    after = V.state(paths, "2026-12-18")
    assert first in after["uncaptured"] and after["current"] != first


def test_pictures_are_fetched_for_the_villain_that_is_up(paths):
    client = publish(paths)
    v = V.current(paths)
    assert V.art(paths, v) == {}
    V.fetch_art(client, paths, v)
    assert V.art(paths, v)["taunting"].startswith("data:image/jpeg;base64,")


GOOD = {
    "imposters": {"items": [{"text": f"s{i}", "fake": i % 2 == 0} for i in range(8)]},
    "duel": {"rounds": [{"attack": "3 + 4 × 2", "right": ["4 × 2 = 8", "3 + 8 = 11"], "wrong": ["3 + 4 = 7", "7 × 2 = 14"]}] * 3},
    "escape": {"rule": "Float or sink?", "bins": ["FLOAT", "SINK"], "items": [{"label": f"o{i}", "detail": "", "bin": i % 2} for i in range(6)]},
    "interrogation": {"rounds": [{"says": ["a", "b", "c"], "lie": 1, "evidence": ["x", "y", "z"], "proof": 0}] * 2},
    "trap": {"rounds": [{"steps": [{"ask": "q", "options": ["a", "b", "c"], "answer": 2}] * 3}] * 2},
    "boss": {"rounds": [{"ask": "2 + 3", "tiles": ["2", "+", "3", "×"], "answers": [["2", "+", "3"], ["3", "+", "2"]]}] * 3},
}


@pytest.mark.parametrize("game", list(GOOD))
def test_a_playable_answer_is_read(game):
    got, content = V.read_game("Here:\n```json\n" + json.dumps({"game": game, "data": GOOD[game]}) + "\n```")
    assert got == game and content


@pytest.mark.parametrize("text", [
    "no json", "{}", json.dumps({"game": "chess", "data": {}}),
    json.dumps({"game": "imposters", "data": {"items": [{"text": "a", "fake": True}] * 8}}),
    json.dumps({"game": "interrogation", "data": {"rounds": [{"says": ["a", "b", "c"], "lie": 5, "evidence": ["x", "y", "z"], "proof": 0}]}}),
    json.dumps({"game": "boss", "data": {"rounds": [{"ask": "q", "tiles": ["1", "2"], "answers": [["9"]]}]}}),
    json.dumps({"game": "duel", "data": {"rounds": []}}),
])
def test_an_answer_that_cannot_be_played_is_refused(text):
    with pytest.raises(V.BadContent):
        V.read_game(text)


def test_a_bad_answer_is_asked_for_once_more():
    replies = ["sorry", json.dumps({"game": "boss", "data": GOOD["boss"]})]
    client = SimpleNamespace(send=lambda *a, **k: SimpleNamespace(text=replies.pop(0)))
    v = {"subject": "MATH", "topic": "t", "trap": "x", "note": "n", "game": "boss"}
    assert V.write_battle(client, v, "lite")[0] == "boss"
    assert not replies


@pytest.mark.parametrize("game", ["", *GOOD])
def test_every_game_has_a_prompt(game):
    text = V.messages({"subject": "SCI", "topic": "t", "trap": "x", "note": "n", "game": game})[0]["content"]
    assert "JSON only" in text


def test_the_app_bridge_prepares_a_battle_and_records_the_result(paths, monkeypatch):
    """The real bridge methods, with the network replaced: tackle, the AI's answer arrives, the battle ends."""
    from app.premium import client as premium
    from app.ui import web_api, webshell
    fake = publish(paths)
    sent, reports = [], []
    fake.send = lambda level, subject, messages, max_tokens=None: SimpleNamespace(text=json.dumps({"game": "boss", "data": GOOD["boss"]}))
    fake.report_wrong = lambda *a: reports.append(a)
    monkeypatch.setattr(premium, "client_for", lambda ctx: fake)
    monkeypatch.setattr(web_api, "lesson_mode", lambda: True)
    B = webshell.Bridge
    me = SimpleNamespace(ctx=SimpleNamespace(db=SimpleNamespace(paths=paths), settings={}), send=lambda name, p=None: sent.append((name, p)))
    for name in ("api_villain_card", "api_villain_end", "_remedial_done", "_battle_payload", "_villain_work", "_villain_arrived"):
        setattr(me, name, getattr(B, name).__get__(me))
    me._villain_done = SimpleNamespace(emit=me._villain_arrived)
    v = V.current(paths)
    me._villain_work(v, True)
    name, out = sent[-1]
    assert name == "villain" and out["ready"]["game"] == "boss" and out["ready"]["art"]["taunting"]
    assert B.api_villain_tackle(me)["ready"]["content"] == out["ready"]["content"]        # coming back costs nothing
    after = B.api_villain_end(me, v["id"], True)
    assert after["done"] == 1 and after["caught"] == 1


def battle(paths, won, rematch=False, vid=None):
    vid = vid or V.current(paths)["id"]
    V.keep_battle(paths, vid, "boss", {}, rematch)
    assert V.finish(paths, vid, won, rematch)
    return vid


def test_a_villain_that_got_away_can_be_caught_later_for_half_xp_outside_the_ten(paths):
    publish(paths)
    battle(paths, won=True)
    assert V.standing(paths)["xp"] == 50
    lost = battle(paths, won=False)
    battle(paths, won=False, rematch=True, vid=lost)
    assert lost in V.state(paths)["uncaptured"]
    battle(paths, won=True, rematch=True, vid=lost)
    s = V.state(paths)
    assert lost in s["captured"] and lost not in s["uncaptured"] and s["done"] == 2
    assert V.standing(paths)["xp"] == 75
    assert V.rematchable(paths, lost) is None


def test_lives_stay_lost_when_she_leaves_and_comes_back(paths):
    publish(paths)
    vid = V.current(paths)["id"]
    V.keep_battle(paths, vid, "boss", {})
    V.lose_life(paths, vid)
    V.lose_life(paths, vid)
    assert V.battle_for(paths, vid)["lives"] == 1


def test_the_decks_are_by_subject_in_unit_rows_and_only_a_caught_card_carries_its_note(paths):
    publish(paths)
    won, lost = battle(paths, True), battle(paths, False)
    assert V.card(paths)["decks"] == [{"code": "MATH", "name": "Mathematics", "captured": 1, "uncaptured": 1}]
    got = V.deck(paths, "MATH", "captured")
    assert got[0]["topic"] == "Pythagoras" and got[0]["cards"][0]["note"] == "Square first."
    assert "note" not in V.deck(paths, "MATH", "uncaptured")[0]["cards"][0]
    assert V.deck(paths, "ENG", "captured") == []


def test_ranks(paths):
    publish(paths, 15)
    s = {"captured": {f"v{i:02}": "d" for i in range(10)}, "rematched": {}}
    assert V.standing(paths, s) == {"xp": 500, "rank": "Tracker", "floor": 500, "next": "Hunter", "next_at": 1500, "caught": 10}


BUILD = {"parts": [{"name": "boat", "icon": "⛵", "at": [1, 1]}], "lines": [[1, 1, 7, 1], [7, 1, 7, 9], [1, 1, 7, 9]], "right_angle": [7, 1]}


def boss_with(**extra):
    return json.dumps({"game": "boss", "data": {"rounds": [GOOD["boss"]["rounds"][0] | extra]}})


def test_a_picture_to_build_and_a_diagram_are_kept():
    assert V.read_game(boss_with(build=BUILD))[1]["rounds"][0]["build"] == BUILD
    d = {"lines": [[0, 0, 4, 0, "4 cm"]], "labels": [[2, 3, "A"]]}
    assert V.read_game(boss_with(diagram=d))[1]["rounds"][0]["diagram"]["lines"] == [[0, 0, 4, 0, "4 cm"]]
    esc = V.read_game(json.dumps({"game": "escape", "data": GOOD["escape"] | {"diagram": d}}))[1]
    assert esc["diagram"]["labels"] == [[2, 3, "A"]]


@pytest.mark.parametrize("extra", [
    {"build": BUILD | {"parts": [{"name": "boat", "icon": "⛵", "at": [5, 5]}]}},
    {"build": BUILD | {"lines": [[1, 1, 1, 1], [1, 1, 2, 2]]}},
    {"build": BUILD | {"right_angle": [9, 9]}},
    {"diagram": {"lines": [[0, 0, 400, 0]]}},
    {"diagram": {"labels": [["x", 1, "A"]]}},
])
def test_a_picture_that_cannot_be_drawn_is_refused(extra):
    with pytest.raises(V.BadContent):
        V.read_game(boss_with(**extra))
