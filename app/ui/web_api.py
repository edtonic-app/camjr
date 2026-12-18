"""Data for the new screens (v0.8.0). Plain Python on top of app.core - no Qt here, so it is tested on its own.

Every function returns JSON-ready dicts. The web screens show numbers, icons and short titles; the full
objective wording travels along for tooltips and the "Official wording" disclosure.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta

from app import support
from app.config import APP_VERSION, SUBJECTS
from app.core import cartoons, chapter_pictures, chapters, curriculum, pathway, planner, repository, scoring, sessions
from app.premium.lesson import lesson_mode

SUBJECT_KEYS = {"MATH": "math", "ENG": "eng", "SCI": "sci"}
SUBJECT_SHORT = {"MATH": "Maths", "ENG": "English", "SCI": "Science"}
STRAND_ICON = {"Biology": "leaf", "Chemistry": "flask", "Physics": "bolt", "Earth and space": "globe",
               "Thinking and working scientifically": "lens", "Science in context": "chat", "Number": "hash",
               "Algebra": "xvar", "Geometry and measure": "tri", "Statistics and probability": "bars",
               "Thinking and working mathematically": "lens", "Reading": "book", "Writing": "pen",
               "Speaking and listening": "chat", "Other": "doc"}
KIND_ICON = {"Revise": "revise", "Fix a gap": "flag", "Confirm mastery": "target", "Practise": "target", "New": "spark"}
TYPE_ICON = {"tutoring": "spark", "practice": "target", "diagnosis": "flag", "reassessment": "target", "retrieval": "revise"}
TYPE_WORD = {"tutoring": "Learn", "practice": "Practise", "diagnosis": "Fix a gap", "reassessment": "Confirm",
             "retrieval": "Revise"}
LEVEL_STEP = {"Not started": 0, "Getting started": 1, "Developing": 2, "Secure": 3, "Mastered": 4, "No objectives": 0}

_VERBS = ("describe", "explain", "know and use", "know that", "know", "understand that", "understand", "use",
          "identify", "recognise", "recognize", "deduce", "estimate", "calculate", "interpret", "discuss", "compare",
          "investigate", "evaluate", "analyse", "analyze", "develop", "make", "apply", "construct", "draw", "plan",
          "suggest", "decide", "sort", "present", "find", "solve", "write", "read", "explore", "consider", "show",
          "demonstrate", "summarise", "summarize", "infer")


_VAGUE = {"science", "issues", "examples", "equipment", "people", "uses", "conclusions", "experiments", "energy",
          "evidence", "results", "models", "symbols", "situation", "situations", "circumstances", "contexts",
          "different", "information", "features", "methods", "processes", "properties", "differences", "similarities"}
_CUT = {"is", "are", "occurs", "occur", "to", "which", "that", "when", "could", "can", "contain", "contains",
        "contribute", "contributes", "affect", "affects", "affected", "relate", "relates", "using", "by", "with",
        "including", "where", "whether"}


def short_title(lo: dict) -> str:
    """A few plain words for an objective (the full wording stays one hover away).
    Uses plain_language when the curriculum has it."""
    if lo.get("plain_language"):
        return lo["plain_language"].strip()
    t = re.sub(r"\s+", " ", (lo.get("lo_text") or "").strip())
    t = re.sub(r"^\(Demo objective[^)]*\)\s*", "", t)
    low = t.lower()
    for v in _VERBS:
        if low.startswith(v + " "):
            t = t[len(v) + 1:]
            break
    t = re.sub(r"^(what could happen to|what happens to|how to|how|what|that|why|when|and \w+|to)\s+", "", t, flags=re.I)
    t = re.sub(r"^(the|a|an|some)\s+", "", t, flags=re.I)
    body = t
    t = re.split(r"\s*(?:[;:(]|\. | e\.g\.)", t, maxsplit=1)[0]
    parts = t.split(", ")
    if len(parts) > 1 and len(parts[0].split()) > 2:
        t = parts[0]
    words = t.split()
    out = []
    for i, w in enumerate(words):
        lw = w.lower().strip(",")
        nxt = words[i + 1].lower() if i + 1 < len(words) else ""
        thin = len(out) == 1 and out[0].lower() in ("situation", "relationship", "way", "idea", "fact")
        if i >= 1 and not thin and (lw in _CUT or (lw == "and" and (nxt in _VERBS or nxt in ("how", "why", "the")))):
            break
        out.append(w)
        if len(out) >= 6:
            break
    t = " ".join(out).rstrip(".,")
    if len(out) >= 6 and len(words) > 6:
        t += "…"
    if len(out) == 1 and (len(out[0]) < 7 or out[0].lower() in _VAGUE) and len(words) > 1:
        bw = body.split()       # too vague on its own: show the opening words instead
        t = " ".join(bw[:6]).rstrip(".,") + ("…" if len(bw) > 6 else "")
    return (t[:1].upper() + t[1:]) if t else (lo.get("lo_code") or "")


def _code(lo_code: str) -> str:
    return re.sub(r"^\*?9", "", lo_code or "")


def _lo_brief(o: dict, subject: str) -> dict:
    strand = chapters.strand_of(subject, o["lo_code"], o.get("topic_name") or "")
    return {"lo_id": o["lo_id"], "code": o["lo_code"], "short_code": _code(o["lo_code"]), "title": short_title(o),
            "text": o.get("lo_text") or "", "subject": SUBJECT_KEYS.get(subject, "sci"), "strand": strand,
            "icon": STRAND_ICON.get(strand, "doc")}


def _state(o: dict) -> str:
    b = chapters.bucket(o)
    if o.get("retention_status") == "due":
        return "due"
    return {"mastered": "done", "provisional": "once", "review": "review", "learning": "learning",
            "not_started": "new"}[b]


# ------------------------------------------------------------------ shell
def shell(ctx, pending_update=None, pending_content=None) -> dict:
    from app.core import content
    db = ctx.db
    locked = content.repository_locked(ctx.settings, db)
    review = len(sessions.pending_evidence(db)) + len(sessions.report_issues(db))
    if not locked:
        try:
            review += len(repository.verification_queue(db))
        except Exception:  # noqa: BLE001
            pass
    show_review = support.shown()
    if not show_review:
        review = 0
    c = content.config(ctx.settings)
    return {"version": APP_VERSION, "theme": ctx.settings.get("ui_theme") or "light",
            "high_contrast": bool(ctx.settings.get("high_contrast")), "demo": bool(db.demo),
            "role": content.role(ctx.settings), "role_fixed": bool(__import__("app.edition", fromlist=["x"]).fixed_role()),
            "app_name": __import__("app.config", fromlist=["x"]).APP_NAME, "name": _learner_name(ctx), "content_version": c.get("installed_version") or 0,
            "review": review, "show_review": show_review, "update": pending_update, "content": pending_content,
            "tutor_level": tutor_level(ctx.settings), "show_level": ctx.settings.get("show_tutor_level") is not False,
            "learner": lesson_mode(),
            "backup": (ctx.settings.get("backup") or {}).get("last_success")}


def _learner_name(ctx) -> str:
    return curriculum.get_student(ctx.db).get("display_name") or ctx.settings.get("display_name") or ""


def tutor_level(settings) -> str:
    """The level chosen in the sidebar (Lite / Standard / Premium); lessons start with it."""
    v = settings.get("tutor_level")
    return v if v in ("lite", "standard", "premium") else "lite"      # the cheapest level until the learner picks another (0.32.3)


def lesson_title(db, session: dict) -> tuple[str, str]:
    """(a few plain words, the full wording) for a session's main objective - students never need the codes."""
    first = session["objectives"][0]
    o = curriculum.objective(db, lo_id=first["lo_id"]) or first
    head = "Power Up: " if session.get("power_error_id") else ""
    return head + short_title(o), (o.get("lo_text") or "").strip()


def thinking_steps(db, subject: str, lo_id: int) -> dict:
    """Which of the six thinking steps this objective's accepted records touch (0.29.0). A step with no record is
    left out, so the screen says nothing is recorded rather than guessing."""
    out: dict = {}
    rows = [r for r in scoring.evidence_rows(db, subject, lo_id=lo_id)
            if r["review_status"] == "accepted" and r.get("bloom_level") in scoring.BLOOM_ORDER]
    for level in scoring.BLOOM_ORDER:
        mine = [r for r in rows if r["bloom_level"] == level]
        if mine:
            alone = [r for r in mine if r["support_level"] == "independent" and (r["available"] or 0) > 0]
            marks = sum(r["available"] for r in alone)
            out[level] = {"shown": bool(marks) and sum(r["awarded"] or 0 for r in alone) / marks >= 0.6}
    return out


# ------------------------------------------------------------------ dashboard cards
def _local_day(stamp: str | None) -> date | None:
    try:
        d = datetime.fromisoformat((stamp or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return (d.astimezone() if d.tzinfo else d).date()


def _dashboard(db) -> dict:
    """Syllabus totals, the last seven days, the pace forecast and what needs attention - all from the records."""
    total = started = mastered = 0
    attention = []
    for code, name, _ in SUBJECTS:
        for o in curriculum.objectives(db, code):
            b = chapters.bucket(o)
            total += 1
            started += b != "not_started"
            mastered += b == "mastered"
            due = o.get("retention_status") == "due"
            if b == "review" or due:
                attention.append((0 if b == "review" else 1, {
                    **_lo_brief(o, code), "subject_code": code, "subject_name": name,
                    "why": "Needs another look" if b == "review" else "Revision due",
                    "session_type": chapters.suggested_type(o)}))
    rows = db.student.execute("SELECT so.lo_id, COALESCE(s.started_at, s.created_at), s.total_time_seconds, s.session_id "
                              "FROM learning_sessions s LEFT JOIN session_objectives so ON so.session_id=s.session_id "
                              "WHERE s.status IN ('completed','partial')").fetchall()
    today_ = date.today()
    first_seen: dict = {}
    seconds: dict = {}
    for lo_id, stamp, secs, sid in rows:
        day = _local_day(stamp)
        if day is None:
            continue
        seconds[sid] = (day, secs or 0)
        if lo_id is not None and (lo_id not in first_seen or day < first_seen[lo_id]):
            first_seen[lo_id] = day
    days = [today_ - timedelta(days=n) for n in range(6, -1, -1)]
    week_days = [{"label": f"{d:%a}"[0], "today": d == today_,
                  "minutes": round(sum(s for day, s in seconds.values() if day == d) / 60)} for d in days]
    streak, d = 0, today_
    active = {day for day, _ in seconds.values()}
    if d not in active:
        d -= timedelta(days=1)
    while d in active:
        streak += 1
        d -= timedelta(days=1)
    # forecast: new objectives begun in the last four weeks
    pace = sum(1 for d_ in first_seen.values() if d_ > today_ - timedelta(days=28)) / 4
    remaining = total - started
    finish = None
    if pace and remaining:
        end = today_ + timedelta(days=round(remaining / pace * 7))
        finish = f"{end.day} {end:%b %Y}"
    attention.sort(key=lambda a: a[0])
    return {"syllabus": {"total": total, "started": started, "mastered": mastered,
                         "pct": round(100 * started / total) if total else 0,
                         "mastered_pct": round(100 * mastered / total) if total else 0},
            "week_days": week_days, "streak": streak,
            "forecast": {"date": finish, "remaining": remaining, "per_week": round(pace, 1)},
            "attention": [a for _, a in attention[:3]]}


# ------------------------------------------------------------------ today
def _subject_rings(db) -> list[dict]:
    out = []
    for code, name, _ in SUBJECTS:
        objs = curriculum.objectives(db, code)
        counts = {b: 0 for b in chapters.BUCKETS}
        due = 0
        for o in objs:
            counts[chapters.bucket(o)] += 1
            due += 1 if o.get("retention_status") == "due" else 0
        total = sum(counts.values())
        started = total - counts["not_started"]
        out.append({"code": code, "key": SUBJECT_KEYS[code], "name": name, "total": total, "started": started,
                    "pct": round(100 * started / total) if total else 0,
                    "mastered": counts["mastered"], "mastered_pct": round(100 * counts["mastered"] / total) if total else 0,
                    "due": due, "level": LEVEL_STEP.get(chapters.level(counts)[1], 0)})
    return out


def today(ctx) -> dict:
    db = ctx.db
    student = curriculum.get_student(db)
    name = student.get("display_name") or ctx.settings.get("display_name") or ""
    h = datetime.now().hour
    greeting = "Good morning" if h < 12 else ("Good afternoon" if h < 18 else "Good evening")
    data = {"greeting": greeting, "name": name, "date": f"{date.today():%a %d %b}",
            "curriculum": curriculum.curriculum_loaded(db), "plan": [], "week": [], "subjects": [],
            "unfinished": [], "missing_reports": 0}
    if not data["curriculum"]:
        return data
    data["subjects"] = _subject_rings(db)
    data.update(_dashboard(db))
    for s in sessions.unfinished_sessions(db):
        codes = s["lo_codes"] or ""
        if lesson_mode():                               # a learner reads the topic, not the codes
            codes = lesson_title(db, sessions.get_session(db, s["session_id"]))[0]
        data["unfinished"].append({"session_id": s["session_id"], "subject": SUBJECT_KEYS.get(s.get("subject_code"), "sci"),
                                   "subject_name": s["subject_name"], "codes": codes,
                                   "status": s["status"]})
    data["missing_reports"] = len(sessions.missing_reports(db))
    if planner.config(ctx.settings).get("enabled", True):
        try:
            days = planner.week_plan(db, ctx.settings)
        except Exception:  # noqa: BLE001 - the plan must never stop Today from showing
            days = []
        for d in days:
            data["week"].append({"day": f"{d.day:%a}"[0], "date": d.day.isoformat(), "today": d.is_today,
                                 "rest": d.rest, "past": d.past, "done_count": d.sessions_done,
                                 "items": [{"subject": SUBJECT_KEYS.get(i.subject, "sci"), "done": i.done} for i in d.items]})
            if d.is_today:
                for i in d.items:
                    o = curriculum.objective(db, lo_id=i.lo_id) or {"lo_code": i.lo_code, "lo_text": i.lo_text,
                                                                    "lo_id": i.lo_id}
                    q = len(repository.items_for_lo(db, ctx.settings, i.lo_code, ("question",)))
                    data["plan"].append({**_lo_brief(o, i.subject), "subject_code": i.subject, "kind": i.kind,
                                         "kind_icon": KIND_ICON.get(i.kind, "spark"), "session_type": i.session_type,
                                         "reason": i.reason, "done": i.done, "questions": q,
                                         "minutes": 30})
                data["rest_today"] = d.rest
    if not data["plan"]:
        # no plan (planner off or rest day): offer the top suggestion per subject
        for code, _, _ in SUBJECTS:
            for r in pathway.recommend(db, code, limit=1):
                o = curriculum.objective(db, lo_id=r["lo_id"])
                if o:
                    data["plan"].append({**_lo_brief(o, code), "subject_code": code, "kind": r["action"],
                                         "kind_icon": TYPE_ICON.get(r["session_type"], "spark"),
                                         "session_type": r["session_type"], "reason": r["reason"], "done": False,
                                         "questions": len(repository.items_for_lo(db, ctx.settings, o["lo_code"],
                                                                                 ("question",))),
                                         "minutes": 30, "suggestion": True})
    data["week_minutes"] = _week_minutes(db)
    return data


def _week_minutes(db) -> int:
    monday = date.fromordinal(date.today().toordinal() - date.today().weekday()).isoformat()
    row = db.student.execute("SELECT COALESCE(SUM(total_time_seconds),0) FROM learning_sessions "
                             "WHERE status IN ('completed','partial') AND COALESCE(started_at, created_at) >= ?",
                             (monday,)).fetchone()
    return round((row[0] or 0) / 60)


# ------------------------------------------------------------------ learn
def learn(ctx, subject: str | None = None) -> dict:
    db = ctx.db
    subject = subject or "MATH"
    ov = chapters.overview(db, subject)
    strands = []
    for s in ov:
        chs = []
        for ch in s.chapters:
            objs = []
            for o in ch.objectives:
                b = _lo_brief(o, subject)
                rec = o.get("rec")
                objs.append({**b, "state": _state(o), "session_type": o["session_type"],
                             "suggested": bool(o.get("suggested")), "rank": rec["rank"] if rec else None,
                             "action": rec["action"] if rec else None, "reason": rec["reason"] if rec else None})
            chs.append({"topic_id": ch.topic_id, "name": ch.name, "started": ch.started, "total": ch.total,
                        "pct": ch.coverage, "level": LEVEL_STEP.get(ch.level[1], 0), "suggested": ch.suggested,
                        "objectives": objs})
        strands.append({"name": s.name, "icon": STRAND_ICON.get(s.name, "doc"), "started": s.started, "total": s.total,
                        "pct": s.coverage, "level": LEVEL_STEP.get(s.level[1], 0), "due": s.due,
                        "suggested": s.suggested, "chapters": chs})
    recs = pathway.recommend(db, subject, limit=3)
    return {"subject": subject, "key": SUBJECT_KEYS.get(subject, "sci"), "strands": strands,
            "top": [r["lo_id"] for r in recs]}


def _artwork(paths, code: str) -> dict | None:
    """The topic card's picture and words: one published picture at random, else the topic's cartoon. The plain words
    written in Studio come first, then the cartoon's own words."""
    card = cartoons.get(paths, code)
    picture = chapter_pictures.pick(paths, code)
    words = chapter_pictures.about(paths, code) or (card or {}).get("about", "")
    if not picture:
        return {**card, "about": words} if card else ({"about": words} if words else None)
    return {"about": words, **picture}


def objective(ctx, lo_id: int) -> dict:
    db = ctx.db
    o = curriculum.objective(db, lo_id=lo_id)
    if not o:
        return {}
    subject = o["subject_code"]
    b = _lo_brief(o, subject)
    recs = {r["lo_id"]: r for r in pathway.recommend(db, subject, limit=200)}
    rec = recs.get(lo_id)
    stype = rec["session_type"] if rec else chapters.suggested_type(o)
    n_sessions = db.student.execute("SELECT COUNT(*) FROM session_objectives so JOIN learning_sessions s "
                                    "ON s.session_id=so.session_id WHERE so.lo_id=? AND s.status IN ('completed','partial')",
                                    (lo_id,)).fetchone()[0]
    prereqs = []
    for p in repository.prerequisites_for(db, o["lo_code"], verified_only=True):
        po = curriculum.objective(db, lo_code=p["prerequisite_lo_code"])
        if po:
            prereqs.append({**_lo_brief(po, subject), "state": _state(po)})
    provider = (ctx.settings.get("providers") or {}).get(subject, "chatgpt")
    from app.config import PROVIDERS
    return {**b, "subject_code": subject, "state": _state(o), "session_type": stype,
            "plain": (o.get("plain_language") or "").strip(), "steps": thinking_steps(db, subject, lo_id),
            "cartoon": _artwork(db.paths, o["lo_code"]),
            "mindmap": chapter_pictures.mindmap(db.paths, o["lo_code"]),
            "has_infograph": chapter_pictures.has_infograph(db.paths, o["lo_code"]),
            "types": [{"key": k, "word": TYPE_WORD[k], "icon": TYPE_ICON[k]} for k in
                      ("retrieval", "practice", "tutoring", "reassessment", "diagnosis")],
            "last_score": o.get("latest_score_pct"), "sessions": n_sessions,
            "questions": len(repository.items_for_lo(db, ctx.settings, o["lo_code"], ("question",))),
            "reason": rec["reason"] if rec else None, "action": rec["action"] if rec else None,
            "prerequisites": prereqs, "tutor": PROVIDERS.get(provider, {}).get("name", provider), "minutes": 30}
