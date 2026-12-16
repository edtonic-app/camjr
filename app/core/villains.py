"""Villains on the learner's computer (0.52.0, release 1 of Power Up villains).

Studio publishes the villains; this keeps the list in `<data folder>/villains/`, fetches a villain's pictures when it
comes up, and keeps the day: up to 10 new villains a day, one at a time, the next one after each battle, won or lost.
A battle is one game. Its questions are written live by the AI and checked for shape here before the learner sees them.
No database, no screens."""
from __future__ import annotations

import base64
import binascii
import json
import random
import re
import threading
from datetime import date
from pathlib import Path

PER_DAY = 10
_ID = re.compile(r"^[a-f0-9]{12,40}$")
_LOCK = threading.Lock()
SUBJECT_NAMES = {"MATH": "Mathematics", "ENG": "English", "SCI": "Science"}


def folder(paths) -> Path:
    return Path(paths.root) / "villains"


def _read(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".partial")
    tmp.write_text(json.dumps(data), encoding="utf-8")
    tmp.replace(path)


def sync(client, paths) -> bool:
    answer = client.villains()
    version = int(answer.get("version") or 0)
    path = folder(paths) / "index.json"
    if _read(path).get("version") == version:
        return False
    keep = [v for v in answer.get("villains") or []
            if isinstance(v, dict) and v.get("id") and v.get("name") and v.get("subject") in SUBJECT_NAMES
            and _ID.match(str((v.get("art") or {}).get("taunting") or ""))]
    _write(path, {"version": version, "villains": keep})
    return True


def all_villains(paths) -> dict[str, dict]:
    return {str(v["id"]): v for v in _read(folder(paths) / "index.json").get("villains") or []}


def fetch_art(client, paths, villain: dict) -> None:
    """Background thread: the villain's pictures that are not on this computer yet."""
    for pid in (villain.get("art") or {}).values():
        target = folder(paths) / f"{pid}.jpg"
        if not _ID.match(str(pid)) or target.exists():
            continue
        try:
            data = base64.b64decode(client.picture(pid)["data"], validate=True)
        except (KeyError, binascii.Error):
            continue
        if data and len(data) <= 500_000:
            tmp = target.with_suffix(".partial")
            tmp.write_bytes(data)
            tmp.replace(target)


def art(paths, villain: dict) -> dict:
    out = {}
    for kind, pid in (villain.get("art") or {}).items():
        path = folder(paths) / f"{pid}.jpg"
        if _ID.match(str(pid)) and path.exists():
            out[kind] = "data:image/jpeg;base64," + base64.b64encode(path.read_bytes()).decode("ascii")
    return out


# ------------------------------------------------------------------ the day
def state(paths, today: str | None = None, choose=random.choice) -> dict:
    """Today's standing, with a villain chosen if one is due. A battle left unfinished at midnight has got away."""
    today = today or date.today().isoformat()
    with _LOCK:
        path = folder(paths) / "state.json"
        s = _read(path)
        before = json.dumps(s, sort_keys=True)
        s.setdefault("captured", {})
        s.setdefault("uncaptured", {})
        if s.get("day") != today:
            battle = s.pop("battle", None)
            if battle and battle.get("id"):
                s["uncaptured"][battle["id"]] = s.get("day") or today
                if s.get("current") == battle["id"]:
                    s["current"] = ""
            s["day"], s["done"] = today, 0
        every = all_villains(paths)
        met = set(s["captured"]) | set(s["uncaptured"])
        if s.get("current") not in every or s.get("current") in met:
            s["current"] = ""
            s.pop("battle", None)
        fresh = sorted(set(every) - met)
        if not s["current"] and fresh and s["done"] < PER_DAY:
            s["current"] = choose(fresh)
        if json.dumps(s, sort_keys=True) != before:
            _write(path, s)
        return s


def card(paths) -> dict | None:
    """What Power Up shows, or None while no villains have been published."""
    every = all_villains(paths)
    if not every:
        return None
    s = state(paths)
    out = {"done": s["done"], "per_day": PER_DAY, "caught": len(s["captured"])}
    v = every.get(s["current"])
    if not v or s["done"] >= PER_DAY:
        return out | {"state": "done" if s["done"] >= PER_DAY else "none"}
    return out | {"state": "ready", "started": bool(s.get("battle")),
                  "villain": {k: v.get(k) for k in ("id", "name", "subject", "lurks", "rarity", "series")}
                  | {"subject_name": SUBJECT_NAMES[v["subject"]], "art": art(paths, v)}}


def current(paths) -> dict | None:
    s = state(paths)
    return all_villains(paths).get(s["current"]) if s["done"] < PER_DAY else None


def keep_battle(paths, vid: str, game: str, content: dict) -> None:
    state(paths)
    with _LOCK:
        path = folder(paths) / "state.json"
        s = _read(path)
        if s.get("current") == vid:
            s["battle"] = {"id": vid, "game": game, "content": content}
            _write(path, s)


def finish(paths, vid: str, won: bool) -> bool:
    """Records how the battle ended. False when this villain is no longer the one being fought."""
    state(paths)
    with _LOCK:
        path = folder(paths) / "state.json"
        s = _read(path)
        if not vid or s.get("current") != vid or (s.get("battle") or {}).get("id") != vid:
            return False
        s["captured" if won else "uncaptured"][vid] = s["day"]
        s["done"] += 1
        s["current"] = ""
        s.pop("battle", None)
        _write(path, s)
        return True


# ------------------------------------------------------------------ the games
GAMES = {
    "imposters": ("Imposters", "Sentences fall towards you. Tap the ones that are wrong. Let the right ones pass.",
                  '{"items": [{"text": "a short sentence or statement, under 90 characters", "fake": true}]}  Exactly 8 items: 4 with the mistake (fake true) and 4 correct (fake false), mixed.'),
    "duel": ("Card duel", "Play the two moves that beat the attack, in the right order. Trap cards are in your hand too.",
             '{"rounds": [{"attack": "the problem", "right": ["first correct step", "second correct step"], "wrong": ["tempting wrong step", "another wrong step"]}]}  Exactly 3 rounds. Each step under 45 characters. All four cards in a round must be different.'),
    "escape": ("Escape the lair", "Tap each thing until it is in the right group, then open the door.",
               '{"rule": "one sentence: what to decide, with any fact needed", "bins": ["GROUP A", "GROUP B"], "items": [{"label": "under 30 characters", "detail": "the data needed to decide, under 40 characters, may be empty", "bin": 0}]}  Exactly 6 items, bin is 0 or 1, both groups used. Group names under 14 characters.'),
    "interrogation": ("Interrogation", "One of the three statements is a lie. Catch it, then pick the evidence that proves it.",
                      '{"rounds": [{"says": ["statement", "statement", "statement"], "lie": 1, "evidence": ["option", "option", "option"], "proof": 0}]}  Exactly 2 rounds. lie is the 0-based index of the one false statement. proof is the 0-based index of the evidence that disproves it.'),
    "trap": ("Turn the trap", "This time you set the trap. Pick what would fool them, plant the bait, make the key.",
             '{"rounds": [{"steps": [{"ask": "the instruction or question", "options": ["a", "b", "c"], "answer": 0}]}]}  Exactly 2 rounds of exactly 3 steps: step 1 choose the question that would fool someone, step 2 choose the wrong answer they would most likely give (the bait), step 3 choose the right answer (the key). answer is the 0-based index.'),
    "boss": ("Boss fight", "Build the answer out of the pieces, in order, and cast it. Three hits and the villain falls.",
             '{"rounds": [{"ask": "a short problem with fresh numbers or words, fully stated", "tiles": ["piece", "piece", "decoy"], "answers": [["piece", "piece"]]}]}  Exactly 3 rounds. 5 to 10 tiles each, each tile under 18 characters, including decoys that the trap would tempt. answers lists every correct order of tiles (up to 6), each made only of tiles given, using a tile no more often than it appears.'),
}


class BadContent(ValueError):
    pass


def messages(villain: dict) -> list[dict]:
    game = villain.get("game") if villain.get("game") in GAMES else ""
    if game:
        what = f'The game is "{game}" ({GAMES[game][1]})\nReply with JSON only, in exactly this shape:\n{{"game": "{game}", "data": {GAMES[game][2].split("  ")[0]}}}\nRules for data: {GAMES[game][2].split("  ", 1)[1]}'
    else:
        what = "Choose the ONE game below that best suits this mistake, and write it.\n" + "\n".join(
            f'- "{k}" ({how}) data: {shape}' for k, (_, how, shape) in GAMES.items()) + '\nReply with JSON only: {"game": "the key", "data": {...}}'
    return [{"role": "user", "content": f"""Write one short learning game for a 14-year-old Cambridge Lower Secondary {SUBJECT_NAMES[villain['subject']]} student.
It is built around one mistake that examiners see students make:
Topic: {villain.get('topic') or villain.get('lurks')}
The mistake: {villain.get('trap')}
How examiners explain it: {villain.get('note')}

The game must make the student meet this exact mistake and beat it. New wording and numbers every time. No pictures or diagrams can be shown, so everything needed must be in the words. British English. Plain text, no LaTeX or markdown; write powers like 5² and use × and ÷. Check every answer is right before you reply. Never say what the trick is in the questions.

{what}"""}]


def _text(x, most: int = 400) -> str:
    if not isinstance(x, (str, int, float)) or isinstance(x, bool) or not str(x).strip() or len(str(x)) > most:
        raise BadContent("text")
    return str(x).strip()


def _texts(x, n: int | None = None) -> list[str]:
    if not isinstance(x, list) or (n is not None and len(x) != n):
        raise BadContent("list")
    return [_text(t) for t in x]


def _index(x, n: int) -> int:
    if type(x) is not int or not 0 <= x < n:
        raise BadContent("index")
    return x


def read_game(text: str, wanted: str = "") -> tuple[str, dict]:
    """(game, content) from the AI's reply. Raises BadContent when it could not be played."""
    try:
        raw = json.loads(text[text.index("{"):text.rindex("}") + 1])
        game, d = wanted or raw["game"], raw.get("data", raw)
        if game not in GAMES:
            raise BadContent("game")
        if game == "imposters":
            items = [{"text": _text(i["text"]), "fake": i["fake"]} for i in d["items"]][:12]
            if len(items) < 6 or any(type(i["fake"]) is not bool for i in items) or len({i["fake"] for i in items}) != 2:
                raise BadContent("items")
            out = {"items": items}
        elif game == "duel":
            out = {"rounds": [{"attack": _text(r["attack"]), "right": _texts(r["right"], 2), "wrong": _texts(r["wrong"], 2)} for r in d["rounds"][:3]]}
            if any(len(set(r["right"] + r["wrong"])) != 4 for r in out["rounds"]):
                raise BadContent("cards")
        elif game == "escape":
            items = [{"label": _text(i["label"]), "detail": str(i.get("detail") or "")[:120], "bin": _index(i["bin"], 2)} for i in d["items"][:8]]
            if len(items) < 4:
                raise BadContent("items")
            out = {"rule": _text(d["rule"]), "bins": _texts(d["bins"], 2), "items": items}
        elif game == "interrogation":
            out = {"rounds": [{"says": _texts(r["says"], 3), "lie": _index(r["lie"], 3), "evidence": _texts(r["evidence"], 3), "proof": _index(r["proof"], 3)} for r in d["rounds"][:2]]}
        elif game == "trap":
            rounds = []
            for r in d["rounds"][:2]:
                steps = []
                for st in r["steps"]:
                    opts = _texts(st["options"])
                    if not 2 <= len(opts) <= 4 or len(set(opts)) != len(opts):
                        raise BadContent("options")
                    steps.append({"ask": _text(st["ask"]), "options": opts, "answer": _index(st["answer"], len(opts))})
                if len(steps) != 3:
                    raise BadContent("steps")
                rounds.append({"steps": steps})
            out = {"rounds": rounds}
        else:
            rounds = []
            for r in d["rounds"][:3]:
                tiles = _texts(r["tiles"])
                answers = [_texts(a) for a in r["answers"]]
                answers = [a for a in answers if all(a.count(t) <= tiles.count(t) for t in a)]
                if not answers or not 2 <= len(tiles) <= 16:
                    raise BadContent("tiles")
                rounds.append({"ask": _text(r["ask"], 600), "tiles": tiles, "answers": answers})
            out = {"rounds": rounds}
        if "rounds" in out and not out["rounds"]:
            raise BadContent("rounds")
        return game, out
    except BadContent:
        raise
    except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        raise BadContent(str(exc)) from None


def write_battle(client, villain: dict, level: str) -> tuple[str, dict]:
    """Background thread: asks the AI for the game. One more try if the first answer cannot be played."""
    for attempt in (1, 2):
        reply = client.send(level, villain["subject"], messages(villain), max_tokens=4000)
        try:
            return read_game(reply.text, villain.get("game") if villain.get("game") in GAMES else "")
        except BadContent:
            if attempt == 2:
                raise
    raise BadContent("no reply")
