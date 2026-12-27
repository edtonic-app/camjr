"""How prepared a learner is (0.40.0): a fixed calculation on marked answers. Nothing is "finished" or "mastered".

The AI says whether each answer was complete, part there or not yet, and the Bloom level of the question. There are
no marks or scores (owner, 27 Dec 2026).

Five levels per topic: Recall (remember), Explain (understand), Use (apply), Work it out (analyse, evaluate) and
Make my own (create).
A level is reached with 3 complete answers without help (a Create task is long, so one is enough). It reads
"Check again" when the last 2 answers without help at that level were not complete. Reached on one day only =
"early". A complete answer at a higher level also counts for the levels below it. The same question counts once.
"""
from __future__ import annotations

from datetime import date, datetime

from app.core import scoring
from app.db.connection import Database

COLUMNS = ("recall", "explain", "use", "work", "make")
NAMES = {"recall": "Recall", "explain": "Explain", "use": "Use", "work": "Work it out", "make": "Make my own"}
KIND = {"remember": "recall", "understand": "explain", "apply": "use", "analyse": "work", "evaluate": "work",
        "create": "make"}
HELP = {"independent": 1.0, "nudge": 0.7, "scaffold": 0.4, "worked_step": 0.2, "worked_solution": 0.0}
RULES = {"level_min": 3, "level_pass": 70, "level_keep": 60, "level_half_days": 90}     # set in Studio

# what a topic as a whole can read, weakest first
ORDER = ("new", "begun", "working", "again", "basic", "use", "strong")
WORD = {"new": "Not tried", "begun": "Just begun", "working": "Working on it", "again": "Check again",
        "basic": "Can recall or explain", "use": "Can use it", "strong": "Can work it out"}
MEANING = {"new": "No question on this yet.",
           "begun": "Fewer than {min} answers so far, so it is too soon to say.",
           "working": "Not there yet. That is normal.",
           "again": "You had this before. A few questions will show if you still do.",
           "basic": "You can remember it or say what it means, without help.",
           "use": "You can solve problems with it, without help.",
           "strong": "You can work out new or harder problems with it, without help."}


def kind_of(row: dict) -> str:
    return KIND.get(row.get("bloom_level") or row.get("proposed_bloom") or "", "use")


def _day(row: dict) -> date | None:
    try:
        d = datetime.fromisoformat(str(row.get("session_date") or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return (d.astimezone() if d.tzinfo else d).date()


def _complete(row: dict) -> bool:
    return (row.get("awarded") or 0) >= 1


def _enough_help_free(row: dict) -> bool:
    """A complete answer at a higher level counts below it when it needed no more than a nudge."""
    return _complete(row) and HELP.get(row.get("support_level") or "", 0.4) >= 0.7


def first_tries(rows: list[dict]) -> list[dict]:
    """Marked rows, oldest first, each question once."""
    out, seen = [], set()
    ordered = sorted(rows, key=lambda r: (str(r.get("session_date") or ""), r.get("evidence_id") or 0))
    for r in ordered:
        if (r.get("available") or 0) <= 0:
            continue
        text = r.get("question_key") or r.get("question_text") or r.get("generated_text") or r.get("task_instructions")
        if text and r.get("qid"):
            if r["qid"] in seen:
                continue
            seen.add(r["qid"])
        out.append(r)
    return out


def level_state(rows: list[dict], today: date | None = None, rules: dict | None = None,
                level: str = "") -> dict:
    """`rows`: the records that count for one level, oldest first. {state, answers, alone, good}.
    good counts the complete answers without help. state: new | begun | working | early | reached | again."""
    rules = {**RULES, **(rules or {})}
    need = 1 if level == "make" else rules["level_min"]
    reached, days, alone, good, last = False, set(), 0, 0, []
    for r in rows:
        if r.get("support_level") != "independent":
            continue
        alone += 1
        last = (last + [_complete(r)])[-2:]
        if _complete(r):
            good += 1
            days.add(_day(r) or today or date.today())
        slipped = last == [False, False]
        if good >= need and not slipped:
            reached = True
        elif slipped:
            reached = False
    if not rows:
        state = "new"
    elif reached:
        state = "reached" if len(days) >= 2 else "early"
    elif good >= need:
        state = "again"
    elif len(rows) < need:
        state = "begun"
    else:
        state = "working"
    return {"state": state, "answers": len(rows), "alone": alone, "good": good}


def topic_state(rows: list[dict], today: date | None = None, rules: dict | None = None) -> dict:
    """One topic: {state, early, tried, levels: {recall: {...}, ...}}."""
    rules = {**RULES, **(rules or {})}
    rows = first_tries(rows)
    levels = {}
    for i, level in enumerate(COLUMNS):
        own = [r for r in rows if kind_of(r) == level]
        above = [r for r in rows if COLUMNS.index(kind_of(r)) > i and _enough_help_free(r)]
        mine = [r for r in rows if r in own or r in above]
        levels[level] = level_state(mine, today, rules, level)
    state, early = "new", False
    if rows:
        have = [k for k in COLUMNS if levels[k]["state"] in ("reached", "early")]
        top = None
        for k in have:
            if all(levels[b]["state"] not in ("working", "again") for b in COLUMNS[:COLUMNS.index(k)]):
                top = k
        if any(levels[k]["state"] == "again" for k in COLUMNS):
            state = "again"
        elif top:
            state = {"recall": "basic", "explain": "basic", "use": "use", "work": "strong", "make": "strong"}[top]
            early = levels[top]["state"] == "early"
        elif any(levels[k]["state"] == "working" for k in COLUMNS):
            state = "working"
        else:
            state = "begun"
    return {"state": state, "early": early, "tried": len(rows), "levels": levels}


def cells(db: Database, today: date | None = None, rules: dict | None = None) -> dict[int, dict]:
    """{lo_id: topic_state} for every objective with a record."""
    by_lo: dict[int, list] = {}
    for subject in scoring.TABLES:
        for r in scoring.evidence_rows(db, subject):
            if r["review_status"] == "accepted" and r.get("lo_id") is not None:
                by_lo.setdefault(r["lo_id"], []).append(r)
    return {lo_id: topic_state(rows, today, rules) for lo_id, rows in by_lo.items()}


def best(cell: dict) -> str:
    """One word for a topic."""
    return cell.get("state", "new")
