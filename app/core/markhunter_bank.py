"""The shape of a Mark Hunter bank, checked in one place: Studio checks before it keeps one, the learner's app before it plays one.

A topic's bank is a list of questions. Each question is a real exam question part with the mark points of its real mark
scheme, and a few students' answers to it. Every line of an answer either earns one of the points (`mark` is that point's
label) or earns nothing (`mark` is "" and `reason` is one of REASONS).
"""
from __future__ import annotations

REASONS = ["Repeats the question", "Rule written, not used", "Wrong method", "Answer is wrong", "Correct but not asked for",
           "Too vague", "Not finished", "Same point again", "Names it but no effect"]
ROUND = 5                 # answers in one round, and the fewest a topic needs to be playable


def _text(x, most: int) -> str:
    t = " ".join(str(x or "").split()) if isinstance(x, (str, int, float)) and not isinstance(x, bool) else ""
    return t if 0 < len(t) <= most else ""


def clean_answer(raw, labels: list[str]) -> dict | None:
    if not isinstance(raw, dict) or not isinstance(raw.get("lines"), list) or not 2 <= len(raw["lines"]) <= 6:
        return None
    lines, used = [], set()
    for l in raw["lines"]:
        if not isinstance(l, dict):
            return None
        text, why, mark, reason = _text(l.get("text"), 260), _text(l.get("why"), 260), str(l.get("mark") or ""), str(l.get("reason") or "")
        if not text or not why:
            return None
        if mark:
            if mark not in labels or mark in used or reason:
                return None
            used.add(mark)
        elif reason not in REASONS:
            return None
        lines.append({"text": text, "mark": mark, "reason": reason, "why": why})
    if all(l["mark"] for l in lines):          # "Why it gets nothing" needs a line that gets nothing
        return None
    return {"who": _text(raw.get("who"), 24) or "A student", "lines": lines}


def clean_question(raw) -> dict | None:
    if not isinstance(raw, dict):
        return None
    text = _text(raw.get("text"), 900)
    points = []
    for p in raw.get("points") if isinstance(raw.get("points"), list) else []:
        label, what = (_text(p.get("label"), 16), _text(p.get("text"), 400)) if isinstance(p, dict) else ("", "")
        if not label or not what or label.lower() in ("nothing", "a mark") or label in [x["label"] for x in points]:
            return None
        points.append({"label": label, "text": what})
    if not text or not 2 <= len(points) <= 5:
        return None
    labels = [p["label"] for p in points]
    answers = [a for a in (clean_answer(x, labels) for x in (raw.get("answers") if isinstance(raw.get("answers"), list) else [])) if a]
    if not answers:
        return None
    return {"id": _text(raw.get("id"), 120) or text[:60], "text": text, "points": points, "answers": answers[:12]}


def clean_topic(raw) -> dict | None:
    if not isinstance(raw, dict) or raw.get("subject") not in ("MATH", "ENG", "SCI"):
        return None
    questions = [q for q in (clean_question(x) for x in (raw.get("questions") if isinstance(raw.get("questions"), list) else [])) if q]
    if sum(len(q["answers"]) for q in questions) < ROUND:
        return None
    return {"subject": raw["subject"], "questions": questions}
