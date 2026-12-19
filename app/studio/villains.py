"""Villain Cards, part one (16 Dec 2026): the traps students fall into, found in the examiner reports.

* **Finding** is one AI call for each subject. It only groups mistakes that are already stored from reading the
  reports, by their numbers: every trap is made of real lines, and each line keeps its series, paper and question.
* **Counting** is done by code: the number of different exam series among a trap's lines. Rarity follows from that
  count and the bands, so neither is ever the AI's opinion.
* **Every trap is a villain, and every card is approved as it is written.** The owner unapproves what they don't want.
* **The card** (name, lurks in, examiner note, character idea) is drafted by the AI and can be edited here. The three
  art prompts are made from the character idea, for the owner to paste into any image AI.

Nothing in this module reaches a learner.
"""
from __future__ import annotations

import hashlib
import json
import re

from app.studio import examiner, extract
from app.studio.library import SUBJECTS, Library, LibraryError, PICTURES
from app.studio.store import new_id, now

MAX_TOKENS = 32000
BATCH = 80                                        # mistakes sent in one call: a whole subject's answer does not fit
SMALLEST = 10                                     # a batch whose answer is cut off is halved, down to this
BANDS = {"rare": 4, "legendary": 7}               # series from which a villain is Rare, and Legendary
RARITY = ("Common", "Rare", "Legendary")
CARD = {"name": 40, "lurks": 60, "note": 500, "character": 500}      # field -> most characters
WRITE_AT_ONCE = 10

ART = """Original anime-style character illustration for a collectible card, for teenagers aged 14. Threatening, confident and a little mysterious, never childish, never gory.

Character and setting: {character} This villain is called {name} and lurks in {lurks}.

Moment: {moment}

Sharp angular linework, cel shading, strong contrast, dark moody lighting with one coloured rim light, a detailed background. Landscape picture, 5:4, subject centred, bottom fifth kept calm. No text, letters, numbers, logos, watermarks or borders. Not based on any existing character, franchise or card game. No real person."""
MOMENTS = [("Taunting", "Full strength, taunting the viewer. Low-angle three-quarter pose, glowing eyes, a smug or menacing expression.", ""),
           ("Hurt", "Just been hit. Staggering back, one arm raised to guard, the glow flickering, cracks of light across the body, angry and surprised.", " Keep exactly the same character, costume, setting, colours and style as the attached taunting picture."),
           ("Defeated", "Beaten. Down on one knee, head bowed, the glow almost out, body breaking apart into drifting sparks. No blood.", " Keep exactly the same character, costume, setting, colours and style as the attached taunting picture.")]


KINDS = [label.lower() for label, _, _ in MOMENTS]


def set_art(lib: Library, vid: str, kind: str, jpeg: bytes) -> None:
    """One picture for each moment: a new one replaces the old, and the old file is deleted."""
    v = require(lib, vid)
    if kind not in KINDS:
        raise LibraryError("Choose Taunting, Hurt or Defeated.")
    if not jpeg or len(jpeg) > 440_000:
        raise LibraryError("The picture is too large after shrinking. Try a smaller image.")
    name = f"{PICTURES}/{hashlib.sha256(f'villain {vid} {kind} '.encode() + jpeg).hexdigest()[:24]}.jpg"
    dest = lib.root / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        dest.write_bytes(jpeg)
    art = dict(v.get("art") or {})
    old, art[kind] = art.get(kind), name
    lib.store.write("villain", vid, {"art": art}, action=f"{kind} picture added")
    if old and old != name:
        lib._delete_file(old)


def remove_art(lib: Library, vid: str, kind: str) -> None:
    art = dict(require(lib, vid).get("art") or {})
    old = art.pop(kind, None)
    if old:
        lib.store.write("villain", vid, {"art": art}, action=f"{kind} picture removed")
        lib._delete_file(old)


BATCH_OF, SHEET_ROWS = 25, 5
SHEET = """I need character art for {n} villains, as {sheets} image(s) with 5 villains on each.

Every image is ONE tall picture (1024x1536): a character sheet with a strict grid of 5 rows and 3 columns, 15 equal cells, separated by thin straight white lines. No text, names, numbers or labels anywhere in the image.

Each row is ONE character, identical in face, costume, colours and setting across its three cells:
- Column 1, Taunting: full strength, smug, glowing eyes.
- Column 2, Hurt: staggering, guarding with one arm, cracks of light across the body.
- Column 3, Defeated: down on one knee, head bowed, breaking into drifting sparks. No blood.

Style, the same on every image: original anime-style villains for 14-year-olds. Threatening, never childish, never gory. Sharp linework, cel shading, moody lighting, detailed backgrounds, one strong light colour per character. Keep each character fully inside its cell. Not based on any existing character or franchise. No real person.

How to work: make image 1 now, and only image 1. Each time I type "next", make the following image in exactly the same layout and style. Keep the rows in the order listed. If an image has fewer than 5 characters listed, leave the unused rows plain black, still with 5 rows.

{characters}"""


def batch(lib: Library, fresh: bool = False) -> list[dict]:
    """The villains in the batch being worked on. A new one is only started when asked for."""
    kept = {v["id"]: v for v in all_villains(lib) if v["status"] == "kept" and v.get("card")}
    r = lib.store.get("config", "villain_batch") or {}
    ids = [i for i in r.get("ids") or []]
    if fresh or not ids:
        ids = sorted(i for i, v in kept.items() if not v.get("art"))[:BATCH_OF]
        if not ids:
            raise LibraryError("Every villain with a card already has pictures. Write more cards first.")
        lib.store.write("config", "villain_batch", {"ids": ids}, action="picture batch started")
    every = {v["id"]: v for v in all_villains(lib)}
    return [every.get(i) or {"id": i} for i in ids]       # positions never shift: they are the rows on the sheets


def batch_prompt(villains_: list[dict]) -> str:
    out = []
    for n, v in enumerate(villains_):
        if n % SHEET_ROWS == 0:
            out.append(f"\nIMAGE {n // SHEET_ROWS + 1}")
        out.append(f"Row {n % SHEET_ROWS + 1}: {(v.get('card') or {}).get('character') or 'leave this row plain black'}")
    return SHEET.format(n=len(villains_), sheets=-(-len(villains_) // SHEET_ROWS), characters="\n".join(out).strip())


def batch_screen(lib: Library) -> list[list[dict]]:
    ids = (lib.store.get("config", "villain_batch") or {}).get("ids") or []
    if not ids:
        return []
    every = {v["id"]: v for v in all_villains(lib)}
    rows = [{"name": ((every.get(i) or {}).get("card") or {}).get("name") or "Removed villain",
             "done": len((every.get(i) or {}).get("art") or {}) == 3} for i in ids]
    return [rows[n:n + SHEET_ROWS] for n in range(0, len(rows), SHEET_ROWS)]


def set_sheet(lib: Library, sheet: int, cells: list[bytes]) -> int:
    """Puts the 15 pictures cut from one sheet on its five villains. Returns how many villains got theirs."""
    ids = ((lib.store.get("config", "villain_batch") or {}).get("ids") or [])[sheet * SHEET_ROWS:(sheet + 1) * SHEET_ROWS]
    if sheet < 0 or not ids:
        raise LibraryError("Copy a batch first.")
    if len(cells) != SHEET_ROWS * len(KINDS):
        raise LibraryError("That sheet could not be cut into 15 pictures.")
    have = {v["id"] for v in all_villains(lib)}
    done = 0
    for row, vid in enumerate(ids):
        if vid in have:
            for col, kind in enumerate(KINDS):
                set_art(lib, vid, kind, cells[row * len(KINDS) + col])
            done += 1
    return done


GAMES = {
    "imposters": ("Imposters", "spotting which sentences or statements contain the mistake: spelling, grammar, punctuation, false facts"),
    "duel": ("Card duel", "doing steps in the right order: order of operations, procedures, sequences of working"),
    "escape": ("Escape the lair", "sorting things into one of two groups: float or sink, conductor or insulator, fact or opinion"),
    "interrogation": ("Interrogation", "a misconception that needs catching and then proving with evidence: science ideas, inference from a text"),
    "trap": ("Turn the trap", "confusable choices where knowing why the wrong one tempts is the point: word choice, look-alike terms"),
    "boss": ("Boss fight", "building a calculation or a worked answer from pieces: formulas, perimeter, Pythagoras, units"),
}
PICKER = """Choose the one game that best suits each trap below, for a 14-year-old Cambridge Lower Secondary student. The games:
{games}

Also choose the syllabus unit each trap belongs to, copied exactly from the units listed for its subject. It is how the student's collection of villains is sorted.
{units}

The traps:
{traps}

Reply with JSON only: {{"games": {{"T1": "boss", "T2": "imposters"}}, "units": {{"T1": "a unit from the list", "T2": "another"}}}} with every id above and only these game keys: {keys}"""


def units(lib: Library) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for c in lib.curriculum()["chapters"]:
        out.setdefault(c["subject"], []).append(c["name"])
    return out


def needs_picking(v: dict, known: dict[str, list[str]]) -> bool:
    return v.get("game") not in GAMES or bool(known.get(v["subject"]) and v.get("unit") not in known[v["subject"]])


def set_game(lib: Library, vid: str, game: str) -> None:
    if game not in GAMES:
        raise LibraryError("Choose one of the six games.")
    require(lib, vid)
    lib.store.write("villain", vid, {"game": game}, action="game chosen")


def pick_games(lib: Library, ai, progress=lambda t: None) -> dict:
    known = units(lib)
    todo = sorted((v for v in all_villains(lib) if v["status"] == "kept" and v.get("card") and needs_picking(v, known)), key=lambda v: v["id"])
    if not todo:
        raise LibraryError("Every villain with a card already has a game.")
    done = 0
    for n in range(0, len(todo), 60):
        part = todo[n:n + 60]
        progress(f"Choosing games: {n} of {len(todo)}")
        prompt = PICKER.format(games="\n".join(f"- {k}: {name}. Best for {why}." for k, (name, why) in GAMES.items()), keys=", ".join(GAMES),
                               units="\n".join(f"{s}: " + "; ".join(u) for s, u in known.items()) or "(no units are listed; leave units out)",
                               traps="\n".join(f"T{i + 1}: [{v['subject']}] {v['trap']} ({v['topic']})" for i, v in enumerate(part)))
        out = ai("villain", [{"role": "user", "content": prompt}], max_tokens=6000)
        text = out["text"]
        try:
            reply = json.loads(text[text.index("{"):text.rindex("}") + 1])
            got, where = reply.get("games") or {}, reply.get("units") or {}
        except (ValueError, AttributeError):
            continue
        for i, v in enumerate(part):
            change = {}
            game, unit = got.get(f"T{i + 1}"), where.get(f"T{i + 1}") if isinstance(where, dict) else None
            if game in GAMES and v.get("game") not in GAMES:          # a game the owner chose is left alone
                change["game"] = game
            if unit in known.get(v["subject"], []) and unit != v.get("unit"):
                change["unit"] = unit
            if change:
                lib.store.write("villain", v["id"], change, action="game and unit chosen")
                done += 1
    if not done:
        raise LibraryError("The AI's answer could not be read. Try again, or choose another model.")
    return {"done": done, "failed": []}


def to_publish(lib: Library) -> dict:
    """{index: what the learner's app reads, files: {id: path}}. A villain goes once it has a card and its Taunting picture."""
    b = bands(lib)
    live = {r["id"] for r in examiner.all_reports(lib)}
    out, files = [], {}
    for v in sorted(all_villains(lib), key=lambda v: v["id"]):
        card = v.get("card") or {}
        if v["status"] != "kept" or not card.get("name"):
            continue
        paths = {kind: lib.path(name) for kind, name in (v.get("art") or {}).items()}
        paths = {kind: path for kind, path in paths.items() if path.exists()}
        if "taunting" not in paths:
            continue
        art = {kind: path.stem for kind, path in paths.items()}
        files |= {path.stem: str(path) for path in paths.values()}
        series = {x["series"] for x in v["lines"] if x["report"] in live}
        out.append({"id": v["id"], "subject": v["subject"], "topic": v["topic"], "trap": v["trap"], "name": card["name"], "lurks": card["lurks"],
                    "note": card["note"], "rarity": rarity(max(1, len(series)), b), "series": len(series),
                    "game": v.get("game") if v.get("game") in GAMES else "", "unit": v.get("unit") or "", "art": art})
    return {"index": {"villains": out}, "files": files}


def art_prompts(card: dict) -> list[dict]:
    if not card:
        return []
    return [{"label": label, "text": ART.format(moment=moment + same, **card)} for label, moment, same in MOMENTS]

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


class CutOff(LibraryError):
    pass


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


def _as_now(v: dict) -> dict:
    """Traps saved by 0.51.0 and 0.51.1 waited on a shortlist: they are villains now."""
    return v | {"status": "kept"} if v.get("status") == "found" else v


def all_villains(lib: Library) -> list[dict]:
    return [_as_now(v) for v in lib.store.all("villain") if not v.get("deleted")]


def require(lib: Library, vid: str) -> dict:
    v = lib.store.get("villain", vid)
    if not v or v.get("deleted"):
        raise LibraryError("That trap is gone.")
    return _as_now(v)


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
        if reply.get("finish_reason") == "length":
            raise CutOff(f"{task_file}: the reply was cut off.")        # asking the same thing again would be cut off again
        problem = "the reply could not be read"
    raise LibraryError(f"{task_file}: {problem}, twice.")


def _words(value, most: int) -> str:
    return " ".join(str(value or "").split())[:most]


def _batch(subject: str, batch: list[dict], on_file: list[dict], ai) -> float:
    """One call: each line of `batch` joins a trap in `on_file`, starts a new one there, or is left out."""
    known = ""
    ids = {f"T{n}": t for n, t in enumerate(on_file, start=1)}
    if ids:
        known = KNOWN.format(rows="\n".join(f"{i}: {t['trap']}{' (rejected)' if t['status'] == 'rejected' else ''}"
                                            for i, t in ids.items()))
    ask = FINDER.format(subject=SUBJECTS[subject], known=known,
                        lines="\n".join(f"{n}. {x['text']}" for n, x in enumerate(batch, start=1)))
    data, spent = _ask(ai, f"Villains: finding traps, {SUBJECTS[subject]}", ask, "traps", subject)
    taken: set[int] = set()

    def pick(numbers) -> list[dict]:
        got = []
        for n in numbers if isinstance(numbers, list) else []:
            if isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= len(batch) and n not in taken:
                taken.add(n)
                got.append(batch[n - 1])
        return got

    for e in data.get("known") if isinstance(data.get("known"), list) else []:
        if isinstance(e, dict) and e.get("id") in ids:
            ids[e["id"]]["more"] += pick(e.get("lines"))
    for e in data["traps"]:
        if not isinstance(e, dict) or not _words(e.get("trap"), 140):
            continue
        got = pick(e.get("lines"))
        if got:
            on_file.append({"trap": _words(e["trap"], 140), "topic": _words(e.get("topic"), 60), "status": "found", "more": got})
    return spent


def find_subject(lib: Library, subject: str, lines: list[dict], ai, progress=lambda t: None) -> dict:
    existing = [v for v in all_villains(lib) if v["subject"] == subject]
    decided = existing                    # villains and unapproved traps stay; only mistakes in neither are looked at
    used = {_key(x) for v in decided for x in v["lines"]}
    todo = [x for x in lines if _key(x) not in used]
    if not todo:
        return {"new": 0, "cost_inr": 0.0, "failed": []}
    on_file = [{"id": v["id"], "trap": v["trap"], "status": v["status"], "more": []} for v in decided]
    added = []
    queue = [todo[i:i + BATCH] for i in range(0, len(todo), BATCH)]
    finished, spent, problems = 0, 0.0, []
    while queue:
        batch = queue.pop(0)
        progress(f"{SUBJECTS[subject]}: {finished} of {len(todo)} mistakes done")
        try:
            spent += _batch(subject, batch, on_file, ai)
        except CutOff as exc:
            if len(batch) > SMALLEST:
                half = len(batch) // 2
                queue[:0] = [batch[:half], batch[half:]]
                continue
            problems.append(str(exc))
        except LibraryError as exc:
            problems.append(str(exc))
        finished += len(batch)
    traps = [t for t in on_file if "id" not in t]
    grown = [t for t in on_file if "id" in t and t["more"]]
    if not traps and not grown:
        if decided and not problems:
            return {"new": 0, "cost_inr": spent, "failed": []}
        raise LibraryError(problems[0] if problems else f"{SUBJECTS[subject]}: the AI found no traps. Nothing was changed.")
    by_id = {v["id"]: v for v in decided}
    for t in grown:
        lib.store.write("villain", t["id"], {"lines": by_id[t["id"]]["lines"] + t["more"]}, action="more proof found")
    for t in traps:
        lib.store.write("villain", new_id("V"), {"trap": t["trap"], "topic": t["topic"], "lines": t["more"], "subject": subject,
                                                 "status": "kept", "card": {}, "card_approved": "", "deleted": False},
                        action="trap found")
    failed = [f"{problems[0]} Some {SUBJECTS[subject]} mistakes were not looked at."] if problems else []
    return {"new": len(traps), "cost_inr": spent, "failed": failed}


def find(lib: Library, ai, *, progress=lambda t: None) -> dict:
    found = mistakes(lib)
    if not found:
        raise LibraryError("No examiner report has been read yet. Read one under Examiner Reports first.")
    new, failed = 0, []
    for subject, lines in sorted(found.items()):
        try:
            got = find_subject(lib, subject, lines, ai, progress)
            new += got["new"]
            failed += got["failed"]
        except LibraryError as exc:
            failed.append(str(exc))
    return {"new": new, "failed": failed}


def decide(lib: Library, vid: str, status: str) -> None:
    if status not in ("kept", "rejected"):
        raise LibraryError("Choose approve or unapprove.")
    require(lib, vid)
    lib.store.write("villain", vid, {"status": status}, action="approved" if status == "kept" else "unapproved")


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
            lib.store.write("villain", e["id"], {"card": card, "card_approved": now()}, action="card written")
            written += 1
        if ids:
            failed.append(f"{len(ids)} card(s) came back incomplete. Press Write cards again.")
    return {"written": written, "failed": failed}


def save_card(lib: Library, vid: str, card: dict) -> None:
    require(lib, vid)
    clean = {k: _words(card.get(k), most) for k, most in CARD.items()}
    empty = [k for k, x in clean.items() if not x]
    if empty:
        raise LibraryError("Fill in the name, lurks in, examiner note and character.")
    for other in all_villains(lib):
        if other["id"] != vid and other["status"] == "kept" and (other.get("card") or {}).get("name", "").lower() == clean["name"].lower():
            raise LibraryError(f"Another villain is already called {clean['name']}.")
    lib.store.write("villain", vid, {"card": clean, "card_approved": now()}, action="card edited")


def _where(line: dict) -> str:
    q = re.sub(r"(?i)^question\s*", "", str(line["q"]))
    return f"{line['series']}, paper {line['paper']}, question {q}"


def screen(lib: Library) -> dict:
    known = units(lib)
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
                    "card": v.get("card") or {}, "prompts": art_prompts(v.get("card") or {}), "art": sorted(v.get("art") or {}), "game": v.get("game") or "", "unpicked": needs_picking(v, known)})
    out.sort(key=lambda v: (v["subject"], -len(v["series"]), -len(v["lines"]), v["trap"]))
    found = mistakes(lib)
    return {"villains": out, "bands": b, "series": [f"{r['series']} {r['year']}" for r in reversed(reports)],
            "batch": batch_screen(lib), "games": [[k, name] for k, (name, _) in GAMES.items()], "mistakes": {s: len(x) for s, x in found.items()}}
