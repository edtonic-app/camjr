"""Data for the 0.28.0 screens: Curriculum map, Practice studio, Session history, For parents, Settings.

Like web_api: plain Python on top of app.core, no Qt, JSON-ready dicts, and only what the records hold.
"""
from __future__ import annotations

import json
from datetime import date, datetime, timedelta

from app import edition, support
from app.config import APP_NAME, APP_VERSION, SUBJECTS, WHATS_NEW
from app.core import chapters, curriculum, lesson_tools, mistakes, powerplan, pathway, planner, preparation, progress_view, scoring, session_plan, sessions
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
STATE_TONE = {"begun": "learning", "working": "learning", "again": "missing", "basic": "provisional", "use": "provisional",
              "strong": "mastered"}


def _status(o: dict, cells: dict) -> tuple[str, str]:
    cell = cells.get(o["lo_id"])
    state = preparation.best(cell) if cell else "new"
    if (o.get("status") or "") == "needs_review":
        return "Check again", "missing"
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
    """Home: what there is to carry on, what to go over, and how many answers are not yet counted."""
    db = ctx.db
    cells = preparation.cells(db, rules=progress.rules(ctx.settings))
    errors = _open_errors(db)
    lessons_ = []
    for u in sessions.unfinished_sessions(db):
        s = sessions.get_session(db, u["session_id"])
        lessons_.append({"session_id": u["session_id"], "title": lesson_title(db, s)[0],
                         "subject_name": s["subject_name"], "subject_code": s["subject_code"]})
    due = set()
    for code, _, _ in SUBJECTS:
        for o in curriculum.objectives(db, code):
            if o.get("retention_status") == "due" or (cells.get(o["lo_id"]) or {}).get("state") == "again":
                due.add(o["lo_id"])
    return {"lessons": lessons_, "mistakes": len(errors), "due": len(due), "started": bool(cells or lessons_),
            "update": pending(ctx), "lesson": lesson_mode(), "route": _route(db, errors, cells),
            "planner": bool(planner.config(ctx.settings).get("enabled", True))}


def pending(ctx) -> dict:
    """Answers no update has counted yet, over all lessons, and the number at which it happens by itself."""
    total = sum(w["new_answers"] for w in progress.waiting(ctx.db)) if lesson_mode() else 0
    return {"answers": total, "auto": progress.rules(ctx.settings)["auto"]}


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
    cells = preparation.cells(db, rules=progress.rules(ctx.settings))
    for code, _, _ in SUBJECTS:
        for o in curriculum.objectives(db, code):
            strand = chapters.strand_of(code, o["lo_code"], o.get("topic_name") or "")
            word, tone = _status(o, cells)
            cell = cells.get(o["lo_id"]) or {}
            rows.append({"unit": o.get("topic_name") or NAMES[code], "state": cell.get("state", "new"),
                         "early": cell.get("early", False),
                         "lo_id": o["lo_id"], "code": o["lo_code"], "title": short_title(o),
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


def _day(text: str | None) -> str:
    """A saved time as "13 Dec", on this computer's clock."""
    try:
        d = datetime.fromisoformat(str(text))
    except ValueError:
        return ""
    if d.tzinfo is not None:
        d = d.astimezone()
    return f"{d.day} {d:%b}"


def practice(ctx) -> dict:
    """Power Up: the next session, the progress meter, and each mistake's own record. No marks anywhere."""
    db = ctx.db
    every = mistakes.every(db)
    items, subject_of = [], {}
    for m in mistakes.queue(every) + [m for m in every if m["stage"] == "cracked"]:
        o = curriculum.objective(db, lo_id=m["lo_id"]) or {}
        code = subject_of[m["error_id"]] = _subject_of(db, m["lo_id"])
        items.append({"id": m["error_id"], "kind": m["kind"], "single": mistakes.KINDS[m["kind"]]["single"],
                      "text": mistakes.title_of(db, m), "subject_code": code, "subject_name": NAMES.get(code, code),
                      "topic": short_title(o) if o else "", "stage": m["stage"],
                      "stage_word": mistakes.STAGE_WORD[m["stage"]], "stage_no": mistakes.journey(m),
                      "came_back": bool(m["came_back"]) and m["stage"] != "cracked",
                      "times": int(m.get("recurrence_count") or 1), "last": _day(m.get("last_seen_at")),
                      "next": mistakes.next_step(m), "button": mistakes.button(m),
                      "question": m["example_question"], "answer": m["example_answer"],
                      "history": [{"when": _day(h.get("at")), "text": h.get("text") or "", "detail": h.get("detail") or ""}
                                  for h in reversed(m["history"])]})
    by_id = {i["id"]: i for i in items}
    plan = [{**{k: by_id[m["error_id"]][k] for k in ("id", "kind", "single", "text", "subject_code", "subject_name", "next")},
             "minutes": powerplan.MINUTES[m["stage"]], "questions": powerplan.QUESTIONS[m["stage"]]}
            for m in powerplan.build(every)]
    answers = powerplan.answers_by_subject(db)
    reason = None if plan else powerplan.why_empty(every, sum(answers.values()))
    if reason and reason["date"]:
        reason["date"] = _day(reason["date"])
    return {"meter": powerplan.meter(every, subject_of, answers), "items": items, "plan": plan,
            "minutes": sum(p["minutes"] for p in plan), "questions": sum(p["questions"] for p in plan),
            "number": powerplan.number(ctx.settings), "reason": reason, "stages": list(mistakes.JOURNEY), "lesson": lesson_mode()}


def preparation_map(ctx) -> dict:
    """My progress: every topic by subject and unit, with the four levels of each."""
    db = ctx.db
    rules = progress.rules(ctx.settings)
    cells = preparation.cells(db, rules=rules)
    lessons = {}                       # lo_id -> the open lesson on it, newest first
    for u in sessions.unfinished_sessions(db):
        row = db.student.execute("SELECT lo_id FROM session_objectives WHERE session_id=? AND role='primary'",
                                 (u["session_id"],)).fetchone()
        if row:
            lessons.setdefault(row[0], u["session_id"])
    empty = preparation.topic_state([])
    subjects = []
    for code, _, _ in SUBJECTS:
        units: dict = {}
        for o in curriculum.objectives(db, code):
            units.setdefault(o.get("topic_name") or NAMES[code], []).append(o)
        out = []
        for name, objs in units.items():
            ids = [o["lo_id"] for o in objs]
            last = db.student.execute(
                "SELECT s.summary_json FROM learning_sessions s JOIN session_objectives so "
                f"ON so.session_id=s.session_id WHERE so.lo_id IN ({','.join('?' * len(ids))}) AND s.summary_json IS NOT NULL "
                "AND s.status IN ('completed','partial') ORDER BY s.report_attached_at DESC LIMIT 1", ids).fetchone()
            try:
                summary = json.loads(last[0]) if last else {}
            except (TypeError, ValueError):
                summary = {}
            out.append({"name": name, "try_next": _for_student((summary or {}).get("student_next")),
                        "topics": [{"lo_id": o["lo_id"], "title": short_title(o), "text": o.get("lo_text") or "",
                                    "session_id": lessons.get(o["lo_id"]), **cells.get(o["lo_id"], empty)}
                                   for o in objs]})
        if out:
            subjects.append({"code": code, "name": NAMES[code], "units": out})
    return {"subjects": subjects, "words": preparation.WORD, "names": preparation.NAMES,
            "meaning": {k: v.format(min=rules["level_min"]) for k, v in preparation.MEANING.items()},
            "need": rules["level_min"], "update": pending(ctx), "lesson": lesson_mode()}


# ------------------------------------------------------------------ 0.62.0 My progress, the four cards
SHORT = {"MATH": "Maths", "ENG": "English", "SCI": "Science"}


def remember_steps(ctx) -> None:
    """Before an update counts new answers, keep where every topic stands, so My progress can say what moved."""
    cells = preparation.cells(ctx.db, rules=progress.rules(ctx.settings))
    ctx.settings.set("steps_before", progress_view.steps_of(cells))


def _games(ctx) -> dict:
    """What was played and finished, by subject code. Villains caught and got away; Mark Hunter rounds; papers."""
    from app.core import markhunter, papers, villains
    paths = ctx.db.paths
    out = {c: {"villains": 0, "caught": 0, "rounds": 0, "won": 0, "papers": 0} for c in SHORT}
    rank = ""
    try:
        card = villains.card(paths) or {}
        for d in card.get("decks", []):
            if d["code"] in out:
                out[d["code"]]["villains"] = d["captured"] + d["uncaptured"]
                out[d["code"]]["caught"] = d["captured"]
        rank = (card.get("rank") or {}).get("rank", "")
    except Exception:  # noqa: BLE001 - a missing games folder must never stop My progress
        pass
    try:
        for code, p in markhunter.played(paths).items():
            if code in out:
                out[code]["rounds"], out[code]["won"] = p["rounds"], p["won"]
    except Exception:  # noqa: BLE001
        pass
    try:
        for r in papers.results(paths):
            code = str(r.get("key") or "").split("-")[0]
            if code in out:
                out[code]["papers"] += 1
    except Exception:  # noqa: BLE001
        pass
    return {"by": out, "rank": rank}


def _block(label: str, total: int, topics: list[dict], rows: list[dict], items: list[dict], dates: list, group_of,
           why: dict, games: dict) -> dict:
    steps = progress_view.STEPS
    loss = progress_view.loss_tables(rows, group_of)
    kd = progress_view.kinds(items)
    revise = progress_view.revise_rows(topics, why)
    go = next((t for t in topics if t["flag"] == "revise"), None)
    verb = "Revise"
    if go is None:
        go = next(iter(sorted((t for t in topics if t["step"] < 4 and t["flag"] != "early"), key=lambda t: t["step"])), None)
        verb = "Carry on with"
    act = progress_view.activity(dates)
    return {"label": label, "total": total, "started": len(topics), "stages": progress_view.stage_counts(topics),
            "solve": sum(1 for t in topics if t["step"] >= 3), "moved": sum(1 for t in topics if t["flag"] == "up"),
            "topics": [{"title": t["title"], "tag": t["tag"], "word": steps[t["step"]], "step": t["step"], "flag": t["flag"]} for t in topics],
            "revise": revise, "revise_count": sum(1 for r in revise if r["flag"] == "revise"),
            "next": (revise[0]["title"] if revise and revise[0]["flag"] == "revise" else ""),
            "kinds": kd["kinds"], "slip_head": kd["head"], "lengths": loss["lengths"], "where": loss["where"],
            "act": act | {"villains": games["villains"], "caught": games["caught"], "rounds": games["rounds"],
                          "won": games["won"], "papers": games["papers"]},
            "go": ({"lo_id": go["lo_id"], "subject": go["subject"], "label": f"{verb} {go['title']}",
                    "session_type": "retrieval" if verb == "Revise" else "tutoring"} if go else None)}


def progress_view_data(ctx) -> dict:
    """My progress: for every subject and for all together, the four cards in words. No marks, no percentages."""
    db = ctx.db
    cells = preparation.cells(db, rules=progress.rules(ctx.settings))
    before = ctx.settings.get("steps_before")
    before = before if isinstance(before, dict) and before else None
    every = [m for m in mistakes.every(db) if m["stage"] != "cracked"]
    why: dict[int, str] = {}
    for m in every:
        why.setdefault(m["lo_id"], mistakes.KINDS[m["kind"]]["line"])
    games = _games(ctx)
    parts = {}
    for code, _, _ in SUBJECTS:
        objs = curriculum.objectives(db, code)
        titles = {o["lo_id"]: short_title(o) for o in objs}
        topics = []
        for o in objs:
            c = cells.get(o["lo_id"])
            if not c or not c.get("tried"):
                continue
            step = progress_view.topic_step(c)
            was = None if before is None else before.get(str(o["lo_id"]), 0)
            topics.append({"lo_id": o["lo_id"], "title": titles[o["lo_id"]], "subject": code, "tag": SHORT[code],
                           "step": step, "flag": progress_view.topic_flag(c, step, was)})
        rows = [r for r in scoring.evidence_rows(db, code) if r["review_status"] == "accepted" and r.get("lo_id") is not None]
        mine = [{"kind": m["kind"], "times": m.get("recurrence_count") or 1} for m in every if _subject_of(db, m["lo_id"]) == code]
        dates = [d for d in (preparation._day(r) for r in rows) if d]
        parts[code] = {"total": len(objs), "topics": topics, "rows": rows, "items": mine, "dates": dates, "titles": titles}
    blocks = {}
    for code, p in parts.items():
        blocks[code] = _block(SHORT[code], p["total"], p["topics"], p["rows"], p["items"], p["dates"],
                              lambda r, t=p["titles"]: (r["lo_id"], t.get(r["lo_id"], "")), why, games["by"][code])
    total = {k: sum(games["by"][c][k] for c in SHORT) for k in ("villains", "caught", "rounds", "won", "papers")}
    allrows = [r for p in parts.values() for r in p["rows"]]
    code_of = {r["lo_id"]: c for c, p in parts.items() for r in p["rows"]}
    blocks["all"] = _block("All subjects", sum(p["total"] for p in parts.values()),
                           [t for p in parts.values() for t in p["topics"]], allrows,
                           [i for p in parts.values() for i in p["items"]],
                           [d for p in parts.values() for d in p["dates"]],
                           lambda r: (code_of.get(r["lo_id"], ""), SHORT.get(code_of.get(r["lo_id"], ""), "")), why, total)
    blocks["all"]["by_subject"] = [{"label": SHORT[c], "started": blocks[c]["started"], "total": blocks[c]["total"],
                                    "solve": blocks[c]["solve"], "moved": blocks[c]["moved"]} for c in SHORT]
    blocks["all"]["too_early"] = sum(1 for p in parts.values() for t in p["topics"] if t["flag"] == "early")
    return {"order": ["all"] + list(SHORT), "names": {"all": "All subjects", **SHORT}, "blocks": blocks,
            "rank": games["rank"], "has": any(b["started"] for b in blocks.values()),
            "update": pending(ctx), "lesson": lesson_mode()}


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


def week_summary(db, cells: dict, today: date | None = None) -> dict:
    """The parent's short summary of the last seven days, from the records alone: practice, never a predicted grade."""
    since = ((today or date.today()) - timedelta(days=6)).isoformat()
    by_lo: dict[int, int] = {}
    for code, _, _ in SUBJECTS:
        for r in scoring.evidence_rows(db, code):
            if r["review_status"] == "accepted" and r.get("lo_id") and str(r.get("session_date") or "")[:10] >= since:
                by_lo[r["lo_id"]] = by_lo.get(r["lo_id"], 0) + 1
    title = lambda lo: short_title(curriculum.objective(db, lo_id=lo))
    ranked = sorted(by_lo, key=lambda lo: preparation.ORDER.index((cells.get(lo) or {}).get("state", "new")))
    strongest = [lo for lo in reversed(ranked) if (cells.get(lo) or {}).get("state") in ("basic", "use", "strong")][:2]
    weakest = [lo for lo in ranked if (cells.get(lo) or {}).get("state") in ("working", "again")][:2]
    return {"answers": sum(by_lo.values()), "topics": len(by_lo), "strongest": [title(x) for x in strongest],
            "needs": [title(x) for x in weakest]}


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
    cells = preparation.cells(db, rules=progress.rules(ctx.settings))
    for code, _, _ in SUBJECTS:
        recs = pathway.recommend(db, code, limit=1)
        next_id = recs[0]["lo_id"] if recs else None
        for r in recs:
            support_.append({"subject_name": NAMES[code], "text": f"{r['action']} {r['lo_code']} - {r['reason']}"})
        for o in curriculum.objectives(db, code):
            word, tone = _status(o, cells)
            if (cells.get(o["lo_id"]) or {}).get("state") in ("basic", "use", "strong"):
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
    return {"week": week_summary(db, cells), "days": days, "sessions": len(done), "minutes": minutes, "strengths": strengths[:8], "gaps": gaps,
            "support": support_, "readiness": readiness}


# ------------------------------------------------------------------ credits and account (0.65.0)
def topics_usable(db, rules=None) -> int:
    """How many topics she can use now: the topic's reached step is Use or higher (the same states My progress uses)."""
    cells = preparation.cells(db, rules=rules)
    return sum(1 for c in cells.values() if c.get("state") in ("use", "strong"))


def topup_view(ctx, ats: list) -> dict:
    """For the parent's cost-benefit table. `ats`: the times (seconds) of the top-ups, in any order.
    Returns {"answers": {at: n}, "topics_now": n, "topics_then": {at: n or None}}.
    Answers practised: accepted answers dated from the top-up's day up to the next top-up's day (the latest one runs to today).
    Topics she can use then: only where this computer noted it when the top-up was made; older ones are None."""
    from datetime import datetime
    db = ctx.db
    ats = sorted({int(a) for a in ats if a})
    day = lambda at: datetime.fromtimestamp(at).date().isoformat()
    rows = []
    for code, _, _ in SUBJECTS:
        rows += [str(r.get("session_date") or "")[:10] for r in scoring.evidence_rows(db, code)
                 if r["review_status"] == "accepted" and r.get("lo_id")]
    answers = {}
    for i, at in enumerate(ats):
        lo = day(at)
        hi = day(ats[i + 1]) if i + 1 < len(ats) else None
        answers[str(at)] = sum(1 for d in rows if d >= lo and (hi is None or d < hi))
    snaps = ctx.settings.get("topup_marks") or []
    then = {}
    for at in ats:
        near = [m for m in snaps if 0 <= at - int(m.get("t", 0)) <= 7200]      # noted when Recharge was pressed
        then[str(at)] = int(near[-1]["topics"]) if near else None
    last = max((d for d in rows if d), default="")
    idle = (date.today() - date.fromisoformat(last)).days if last else None
    return {"answers": answers, "topics_now": topics_usable(db, progress.rules(ctx.settings)), "topics_then": then,
            "idle_days": idle}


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
