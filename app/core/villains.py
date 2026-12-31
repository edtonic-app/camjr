"""Villains on the learner's computer (0.52.0, release 1 of Power Up villains).

Studio publishes the villains; this keeps the list in `<data folder>/villains/`, fetches a villain's pictures when it
comes up, and keeps the day: up to 10 new villains a day, one at a time, the next one after each battle, won or lost.
A battle is three levels against the same villain and the same mistake: cut the wires, drop the bridge, open the
drawbridge. He is caught when all three are won. The words for all three levels are written live by the AI in one go, one
set for each life, and checked for shape here before the learner sees them.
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

from app.core.papers import Ask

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
LEVELS = 3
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
    from app.core import markhunter                     # Mark Hunter wins count towards the same rank
    xp = sum(xp_for(every.get(vid) or {}, vid in s["rematched"]) for vid in s["captured"]) + markhunter.xp(paths)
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
            s["rematch" if rematch else "battle"] = {"id": vid, "game": game, "content": content, "lives": LIVES, "level": 1}
            _write(_state_path(paths), s)


def level_won(paths, vid: str, level: int, rematch: bool = False) -> bool:
    """Moves the battle on to its next level, with full lives again."""
    state(paths)
    slot = "rematch" if rematch else "battle"
    with _LOCK:
        s = _read(_state_path(paths))
        b = s.get(slot)
        if not b or b.get("id") != vid or not b.get("game") or b.get("level", 1) != level or level >= LEVELS:
            return False
        b["level"], b["lives"] = level + 1, LIVES
        _write(_state_path(paths), s)
        return True


def lose_life(paths, vid: str, rematch: bool = False) -> None:
    """Kept as it happens, so leaving a battle that is going badly doesn't give the lives back."""
    state(paths)
    with _LOCK:
        s = _read(_state_path(paths))
        b = s.get("rematch" if rematch else "battle")
        if b and b.get("id") == vid:
            b["lives"] = max(0, int(b.get("lives", LIVES)) - 1)
            _write(_state_path(paths), s)


def on_screen(battle: dict):
    """The words of the level she is on, for a "Something's wrong" report: this life's set and the one before."""
    sets = (battle.get("content") or {}).get(f"level{battle.get('level', 1)}") or []
    at = min(2, LIVES - int(battle.get("lives", LIVES)))
    return sets[max(0, at - 1):at + 1]


def finish(paths, vid: str, won: bool, rematch: bool = False) -> bool:
    """Records how the battle ended. False when this villain is no longer the one being fought."""
    state(paths)
    slot = "rematch" if rematch else "battle"
    with _LOCK:
        s = _read(_state_path(paths))
        b = s.get(slot) or {}
        if not vid or b.get("id") != vid or (won and b.get("level", 1) < LEVELS):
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
GAME = "levels"      # the one game there is, in three levels. A battle saved by an older version is written again.


class BadContent(ValueError):
    pass


def messages(villain: dict) -> list[dict]:
    job = f"""Write the words for a three-level game for a 12 to 14 year old Cambridge Lower Secondary {SUBJECT_NAMES[villain['subject']]} student.
The whole game is about ONE mistake that examiners see students make. Every item is about this mistake; only one wrong answer in each level 1 set may be wrong another way, as said there:
Topic: {villain.get('topic') or villain.get('lurks')}
It comes up in: {villain.get('lurks')}
The mistake: {villain.get('trap')}
How examiners explain it: {villain.get('note')}

LEVEL 1, cut the wires. Six students answered the same kind of question. Two are right and four are wrong; the student cuts the wires of the two right ones. Each item is one or two short whole sentences in a student's voice, with the actual answer in it (the working, the word they used, the sentence they wrote), so that the mistake can be SEEN. Under 100 characters each. At least two of the four wrong ones make exactly the examiner's mistake. One wrong one over-corrects or is wrong another way, so "pick the one that avoids the obvious trap" does not win. The right ones must not share a giveaway: not longer, not more technical, not always the bigger number.

LEVEL 2, drop the bridge. Six short statements or worked claims, under 75 characters each. Between two and four are false, mostly because of the mistake. The student must pick out every false one and no true one. Include true ones that look suspicious. Vary how many are false between the sets.

LEVEL 3, open the drawbridge. A student wrote something that falls for the mistake, and our student types the correction with no options to pick from. So the correction MUST be one number, one word or one term of at most three words. "before" and "after" are the words around the box they type into, for example before "I filled", after "cups", or before "The word should be". "accept" lists every reasonable way of typing the right answer (spellings, with and without a unit or article). What the student wrote must not state the right answer as the answer (it may contain the word when the task is to find it in a sentence).

Every "why" is one or two short sentences said to the student, explaining the point without giving away any other item.

Make THREE complete sets for each level, because each retry uses the next set. No item, context or set of numbers may appear twice. British English, plain text, no LaTeX or markdown; write powers like 5² and use × and ÷. No pictures or diagrams can be shown, so everything needed is in the words. Work out every answer yourself and check it before you reply: one wrongly marked item ruins the game.

Reply with JSON only, in exactly this shape:
{{"lesson": "the one-line rule that beats this mistake, under 120 characters",
"level1": [{{"ask": "what the six students were answering, under 90 characters", "right": ["...", "..."], "wrong": [{{"text": "...", "why": "..."}}, four of these]}}, three of these],
"level2": [{{"claims": [{{"text": "...", "true": false, "why": "..."}}, six of these]}}, three of these],
"level3": [{{"wrote": "what the student wrote, under 200 characters", "before": "...", "after": "...", "accept": ["..."], "why": "..."}}, three of these]}}"""
    # named as its own task, so the server gives it the game writer's text and nobody else's
    return [{"role": "user", "content": Ask("game", "{job}", job=job)}]


def _text(x, most: int) -> str:
    if not isinstance(x, (str, int, float)) or isinstance(x, bool) or not str(x).strip() or len(str(x)) > most:
        raise BadContent("text")
    return " ".join(str(x).split())


def _list(x, n: int) -> list:
    if not isinstance(x, list) or len(x) != n:
        raise BadContent(f"expected {n} items")
    return x


def _tidy(t: str) -> str:
    return " ".join(re.sub(r"[^\w.%/+-]+", " ", t.lower()).split()).strip(".")


def _once(texts: list[str]) -> None:
    if len({_tidy(t) for t in texts}) != len(texts):
        raise BadContent("the same item twice")


def read_game(text: str) -> tuple[str, dict]:
    """(game, content) from the AI's reply. Raises BadContent when it could not be played."""
    try:
        raw = json.loads(text[text.index("{"):text.rindex("}") + 1])
        out = {"lesson": _text(raw["lesson"], 220), "level1": [], "level2": [], "level3": []}
        for d in _list(raw["level1"], 3):
            out["level1"].append({"ask": _text(d["ask"], 160),
                                  "right": [_text(t, 150) for t in _list(d["right"], 2)],
                                  "wrong": [{"text": _text(w["text"], 150), "why": _text(w["why"], 320)} for w in _list(d["wrong"], 4)]})
        _once([t for d in out["level1"] for t in d["right"] + [w["text"] for w in d["wrong"]]])
        for d in _list(raw["level2"], 3):
            claims = []
            for c in _list(d["claims"], 6):
                if type(c["true"]) is not bool:
                    raise BadContent("true or false")
                claims.append({"text": _text(c["text"], 120), "true": c["true"], "why": _text(c["why"], 320)})
            if not 2 <= sum(not c["true"] for c in claims) <= 4:
                raise BadContent("between two and four claims must be false")
            out["level2"].append({"claims": claims})
        _once([c["text"] for d in out["level2"] for c in d["claims"]])
        for d in _list(raw["level3"], 3):
            accept = [_text(a, 48) for a in d["accept"]]
            if not 1 <= len(accept) <= 12:
                raise BadContent("accept")
            wrote = _text(d["wrote"], 300)
            out["level3"].append({"wrote": wrote, "before": str(d.get("before") or "")[:90], "after": str(d.get("after") or "")[:60],
                                  "accept": accept, "why": _text(d["why"], 320)})
        _once([d["wrote"] for d in out["level3"]])
        return GAME, out
    except BadContent:
        raise
    except (ValueError, KeyError, TypeError, IndexError, AttributeError) as exc:
        raise BadContent(str(exc)) from None


class CutShort(BadContent):
    """The reply ran out of room."""


def write_battle(client, villain: dict, level: str) -> tuple[str, dict]:
    """Background thread: asks the AI for all three levels. One more try if the first answer cannot be played,
    but not if it ran out of room: the same request would cost the same again."""
    for attempt in (1, 2):
        reply = client.send(level, villain["subject"], messages(villain), max_tokens=8000)
        try:
            return read_game(reply.text)
        except BadContent:
            if getattr(reply, "finish", None) == "length":
                raise CutShort("the reply was cut short") from None
            if attempt == 2:
                raise
    raise BadContent("no reply")
