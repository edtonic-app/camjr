"""What the student sees when a lesson ends (0.24.0): saving, the summary, or "results pending". The student never
sees the report or is asked to fix it."""
from __future__ import annotations

import re

from app.core import mistakes, sessions
from app.logging_setup import get_logger

STEPS = ("Your tutor is writing up the lesson", "Checking your results", "Getting your summary ready")


def opening(step: int, topic: str, new: bool = True) -> dict:
    """What is happening while a lesson opens (0.31.0). The lesson itself is shown only when it is ready."""
    steps = ["Opening your lesson", "Connecting to CamJr",
             "Your tutor is preparing the first question" if new else "Bringing back where you were"]
    return {"title": "Getting your lesson ready\u2026", "topic": topic, "steps": steps, "step": step,
            "note": "The first question can take a little while." if new else ""}


def saving(step: int = 0) -> dict:
    return {"kind": "saving", "title": "Saving your lesson\u2026", "steps": list(STEPS), "step": step,
            "note": "Nothing to do. This happens by itself."}


def _for_student(text) -> str:
    """The tutor's words to the student, without internal labels such as (T2) or (9Rv.03)."""
    return re.sub(r"\s*\((?:[TQP]\d+|\d[A-Z][a-z]?\.\d+)(?:,\s*(?:[TQP]\d+|\d[A-Z][a-z]?\.\d+))*\)", "", str(text or "")).strip()


def done(summary: dict, topic: str) -> dict:
    marked = [o for o in summary.get("objectives") or [] if o.get("available")]
    got, out_of = sum(o["awarded"] for o in marked), sum(o["available"] for o in marked)
    waiting = sum(o.get("pending") or 0 for o in summary.get("objectives") or [])
    parts = []
    if summary.get("minutes"):
        parts.append(f"{summary['minutes']} minutes")
    note = ""
    if waiting:
        note = ("One answer couldn't be marked, so it doesn't count." if waiting == 1 else
                f"{waiting} answers couldn't be marked, so they don't count.")
    return {"kind": "done", "title": ("Nice work." if out_of and got / out_of >= 0.6 else "Lesson done."),
            "topic": topic, "score": f"{got:g} / {out_of:g}" if out_of else "",
            "meta": " \u00b7 ".join((["marks"] if out_of else []) + parts),
            "good": _for_student(summary.get("student_well")), "practise": _for_student(summary.get("student_next")),
            "note": note,   # never "strengths"/"gaps": those are notes about the student, for the adult
            "buttons": [{"id": "again", "label": "Start another lesson", "primary": True},
                        {"id": "home", "label": "Back to Home"}]}


def power_up(m: dict | None, topic: str) -> dict:
    """The end of a Power Up session: where the mistake stands now. No marks."""
    cracked = bool(m) and m["stage"] == "cracked"
    return {"kind": "done", "title": "Cracked it!" if cracked else "Nice work.", "topic": topic, "score": "",
            "meta": "", "good": mistakes.next_step(m) if m else "", "practise": "", "note": "",
            "buttons": [{"id": "home", "label": "Back to Power Up", "primary": True}]}


def next_part(parts: list[str], at: int, then: int) -> dict:
    """Power Up: one part is done, and the next one opens by itself."""
    return {"kind": "move", "title": f"Part {at + 1} of {len(parts)} done", "steps": parts, "step": then,
            "note": "The next part opens by itself."}


def session_over(number: int | None, parts: list[str]) -> dict:
    """Power Up: the last part is done. Shown for a moment, then back to Power Up."""
    return {"kind": "over", "title": f"Session plan {number} done" if number else "Done",
            "steps": parts, "step": len(parts), "note": "Exiting this Power Up session. Taking you to Power Up."}


def pending(held: bool) -> dict:
    note = ("I couldn't mark this lesson, so it hasn't counted yet." if held else
            "I couldn't mark this lesson, so nothing has been counted. You'll find it on Home.")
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
