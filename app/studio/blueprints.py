"""Blueprints (17 Dec 2026): the shape of a Checkpoint paper, worked out from the real papers already in Studio.

* **Reading** is one AI call for each batch of question parts in a paper: which strand, topic and level each part is.
  What a part is worth comes from the paper itself, never from the AI. A paper that was read once is not read again.
* **The grid** (marks for each strand at each level) is counted by code: each paper's share, averaged, then scaled to
  the paper's total.
* **The test** is by code too: the grid is rebuilt without one paper at a time and compared with that paper's strands.
* **Approval is automatic.** The owner can change any number afterwards, or go back to what the papers say.

The learner's app writes new questions from the published blueprint. No question from a real paper is in it.
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter

from app.studio import extract, villains
from app.studio.library import SUBJECTS, Library, LibraryError

LEVELS = ["Recall", "Explain", "Use", "Work it out"]
STRANDS = {"MATH": ["Number", "Algebra", "Geometry and Measure", "Statistics and Probability"],
           "SCI": ["Biology", "Chemistry", "Physics", "Earth and space"],
           "ENG": ["Finding information", "Inference", "Language and effect", "Structure and purpose", "Writing"]}
PAPERS = {  # key -> (subject, paper number, minutes, calculator)
    "MATH-2": ("MATH", "2", 60, True), "MATH-1": ("MATH", "1", 60, False),
    "SCI-1": ("SCI", "1", 45, True), "SCI-2": ("SCI", "2", 45, True),
    "ENG-1": ("ENG", "1", 70, False), "ENG-2": ("ENG", "2", 70, False)}
TOTAL = 50
AT_ONCE = 25            # question parts in one call
MAX_TOKENS = 16000
CLOSE_ENOUGH = 7        # a strand may be this many marks away from a held-back paper before the owner is asked
START_CREDITS = 100     # what a learner needs in the wallet to start a paper, until the owner changes it

READER = """Below are question parts from one Cambridge Lower Secondary Checkpoint {subject} paper, each with its marks and its mark scheme.
For every part say:
- "strand": exactly one of: {strands}
- "level": exactly one of: Recall (remember a fact, name or rule), Explain (say what it means or why, show that),
  Use (apply a known method where it is clear which method), Work it out (the student must decide what to do, combine
  steps or ideas, or judge a claim). Decide from the command words AND what the mark scheme gives the marks for. If they
  disagree, go by the mark scheme.
- "topic": 2 to 5 plain words, such as "Reverse percentages". Never the question's own story or numbers.
- "thinking": {thinking}
- "diagram": true if the part needs a diagram, graph or picture to be answered.

Reply with one JSON object and nothing else, one entry per part, using the part numbers given:
{{"parts": [{{"n": 1, "strand": "...", "level": "...", "topic": "...", "thinking": "...", "diagram": false}}]}}

PARTS
{parts}"""
TWM = ("the main Thinking and Working Mathematically characteristic: Specialising, Generalising, Conjecturing, Convincing, "
       "Characterising, Classifying, Critiquing or Improving")
SKILL = "the main reading or writing skill, in 1 to 4 words, such as Summarising, Quoting evidence or Narrative writing"
ENQUIRY = "the main kind of scientific thinking, in 1 to 4 words, such as Planning, Interpreting data or Using a model"


def paper_no(r: dict) -> str:
    return str(r.get("paper") or "").strip().lstrip("0")[:1]


def papers_for(lib: Library, key: str) -> list[dict]:
    subject, number, _, _ = PAPERS[key]
    return sorted((r for r in lib.store.all("resource")
                   if r.get("type") == "qp" and r.get("origin") == "official" and not r.get("deleted")
                   and r.get("subject") == subject and paper_no(r) == number
                   and "specimen" not in str(r.get("session") or "").lower()), key=lambda r: (r.get("year") or 0, r["title"]))


def paired(r: dict) -> bool:
    files = r.get("files") or {}
    return bool(files.get("qp") and files.get("ms"))


def parts_of(lib: Library, rid: str, most: int = 10) -> list[dict]:
    out = []
    for i in extract.items_of(lib, rid):
        if i.get("deleted") or i.get("origin") == "generated" or i.get("status") in ("rejected", "excluded"):
            continue
        marks = i.get("marks") or i.get("ms_marks")
        try:
            marks = int(marks)
        except (TypeError, ValueError):
            continue
        if 1 <= marks <= most and str(i.get("text") or "").strip():
            out.append({"marks": marks, "text": " ".join(str(i["text"]).split())[:900],
                        "scheme": " ".join(str(i.get("mark_scheme") or i.get("answer") or "").split())[:500]})
    return out


def _fingerprint(parts: list[dict]) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()[:20]


def read_one(lib: Library, key: str, r: dict, ai) -> list[dict]:
    """The classified parts of one paper, from the store if it was read before and has not changed."""
    subject = PAPERS[key][0]
    parts = parts_of(lib, r["id"], most=40 if subject == "ENG" else 10)     # an English writing task is one long part
    if not parts:
        raise LibraryError(f"{r['title']}: no questions with marks were found in it.")
    mark = _fingerprint(parts)
    have = lib.store.get("blueprint_read", r["id"])
    if have and have.get("fingerprint") == mark:
        return have["parts"]
    out: list[dict] = []
    for start in range(0, len(parts), AT_ONCE):
        batch = parts[start:start + AT_ONCE]
        ask = READER.format(subject=SUBJECTS[subject], strands="; ".join(STRANDS[subject]),
                            thinking={"MATH": TWM, "SCI": ENQUIRY}.get(subject, SKILL),
                            parts="\n\n".join(f"{n}. [{p['marks']} mark{'s' if p['marks'] > 1 else ''}] {p['text']}\nMark scheme: {p['scheme'] or '(not read)'}"
                                              for n, p in enumerate(batch, start=1)))
        got: dict[int, dict] = {}
        for _ in range(2):
            reply = ai("blueprint", [{"role": "user", "content": ask}], subject=subject, file=f"Blueprint: {r['title']}", max_tokens=MAX_TOKENS)
            try:
                rows = extract.parse_reply(reply["text"], need_items=False).get("parts")
            except ValueError:
                continue
            for e in rows if isinstance(rows, list) else []:
                if (isinstance(e, dict) and type(e.get("n")) is int and 1 <= e["n"] <= len(batch)
                        and e.get("strand") in STRANDS[subject] and e.get("level") in LEVELS):
                    got[e["n"]] = e
            if len(got) == len(batch):
                break
        if len(got) < len(batch) * 0.8:
            raise LibraryError(f"{r['title']}: the AI's answer could not be read. Try again, or choose another model.")
        for n, e in got.items():
            out.append({"marks": batch[n - 1]["marks"], "strand": e["strand"], "level": e["level"],
                        "topic": " ".join(str(e.get("topic") or e["strand"]).split())[:60],
                        "thinking": " ".join(str(e.get("thinking") or "").split())[:40], "diagram": e.get("diagram") is True})
    lib.store.write("blueprint_read", r["id"], {"fingerprint": mark, "parts": out, "key": key}, action="read for a blueprint")
    return out


def scale(weights: dict, total: int) -> dict:
    """Whole numbers in proportion to `weights` that add up to `total` (largest remainder)."""
    whole = sum(weights.values())
    if not weights or whole <= 0:
        return {k: 0 for k in weights}
    exact = {k: v * total / whole for k, v in weights.items()}
    out = {k: int(x) for k, x in exact.items()}
    for k in sorted(exact, key=lambda k: (out[k] - exact[k], str(k)))[:total - sum(out.values())]:
        out[k] += 1
    return out


def grid_of(subject: str, papers: list[list[dict]], total: int = TOTAL) -> dict:
    """{strand: {level: marks}}. Every paper counts the same, however completely it was read."""
    share: dict[tuple, float] = {(s, l): 0.0 for s in STRANDS[subject] for l in LEVELS}
    for parts in papers:
        marks = sum(p["marks"] for p in parts)
        for p in parts:
            share[p["strand"], p["level"]] += p["marks"] / marks
    cells = scale(share, total)
    return {s: {l: cells[s, l] for l in LEVELS} for s in STRANDS[subject]}


def test_of(subject: str, papers: list[list[dict]]) -> dict:
    """Rebuild without each paper in turn and see how far off that paper's strands are."""
    if len(papers) < 3:
        return {"tested": 0, "worst": None, "ok": True}
    worst = 0
    for n, held in enumerate(papers):
        guess = grid_of(subject, papers[:n] + papers[n + 1:])
        real = grid_of(subject, [held])
        worst = max(worst, max(abs(sum(guess[s].values()) - sum(real[s].values())) for s in STRANDS[subject]))
    return {"tested": len(papers), "worst": worst, "ok": worst <= CLOSE_ENOUGH}


def build(lib: Library, key: str, ai, process, progress=lambda t: None) -> dict:
    """`process(rid)` splits a paper into questions the usual way, for papers that were never read."""
    if key not in PAPERS:
        raise LibraryError("Choose a paper.")
    every = papers_for(lib, key)
    ready = [r for r in every if paired(r)]
    if not ready:
        raise LibraryError("No question paper with its mark scheme was found for this paper. Add them under Question Papers first.")
    subject, _, minutes, calculator = PAPERS[key]
    read, used, problems = [], [], []
    for n, r in enumerate(ready, start=1):
        head = f"{n} of {len(ready)}: {r['title']}"
        try:
            status = extract.document_status(r, extract.items_of(lib, r["id"]))
            if status in ("not_processed", "failed"):
                progress(f"{head}. Splitting it into questions")
                process(r["id"])
            progress(f"{head}. Reading what each question tests")
            read.append(read_one(lib, key, lib.require(r["id"]), ai))
            used.append(r["title"])
        except LibraryError as exc:
            problems.append(str(exc))
    if not read:
        raise LibraryError(problems[0])
    grid = grid_of(subject, read)
    sizes: Counter = Counter()
    topics: dict[str, Counter] = {s: Counter() for s in STRANDS[subject]}
    thinking: dict[str, Counter] = {s: Counter() for s in STRANDS[subject]}
    diagrams = total_parts = 0
    for parts in read:
        for p in parts:
            sizes[min(p["marks"], 5)] += 1
            topics[p["strand"]][p["topic"]] += p["marks"]
            if p["thinking"]:
                thinking[p["strand"]][p["thinking"]] += p["marks"]
            diagrams += p["diagram"]
            total_parts += 1
    old = lib.store.get("blueprint", key) or {}
    test = test_of(subject, read)
    bp = {"key": key, "subject": subject, "grid": grid, "from_papers": grid, "test": test,
          "papers": used, "problems": problems[:8], "unpaired": [r["title"] for r in every if not paired(r)],
          "sizes": {str(k): v for k, v in sorted(sizes.items())},
          "topics": {s: [{"name": t, "weight": w} for t, w in c.most_common(25)] for s, c in topics.items()},
          "thinking": {s: [t for t, _ in c.most_common(4)] for s, c in thinking.items()},
          "diagrams": round(diagrams / max(1, total_parts), 2),
          "minutes": minutes, "calculator": calculator, "credits": old.get("credits") or START_CREDITS, "deleted": False}
    lib.store.write("blueprint", key, bp, action="blueprint built")
    return bp


def set_cell(lib: Library, key: str, strand: str, level: str, marks) -> dict:
    """Change one number. The other cells give or take the difference in proportion, so the paper stays at 50."""
    bp = lib.store.get("blueprint", key)
    if not bp:
        raise LibraryError("Build this blueprint first.")
    try:
        marks = int(marks)
    except (TypeError, ValueError):
        raise LibraryError("Type a whole number of marks.") from None
    grid = {s: dict(row) for s, row in bp["grid"].items()}
    if strand not in grid or level not in LEVELS or not 0 <= marks <= TOTAL:
        raise LibraryError(f"Type a number of marks from 0 to {TOTAL}.")
    rest = {(s, l): v for s, row in grid.items() for l, v in row.items() if (s, l) != (strand, level)}
    if not sum(rest.values()):
        rest = {k: 1 for k in rest}
    for (s, l), v in scale(rest, TOTAL - marks).items():
        grid[s][l] = v
    grid[strand][level] = marks
    return lib.store.write("blueprint", key, {"grid": grid}, action="blueprint changed")


def reset(lib: Library, key: str) -> dict:
    bp = lib.store.get("blueprint", key)
    if not bp:
        raise LibraryError("Build this blueprint first.")
    return lib.store.write("blueprint", key, {"grid": bp["from_papers"]}, action="blueprint reset")


def set_credits(lib: Library, key: str, credits) -> None:
    try:
        credits = int(credits)
    except (TypeError, ValueError):
        raise LibraryError("Type a whole number of credits.") from None
    if not 1 <= credits <= 5000:
        raise LibraryError("Type a number of credits from 1 to 5000.")
    if not lib.store.get("blueprint", key):
        raise LibraryError("Build this blueprint first.")
    lib.store.write("blueprint", key, {"credits": credits}, action="credits to start changed")


def to_publish(lib: Library) -> dict:
    """What the learner's app reads."""
    traps: dict[str, list] = {}
    for v in villains.all_villains(lib):
        if v.get("status") == "kept":
            traps.setdefault(v["subject"], []).append((len(v.get("lines") or []), {"topic": v["topic"], "trap": v["trap"]}))
    out = []
    for key, (subject, number, minutes, calculator) in PAPERS.items():
        bp = lib.store.get("blueprint", key)
        if not bp or bp.get("deleted"):
            continue
        common = [t for _, t in sorted(traps.get(subject, []), key=lambda x: (-x[0], x[1]["trap"]))[:40]]
        out.append({"key": key, "subject": subject, "paper": number, "minutes": minutes, "calculator": calculator, "marks": TOTAL,
                    "credits": bp["credits"], "grid": bp["grid"], "sizes": bp["sizes"], "topics": bp["topics"],
                    "thinking": bp["thinking"], "diagrams": bp["diagrams"], "traps": common})
    return {"blueprints": out}


def screen(lib: Library) -> dict:
    out = []
    for key, (subject, number, minutes, calculator) in PAPERS.items():
        every = papers_for(lib, key)
        bp = lib.store.get("blueprint", key)
        out.append({"key": key, "name": f"{SUBJECTS[subject]} Paper {number}", "found": len(every),
                    "paired": sum(paired(r) for r in every), "unpaired": [r["title"] for r in every if not paired(r)],
                    "blueprint": {k: bp.get(k) for k in ("grid", "from_papers", "test", "papers", "problems", "credits")} if bp else None})
    return {"papers": out, "levels": LEVELS}
