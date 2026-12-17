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


# ------------------------------------------------------------------ the day, the collection, XP
LIVES = 3
XP = {"Common": 50, "Rare": 100, "Legendary": 200}
RANKS = [(0, "Rookie"), (500, "Tracker"), (1500, "Hunter"), (4000, "Legend")]


def _state_path(paths) -> Path:
    return folder(paths) / "state.json"


def state(paths, today: str | None = None, choose=random.choice) -> dict:
    """Today's standing, with a villain chosen if one is due. A battle left unfinished at midnight has got away."""
    today = today or date.today().isoformat()
    with _LOCK:
        path = _state_path(paths)
        s = _read(path)
        before = json.dumps(s, sort_keys=True)
        for key in ("captured", "uncaptured", "rematched"):
            s.setdefault(key, {})
        if s.get("day") != today:
            s.pop("rematch", None)                      # it was already uncaptured, and stays so
            battle = s.pop("battle", None)
            if battle and battle.get("id"):
                s["uncaptured"][battle["id"]] = s.get("day") or today
                if s.get("current") == battle["id"]:
                    s["current"] = ""
            s["day"], s["done"], s["tried"] = today, 0, False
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


def standing(paths, s: dict | None = None) -> dict:
    """XP and Hunter rank. Worked out from what was caught, so villains caught before ranks existed count too."""
    s = s or state(paths)
    every = all_villains(paths)
    xp = sum(xp_for(every.get(vid) or {}, vid in s["rematched"]) for vid in s["captured"])
    at = max(i for i, (need, _) in enumerate(RANKS) if xp >= need)
    nxt = RANKS[at + 1] if at + 1 < len(RANKS) else None
    return {"xp": xp, "rank": RANKS[at][1], "floor": RANKS[at][0], "next": nxt[1] if nxt else "", "next_at": nxt[0] if nxt else 0,
            "caught": len(s["captured"])}


def xp_for(villain: dict, rematch: bool) -> int:
    full = XP.get(villain.get("rarity"), XP["Common"])
    return full // 2 if rematch else full


def _face(paths, v: dict) -> dict:
    return {k: v.get(k) for k in ("id", "name", "subject", "lurks", "rarity", "series")} | {
        "subject_name": SUBJECT_NAMES[v["subject"]], "art": art(paths, v)}


def card(paths) -> dict | None:
    """What Power Up shows, or None while no villains have been published."""
    every = all_villains(paths)
    if not every:
        return None
    s = state(paths)
    decks = {}
    for kind in ("captured", "uncaptured"):
        for vid in s[kind]:
            v = every.get(vid)
            if v:
                d = decks.setdefault(v["subject"], {"code": v["subject"], "name": SUBJECT_NAMES[v["subject"]], "captured": 0, "uncaptured": 0})
                d[kind] += 1
    out = {"done": s["done"], "per_day": PER_DAY, "caught": len(s["captured"]), "tried": bool(s.get("tried")),
           "rank": standing(paths, s), "decks": [decks[k] for k in SUBJECT_NAMES if k in decks]}
    v = every.get(s["current"])
    if not v or s["done"] >= PER_DAY:
        return out | {"state": "done" if s["done"] >= PER_DAY else "none"}
    return out | {"state": "ready", "started": bool(s.get("battle")), "villain": _face(paths, v)}


def deck(paths, subject: str, kind: str) -> list[dict]:
    """One deck of the collection, in topic rows. The examiner's note goes only with a villain that was caught."""
    if kind not in ("captured", "uncaptured"):
        return []
    every = all_villains(paths)
    rows: dict[str, list] = {}
    for vid in state(paths)[kind]:
        v = every.get(vid)
        if v and v["subject"] == subject:
            face = _face(paths, v) | ({"note": v.get("note") or ""} if kind == "captured" else {})
            rows.setdefault(str(v.get("unit") or v.get("topic") or "Other"), []).append(face)
    return [{"topic": t, "cards": sorted(c, key=lambda x: str(x["name"]))} for t, c in sorted(rows.items())]


def current(paths) -> dict | None:
    s = state(paths)
    return all_villains(paths).get(s["current"]) if s["done"] < PER_DAY else None


def rematchable(paths, vid: str) -> dict | None:
    return all_villains(paths).get(vid) if vid in state(paths)["uncaptured"] else None


def battle_for(paths, vid: str, rematch: bool = False) -> dict | None:
    b = state(paths).get("rematch" if rematch else "battle")
    return b if b and b.get("id") == vid else None


def mark_tried(paths) -> None:
    state(paths)
    with _LOCK:
        s = _read(_state_path(paths))
        if not s.get("tried"):
            s["tried"] = True
            _write(_state_path(paths), s)


def keep_battle(paths, vid: str, game: str, content: dict, rematch: bool = False) -> None:
    state(paths)
    with _LOCK:
        s = _read(_state_path(paths))
        if (vid in s["uncaptured"]) if rematch else (s.get("current") == vid):
            s["rematch" if rematch else "battle"] = {"id": vid, "game": game, "content": content, "lives": LIVES}
            _write(_state_path(paths), s)


def lose_life(paths, vid: str, rematch: bool = False, at: int | None = None) -> None:
    """Kept as it happens, so leaving a battle that is going badly doesn't give the lives back."""
    state(paths)
    with _LOCK:
        s = _read(_state_path(paths))
        b = s.get("rematch" if rematch else "battle")
        if b and b.get("id") == vid:
            b["lives"] = max(0, int(b.get("lives", LIVES)) - 1)
            if at is not None:       # the question it was lost on, so coming back doesn't ask it again
                b["at"] = at
            _write(_state_path(paths), s)


def finish(paths, vid: str, won: bool, rematch: bool = False) -> bool:
    """Records how the battle ended. False when this villain is no longer the one being fought."""
    state(paths)
    slot = "rematch" if rematch else "battle"
    with _LOCK:
        s = _read(_state_path(paths))
        if not vid or (s.get(slot) or {}).get("id") != vid:
            return False
        s.pop(slot)
        if rematch:
            if vid not in s["uncaptured"]:
                return False
            if won:
                del s["uncaptured"][vid]
                s["captured"][vid] = s["rematched"][vid] = s["day"]
        else:
            if s.get("current") != vid:
                return False
            s["captured" if won else "uncaptured"][vid] = s["day"]
            s["done"] += 1
            s["current"] = ""
        _write(_state_path(paths), s)
        return True


# ------------------------------------------------------------------ the games
GAMES = {
    "imposters": ("Imposters", "Sentences fall towards you. Tap the ones that are wrong. Let the right ones pass.",
                  '{"items": [{"text": "a short sentence or statement, under 90 characters", "fake": true}]}  Exactly 10 items: 5 with the mistake (fake true) and 5 correct (fake false), mixed. The correct ones must use the same words and look just as suspicious, so only knowing the rule tells them apart.'),
    "duel": ("Card duel", "Play the two moves that beat the attack, in the right order. Trap cards are in your hand too.",
             '{"rounds": [{"attack": "the problem", "right": ["first correct step", "second correct step"], "wrong": ["tempting wrong step", "another wrong step"]}]}  Exactly 3 rounds. Each step under 45 characters. All four cards in a round must be different.'),
    "escape": ("Escape the lair", "Tap each thing until it is in the right group, then open the door.",
               '{"rule": "one sentence: what to decide, with any fact needed", "bins": ["GROUP A", "GROUP B"], "items": [{"label": "under 30 characters", "detail": "the data needed to decide, under 40 characters, may be empty", "bin": 0}]}  Exactly 6 items, bin is 0 or 1, both groups used. Group names under 14 characters.'),
    "interrogation": ("Interrogation", "One of the three statements is a lie. Catch it, then pick the evidence that proves it.",
                      '{"rounds": [{"says": ["statement", "statement", "statement"], "lie": 1, "evidence": ["option", "option", "option"], "proof": 0}]}  Exactly 3 rounds. lie is the 0-based index of the one false statement. proof is the 0-based index of the evidence that disproves it.'),
    "trap": ("Turn the trap", "This time you set the trap. Pick what would fool them, plant the bait, make the key.",
             '{"rounds": [{"steps": [{"ask": "the instruction or question", "options": ["a", "b", "c"], "answer": 0}]}]}  Exactly 2 rounds of exactly 3 steps: step 1 choose the question that would fool someone, step 2 choose the wrong answer they would most likely give (the bait), step 3 choose the right answer (the key). answer is the 0-based index.'),
    "boss": ("Boss fight", "Build the answer out of the pieces, in order, and cast it. Three hits and the villain falls.",
             '{"rounds": [{"ask": "a short problem with fresh numbers or words, fully stated", "tiles": ["piece", "piece", "decoy"], "answers": [["piece", "piece"]]}]}  Exactly 3 rounds. 5 to 10 tiles each, each tile under 18 characters, including decoys that the trap would tempt. answers lists every correct order of tiles (up to 6), each made only of tiles given, using a tile no more often than it appears.'),
    "river": ("Across the river", "He's pulled the bridge up. Throw the one thing that will get it down. Five good throws and you're across.",
              '{"rounds": [{"kind": "float", "ask": "what has to happen, under 140 characters", "things": [{"name": "under 22 characters", "icon": "one emoji", "detail": "the data needed to decide, under 40 characters, may be empty"}], "answer": 0, "why": "one or two sentences: why that one works and the tempting one does not"}]}  Exactly 7 rounds, each with exactly 3 things. kind is one of: float (only one will float over the water to a key), conduct (only one will complete a broken electric circuit), magnet (only one can be used to pull an iron key out with a magnet), react (only one liquid or powder will react to free a jammed lock). answer is the 0-based index of the one that works. The thing is thrown and nobody stands on it. Each round must be scientifically true, with exactly one thing that works. Do not let the name give it away: build rounds around the mistake, so the tempting thing is wrong, and vary which kinds of object are right from round to round.'),
}


DIAGRAM = """A round may also carry "diagram" when the question is much easier to follow with a figure (shapes, angles, graphs, circuits, forces). The app draws it on a grid where x goes right and y goes UP, both 0 to 10: {"lines": [[x1, y1, x2, y2, "label or empty"]], "circles": [[x, y, r, "label or empty"]], "labels": [[x, y, "text"]]}. It must match the words exactly, including which way things point, and must not give the answer away. Leave it out when words are enough."""
BUILD = """In a boss fight about a shape, distance, direction or position, the first round should also carry "build": the picture the student draws for themselves before answering (then give no diagram for that round). Grid as above: x is east, y is north, whole numbers 0 to 10. {"parts": [{"name": "boat", "icon": "⛵", "at": [1, 2]}], "lines": [[1, 2, 7, 2], [7, 2, 7, 10], [1, 2, 7, 10]], "right_angle": [7, 2]}  2 to 6 straight lines, each one whole side. 0 to 3 parts, each a single emoji with a one-word name, each sitting on the end of a line. right_angle is the corner with the right angle, or null. The words of the question must state every direction and position, so that only one picture is right."""


class BadContent(ValueError):
    pass


def messages(villain: dict) -> list[dict]:
    game = villain.get("game") if villain.get("game") in GAMES else ""
    science = villain["subject"] == "SCI"

    def one(k: str) -> str:
        return f'The game is "{k}" ({GAMES[k][1]})\nReply with JSON only, in exactly this shape:\n{{"game": "{k}", "data": {GAMES[k][2].split("  ")[0]}}}\nRules for data: {GAMES[k][2].split("  ", 1)[1]}'
    if game and science and game != "river":
        what = ('There are two possible games. If, and only if, this mistake is about what a material or object will do (whether it floats or sinks, conducts electricity, is magnetic, or reacts), write game B. Otherwise write game A.\n\nGAME A. '
                + one(game) + "\n\nGAME B. " + one("river"))
    elif game:
        what = f'The game is "{game}" ({GAMES[game][1]})\nReply with JSON only, in exactly this shape:\n{{"game": "{game}", "data": {GAMES[game][2].split("  ")[0]}}}\nRules for data: {GAMES[game][2].split("  ", 1)[1]}'
    else:
        what = "Choose the ONE game below that best suits this mistake, and write it.\n" + "\n".join(
            f'- "{k}" ({how}) data: {shape}' for k, (_, how, shape) in GAMES.items() if science or k != "river") + '\nReply with JSON only: {"game": "the key", "data": {...}}'
    extras = "No pictures can be shown, so everything needed must be in the words." if game == "imposters" else DIAGRAM + ("\n" + BUILD if game in ("boss", "") else "")
    return [{"role": "user", "content": f"""Write one short learning game for a 14-year-old Cambridge Lower Secondary {SUBJECT_NAMES[villain['subject']]} student.
It is built around one mistake that examiners see students make:
Topic: {villain.get('topic') or villain.get('lurks')}
The mistake: {villain.get('trap')}
How examiners explain it: {villain.get('note')}

The game must make the student meet this exact mistake and beat it. New wording and numbers every time. {extras} British English. Plain text, no LaTeX or markdown; write powers like 5² and use × and ÷. Check every answer is right before you reply. Never say what the trick is in the questions. A student who doesn't know the topic must not be able to win: wrong options are as long, as detailed and as confident as the right one, and nothing about length, wording or position gives the answer away.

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


def _num(x) -> float:
    if type(x) not in (int, float) or not -1 <= x <= 11:
        raise BadContent("coordinate")
    return x


def _diagram(d) -> dict:
    out = {"lines": [], "circles": [], "labels": []}
    for ln in d.get("lines") or []:
        out["lines"].append([*map(_num, ln[:4]), str(ln[4])[:40] if len(ln) > 4 and ln[4] else ""])
        if len(ln) < 4:
            raise BadContent("line")
    for c in d.get("circles") or []:
        if len(c) < 3:
            raise BadContent("circle")
        out["circles"].append([*map(_num, c[:3]), str(c[3])[:40] if len(c) > 3 and c[3] else ""])
    for t in d.get("labels") or []:
        out["labels"].append([_num(t[0]), _num(t[1]), _text(t[2], 60)])
    if not 1 <= sum(map(len, out.values())) <= 60:
        raise BadContent("diagram")
    return out


def _build(d) -> dict:
    lines = []
    for ln in d["lines"]:
        if len(ln) != 4 or any(type(n) is not int or not 0 <= n <= 10 for n in ln) or ln[:2] == ln[2:]:
            raise BadContent("build line")
        lines.append(list(ln))
    ends = {tuple(x) for ln in lines for x in (ln[:2], ln[2:])}
    edges = {frozenset((tuple(ln[:2]), tuple(ln[2:]))) for ln in lines}
    if not 2 <= len(lines) <= 6 or len(edges) != len(lines) or len(ends) > 7:
        raise BadContent("build lines")
    parts = []
    for part in d.get("parts") or []:
        at = part["at"]
        if not isinstance(at, list) or tuple(at) not in ends:
            raise BadContent("part is not on the end of a line")
        parts.append({"name": _text(part["name"], 24), "icon": _text(part["icon"], 12), "at": list(at)})
    if len(parts) > 4:
        raise BadContent("parts")
    corner = d.get("right_angle")
    if corner is not None and (not isinstance(corner, list) or tuple(corner) not in ends):
        raise BadContent("right angle")
    return {"lines": lines, "parts": parts, "right_angle": corner}


def _extras(game: str, raw, out: dict) -> None:
    """Carries each round's diagram (and a boss round's picture to build) into the checked content."""
    if game == "river":
        return
    if game == "escape":
        if raw.get("diagram"):
            out["diagram"] = _diagram(raw["diagram"])
        return
    for src, dst in zip(raw.get("rounds") or [], out.get("rounds") or []):
        if game == "boss" and src.get("build"):
            dst["build"] = _build(src["build"])
        elif src.get("diagram"):
            dst["diagram"] = _diagram(src["diagram"])


def read_game(text: str, wanted: str = "") -> tuple[str, dict]:
    """(game, content) from the AI's reply. Raises BadContent when it could not be played."""
    try:
        raw = json.loads(text[text.index("{"):text.rindex("}") + 1])
        game, d = wanted or raw["game"], raw.get("data", raw)
        if wanted and raw.get("game") == "river":      # a science villain may come back as the river game
            game = "river"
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
        elif game == "river":
            rounds = []
            for r in d["rounds"][:7]:
                things = [{"name": _text(t["name"], 60), "icon": _text(t.get("icon") or "📦", 12), "detail": str(t.get("detail") or "")[:120]} for t in r["things"]]
                if len(things) != 3 or len({t["name"].lower() for t in things}) != 3 or r["kind"] not in ("float", "conduct", "magnet", "react"):
                    raise BadContent("things")
                rounds.append({"kind": r["kind"], "ask": _text(r["ask"]), "things": things, "answer": _index(r["answer"], 3), "why": _text(r["why"], 600)})
            if len(rounds) != 7:      # five right before three wrong can take seven questions
                raise BadContent("rounds")
            out = {"rounds": rounds}
        elif game == "interrogation":
            out = {"rounds": [{"says": _texts(r["says"], 3), "lie": _index(r["lie"], 3), "evidence": _texts(r["evidence"], 3), "proof": _index(r["proof"], 3)} for r in d["rounds"][:3]]}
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
        _extras(game, d, out)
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
            game, content = read_game(reply.text, villain.get("game") if villain.get("game") in GAMES else "")
            if game == "river" and villain["subject"] != "SCI":
                raise BadContent("the river game is for science")
            return game, content
        except BadContent:
            if attempt == 2:
                raise
    raise BadContent("no reply")
