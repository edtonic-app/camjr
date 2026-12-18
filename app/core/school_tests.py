"""0.64.0: the learner's own school tests, entered on the Home calendar.

Kept in this computer's settings only: nothing goes to the server and no AI is used. A test stays until the
day after its date. Up to three at a time, one a day.
"""
from __future__ import annotations

from datetime import date

KEY = "school_tests"
MAX = 3
SUBJECTS = ("MATH", "ENG", "SCI")
REMIND = ("before", "morning", "both", "none")


def _one(item, today: date) -> dict | None:
    if not isinstance(item, dict):
        return None
    try:
        day = date.fromisoformat(str(item.get("date")))
    except ValueError:
        return None
    if day < today or item.get("subject") not in SUBJECTS:
        return None
    units = [str(u)[:60] for u in (item.get("units") or []) if str(u).strip()][:12]
    remind = item.get("remind") if item.get("remind") in REMIND else "before"
    return {"date": day.isoformat(), "subject": item["subject"], "units": units, "remind": remind}


def clean(items, today: date | None = None) -> list[dict]:
    """Valid, not yet past, one per day, soonest first, at most MAX."""
    today = today or date.today()
    by_day: dict[str, dict] = {}
    for item in items if isinstance(items, list) else []:
        one = _one(item, today)
        if one:
            by_day[one["date"]] = one
    return sorted(by_day.values(), key=lambda t: t["date"])[:MAX]


def load(settings, today: date | None = None) -> list[dict]:
    return clean(settings.get(KEY, []), today)


def save(settings, items, today: date | None = None) -> list[dict]:
    kept = clean(items, today)
    settings.set(KEY, kept)
    return kept
