"""0.44.0 - Power Up's next session: about 30 minutes, filled by what matters most, and the progress meter.

Mix-ups come first, then a little of the other kinds; with no mix-ups the others fill the time. Nothing is stored:
the plan is worked out from the open mistakes each time, so whatever was not finished simply comes back.
"""
from __future__ import annotations

from datetime import date

from app.core import mistakes, scoring
from app.db.connection import Database

BUDGET = 30                                          # minutes in a session
SPRINKLE = 10                                        # of which the other kinds get up to about this, beside mix-ups
MINUTES = {"spotted": 10, "checked": 8, "training": 8, "nearly": 5}      # estimates, never a timer
QUESTIONS = {"spotted": 4, "checked": 3, "training": 3, "nearly": 2}

# how far a mistake has got, for the meter
_PROGRESS = (0.1, 0.25, 0.45, 0.65, 0.8, 1.0)
_SCOPE = {"method": ("MATH", "SCI"), "reading": ("MATH", "ENG", "SCI"), "calculation": ("MATH",), "writing": ("ENG",)}
_SHORT = {"MATH": "Maths", "ENG": "English", "SCI": "Science"}


def build(items: list[dict], today: str | None = None) -> list[dict]:
    """The mistakes for the next session, in the order they will be done."""
    today = today or date.today().isoformat()
    due = [m for m in mistakes.queue(items, today) if mistakes.is_due(m, today)]
    main = [m for m in due if m["kind"] == "misconception"]
    rest = [m for m in due if m["kind"] != "misconception"]
    sprinkle, spent = [], 0
    if main:                                          # one of each other kind, while there is room for it
        for m in rest:
            cost = MINUTES[m["stage"]]
            if m["kind"] not in {s["kind"] for s in sprinkle} and (not sprinkle or spent + cost <= SPRINKLE):
                sprinkle.append(m)
                spent += cost
    chosen: list[dict] = []
    used = 0
    for m in main:
        cost = MINUTES[m["stage"]]
        if not chosen or used + cost <= BUDGET - spent:
            chosen.append(m)
            used += cost
    for m in sprinkle + main + rest:
        if m not in chosen and (not chosen or used + MINUTES[m["stage"]] <= BUDGET):
            chosen.append(m)
            used += MINUTES[m["stage"]]
    return sorted(chosen, key=due.index)


def why_empty(items: list[dict], answers: int, today: str | None = None) -> dict | None:
    """When there is no session to give: which of the three reasons it is."""
    today = today or date.today().isoformat()
    open_ = [m for m in items if m["stage"] != "cracked"]
    if any(mistakes.is_due(m, today) for m in open_):
        return None
    if open_:
        dates = [d for d in (mistakes.check_due(m) for m in open_) if d and d > today]
        return {"key": "waiting", "date": min(dates) if dates else ""}
    if not items and not answers:
        return {"key": "unchecked", "date": ""}
    return {"key": "clear", "date": ""}


def number(settings, today: str | None = None) -> int:
    """Which session plan of the day this is: 1, then 2 after the first is completed, and so on."""
    kept = settings.get("power_sessions") or {}
    return (int(kept.get("done", 0)) if kept.get("day") == (today or date.today().isoformat()) else 0) + 1


def completed(settings, today: str | None = None) -> None:
    today = today or date.today().isoformat()
    settings.set("power_sessions", {"day": today, "done": number(settings, today)})


def answers_by_subject(db: Database) -> dict[str, int]:
    return {code: sum(1 for r in scoring.evidence_rows(db, code) if r["review_status"] == "accepted")
            for code in _SHORT}


def meter(items: list[dict], subject_of: dict[int, str], answers: dict[str, int]) -> list[dict]:
    """One bar for each kind of mistake. A kind with nothing on record is never shown as healthy: its bar is empty and
    says whether anything has been checked. `subject_of` maps error_id to the subject code."""
    out = []
    for key, words in mistakes.KINDS.items():
        mine = [m for m in items if m["kind"] == key]
        open_ = sum(1 for m in mine if m["stage"] != "cracked")
        if key == "unsure" and not open_:
            continue
        codes = [c for c in _SHORT if any(subject_of.get(m["error_id"]) == c for m in mine)]
        usual = _SCOPE.get(key, ())
        scope = [c for c in _SHORT if c in usual or c in codes]
        if mine:
            share = sum(_PROGRESS[mistakes.journey(m)] for m in mine) / len(mine)
            word = ("All cracked" if not open_ else "Needs work" if share < 0.34
                    else "Working on it" if share < 0.67 else "Nearly there")
            bar = max(1, round(share * 10))
        else:
            # writing slips were not recorded before 0.44.0, so past answers say nothing about them
            checked = key != "writing" and any(answers.get(c) for c in (scope or _SHORT))
            word, bar = ("None found yet" if checked else "Not checked yet"), None
        out.append({"key": key, **words, "scope": " · ".join(_SHORT[c] for c in scope) or "All subjects",
                    "word": word, "bar": bar, "open": open_})
    return out
