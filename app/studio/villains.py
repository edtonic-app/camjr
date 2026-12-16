"""Villain Cards, part one (16 Dec 2026): the traps students fall into, found in the examiner reports.

* **Finding** is one AI call for each subject. It only groups mistakes that are already stored from reading the
  reports, by their numbers: every trap is made of real lines, and each line keeps its series, paper and question.
* **Counting** is done by code: the number of different exam series among a trap's lines. Rarity follows from that
  count and the bands, so neither is ever the AI's opinion.
* **Picking** is the owner's: keep, reject or merge. A kept trap is a villain.
* **The card** (name, lurks in, examiner note, character idea) is drafted by the AI, then edited and approved here.

Nothing in this module reaches a learner.
"""
from __future__ import annotations

import re

from app.studio import examiner, extract
from app.studio.library import SUBJECTS, Library, LibraryError
from app.studio.store import new_id, now

MAX_TOKENS = 16000
MAX_LINES = 1500                                  # mistakes sent for one subject
BANDS = {"rare": 4, "legendary": 7}               # series from which a villain is Rare, and Legendary
RARITY = ("Common", "Rare", "Legendary")
CARD = {"name": 40, "lurks": 60, "note": 500, "character": 500}      # field -> most characters
WRITE_AT_ONCE = 10

FINDER = """Below are mistakes that students made in Cambridge Checkpoint {subject} exams, taken from examiners' reports.
Each line has a number. Group the lines that are the SAME TRAP: the same wrong move, tempting for the same reason, so
that one short explanation would cure all of them. These will become villains in a game for 14 year olds.

- A good trap: "Adds the two sides instead of squaring them first". Too broad: "Makes errors in geometry". Too narrow:
  "Wrote 13 instead of 17 in question 8".
- The same trap often returns in other years in other words. Putting those together matters most.
- A line that is only about not knowing a fact, leaving a blank, or handwriting is not a trap: leave it out.
- A line goes in one trap at most. A trap may have one line if it is a strong, teachable trap.
- "trap": the wrong move in one plain sentence, at most 140 characters, without numbers from any one question.
- "topic": where it happens, 2 to 5 words, such as "Pythagoras' theorem".
- "lines": the numbers of its lines. Only numbers from the list.
{known}
Reply with one JSON object and nothing else:
{{"traps": [{{"trap": "...", "topic": "...", "lines": [3, 41]}}], "known": [{{"id": "<id>", "lines": [7]}}]}}

MISTAKES
{lines}"""

KNOWN = """
These traps are already on file. If a line belongs to one of them, put its number under that id in "known" and do not
make a new trap for it. This includes the ones marked rejected.
{rows}
"""

WRITER = """Write collectible villain cards for a learning game for 14 year olds. Each villain stands for one trap that
students fall into in Cambridge Checkpoint exams. For each trap below give:

- "name": the villain's own name, 1 to 3 words, memorable and a little menacing, such as "The Adder" for adding sides
  in Pythagoras. It must not give the cure away. No names of real people, brands or characters from anything else.
- "lurks": the topic, 2 to 5 words.
- "note": the examiner note, which the student unlocks only after beating the villain. 2 or 3 short sentences in plain
  English: what students do, why it is tempting, what to do instead. Only what the report lines support. No mention of
  exam series, years or question numbers. No question copied from a paper.
- "character": what the villain looks like, for an artist, in 2 or 3 sentences. Anime style, threatening but right for
  a 14 year old, not childish, no blood or weapons pointed at anyone. A figure in a setting that hints at the topic. It
  may have traits of an animal or object but is not simply that animal or object. No text or lettering in the picture.

Names already taken, do not use them: {taken}

Reply with one JSON object and nothing else:
{{"cards": [{{"id": "<id>", "name": "...", "lurks": "...", "note": "...", "character": "..."}}]}}

TRAPS
{traps}"""


def bands(lib: Library) -> dict:
    have = lib.store.get("config", "villain_bands") or {}
    return {k: int(have.get(k) or v) for k, v in BANDS.items()}


def save_bands(lib: Library, rare, legendary) -> dict:
    try:
        rare, legendary = int(rare), int(legendary)
    except (TypeError, ValueError):
        raise LibraryError("Type a whole number of series in both boxes.") from None
    if not 2 <= rare < legendary:
        raise LibraryError("Rare must start at 2 series or more, and Legendary must start above Rare.")
    lib.store.write("config", "villain_bands", {"rare": rare, "legendary": legendary}, action="rarity bands changed")
    return {"rare": rare, "legendary": legendary}


def rarity(series: int, b: dict) -> str:
    return RARITY[2] if series >= b["legendary"] else RARITY[1] if series >= b["rare"] else RARITY[0]


def all_villains(lib: Library) -> list[dict]:
    return [v for v in lib.store.all("villain") if not v.get("deleted")]


def require(lib: Library, vid: str) -> dict:
    v = lib.store.get("villain", vid)
    if not v or v.get("deleted"):
        raise LibraryError("That trap is gone.")
    return v


def mistakes(lib: Library) -> dict[str, list[dict]]:
    """Every stored mistake line, by subject, with where it came from. Removed reports are not included."""
    out: dict[str, list[dict]] = {}
    for p in examiner.placed(lib, lambda _iid: set()):
        for text in p["mistakes"]:
            out.setdefault(p["subject"], []).append(
                {"report": p["report"], "series": p["series"], "paper": p["paper"], "q": p["q"], "page": p["page"], "text": text})
    return out


def _key(line: dict) -> tuple:
    return (line["series"], line["paper"], line["q"], line["text"])


def _ask(ai, task_file: str, ask: str, field: str, subject: str = "") -> tuple[dict, float]:
    problem, spent = "", 0.0
    for _ in range(2):
        reply = ai("villain", [{"role": "user", "content": ask}], subject=subject, file=task_file, max_tokens=MAX_TOKENS)
        spent += reply.get("cost_inr") or 0
        try:
            data = extract.parse_reply(reply["text"], need_items=False)
            if isinstance(data.get(field), list):
                return data, spent
        except ValueError:
            pass
        problem = "the reply was cut off" if reply.get("finish_reason") == "length" else "the reply could not be read"
    raise LibraryError(f"{task_file}: {problem}, twice.")


def _words(value, most: int) -> str:
    return " ".join(str(value or "").split())[:most]


def find_subject(lib: Library, subject: str, lines: list[dict], ai) -> dict:
    existing = [v for v in all_villains(lib) if v["subject"] == subject]
    # an undecided trap is found afresh each time; kept and rejected ones are the owner's and stay
    decided = [v for v in existing if v["status"] != "found"]
    used = {_key(x) for v in decided for x in v["lines"]}
    todo = [x for x in lines if _key(x) not in used][:MAX_LINES]
    if not todo:
        return {"new": 0, "cost_inr": 0.0}
    known = ""
    if decided:
        known = KNOWN.format(rows="\n".join(
            f"{v['id']}: {v['trap']}{' (rejected)' if v['status'] == 'rejected' else ''}" for v in decided))
    ask = FINDER.format(subject=SUBJECTS[subject], known=known,
                        lines="\n".join(f"{n}. {x['text']}" for n, x in enumerate(todo, start=1)))
    data, spent = _ask(ai, f"Villains: finding traps, {SUBJECTS[subject]}", ask, "traps", subject)
    taken: set[int] = set()

    def pick(numbers) -> list[dict]:
        got = []
        for n in numbers if isinstance(numbers, list) else []:
            if isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= len(todo) and n not in taken:
                taken.add(n)
                got.append(todo[n - 1])
        return got

    by_id = {v["id"]: v for v in decided}
    grown: dict[str, list[dict]] = {}
    for e in data.get("known") if isinstance(data.get("known"), list) else []:
        if isinstance(e, dict) and e.get("id") in by_id:
            grown.setdefault(e["id"], []).extend(pick(e.get("lines")))
    traps = []
    for e in data["traps"]:
        if not isinstance(e, dict) or not _words(e.get("trap"), 140):
            continue
        got = pick(e.get("lines"))
        if got:
            traps.append({"trap": _words(e["trap"], 140), "topic": _words(e.get("topic"), 60), "lines": got})
    if not traps and not any(grown.values()):
        raise LibraryError(f"{SUBJECTS[subject]}: the AI found no traps. Nothing was changed.")
    for v in existing:
        if v["status"] == "found":
            lib.store.write("villain", v["id"], {"deleted": True}, action="found again")
    for vid, more in grown.items():
        if more:
            lib.store.write("villain", vid, {"lines": by_id[vid]["lines"] + more}, action="more proof found")
    for t in traps:
        lib.store.write("villain", new_id("V"), t | {"subject": subject, "status": "found", "card": {}, "card_approved": "",
                                                     "deleted": False}, action="trap found")
    return {"new": len(traps), "cost_inr": spent}


def find(lib: Library, ai, *, progress=lambda t: None) -> dict:
    found = mistakes(lib)
    if not found:
        raise LibraryError("No examiner report has been read yet. Read one under Examiner Reports first.")
    new, failed = 0, []
    for n, (subject, lines) in enumerate(sorted(found.items()), start=1):
        progress(f"{n} of {len(found)}: {SUBJECTS[subject]}, {len(lines)} mistakes")
        try:
            new += find_subject(lib, subject, lines, ai)["new"]
        except LibraryError as exc:
            failed.append(str(exc))
    return {"new": new, "failed": failed}


def decide(lib: Library, vid: str, status: str) -> None:
    if status not in ("found", "kept", "rejected"):
        raise LibraryError("Choose keep or reject.")
    require(lib, vid)
    lib.store.write("villain", vid, {"status": status}, action={"found": "back on the shortlist"}.get(status, status))


def merge(lib: Library, ids: list[str]) -> str:
    chosen = [require(lib, i) for i in dict.fromkeys(ids)]
    if len(chosen) < 2:
        raise LibraryError("Tick two or more traps to merge.")
    if len({v["subject"] for v in chosen}) > 1:
        raise LibraryError("Traps from different subjects cannot be merged.")
    # a kept one keeps its card; otherwise the one with most proof keeps its wording
    first = max(chosen, key=lambda v: (v["status"] == "kept", len(v["lines"])))
    lines, seen = [], set()
    for v in [first] + [x for x in chosen if x["id"] != first["id"]]:
        for x in v["lines"]:
            if _key(x) not in seen:
                seen.add(_key(x))
                lines.append(x)
    lib.store.write("villain", first["id"], {"lines": lines}, action="merged")
    for v in chosen:
        if v["id"] != first["id"]:
            lib.store.write("villain", v["id"], {"deleted": True}, action=f"merged into {first['id']}")
    return first["id"]


def write_cards(lib: Library, ai, *, progress=lambda t: None) -> dict:
    """Draft a card for every kept villain that has none."""
    kept = [v for v in all_villains(lib) if v["status"] == "kept"]
    todo = [v for v in kept if not v.get("card")]
    if not todo:
        raise LibraryError("Every kept villain already has a card.")
    taken = [v["card"]["name"] for v in kept if v.get("card")]
    written, failed = 0, []
    for start in range(0, len(todo), WRITE_AT_ONCE):
        batch = todo[start:start + WRITE_AT_ONCE]
        progress(f"{start + 1} to {start + len(batch)} of {len(todo)}")
        traps = "\n\n".join(f"id {v['id']} ({SUBJECTS[v['subject']]}, {v['topic']})\nTrap: {v['trap']}\nReport lines:\n"
                            + "\n".join(f"- {x['text']}" for x in v["lines"][:8]) for v in batch)
        try:
            data, _ = _ask(ai, "Villains: writing cards", WRITER.format(taken=", ".join(taken) or "none", traps=traps), "cards")
        except LibraryError as exc:
            failed.append(str(exc))
            continue
        ids = {v["id"] for v in batch}
        for e in data["cards"]:
            if not isinstance(e, dict) or e.get("id") not in ids:
                continue
            card = {k: _words(e.get(k), most) for k, most in CARD.items()}
            if not all(card.values()) or card["name"].lower() in {t.lower() for t in taken}:
                continue
            ids.discard(e["id"])
            taken.append(card["name"])
            lib.store.write("villain", e["id"], {"card": card, "card_approved": ""}, action="card drafted")
            written += 1
        if ids:
            failed.append(f"{len(ids)} card(s) came back incomplete. Press Write cards again.")
    return {"written": written, "failed": failed}


def save_card(lib: Library, vid: str, card: dict, approve: bool = False) -> None:
    v = require(lib, vid)
    clean = {k: _words(card.get(k), most) for k, most in CARD.items()}
    empty = [k for k, x in clean.items() if not x]
    if empty:
        raise LibraryError("Fill in the name, lurks in, examiner note and character.")
    for other in all_villains(lib):
        if other["id"] != vid and other["status"] == "kept" and (other.get("card") or {}).get("name", "").lower() == clean["name"].lower():
            raise LibraryError(f"Another villain is already called {clean['name']}.")
    if approve and v["status"] != "kept":
        raise LibraryError("Keep this trap as a villain first.")
    lib.store.write("villain", vid, {"card": clean, "card_approved": now() if approve else ""},
                    action="card approved" if approve else "card edited")


def _where(line: dict) -> str:
    q = re.sub(r"(?i)^question\s*", "", str(line["q"]))
    return f"{line['series']}, paper {line['paper']}, question {q}"


def screen(lib: Library) -> dict:
    b = bands(lib)
    reports = examiner.all_reports(lib)
    live = {r["id"] for r in reports}
    out = []
    for v in all_villains(lib):
        lines = [x for x in v["lines"] if x["report"] in live]
        series = sorted({x["series"] for x in lines}, key=lambda s: (s.split()[-1], examiner.SERIES.index(s.split()[0])))
        out.append({"id": v["id"], "subject": v["subject"], "trap": v["trap"], "topic": v["topic"], "status": v["status"],
                    "series": series, "rarity": rarity(len(series), b) if series else "",
                    "lines": [{"where": _where(x), "text": x["text"]} for x in lines],
                    "card": v.get("card") or {}, "approved": bool(v.get("card_approved"))})
    out.sort(key=lambda v: (v["subject"], -len(v["series"]), -len(v["lines"]), v["trap"]))
    found = mistakes(lib)
    return {"villains": out, "bands": b, "series": [f"{r['series']} {r['year']}" for r in reversed(reports)],
            "mistakes": {s: len(x) for s, x in found.items()}}
