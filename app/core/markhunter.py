"""Mark Hunter on the learner's computer: the learner is the examiner and marks other students' answers.

Studio publishes a bank of answers per topic; this keeps it in `<data folder>/markhunter/`, chooses the next round (a
random unlocked topic at a random level), and marks what the learner stamped. A round is five answers and three pens:
an answer marked wrongly costs a pen, and getting through all five with a pen left wins. Up to ten rounds a day.
The key never goes to the screen before the learner has sent their marking.
No database, no screens.
"""
from __future__ import annotations

import json
import random
import threading
from datetime import date
from pathlib import Path

from app.core import markhunter_bank as bank

PER_DAY = 10
PENS = 3
XP_PER_ANSWER = 10              # times the streak, up to x3
LEVELS = {1: "Marks or nothing", 2: "Which mark", 3: "Why it gets nothing", 4: "Mark every line"}
_LOCK = threading.Lock()


def folder(paths) -> Path:
    return Path(paths.root) / "markhunter"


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
    answer = client.markhunter()
    version = str(answer.get("version") or "")
    path = folder(paths) / "bank.json"
    if _read(path).get("version") == version:
        return False
    topics = {}
    for code, raw in (answer.get("topics") or {}).items():
        kept = bank.clean_topic(raw)
        if kept:
            topics[str(code)] = kept
    _write(path, {"version": version, "topics": topics})
    return True


def topics(paths) -> dict[str, dict]:
    return _read(folder(paths) / "bank.json").get("topics") or {}


def unlocked(cells: dict[str, dict]) -> set[str]:
    """Objective codes where the learner has reached Analyse ("Work it out"). `cells`: {lo_code: preparation.topic_state}."""
    return {code for code, c in cells.items()
            if ((c.get("levels") or {}).get("work") or {}).get("state") in ("reached", "early")}


def _path(paths) -> Path:
    return folder(paths) / "state.json"


def _load(paths, today: str) -> dict:
    s = _read(_path(paths))
    s.setdefault("xp", 0)
    s.setdefault("seen", {})
    if s.get("day") != today:
        s.pop("round", None)
        s["day"], s["done"] = today, 0
    return s


def xp(paths) -> int:
    try:
        return max(0, int(_read(_path(paths)).get("xp") or 0))
    except (TypeError, ValueError):
        return 0


def card(paths, open_codes: set[str], titles: dict[str, str], today: str | None = None, rng=random) -> dict:
    """What Power Up shows: locked, empty (unlocked but nothing published for those topics), done for today, or ready."""
    today = today or date.today().isoformat()
    have = topics(paths)
    with _LOCK:
        s = _load(paths, today)
        base = {"done": s["done"], "per_day": PER_DAY}
        r = s.get("round")
        if r:
            _write(_path(paths), s)
            return base | {"state": "ready", "started": True, "topic": titles.get(r["lo"], r["lo"]), "level": LEVELS[r["level"]]}
        if not open_codes:
            return base | {"state": "locked"}
        can = sorted(set(open_codes) & set(have))
        if not can:
            return base | {"state": "empty"}
        if s["done"] >= PER_DAY:
            return base | {"state": "done"}
        nxt = s.get("next") or {}
        if nxt.get("lo") not in can or nxt.get("level") not in LEVELS:
            nxt = s["next"] = {"lo": rng.choice(can), "level": rng.choice(sorted(LEVELS))}
            _write(_path(paths), s)
        return base | {"state": "ready", "started": False, "topic": titles.get(nxt["lo"], nxt["lo"]), "level": LEVELS[nxt["level"]]}


def _pick(topic: dict, seen: list[str], rng) -> list[tuple[int, int]]:
    """Five answers, the ones not seen for longest first."""
    every = [(qi, ai) for qi, q in enumerate(topic["questions"]) for ai in range(len(q["answers"]))]
    rng.shuffle(every)
    age = {k: n for n, k in enumerate(seen)}
    every.sort(key=lambda x: age.get(f"{topic['questions'][x[0]]['id']}#{x[1]}", -1))
    chosen = every[:bank.ROUND]
    rng.shuffle(chosen)
    return chosen


def start(paths, today: str | None = None, rng=random) -> dict | None:
    """The round to play: the one left unfinished, or the one the card was showing. None if there is none."""
    today = today or date.today().isoformat()
    have = topics(paths)
    with _LOCK:
        s = _load(paths, today)
        if not s.get("round"):
            nxt = s.get("next") or {}
            topic = have.get(nxt.get("lo"))
            if not topic or nxt.get("level") not in LEVELS or s["done"] >= PER_DAY:
                return None
            answers = []
            for qi, ai in _pick(topic, s["seen"].get(nxt["lo"]) or [], rng):
                q = topic["questions"][qi]
                answers.append({"key": f"{q['id']}#{ai}", "question": q["text"], "points": q["points"], **q["answers"][ai]})
            # the whole round is copied, so a new publish from Studio cannot change it half way
            s["round"] = {"lo": nxt["lo"], "subject": topic["subject"], "level": nxt["level"], "answers": answers,
                          "i": 0, "pens": PENS, "streak": 0, "xp": 0, "marked": None}
            s.pop("next", None)
        _write(_path(paths), s)
        return _screen(s["round"], rng)


def _options(line: dict, seed: str) -> list[str]:
    r = random.Random(seed)
    out = [line["reason"]] + r.sample([x for x in bank.REASONS if x != line["reason"]], 2)
    r.shuffle(out)
    return out


def _screen(r: dict, rng=random) -> dict:
    a, lv = r["answers"][r["i"]], r["level"]
    lines = []
    for n, l in enumerate(a["lines"]):
        row = {"text": l["text"]}
        if lv == 3:
            row |= {"given": l["mark"]} if l["mark"] else {"reasons": _options(l, f"{a['key']}:{n}")}
        lines.append(row)
    choices = {1: ["A mark", "Nothing"], 3: []}.get(lv, [p["label"] for p in a["points"]] + ["Nothing"])
    return {"level": lv, "level_name": LEVELS[lv], "n": r["i"] + 1, "of": len(r["answers"]), "pens": r["pens"],
            "streak": r["streak"], "question": a["question"], "points": a["points"], "who": a["who"], "lines": lines,
            "choices": choices, "all_reasons": bank.REASONS if lv == 4 else [], "marked": r["marked"]}


def mark(paths, picks: list, today: str | None = None) -> dict | None:
    """Marks the learner's marking of the answer on screen. `picks`: one {"mark", "reason"} per line. Kept as it happens."""
    today = today or date.today().isoformat()
    with _LOCK:
        s = _load(paths, today)
        r = s.get("round")
        if not r:
            return None
        if r["marked"]:
            return _screen(r)
        a, lv = r["answers"][r["i"]], r["level"]
        if not isinstance(picks, list) or len(picks) != len(a["lines"]):
            return None
        out = []
        for l, p in zip(a["lines"], picks):
            p = p if isinstance(p, dict) else {}
            got, why = str(p.get("mark") or ""), str(p.get("reason") or "")
            if lv == 1:
                ok = got == ("A mark" if l["mark"] else "Nothing")
            elif lv == 2:
                ok = got == (l["mark"] or "Nothing")
            elif lv == 3:
                ok = bool(l["mark"]) or why == l["reason"]
            else:
                ok = got == l["mark"] if l["mark"] else got == "Nothing" and why == l["reason"]
            out.append({"ok": ok, "mark": l["mark"], "reason": l["reason"], "why": l["why"]})
        right = all(x["ok"] for x in out)
        if right:
            r["streak"] += 1
            r["xp"] += XP_PER_ANSWER * min(3, r["streak"])
        else:
            r["streak"] = 0
            r["pens"] = max(0, r["pens"] - 1)
        r["marked"] = {"right": right, "lines": out}
        seen = [k for k in s["seen"].get(r["lo"]) or [] if k != a["key"]] + [a["key"]]
        s["seen"][r["lo"]] = seen[-200:]
        _write(_path(paths), s)
        return _screen(r)


def next_answer(paths, today: str | None = None) -> dict | None:
    """After a marked answer: the next one, or {"over": {...}} when the round is won or lost."""
    today = today or date.today().isoformat()
    with _LOCK:
        s = _load(paths, today)
        r = s.get("round")
        if not r:
            return None
        if not r["marked"]:
            return _screen(r)
        if r["pens"] <= 0 or r["i"] + 1 >= len(r["answers"]):
            won = r["pens"] > 0
            s.pop("round")
            s["done"] += 1
            if won:
                s["xp"] += r["xp"]
            played = s.setdefault("played", {}).setdefault(str(r.get("subject") or ""), {"rounds": 0, "won": 0})
            played["rounds"] += 1                      # 0.62.0: My progress counts rounds played and won from here on
            played["won"] += 1 if won else 0
            _write(_path(paths), s)
            return {"over": {"won": won, "pens": r["pens"], "xp": r["xp"] if won else 0, "more": s["done"] < PER_DAY}}
        r["i"] += 1
        r["marked"] = None
        _write(_path(paths), s)
        return _screen(r)


def played(paths) -> dict[str, dict]:
    """Rounds played and won, by subject code, since 0.62.0. Earlier rounds were not counted."""
    out = {}
    for code, v in ((_read(_path(paths)).get("played")) or {}).items():
        try:
            out[str(code)] = {"rounds": max(0, int(v.get("rounds") or 0)), "won": max(0, int(v.get("won") or 0))}
        except (AttributeError, TypeError, ValueError):
            continue
    return out
