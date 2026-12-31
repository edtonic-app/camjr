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
        V.keep_battle(paths, vid, "levels", {})
        _last_level(paths, vid)
        assert V.finish(paths, vid, won=n % 2 == 0)
    assert len(set(seen)) == 10
    assert V.card(paths)["state"] == "done"
    s = V.state(paths)
    assert len(s["captured"]) == 5 and len(s["uncaptured"]) == 5


def test_a_villain_cannot_be_finished_without_a_battle_or_twice(paths):
    publish(paths)
    vid = V.card(paths)["villain"]["id"]
    assert not V.finish(paths, vid, True)
    V.keep_battle(paths, vid, "levels", {})
    _last_level(paths, vid)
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
        s["battle"] = {"id": first, "game": "levels", "content": {}}
        p.write_text(json.dumps(s))
    after = V.state(paths, "2026-12-18")
    assert first in after["uncaptured"] and after["current"] != first


def test_pictures_are_fetched_for_the_villain_that_is_up(paths):
    client = publish(paths)
    v = V.current(paths)
    assert V.art(paths, v) == {}
    V.fetch_art(client, paths, v)
    assert V.art(paths, v)["taunting"].startswith("data:image/jpeg;base64,")


def good():
    def l1(k):
        return {"ask": f"Question {k}", "right": [f"right {k}a", f"right {k}b"], "wrong": [{"text": f"wrong {k}{i}", "why": "because"} for i in range(4)]}

    def l2(k):
        return {"claims": [{"text": f"claim {k}{i}", "true": i > 2, "why": "because"} for i in range(6)]}
    return {"lesson": "Count how many fit.", "level1": [l1(k) for k in range(3)], "level2": [l2(k) for k in range(3)],
            "level3": [{"wrote": f"I filled {k} cups", "before": "I filled", "after": "cups", "accept": [str(50 + k)], "why": "count"} for k in range(3)]}


def test_a_playable_answer_is_read():
    game, content = V.read_game("Here:\n```json\n" + json.dumps(good()) + "\n```")
    assert game == "levels" and content == good()


def _break(how):
    d = good()
    how(d)
    return json.dumps(d)


@pytest.mark.parametrize("text", [
    "no json here", "{}",
    _break(lambda d: d["level1"].pop()),
    _break(lambda d: d["level1"][0]["right"].append("a third")),
    _break(lambda d: d["level1"][1].update(right=d["level1"][0]["right"])),        # a retry would repeat itself
    _break(lambda d: d["level2"][0]["claims"].__setitem__(0, {"text": "x", "true": "no", "why": "y"})),
    _break(lambda d: [c.update(true=True) for c in d["level2"][0]["claims"]]),
    _break(lambda d: [c.update(true=False) for c in d["level2"][2]["claims"]]),
    _break(lambda d: d["level2"][0]["claims"].pop()),
    _break(lambda d: d["level3"][0].update(accept=[])),
    _break(lambda d: d["level3"][0].pop("why")),
    _break(lambda d: d.pop("lesson")),
])
def test_an_answer_that_cannot_be_played_is_refused(text):
    with pytest.raises(V.BadContent):
        V.read_game(text)


def test_a_bad_answer_is_asked_for_once_more():
    replies = iter(["sorry", json.dumps(good())])
    client = SimpleNamespace(send=lambda *a, **k: SimpleNamespace(text=next(replies)))
    v = {"subject": "MATH", "trap": "t", "note": "n", "topic": "x", "lurks": "x"}
    assert V.write_battle(client, v, "lite")[0] == "levels"


def test_a_game_that_ran_out_of_room_is_not_paid_for_twice():
    calls = []
    client = SimpleNamespace(send=lambda *a, **k: calls.append(1) or SimpleNamespace(text="", finish="length"))
    with pytest.raises(V.CutShort):
        V.write_battle(client, {"subject": "MATH", "trap": "t", "note": "n", "topic": "x", "lurks": "x"}, "lite")
    assert len(calls) == 1


def test_the_prompt_is_built_around_the_villains_mistake():
    for subject in ("MATH", "SCI", "ENG"):
        text = V.messages({"subject": subject, "trap": "Describes it instead of naming it", "note": "Name it.", "topic": "Separating", "lurks": "Methods"})[0]["content"]
        assert "Describes it instead of naming it" in text and "Name it." in text and "LEVEL 3" in text


def test_the_app_bridge_prepares_a_battle_and_records_the_result(paths, monkeypatch):
    """The real bridge methods, with the network replaced: tackle, the AI's answer arrives, the battle ends."""
    from app.premium import client as premium
    from app.ui import web_api, webshell
    fake = publish(paths)
    sent, reports = [], []
    fake.send = lambda level, subject, messages, max_tokens=None: SimpleNamespace(text=json.dumps(good()))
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
    assert name == "villain" and out["ready"]["art"]["taunting"]
    assert B.api_villain_tackle(me)["ready"]["content"] == out["ready"]["content"]        # coming back costs nothing
    _last_level(paths, v["id"])
    after = B.api_villain_end(me, v["id"], True)
    assert after["done"] == 1 and after["caught"] == 1


def battle(paths, won, rematch=False, vid=None):
    vid = vid or V.current(paths)["id"]
    V.keep_battle(paths, vid, "boss", {}, rematch)
    _last_level(paths, vid, rematch)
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
    V.keep_battle(paths, vid, "levels", {})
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


def test_three_levels_keep_their_words_and_get_their_lives_back(paths):
    publish(paths)
    vid = V.card(paths)["villain"]["id"]
    _, content = V.read_game(json.dumps(good()))
    V.keep_battle(paths, vid, V.GAME, content)
    assert not V.finish(paths, vid, True)                # not caught after one level
    V.lose_life(paths, vid)
    assert V.battle_for(paths, vid)["lives"] == 2
    assert V.level_won(paths, vid, 1)
    assert not V.level_won(paths, vid, 1)                # the same win twice moves nothing
    b = V.battle_for(paths, vid)
    assert b["level"] == 2 and b["lives"] == 3 and b["content"] == content
    assert V.level_won(paths, vid, 2) and not V.level_won(paths, vid, 3)
    assert V.finish(paths, vid, True)


def test_a_report_carries_the_words_she_was_looking_at(paths):
    b = {"content": good(), "level": 2, "lives": 2}
    assert V.on_screen(b) == good()["level2"][:2]


def _last_level(paths, vid, rematch=False):
    for n in range(1, V.LEVELS):
        V.level_won(paths, vid, n, rematch)
