"""0.32.1: count the lessons that were left out of progress.

From 0.18.0 to 0.32.0 a lesson inside CamJr kept no record of its brief, so the report check stored every question the
tutor wrote as not counting. The reports are all here, so the same checks (sessions.generated_counts) are applied to
them now. Only rows nobody has reviewed or flagged are touched, marks are never changed, and a backup is made first.
Safe to run at every start: once counted, a row is not looked at again.
"""
from __future__ import annotations

import json

from app.config import Paths, Settings
from app.core import backup, curriculum, scoring, sessions
from app.db.connection import Database
from app.premium.lesson import LESSON_PROVIDER, lesson_mode


def missed(db: Database) -> list[tuple[str, int, int]]:
    """(evidence table, evidence_id, lo_id) of every answer that should have counted."""
    out = []
    reports = db.student.execute(
        "SELECT s.session_id, s.prompt_template_version AS template, a.canonical_json, sub.subject_code "
        "FROM learning_sessions s JOIN accepted_reports a ON a.session_id=s.session_id "
        "JOIN subjects sub ON sub.subject_id=s.subject_id "
        "WHERE s.provider=? AND a.acceptance_route='validated' "
        "AND NOT EXISTS (SELECT 1 FROM session_prompts p WHERE p.session_id=s.session_id)", (LESSON_PROVIDER,)).fetchall()
    for r in reports:
        if sessions._template_no({"template_version": r["template"]}) < 2:
            continue
        table = scoring.TABLES[r["subject_code"]]
        for it in json.loads(r["canonical_json"]).get("items") or []:
            if it.get("_had_errors") or not sessions.generated_counts(it, []):
                continue
            extra = " AND product_rules_applied IS NULL" if r["subject_code"] == "MATH" else ""   # those go to review
            for e in db.student.execute(
                    f"SELECT evidence_id, lo_id FROM {table} WHERE session_id=? AND report_item_id=? AND is_current=1 "
                    f"AND version_no=1 AND item_authoritative=0 AND uncertain=0 AND review_status='accepted' "
                    f"AND flags_json IS NULL{extra}", (r["session_id"], it.get("item_id"))):
                out.append((table, e["evidence_id"], e["lo_id"]))
    return out


def undo_zero_rules(db: Database, paths: Paths, settings: Settings) -> int:
    """0.69.0: the rules that scored a right answer 0 (no working, or a unit slip) are gone (owner, 27 Dec 2026).
    Answers they zeroed get back what the tutor gave. A hand-corrected answer is left alone. Safe at every start."""
    rows = db.student.execute(
        "SELECT evidence_id, lo_id, review_status, flags_json FROM math_evidence "
        "WHERE product_rules_applied IS NOT NULL AND is_current=1 AND version_no=1").fetchall()
    if not rows:
        return 0
    backup.create_backup(db, paths, settings, "pre-recount")
    student = curriculum.get_student(db)
    with db.tx(db.student):
        for r in rows:
            flags = json.loads(r["flags_json"] or "[]")
            left = [f for f in flags if not f.startswith("product rule applied")]
            status = "accepted" if r["review_status"] == "pending_review" and flags and not left else r["review_status"]
            db.student.execute(
                "UPDATE math_evidence SET accepted_marks_awarded=ai_marks_awarded, product_rules_applied=NULL, "
                "flags_json=?, review_status=? WHERE evidence_id=?",
                (json.dumps(left) if left else None, status, r["evidence_id"]))
        for lo_id in {r["lo_id"] for r in rows if r["lo_id"]}:
            scoring.recompute_lo(db, student["student_id"], lo_id)
    db.log_app_event("zero_rule_undone", f"{len(rows)} answer(s) no longer scored zero")
    return len(rows)


def drop_scores(db: Database, paths: Paths, settings: Settings) -> int:
    """0.70.0: no scores are kept (owner, 27 Dec 2026). Percentages saved earlier are cleared and each topic is worked
    out again from complete answers. Safe at every start."""
    if db.demo:
        return 0
    rows = db.student.execute("SELECT student_id, lo_id FROM student_lo_progress "
                              "WHERE latest_score_pct IS NOT NULL OR overall_score_pct IS NOT NULL").fetchall()
    if not rows:
        return 0
    backup.create_backup(db, paths, settings, "pre-recount")
    with db.tx(db.student):
        for r in rows:
            scoring.recompute_lo(db, r["student_id"], r["lo_id"])
    return len(rows)


def run(db: Database, paths: Paths, settings: Settings) -> int:
    """How many answers were counted now. CamJr only, never demo data."""
    if db.demo or not lesson_mode():
        return 0
    rows = missed(db)
    if not rows:
        return 0
    backup.create_backup(db, paths, settings, "pre-recount")
    student = curriculum.get_student(db)
    with db.tx(db.student):
        for table, evidence_id, _ in rows:
            db.student.execute(f"UPDATE {table} SET item_authoritative=1 WHERE evidence_id=?", (evidence_id,))
        for lo_id in {lo for _, _, lo in rows if lo}:
            scoring.recompute_lo(db, student["student_id"], lo_id)
    db.log_app_event("lessons_recounted", f"{len(rows)} answer(s) now count towards progress")
    return len(rows)
