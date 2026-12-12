"""Data for the 0.28.0 screens: Curriculum map, Practice studio, Session history, Family & teacher, Settings.

Like web_api: plain Python on top of app.core, no Qt, JSON-ready dicts, and only what the records hold.
"""
from __future__ import annotations

import json
from datetime import date, timedelta

from app import edition, support
from app.config import APP_NAME, APP_VERSION, SUBJECTS, WHATS_NEW
from app.core import chapters, curriculum, lesson_tools, pathway, planner, preparation, scoring, session_plan, sessions
from app.core.prompts import SESSION_TYPES
from app.premium import notebook, progress
from app.premium.ending import _for_student
from app.premium.client import client_for
from app.premium.lesson import END_TEXT, START_TEXT, lesson_mode
from app.ui.web_api import SUBJECT_KEYS, TYPE_WORD, lesson_title, short_title

NAMES = {"MATH": "Mathematics", "ENG": "English", "SCI": "Science"}
DATE_FORMATS = (("03 Nov 2026", "%d %b %Y"), ("03/11/2026", "%d/%m/%Y"), ("11/03/2026", "%m/%d/%Y"),
                ("2026-11-03", "%Y-%m-%d"))
# 0.39.0: nothing is ever "mastered". The words are the preparation map's (app/core/preparation.py).
STATE_TONE = {"starting": "learning", "help": "learning", "own": "provisional", "strong": "mastered"}


def _status(o: dict, cells: dict) -> tuple[str, str]:
    cell = cells.get(o["lo_id"])
    state = preparation.best(cell) if cell else "new"
    if (o.get("status") or "") == "needs_review":
        return "Needs review", "missing"
    if state != "new":
        return preparation.WORD[state], STATE_TONE[state]
    if (o.get("status") or "not_started") != "not_started":
        return "In progress", "learning"
    return "Not started", ""


def _open_errors(db) -> list[dict]:
    return [dict(r) for r in db.student.execute(
        "SELECT e.lo_id, e.description, e.recurrence_count, e.diagnosis_status, lo.lo_code "
        "FROM student_error_log e JOIN learning_objectives lo ON lo.lo_id=e.lo_id "
        "WHERE e.status IN ('open','monitoring') ORDER BY e.recurrence_count DESC, e.lo_id")]


def _subject_of(db, lo_id: int) -> str:
    o = curriculum.objective(db, lo_id=lo_id) or {}
    return o.get("subject_code") or "SCI"


def overview(ctx) -> dict:
    """The four numbers at the top of Overview and the progress by subject."""
    db = ctx.db
    errors = _open_errors(db)
    per_subject_errors: dict[str, int] = {}
    for e in errors:
        code = _subject_of(db, e["lo_id"])
        per_subject_errors[code] = per_subject_errors.get(code, 0) + 1
    subjects, in_progress, passed, due = [], [], [], 0
    total = started = strong = 0
    cells = preparation.cells(db)
    for code, _, _ in SUBJECTS:
        objs = curriculum.objectives(db, code)
        s = sum(1 for o in objs if chapters.bucket(o) != "not_started")
        total += len(objs)
        started += s
        strong += sum(1 for o in objs if o["lo_id"] in cells and preparation.best(cells[o["lo_id"]]) == "strong")
        due += sum(1 for o in objs if o.get("retention_status") == "due")
        subjects.append({"code": code, "key": SUBJECT_KEYS[code], "name": NAMES[code], "total": len(objs),
                         "started": s, "pct": round(100 * s / len(objs), 1) if objs else 0,
                         "errors": per_subject_errors.get(code, 0)})
        for o in objs:
            bucket = chapters.bucket(o)
            if bucket == "not_started":
                continue
            word, tone = _status(o, cells)
            row = {"lo_id": o["lo_id"], "code": o["lo_code"], "title": short_title(o),
                   "subject_code": code, "subject_name": NAMES[code], "status": word, "tone": tone}
            if tone in ("mastered", "provisional"):
                passed.append((o.get("confirmed_at") or o.get("provisional_at") or "", row))
            else:
                in_progress.append(row)
    return {"route": _route(db, errors, cells),
            "waiting": _waiting(ctx), "lesson": lesson_mode(),
            "stats": {"started": started, "total": total, "mastered": strong, "due": due, "gaps": len(errors)},
            "subjects": subjects, "in_progress": in_progress[:5], "in_progress_total": len(in_progress),
            "passed": [r for _, r in sorted(passed, key=lambda p: p[0], reverse=True)[:5]], "passed_total": len(passed),
            "planner": bool(planner.config(ctx.settings).get("enabled", True))}


def _waiting(ctx) -> list[dict]:
    """Open lessons whose new answers have not been counted: the Overview offers Update my progress."""
    db = ctx.db
    if not lesson_mode():
        return []
    suggest = progress.rules(ctx.settings)["suggest"]
    out = []
    for w in progress.waiting(db)[:3]:
        s = sessions.get_session(db, w["session_id"])
        out.append({**w, "title": lesson_title(db, s)[0], "subject_name": s["subject_name"],
                    "suggest": w["new_answers"] >= suggest})
    return out


def _route(db, errors: list[dict], cells: dict, limit: int = 40) -> list[dict]:
    """The stops on Overview's route (0.29.0): what is due, has an open gap or is under way, then what is mastered
    and the next one suggested. Only objectives the records or the recommendations point to."""
    gaps = {e["lo_id"] for e in errors}
    stops = []
    for code, _, _ in SUBJECTS:
        next_ids = {r["lo_id"] for r in pathway.recommend(db, code, limit=1)}
        for o in curriculum.objectives(db, code):
            begun = chapters.bucket(o) != "not_started"
            due = o.get("retention_status") == "due"
            mastered = o["lo_id"] in cells and preparation.best(cells[o["lo_id"]]) == "strong"
            if not (begun or due or o["lo_id"] in gaps or o["lo_id"] in next_ids):
                continue
            tags = [t for t, on in (("started", begun), ("mastered", mastered), ("due", due), ("gap", o["lo_id"] in gaps)) if on]
            word, tone = _status(o, cells)
            rank = 0 if due else 1 if o["lo_id"] in gaps else 3 if mastered else 2 if begun else 4
            stops.append((rank, {"lo_id": o["lo_id"], "code": o["lo_code"], "title": short_title(o),
                                 "subject_name": NAMES[code], "status": "Revision due" if due else word,
                                 "tone": tone, "tags": tags}))
    stops.sort(key=lambda s: s[0])
    return [s for _, s in stops[:limit]]


def curriculum_map(ctx) -> dict:
    db = ctx.db
    rows, strands = [], {}
    cells = preparation.cells(db)
    for code, _, _ in SUBJECTS:
        for o in curriculum.objectives(db, code):
            strand = chapters.strand_of(code, o["lo_code"], o.get("topic_name") or "")
            word, tone = _status(o, cells)
            rows.append({"lo_id": o["lo_id"], "code": o["lo_code"], "title": short_title(o),
                         "text": o.get("lo_text") or "", "subject_code": code, "subject_name": NAMES[code],
                         "strand": strand, "status": word, "tone": tone})
            s = strands.setdefault((code, strand), {"subject_code": code, "name": strand, "total": 0, "started": 0})
            s["total"] += 1
            s["started"] += chapters.bucket(o) != "not_started"
    # "builds on" lines are drawn only for links a person has verified
    ids = {r["code"]: r["lo_id"] for r in rows}
    links = [[ids[r["lo_code"]], ids[r["prerequisite_lo_code"]]] for r in db.repo.execute(
        "SELECT lo_code, prerequisite_lo_code FROM lo_prerequisites WHERE status='verified'")
        if r["lo_code"] in ids and r["prerequisite_lo_code"] in ids]
    return {"rows": rows, "strands": list(strands.values()), "links": links}


def practice(ctx) -> dict:
    db = ctx.db
    recommended, subjects, topics = [], [], []
    for code, _, _ in SUBJECTS:
        mine = curriculum.objectives(db, code)
        subjects.append({"code": code, "name": NAMES[code], "total": len(mine)})
        topics += [{"lo_id": o["lo_id"], "code": o["lo_code"], "title": short_title(o), "text": o.get("lo_text") or "",
                    "subject_code": code, "strand": chapters.strand_of(code, o["lo_code"], o.get("topic_name") or "")}
                   for o in mine]
        for r in pathway.recommend(db, code, limit=5):
            o = curriculum.objective(db, lo_id=r["lo_id"])
            if o:
                recommended.append({"lo_id": r["lo_id"], "code": o["lo_code"], "title": short_title(o),
                                    "subject_code": code, "subject_name": NAMES[code], "reason": r["reason"],
                                    "session_type": r["session_type"], "action": r["action"]})
    mistakes = [{"lo_id": e["lo_id"], "code": e["lo_code"], "subject_code": _subject_of(db, e["lo_id"]),
                 "text": e["description"], "times": e["recurrence_count"]} for e in _open_errors(db)]
    titles = {t["lo_id"]: t["title"] for t in topics}
    for m in mistakes:
        m["subject_name"] = NAMES.get(m["subject_code"], m["subject_code"])
        m["title"] = titles.get(m["lo_id"], m["code"])
    return {"recommended": recommended, "mistakes": mistakes, "subjects": subjects, "topics": topics}


def preparation_map(ctx) -> dict:
    """My preparation: by chapter, each objective against Know it / Use it / Explain it (0.39.0)."""
    db = ctx.db
    cells = preparation.cells(db)
    lessons = {}                       # lo_id -> the open lesson on it, newest first
    suggest = progress.rules(ctx.settings)["suggest"]
    for s in sessions.unfinished_sessions(db):
        row = db.student.execute("SELECT lo_id FROM session_objectives WHERE session_id=? AND role='primary'",
                                 (s["session_id"],)).fetchone()
        if row:
            lessons.setdefault(row[0], {"session_id": s["session_id"], "new_answers": progress.new_answers(db, s["session_id"])})
    nothing = {k: "new" for k in preparation.COLUMNS} | {"tried": 0}
    topics = []
    for code, _, _ in SUBJECTS:
        chapters_: dict = {}
        for o in curriculum.objectives(db, code):
            chapters_.setdefault(o.get("topic_name") or NAMES[code], []).append(o)
        for name, objs in chapters_.items():
            ids = [o["lo_id"] for o in objs]
            mine = [lessons[i] for i in ids if i in lessons]
            if not mine and not any(i in cells for i in ids):
                continue
            last = db.student.execute(
                "SELECT s.summary_json, s.report_attached_at FROM learning_sessions s JOIN session_objectives so "
                f"ON so.session_id=s.session_id WHERE so.lo_id IN ({','.join('?' * len(ids))}) AND s.summary_json IS NOT NULL "
                "AND s.status IN ('completed','partial') ORDER BY s.report_attached_at DESC LIMIT 1", ids).fetchone()
            try:
                summary = json.loads(last[0]) if last else {}
            except (TypeError, ValueError):
                summary = {}
            news = sum(w["new_answers"] for w in mine)
            open_one = max(mine, key=lambda w: w["new_answers"], default=None)
            topics.append({
                "subject_code": code, "subject_name": NAMES[code], "name": name, "new_answers": news,
                "suggest": bool(open_one) and open_one["new_answers"] >= suggest,
                "session_id": open_one["session_id"] if open_one else None,
                "updated": ctx.fmt_date(last[1], True) if last and last[1] else "",
                "try_next": _for_student((summary or {}).get("student_next")),
                "stamp": (last[1] if last else "") or "",
                "rows": [{"lo_id": o["lo_id"], "title": short_title(o), "text": o.get("lo_text") or "",
                          **cells.get(o["lo_id"], nothing)} for o in objs]})
    topics.sort(key=lambda t: (t["new_answers"] > 0, t["stamp"]), reverse=True)
    return {"topics": topics, "words": preparation.WORD, "lesson": lesson_mode()}


def _status_label(r: dict) -> str:
    if r.get("ended_without_report") and r["status"] == "awaiting_report":
        return "ended - report missing"
    return r["status"].replace("_", " ")


OUTCOME = {"completed": ("Progress saved", "mastered"), "partial": ("Partly done", "provisional"),
           "awaiting_report": ("Waiting for report", "learning"), "in_progress": ("Not finished", "learning"),
           "prepared": ("Not finished", "learning"), "abandoned": ("Abandoned", "")}


def _outcome(r: dict) -> tuple[str, str]:
    if r.get("ended_without_report") and r["status"] == "awaiting_report":
        return "Report missing", "missing"
    return OUTCOME.get(r["status"], (r["status"].replace("_", " ").capitalize(), ""))


def _transcript(db, session_id: int) -> list[dict]:
    """The lesson chat in plain words: no report, no instructions the app sent for itself."""
    out = []
    for m in sessions.kept_chat(db, session_id):
        if m["role"] == "user":
            text = m["content"].strip()
            if text in (START_TEXT, END_TEXT) or text.startswith("<correction_request"):
                continue
            out.append({"who": "you", "text": text})
        else:
            text = notebook.as_text(m["content"])
            if text:
                out.append({"who": "tutor", "text": text})
    return out


def session_detail(ctx, session_id: int) -> dict:
    """What opening a row of Session history shows. Only what the report and the records hold."""
    db = ctx.db
    s = sessions.get_session(db, session_id)
    summ = sessions.session_summary(db, session_id)
    marks = [o for o in summ["objectives"] if o["available"]]
    # never "strengths"/"gaps" here: those are notes about the learner, written for the adult (see ending.done)
    mistakes = [r[0] for r in db.student.execute(
        "SELECT DISTINCT description FROM student_error_log WHERE session_id=? ORDER BY rowid", (session_id,))]
    return {"session_id": session_id, "ref": summ["session_ref"],
            "well": _for_student(summ["student_well"]), "watch": [_for_student(m) for m in mistakes if m],
            "next": _for_student(summ["student_next"]),
            "awarded": sum(o["awarded"] for o in marks), "available": sum(o["available"] for o in marks),
            "objectives": [{"code": o["lo_code"], "text": o["lo_text"] or ""} for o in s["objectives"]],
            "chat": _transcript(db, session_id)}


def history(ctx) -> dict:
    db = ctx.db
    out = []
    for r in sessions.list_sessions(db):
        s = sessions.get_session(db, r["session_id"])
        title = lesson_title(db, s)[0] if s["objectives"] else ""
        out.append({"session_id": r["session_id"], "ref": r["session_ref"],
                    "when": ctx.fmt_date(r["created_at"], True), "subject_code": r["subject_code"],
                    "subject_name": r["subject_name"], "codes": r["lo_codes"] or "", "title": title,
                    "type": TYPE_WORD.get(r["session_type"], r["session_type"]), "status": _status_label(r),
                    "outcome": _outcome(r)[0], "tone": _outcome(r)[1],
                    "open": r["status"] in sessions.OPEN_STATUSES,
                    "minutes": round((r["total_time_seconds"] or 0) / 60)})
    return {"sessions": out}


def family(ctx, days: int = 30) -> dict:
    db = ctx.db
    since = (date.today() - timedelta(days=days)).isoformat()
    done = [s for s in sessions.list_sessions(db, since=since) if s["status"] in ("completed", "partial")]
    minutes = {NAMES[c]: round(sum((s["total_time_seconds"] or 0) for s in done if s["subject_code"] == c) / 60)
               for c, _, _ in SUBJECTS}
    errors = _open_errors(db)
    by_lo: dict[int, int] = {}
    for e in errors:
        by_lo[e["lo_id"]] = by_lo.get(e["lo_id"], 0) + 1
    strengths, readiness, support_ = [], [], []
    cells = preparation.cells(db)
    for code, _, _ in SUBJECTS:
        recs = pathway.recommend(db, code, limit=1)
        next_id = recs[0]["lo_id"] if recs else None
        for r in recs:
            support_.append({"subject_name": NAMES[code], "text": f"{r['action']} {r['lo_code']} - {r['reason']}"})
        for o in curriculum.objectives(db, code):
            word, tone = _status(o, cells)
            if o.get("mastery_stage") in ("confirmed", "provisional"):
                strengths.append({"subject_name": NAMES[code], "code": o["lo_code"], "title": short_title(o),
                                  "status": word})
            if chapters.bucket(o) == "not_started" and o["lo_id"] not in by_lo and o["lo_id"] != next_id:
                continue
            rows = scoring.evidence_rows(db, code, lo_id=o["lo_id"])
            accepted = [r for r in rows if r["review_status"] == "accepted"]
            readiness.append({
                "lo_id": o["lo_id"], "code": o["lo_code"], "title": short_title(o), "status": word, "tone": tone,
                "evidence": f"{len(accepted)} accepted" + (f", {o['pending_review_count']} pending"
                                                           if o.get("pending_review_count") else ""),
                "independent": (f"{sum(1 for r in accepted if r['support_level'] == 'independent')} of {len(accepted)}"
                                if accepted else "-"),
                "gaps": by_lo.get(o["lo_id"], 0),
                "next": o.get("status_reason") or ("Start when ready" if tone == "" else "")})
    gaps = [{"subject_name": NAMES.get(_subject_of(db, e["lo_id"])), "code": e["lo_code"], "text": e["description"]}
            for e in errors[:6]]
    return {"days": days, "sessions": len(done), "minutes": minutes, "strengths": strengths[:8], "gaps": gaps,
            "support": support_, "readiness": readiness}


# ------------------------------------------------------------------ settings
def settings_page(ctx) -> dict:
    s = ctx.settings
    pl = {**planner.DEFAULTS, **(s.get("planner") or {})}
    u = s.get("updates") or {}
    client = client_for(ctx)
    consent = None
    if client.is_linked():
        consent = client.student_name() or client.saved_account()
    news = [{"version": v, "notes": n} for v, n in list(WHATS_NEW.items())]
    return {"app_name": APP_NAME, "version": APP_VERSION,
            "news": [x for x in news if x["version"] == APP_VERSION]
                    + [x for x in news if x["version"] != APP_VERSION][:3],      # 0.31.0: shown under Updates
            "last_check": ctx.fmt_date(u["last_check"], True) if u.get("last_check") else "not yet",
            "name": s.get("display_name") or "", "font_size": int(s.get("font_size", 11)),
            "high_contrast": bool(s.get("high_contrast")), "classic": bool(s.get("classic_ui")),
            "date_format": s.get("date_format"), "date_formats": [{"label": a, "value": b} for a, b in DATE_FORMATS],
            "data_folder": str(ctx.paths.root), "demo": bool(ctx.db.demo), "consent": consent,
            "planner": bool(pl.get("enabled", True)), "per_day": int(pl.get("sessions_per_day", 2)),
            "lessons": lesson_mode(), "support": support.shown(), "more": not edition.is_student(),
            "tools": lesson_tools.screen(s),
            "subjects": [{"code": c, "name": NAMES[c]} for c, _, _ in SUBJECTS],
            "types": [{"key": k, "name": v.split(" - ")[0]} for k, v in SESSION_TYPES.items()]}


def plan(ctx, subject: str | None = None, session_type: str | None = None) -> dict:
    subject = subject if subject in NAMES else session_plan.DEFAULT_SUBJECT
    session_type = session_type if session_type in SESSION_TYPES else session_plan.DEFAULT_TYPE
    return {"subject": subject, "session_type": session_type,
            "rows": session_plan.get_plan(ctx.settings, subject, session_type)}
