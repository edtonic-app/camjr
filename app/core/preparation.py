"""How prepared a learner is (0.40.0): a fixed calculation on marked answers. Nothing is "finished" or "mastered".

The AI supplies the marks and the Bloom level of each question; everything below is plain arithmetic, so the same
records always give the same result.

Five levels per topic: Recall (remember), Explain (understand), Use (apply), Work it out (analyse, evaluate) and
Make my own (create). A Create task is long, so one answer is enough to judge it.
For one level:  value = share of marks x help factor;  weight = 0.5 ^ (days old / half life)
                score = (sum(weight x value) + 1) / (sum(weight) + 2)
The level is reached with enough answers without help and score >= pass; it is kept until the score falls below keep,
and then reads "Check again". Reached on one day only = "early". A success at a higher level also counts for the
levels below it. The same question counts once (its first try).
"""
from __future__ import annotations

from datetime import date, datetime

from app.core import scoring
from app.db.connection import Database

COLUMNS = ("recall", "explain", "use", "work", "make")
CREATE_PASS = 65      # one full-mark answer without help scores 2/3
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


def _value(row: dict) -> float:
    share = min(1.0, max(0.0, (row.get("awarded") or 0) / row["available"]))
    return share * HELP.get(row.get("support_level") or "", 0.4)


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


def score(rows: list[dict], on: date, half_days: int) -> float:
    total = weight = 0.0
    for r in rows:
        day = _day(r)
        w = 0.5 ** (max(0, (on - day).days) / half_days) if day else 0.5
        total += w * _value(r)
        weight += w
    return (total + 1) / (weight + 2)


def level_state(rows: list[dict], today: date | None = None, rules: dict | None = None,
                level: str = "") -> dict:
    """`rows`: the records that count for one level, oldest first. {state, answers, alone, score}.
    good counts the answers without help that earned the marks. state: new | begun | working | early | reached | again."""
    rules = {**RULES, **(rules or {})}
    today = today or date.today()
    need, passed, keep = rules["level_min"], rules["level_pass"] / 100, rules["level_keep"] / 100
    half = max(1, rules["level_half_days"])
    if level == "make":
        need, passed = 1, min(passed, CREATE_PASS / 100)
        keep = min(keep, passed)
    reached, days, alone, good, so_far = False, set(), 0, 0, []
    for r in rows:                                  # replayed in order, so "kept until" is the same every time
        so_far.append(r)
        day = _day(r) or today
        if r.get("support_level") == "independent":
            alone += 1
        now = score(so_far, day, half)
        if r.get("support_level") == "independent" and _value(r) >= keep:
            good += 1
            days.add(day)
        if alone >= need and now >= passed:
            reached = True
        elif now < keep:
            reached = False
    now = score(so_far, today, half) if so_far else 0.5
    had = reached
    if reached and now < keep:
        reached = False
    if not so_far:
        state = "new"
    elif reached:
        state = "reached" if len(days) >= 2 else "early"
    elif had or (so_far and alone >= need and _was_reached(so_far, need, passed, half)):
        state = "again"
    elif len(so_far) < need:
        state = "begun"
    else:
        state = "working"
    return {"state": state, "answers": len(so_far), "alone": alone, "good": good, "score": round(now, 2)}


def _was_reached(rows: list[dict], need: int, passed: float, half: int) -> bool:
    for i in range(need, len(rows) + 1):
        part = rows[:i]
        if sum(r.get("support_level") == "independent" for r in part) >= need \
                and score(part, _day(part[-1]) or date.today(), half) >= passed:
            return True
    return False


def topic_state(rows: list[dict], today: date | None = None, rules: dict | None = None) -> dict:
    """One topic: {state, early, tried, levels: {recall: {...}, ...}}."""
    rules = {**RULES, **(rules or {})}
    rows = first_tries(rows)
    levels = {}
    for i, level in enumerate(COLUMNS):
        own = [r for r in rows if kind_of(r) == level]
        above = [r for r in rows if COLUMNS.index(kind_of(r)) > i and _value(r) >= rules["level_pass"] / 100]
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
