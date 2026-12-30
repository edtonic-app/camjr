"""Power Up: the student's mistakes, each with its kind, its stage and its history.

A lesson's report only *spots* a mistake: what it calls it is provisional. A Power Up session then checks it (is it a
mix-up, a method step, a calculation slip or a question read wrongly?), trains it, and asks for proof. A mistake is
cracked only after a right answer with no help, then two check-backs about two and six weeks later, and one that pops up
again is reopened with its history kept. Nothing here shows marks: the cost of a kind of mistake is how often it happened in recent answers.

Records live in student_error_log. Older rows have no kind or stage; they are worked out when read.
"""
from __future__ import annotations

import json
import re
from datetime import date, timedelta

from app.core import curriculum, scoring
from app.db.connection import Database, now_iso
from app.premium import notebook

KINDS = {   # in the order of what matters most
    "misconception": {"name": "Mix-ups", "single": "Mix-up", "line": "An idea to put right"},
    "method": {"name": "Method steps", "single": "Method step", "line": "Your idea works; fix the steps"},
    "reading": {"name": "Read it right", "single": "Read it right", "line": "Answer exactly what is asked"},
    "calculation": {"name": "Calculation slips", "single": "Calculation slip",
                    "line": "Your method works; check the sums"},
    "writing": {"name": "Writing accuracy", "single": "Writing slip", "line": "Capitals, punctuation and sentences"},
    "unsure": {"name": "Not sure yet", "single": "Not sure yet", "line": "A quick check will tell"},
}
_ALIASES = {"misconception": "misconception", "conceptual": "misconception",
            "method": "method", "method_error": "method", "procedural": "method",
            "calculation": "calculation", "calculation_slip": "calculation", "calculation_error": "calculation",
            "reading": "reading", "reading_interpretation": "reading", "not_as_asked": "reading",
            "writing": "writing", "writing_accuracy": "writing", "grammar": "writing", "punctuation": "writing",
            "capitalisation": "writing", "spelling": "writing", "sentence": "writing",
            "unsure": "unsure", "uncertain": "unsure", "not_sure": "unsure"}

STAGES = ("spotted", "checked", "training", "nearly", "cracked")
STAGE_WORD = {"spotted": "Spotted", "checked": "Checked", "training": "Practising", "nearly": "Check-back",
              "cracked": "Cracked"}
CLEARED = "cleared"          # not a mistake after all; kept in the database, not shown
CHECK_BACK_DAYS = (14, 42)   # days after the last right answer before each check-back counts
PROOFS = 1 + len(CHECK_BACK_DAYS)
# what the student sees: where a mistake is on the way to Cracked
JOURNEY = ("Spotted", "Checked", "Practice", "Check-back 1", "Check-back 2", "Cracked")
RECENT = 40                  # the share of a kind of mistake is out of this many recent answers
SESSION_REASON = "Power Up"

TAG = re.compile(r"<powerup\b([^>]*)>", re.I)


def normalize_kind(*values) -> str:
    for v in values:
        k = _ALIASES.get(str(v or "").strip().lower().replace(" ", "_").replace("-", "_"))
        if k:
            return k
    return "unsure"


def _load(text) -> list:
    try:
        value = json.loads(text or "[]")
    except (TypeError, ValueError):
        return []
    return value if isinstance(value, list) else []


def _classification(db: Database, session_id, item_id) -> str | None:
    if not session_id or not item_id:
        return None
    row = db.student.execute("SELECT error_classification FROM math_evidence WHERE session_id=? AND report_item_id=? "
                             "AND is_current=1", (session_id, item_id)).fetchone()
    return row[0] if row and row[0] not in (None, "none") else None


def _answer(db: Database, session_id, item_id) -> tuple[str, str]:
    """The question and what the student wrote, for the answer a mistake was seen in."""
    if not session_id or not item_id:
        return "", ""
    for table, q, a in (("math_evidence", "question_text", "student_answer"),
                        ("science_evidence", "question_text", "student_response"),
                        ("english_evidence", "task_instructions", "student_response")):
        row = db.student.execute(f"SELECT {q}, {a} FROM {table} WHERE session_id=? AND report_item_id=? "
                                 "AND is_current=1", (session_id, item_id)).fetchone()
        if row:
            return str(row[0] or "")[:600], str(row[1] or "")[:600]
    return "", ""


def passage(db: Database, m: dict) -> str:
    """The text that was on screen with the example question (English reading), so that it can be shown again."""
    places = [(e.get("session"), e.get("item")) for e in reversed(m.get("history") or [])]
    places.append((m.get("session_id"), m.get("report_item_id")))
    for session_id, item_id in places:
        if not session_id or not item_id:
            continue
        row = db.student.execute("SELECT generated_text, task_instructions FROM english_evidence WHERE session_id=? "
                                 "AND report_item_id=? AND is_current=1", (session_id, item_id)).fetchone()
        if row and str(row[1] or "")[:600] == (m.get("example_question") or "") and row[0]:
            return f"{row[0]}\n\nQuestion: {row[1]}"[:3000]
    return ""


def _record(db: Database, row: dict) -> dict:
    """One database row with its kind and stage filled in."""
    m = dict(row)
    m["kind"] = m.get("kind") or normalize_kind(_classification(db, m.get("session_id"), m.get("report_item_id")))
    if m.get("status") in ("resolved", "improved"):
        m["stage"] = CLEARED if m.get("stage") == CLEARED else "cracked"
    else:
        m["stage"] = m["stage"] if m.get("stage") in STAGES[:-1] else "spotted"
    m["came_back"] = int(m.get("came_back") or 0)
    m["proofs"] = _load(m.get("proofs_json"))
    m["history"] = _load(m.get("history_json"))
    if not m["history"]:
        m["history"] = [_entry("spotted", "Spotted in a lesson.", m.get("first_seen_at"))]
    if not m.get("example_question"):
        m["example_question"], m["example_answer"] = _answer(db, m.get("session_id"), m.get("report_item_id"))
    return m


def _entry(event: str, text: str, at: str | None = None, detail: str = "", **more) -> dict:
    return {"at": at or now_iso(), "event": event, "text": text, "detail": detail[:200], **more}


def get(db: Database, error_id: int) -> dict | None:
    row = db.student.execute("SELECT e.*, lo.lo_code FROM student_error_log e "
                             "JOIN learning_objectives lo ON lo.lo_id=e.lo_id WHERE e.error_id=?",
                             (error_id,)).fetchone()
    return _record(db, dict(row)) if row else None


def every(db: Database) -> list[dict]:
    """Every mistake on record, newest sighting first. Ones found not to be mistakes are left out."""
    rows = db.student.execute("SELECT e.*, lo.lo_code FROM student_error_log e "
                              "JOIN learning_objectives lo ON lo.lo_id=e.lo_id "
                              "ORDER BY e.last_seen_at DESC, e.error_id DESC").fetchall()
    return [m for m in (_record(db, dict(r)) for r in rows) if m["stage"] != CLEARED]


def _save(db: Database, m: dict) -> None:
    status = {"cracked": "resolved", CLEARED: "resolved", "nearly": "monitoring"}.get(m["stage"], "open")
    db.student.execute(
        "UPDATE student_error_log SET kind=?, stage=?, status=?, came_back=?, proofs_json=?, history_json=?, "
        "example_question=?, example_answer=?, cracked_at=?, diagnosis_status=? WHERE error_id=?",
        (m["kind"], m["stage"], status, m["came_back"], json.dumps(m["proofs"]), json.dumps(m["history"][-60:]),
         m.get("example_question") or "", m.get("example_answer") or "", m.get("cracked_at"),
         m.get("diagnosis_status") or "uncertain", m["error_id"]))


def _words(text: str) -> set[str]:
    return {w.rstrip("s") for w in re.findall(r"[a-z]{3,}", str(text or "").lower())} - {"the", "and", "when", "with"}


def same(m: dict, error_type: str, kind: str, description: str) -> bool:
    """Is a mistake named in a report this one? The tutor does not always use the same name twice, so the same kind
    with mostly the same description also counts."""
    if str(m.get("error_type") or "").strip().lower() == error_type:
        return True
    a, b = _words(m.get("description")), _words(description)
    return kind != "unsure" and m.get("kind") == kind and bool(a and b) and len(a & b) / len(a | b) >= 0.5


# ---------------------------------------------------------------- spotting (from a lesson's report)
def seen(db: Database, student_id: str, lo_id: int, session_id: int | None, e: dict, ts: str,
         where: str = "a lesson", example: tuple[str, str] | None = None) -> None:
    """A report names a mistake: a new record, another sighting of an open one, or a cracked one popping up again.
    A practice paper has no session: it says where the mistake was made and gives the question and answer itself."""
    etype = (e.get("error_type") or "unspecified").strip().lower()
    item = e.get("item_id")
    description = e.get("description") or ""
    kind = normalize_kind(e.get("kind"), _classification(db, session_id, item))
    question, answer = example or _answer(db, session_id, item)
    sighting = {"session": session_id, "item": item}
    row = db.student.execute(
        "SELECT e.* FROM student_error_log e WHERE e.student_id=? AND e.lo_id=? AND lower(e.error_type)=? "
        "AND COALESCE(e.stage, '') != ? ORDER BY e.error_id DESC LIMIT 1",
        (student_id, lo_id, etype, CLEARED)).fetchone()
    if not row:
        others = db.student.execute("SELECT * FROM student_error_log WHERE student_id=? AND lo_id=? "
                                    "AND COALESCE(stage, '') != ? ORDER BY error_id DESC", (student_id, lo_id, CLEARED))
        row = next((r for r in others.fetchall() if same(_record(db, dict(r)), etype, kind, description)), None)
    if not row:
        history = [_entry("spotted", f"Spotted in {where}.", ts, answer, **sighting)]
        db.student.execute(
            "INSERT INTO student_error_log(student_id, lo_id, session_id, report_item_id, error_type, description, "
            "diagnosis_status, first_seen_at, last_seen_at, kind, stage, history_json, example_question, "
            "example_answer) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (student_id, lo_id, session_id, item, etype, description, e.get("diagnosis_status") or "uncertain", ts, ts,
             kind, "spotted", json.dumps(history), question, answer))
        return
    m = _record(db, dict(row))
    if m["stage"] == "cracked":
        m["came_back"] += 1
        m["stage"], m["proofs"], m["cracked_at"] = "spotted", [], None
        m["history"].append(_entry("popped", f"Popped up again in {where}.", ts, answer, **sighting))
    else:
        if m["stage"] == "nearly":
            m["stage"], m["proofs"] = "training", []
        m["history"].append(_entry("again", f"Seen again in {where}.", ts, answer, **sighting))
    if m["kind"] == "unsure":
        m["kind"] = kind
    if question:
        m["example_question"], m["example_answer"] = question, answer
    db.student.execute("UPDATE student_error_log SET recurrence_count=recurrence_count+1, last_seen_at=?, "
                       "description=? WHERE error_id=?", (ts, description or m["description"], m["error_id"]))
    _save(db, m)


# ---------------------------------------------------------------- treating (in a Power Up session)
def tag(content: str) -> dict:
    """The <powerup phase="..." found="..."/> mark of one tutor reply, or {}."""
    found = TAG.search(content or "")
    if not found:
        return {}
    return {k.lower(): v.lower() for k, v in re.findall(r"(\w+)\s*=\s*[\"']?([\w-]+)", found.group(1))}


def phase_now(messages: list[dict]) -> str:
    """The kind of question now on the screen: check, train or proof. It is read from the replies since that question
    went up, so a "proof" mark never carries over to a later question."""
    for m in reversed(messages):
        if m.get("role") == "assistant":
            p = tag(m.get("content", "")).get("phase")
            if p in ("check", "train", "proof"):
                return p
            if _puts_question(notebook.parse(m.get("content", ""), cue=False)):
                return ""
    return ""


def _puts_question(parsed: dict) -> bool:
    return parsed["action"] != "keep" and any(b["type"] == "question" for b in parsed["blocks"])


def _unaided(before: list[dict]) -> bool:
    """Was the question now being answered done alone? `before` is the chat up to, not including, this answer. Since
    the reply that put the question up there may only be correct steps: no hint, no "I don't know", no wrong try and no
    other talk (a request for a clue is answered with teaching)."""
    for m in reversed(before):
        if m.get("role") == "assistant":
            p = notebook.parse(m.get("content", ""), cue=False)
            if _puts_question(p):
                return True
            if p.get("heard") != "right":
                return False
        elif str(m.get("content", "")).startswith((notebook.HINT, notebook.DUNNO)):
            return False
    return True


def follow(db: Database, error_id: int, messages: list[dict], today: str | None = None) -> str | None:
    """Move the mistake on after the tutor's latest reply. Only that reply and the answer before it are looked at, so
    nothing is counted twice. Returns the stage now."""
    m = get(db, error_id)
    if m is None or len(messages) < 2 or messages[-1].get("role") != "assistant":
        return m and m["stage"]
    today = today or date.today().isoformat()
    reply, said = messages[-1].get("content", ""), messages[-2].get("content", "")
    before = messages[:-2]
    now, asked = tag(reply), phase_now(before)
    p = notebook.parse(reply, cue=False)
    attempt = notebook.is_answer(said) and p.get("heard") != "other" and bool(before)
    right = attempt and (p.get("heard") == "right" or p["state"] == "solved")
    wrong = attempt and not right and p.get("heard") == "wrong"
    whole = right and p["state"] in ("solved", "finished")   # a correct step towards an answer is not yet the proof
    start = m["stage"], m["kind"], len(m["proofs"]), len(m["history"])
    detail = said if attempt else ""
    found = now.get("found")

    def prove() -> None:
        if today in m["proofs"] or today < (check_due(m) or ""):      # too soon to show that it has stayed
            return
        m["proofs"].append(today)
        if len(m["proofs"]) >= PROOFS:
            m["stage"], m["cracked_at"] = "cracked", now_iso()
            m["history"].append(_entry("cracked", "Cracked. Right on your own, and again weeks later.", detail=detail))
        else:
            m["stage"] = "nearly"
            said_ = ("Right on your own. Check-back 1 comes in about two weeks." if len(m["proofs"]) == 1
                     else "Check-back 1 passed. One more in about six weeks.")
            m["history"].append(_entry("proof", said_, detail=detail))

    if m["stage"] == "cracked":
        return "cracked"
    # a finding needs an answer to rest on: the AI sometimes writes "none" beside its first question (30 Dec 2026)
    if found and before and (attempt or found != "none") and m["stage"] == "spotted":
        if found == "none":                       # got the check right: one good day, not yet a release
            m["stage"] = "checked"
            if whole and _unaided(before):
                m["history"].append(_entry("checked", "Checked: you got it on your own.", detail=detail))
                prove()
        elif normalize_kind(found) != "unsure":
            m["kind"], m["stage"], m["diagnosis_status"] = normalize_kind(found), "checked", "observed"
            single = KINDS[m["kind"]]["single"].lower()
            m["history"].append(_entry("checked", f"Checked: it is a {single}." if m["kind"] != "reading"
                                       else "Checked: the question was read differently.", detail=detail))
    elif asked == "proof" and attempt:
        if whole and _unaided(before):
            prove()
        elif wrong:
            m["stage"], m["proofs"] = "training", []
            m["history"].append(_entry("retry", "Not yet. A bit more practice.", detail=detail))
    if now.get("phase") == "train" and m["stage"] in ("spotted", "checked"):
        m["stage"] = "training"
        m["history"].append(_entry("trained", "Started practising."))
    if (m["stage"], m["kind"], len(m["proofs"]), len(m["history"])) != start:
        _save(db, m)
    return m["stage"]


# ---------------------------------------------------------------- what the screens show
def proven_today(m: dict, today: str | None = None) -> bool:
    return (today or date.today().isoformat()) in m["proofs"]


def check_due(m: dict) -> str | None:
    """The day from which the next check-back counts; None when the mistake is not waiting for one."""
    if m["stage"] != "nearly" or not m["proofs"]:
        return None
    days = CHECK_BACK_DAYS[min(len(m["proofs"]), len(CHECK_BACK_DAYS)) - 1]
    try:
        return (date.fromisoformat(m["proofs"][-1]) + timedelta(days=days)).isoformat()
    except ValueError:
        return None


def is_due(m: dict, today: str | None = None) -> bool:
    """Is there something to do on this mistake now?"""
    today = today or date.today().isoformat()
    return m["stage"] != "cracked" and not proven_today(m, today) and today >= (check_due(m) or "")


def journey(m: dict) -> int:
    """Where this mistake is in JOURNEY."""
    if m["stage"] == "cracked":
        return len(JOURNEY) - 1
    if m["stage"] == "nearly":
        return 2 + min(max(len(m["proofs"]), 1), 2)
    return STAGES.index(m["stage"])


def _date_words(day: str) -> str:
    try:
        d = date.fromisoformat(day)
    except ValueError:
        return day
    return f"{d.day} {d:%B}"


def next_step(m: dict, today: str | None = None) -> str:
    today = today or date.today().isoformat()
    stage = m["stage"]
    if stage == "cracked":
        return "Cracked. Well done. If it shows up in a lesson, it will come back here."
    if stage == "nearly":
        day = check_due(m)
        if day and day > today:
            return f"Your check-back is on {_date_words(day)}."
        return "Check-back due: one more, on your own."
    if stage == "training":
        return "Finish practising, then show it on your own."
    if stage == "checked":
        return "Practise it: see why it goes wrong, then explain it yourself."
    kind = m.get("kind") or "unsure"
    if kind == "unsure":
        return "A quick check will show what kind of mistake this is."
    guess = {"misconception": "a mix-up", "reading": "a question read differently", "writing": "a writing slip",
             "calculation": "a calculation slip", "method": "a method step"}[kind]
    return f"First guess: {guess}. A quick check will confirm it."


def button(m: dict, today: str | None = None) -> str:
    if m["stage"] == "nearly":
        return "Check back" if is_due(m, today) else ""
    return {"spotted": "Start", "checked": "Start", "training": "Continue", "cracked": ""}[m["stage"]]


def queue(items: list[dict], today: str | None = None) -> list[dict]:
    """Open mistakes in the order of what matters most: ones with something to do now, then by kind (mix-ups first),
    then check-backs, ones that popped up again, the closest to cracked and the most seen."""
    rank = {k: n for n, k in enumerate(KINDS)}
    order = {"nearly": 0, "training": 1, "checked": 2, "spotted": 3}
    live = [m for m in items if m["stage"] != "cracked"]
    live.sort(key=lambda m: str(m.get("last_seen_at") or ""), reverse=True)
    live.sort(key=lambda m: (not is_due(m, today), rank[m["kind"]], 0 if m["stage"] == "nearly" else 1,
                             0 if m["came_back"] else 1, order[m["stage"]], -int(m.get("recurrence_count") or 1)))
    return live


def costs(db: Database, items: list[dict], subjects=("MATH", "ENG", "SCI"), recent: int = RECENT) -> dict:
    """In how many of the last `recent` answers each kind of mistake was made: {total, kinds: {kind: n},
    subjects: {kind: {subject codes}}}."""
    rows = []
    for code in subjects:
        rows += [r for r in scoring.evidence_rows(db, code) if r["review_status"] == "accepted"]
    rows.sort(key=lambda r: (str(r.get("session_date") or ""), r["evidence_id"]))
    rows = rows[-recent:]
    at: dict[tuple, str] = {}
    for m in items:
        if m.get("report_item_id"):
            at[(m.get("session_id"), m["report_item_id"])] = m["kind"]
        for h in m["history"]:
            if h.get("item"):
                at[(h.get("session"), h["item"])] = m["kind"]
    counts, where = {}, {}
    for r in rows:
        kind = at.get((r["session_id"], r.get("report_item_id")))
        classified = r.get("error_classification")
        if not kind and classified not in (None, "none"):
            kind = normalize_kind(classified)
        if kind:
            counts[kind] = counts.get(kind, 0) + 1
            where.setdefault(kind, set()).add(r["subject"])
    return {"total": len(rows), "kinds": counts, "subjects": where}


def title_of(db: Database, m: dict) -> str:
    """The mistake in one line, without the report's internal labels."""
    text = re.sub(r"\s*\((?:[TQP]\d+|\d[A-Z][a-z]?\.\d+)(?:,\s*(?:[TQP]\d+|\d[A-Z][a-z]?\.\d+))*\)", "",
                  str(m.get("description") or "")).strip()
    if not text:
        o = curriculum.objective(db, lo_id=m["lo_id"]) or {}
        text = o.get("lo_text") or m.get("error_type") or "A mistake to check"
    return text
