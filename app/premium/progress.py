"""Update my progress (0.39.0): a checked report on the answers not yet counted, while the lesson stays open.

A session takes one accepted report. So an update gives the open session its report (it becomes a finished record in
Session history) and the lesson carries on in a new session that holds the same chat. The learner sees one lesson.
The tutor is asked to report only the messages after the last update (LessonChat.window).
"""
from __future__ import annotations

from app.config import Settings
from app.core import preparation, sessions
from app.db.connection import Database
from app.premium import ending, notebook
from app.premium.lesson import LessonChat, LessonError, strip_reports

# the owner changes these in Studio > Premium settings
RULES = {"suggest": 5, "auto": 15, **preparation.RULES}
AUTO_LEAST = 3           # an automatic update leaves smaller lessons for later


def rules(settings: Settings) -> dict:
    """As the server last said; auto 0 = never by itself."""
    got = settings.get("progress_rules")
    got = got if isinstance(got, dict) else {}
    return {k: got[k] if isinstance(got.get(k), int) and got[k] >= 0 else v for k, v in RULES.items()}


def keep_rules(settings: Settings, got) -> None:
    if isinstance(got, dict) and got and got != settings.get("progress_rules"):
        settings.set("progress_rules", got)


def new_answers(db: Database, session_id: int) -> int:
    """Tries at questions that no report has counted yet."""
    d = sessions.get_draft(db, session_id)
    chat = sessions.kept_chat(db, session_id)
    if not d or not chat:
        return 0
    chat = strip_reports(chat)
    n, board_has_question = 0, False
    for i, m in enumerate(chat):
        if m["role"] == "assistant":
            board_has_question = board_has_question or bool(notebook.parse(m["content"])["blocks"])
            continue
        if i < reported(db, session_id) or not board_has_question or not notebook.is_answer(m["content"]):
            continue
        after = chat[i + 1]["content"] if i + 1 < len(chat) else ""
        n += notebook.parse(after).get("heard") != "other"      # a question or "why?" is not an answer
    return n


def reported(db: Database, session_id: int) -> int:
    """How many messages of the kept chat are already counted."""
    import json
    d = sessions.get_draft(db, session_id)
    try:
        return int(json.loads(d["state_json"]).get("reported") or 0)
    except (TypeError, ValueError, AttributeError, KeyError):
        return 0


def waiting(db: Database) -> list[dict]:
    """Open lessons with answers to count: [{session_id, new_answers}], most answers first."""
    out = [{"session_id": s["session_id"], "new_answers": new_answers(db, s["session_id"])}
           for s in sessions.unfinished_sessions(db)]
    return sorted((w for w in out if w["new_answers"]), key=lambda w: -w["new_answers"])


def carry_on(db: Database, old_id: int, chat: list[dict], level: str, marks: dict) -> int:
    """The new open session that the lesson continues in."""
    s = sessions.get_session(db, old_id)
    import json
    new_id = sessions.create_session(
        db, s["subject_code"], s["session_type"], [o["lo_id"] for o in s["objectives"]], s["provider"], s["plan"],
        json.loads(s["english_spec_json"]) if s.get("english_spec_json") else None,
        s.get("selection_reason") or "", bool(s.get("recommended")))
    if s.get("power_error_id"):
        db.student.execute("UPDATE learning_sessions SET power_error_id=? WHERE session_id=?",
                           (s["power_error_id"], new_id))
    sessions.save_draft(db, new_id, {"chat": chat, "level": level, "lesson": True, "marks": marks,
                                     "reported": len(chat)})
    sessions.mark_started(db, new_id)
    sessions.note_lesson_brief(db, new_id)
    return new_id


def update(chat: LessonChat, net=None) -> int:
    """Counts the new answers of an open lesson. Returns the session the lesson continues in.
    Raises LessonError (or the client's PremiumError) when nothing could be counted; nothing is lost then."""
    db = chat.db
    if not new_answers(db, chat.session_id):
        raise LessonError("Nothing new to check yet. Answer a question first.")
    chat.updating = True
    try:
        base = strip_reports(chat.messages)
        res = chat.finish(net)
        if not res.accepted and not res.already and not ending.hold(db, chat.session_id, res):
            raise LessonError("Your progress could not be updated this time. Nothing was lost.")
        if res.accepted:            # an update is not a part-done lesson: the lesson carries on
            db.student.execute("UPDATE learning_sessions SET status='completed' WHERE session_id=? AND status='partial'",
                               (chat.session_id,))
    finally:
        chat.updating = False
    return carry_on(db, chat.session_id, base, chat.level, chat.marks)
