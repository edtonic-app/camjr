"""The learner's session plan, set in Settings (0.28.0). It used to be edited on a Plan step before every lesson.

One plan per subject and lesson type is kept in the settings, and only what the learner chose: the order, the
minutes and which activities are left out. Titles and purposes always come from the built-in plans, so a later change
of wording reaches saved plans too. A new activity not in a saved plan is added at its usual place.
"""
from __future__ import annotations

from app.core.prompts import default_plan

KEY = "session_plans"
DEFAULT_SUBJECT, DEFAULT_TYPE = "MATH", "practice"     # the one shown first in Settings


def get_plan(settings, subject: str, session_type: str) -> list[dict]:
    """The plan a new lesson uses: the built-in one with the learner's choices on top."""
    base = default_plan(subject, session_type)
    saved = ((settings.get(KEY) or {}).get(f"{subject}/{session_type}")) or []
    by_id = {a["id"]: a for a in base}
    out = []
    for choice in saved:
        a = by_id.pop(choice.get("id"), None)
        if a is not None:
            a["minutes"] = _minutes(choice.get("minutes"), a["minutes"])
            a["skip"] = bool(choice.get("skip"))
            out.append(a)
    for i, a in enumerate(base):
        if a["id"] in by_id:
            out.insert(min(i, len(out)), a)
    return _closing_last(out, base)


def _closing_last(rows: list[dict], base: list[dict]) -> list[dict]:
    """The software's own step ("Close and report") is not the learner's to move, shorten or leave out: it always
    runs last, with its usual time."""
    usual = {a["id"]: a for a in base}
    mine = [a for a in rows if not a.get("fixed")]
    closing = [dict(usual[a["id"]]) for a in rows if a.get("fixed") and a["id"] in usual]
    return mine + closing


def save_plan(settings, subject: str, session_type: str, rows: list[dict]) -> list[dict]:
    """Keep the order, minutes and ticks. At least one activity must stay ticked."""
    known = {a["id"]: a for a in default_plan(subject, session_type)}
    keep = [{"id": r["id"], "minutes": _minutes(r.get("minutes"), known[r["id"]]["minutes"]),
             "skip": bool(r.get("skip"))} for r in rows if r.get("id") in known and not known[r["id"]].get("fixed")]
    if not any(not r["skip"] for r in keep):
        raise ValueError("Keep at least one activity ticked.")
    plans = dict(settings.get(KEY) or {})
    plans[f"{subject}/{session_type}"] = keep
    settings.set(KEY, plans)
    return get_plan(settings, subject, session_type)


def _minutes(value, fallback: int) -> int:
    try:
        return max(1, min(90, int(value)))
    except (TypeError, ValueError):
        return fallback
