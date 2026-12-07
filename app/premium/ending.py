"""What the student sees when a lesson ends (0.24.0): saving, the summary, or "results pending". The student never
sees the report or is asked to fix it."""
from __future__ import annotations

from app.core import sessions
from app.logging_setup import get_logger

STEPS = ("Your tutor is writing up the lesson", "Checking your results", "Getting your summary ready")


def saving(step: int = 0) -> dict:
    return {"kind": "saving", "title": "Saving your lesson\u2026", "steps": list(STEPS), "step": step,
            "note": "Nothing to do. This happens by itself."}


def done(summary: dict, topic: str) -> dict:
    marked = [o for o in summary.get("objectives") or [] if o.get("available")]
    got, out_of = sum(o["awarded"] for o in marked), sum(o["available"] for o in marked)
    waiting = sum(o.get("pending") or 0 for o in summary.get("objectives") or [])
    parts = []
    if summary.get("minutes"):
        parts.append(f"{summary['minutes']} minutes")
    note = ""
    if waiting:
        note = f"{waiting} answer(s) are waiting to be checked and don't count yet."
    return {"kind": "done", "title": ("Nice work." if out_of and got / out_of >= 0.6 else "Lesson done."),
            "topic": topic, "score": f"{got:g} / {out_of:g}" if out_of else "",
            "meta": " \u00b7 ".join((["marks"] if out_of else []) + parts),
            "good": str(summary.get("strengths") or ""), "practise": str(summary.get("gaps") or ""), "note": note,
            "buttons": [{"id": "again", "label": "Start another lesson", "primary": True},
                        {"id": "home", "label": "Back to Home"}]}


def pending(held: bool) -> dict:
    note = ("Your results aren't ready yet. They won't count until they've been checked. You don't need to do anything."
            if held else "Your results aren't ready yet and nothing has been counted. You'll find this lesson on Home.")
    return {"kind": "pending", "title": "Your lesson is saved.", "note": note,
            "buttons": [{"id": "home", "label": "Back to Home", "primary": True}]}


def failed(why: str) -> dict:
    return {"kind": "error", "title": "Your lesson is saved.", "note": f"I couldn't finish it just now. {why}",
            "buttons": [{"id": "retry", "label": "Try again", "primary": True},
                        {"id": "back", "label": "Back to the lesson"}, {"id": "home", "label": "Back to Home"}]}


def hold(db, session_id: int, res) -> bool:
    """A report the tutor could not get right: keep the usable parts for review (they don't count) and note why.
    False when nothing could be filed, so the session stays open."""
    problems = [f"{i.path or 'report'}: {i.message}" for i in (res.validation.errors if res.validation else [])]
    get_logger().warning("Lesson report not accepted for session %s: %s %s", session_id, res.message, problems[:12])
    if res.belongs_to is not None:
        return False
    try:
        sessions.accept_provisional(db, session_id)
    except Exception as exc:  # noqa: BLE001 - the session stays open and nothing is lost
        get_logger().warning("The report of session %s could not be filed: %r", session_id, exc)
        return False
    return True
