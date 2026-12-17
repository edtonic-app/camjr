"""Mark Hunter (17 Dec 2026): students' answers for the learner to mark, made once here and sent to learners.

For each learning objective Studio takes a few real question parts that have their real mark scheme. The AI splits the
scheme into its mark points and writes students' answers, saying which point each line earns. A second call then marks
those answers without seeing that key, and an answer is kept only if both agree on every line.
"""
from __future__ import annotations

import hashlib

from app.core import markhunter_bank as bank
from app.studio import extract, mapping, modelchoice
from app.studio.library import SUBJECTS, Library
from app.studio.store import now

TASK = "generate"
QUESTIONS_PER_TOPIC = 3
TRIES_PER_TOPIC = 7              # parts tried before giving up on a topic
ANSWERS_ASKED = 6
AT_ONCE = 12                     # topics made by one press of the button

WRITE = """Below is one question part from a Cambridge Lower Secondary Checkpoint {subject} paper, with its real mark scheme.
It will be used in a game where a 14-year-old plays the examiner and marks other students' answers.

First decide whether it can be used. It can NOT be used if it needs a figure, table, passage, earlier part or anything
else that is not in the text below, if the mark scheme is unclear, or if fewer than two separate marks can be told apart.
Then reply {{"skip": "why, in a few words"}} and nothing else.

Otherwise:
1. "points": split the mark scheme into its {marks} separate marks, in order. "label" is the scheme's own label if it prints
   one (M1, A1, B1), otherwise "Mark 1", "Mark 2". Labels must all be different (B1, B1 becomes B1a, B1b). "text" is what
   that mark is given for, in the scheme's words or very close to them. Add nothing the scheme does not say.
2. "answers": {n} answers as different students might write them, each with "who" (a first name) and 2 to 5 short "lines".
   Each line either earns exactly one point: "mark" is its label and "reason" is "". Or it earns nothing: "mark" is "" and
   "reason" is exactly one of: {reasons}.
   Every answer has at least one line that earns nothing. A point is earned at most once in an answer. Across the answers,
   include full marks with an extra line, no marks at all, and method right but answer wrong. Lines that earn nothing must
   look tempting. No line may be a borderline case that two examiners could mark differently. Each line must be markable
   from the scheme alone.
   "why" is one short sentence to the student saying why that line gets what it gets.
Write maths in ordinary characters (x², √, ×, ÷), never LaTeX. British spelling.

Reply with one JSON object and nothing else:
{{"points": [{{"label": "M1", "text": "..."}}], "answers": [{{"who": "Zoya", "lines": [{{"text": "...", "mark": "M1", "reason": "", "why": "..."}}]}}]}}

QUESTION ({marks} marks)
{text}

MARK SCHEME
{scheme}"""

CHECK = """You are an examiner. Mark each line of each answer below against the mark scheme points. For every line give the label of the
one point it earns, or "" if it earns nothing. A point is earned at most once in an answer, by the first line that earns it.

QUESTION
{text}

MARK SCHEME POINTS
{points}

ANSWERS
{answers}

Reply with one JSON object and nothing else, with one list per answer and one label or "" per line, in order:
{{"marks": [["M1", "", "A1"]]}}"""


class MarkHunterError(Exception):
    pass


def candidates(lib: Library) -> dict[str, list[dict]]:
    """{lo_code: [usable question part]}: official questions of 2 to 5 marks, with a mark scheme and no figure."""
    out: dict[str, list[dict]] = {}
    for code, pairs in mapping.usable_by_outcome(lib).items():
        for r, i in pairs:
            if r.get("type") != "qp" or r.get("origin") != "official" or r.get("deleted") or i.get("deleted") or i.get("origin") == "generated":
                continue
            try:
                marks = int(i.get("marks") or i.get("ms_marks"))
            except (TypeError, ValueError):
                continue
            text = " ".join(str(i.get("text") or "").split())
            scheme = " ".join(str(i.get("mark_scheme") or i.get("answer") or "").split())
            if 2 <= marks <= 5 and text and scheme and len(text) <= 900 and not str(i.get("diagram") or "").strip():
                out.setdefault(code, []).append({"id": i["id"], "text": text, "scheme": scheme[:1500], "marks": marks})
    for parts in out.values():
        parts.sort(key=lambda p: hashlib.sha1(p["id"].encode()).hexdigest())     # a fixed mix of years and papers
    return out


def banks(lib: Library) -> dict[str, dict]:
    out = {}
    for rec in lib.store.all("markhunter"):
        kept = bank.clean_topic(rec)
        if kept and rec.get("lo") and not rec.get("deleted"):
            out[rec["lo"]] = kept
    return out


def screen(lib: Library) -> dict:
    have, can = banks(lib), candidates(lib)
    objectives = {o["lo_code"]: o for o in lib.curriculum()["objectives"]}
    tried = {r.get("lo") for r in lib.store.all("markhunter") if r.get("failed")}
    waiting = [c for c in can if c in objectives and c not in have]
    ready = sorted((c for c in waiting if c not in tried)) + sorted(c for c in waiting if c in tried)
    choice = modelchoice.get(lib)
    n = min(len(ready), AT_ONCE)
    return {"topics": [{"code": c, "subject": SUBJECTS[b["subject"]], "text": (objectives.get(c) or {}).get("lo_text") or c,
                        "answers": sum(len(q["answers"]) for q in b["questions"]), "questions": b["questions"]} for c, b in sorted(have.items())],
            "waiting": len(ready), "next": ready[:AT_ONCE], "none": len([c for c in objectives if c not in can and c not in have]),
            "cost": round(modelchoice.rupees(choice, TASK, "", 2400 * n * QUESTIONS_PER_TOPIC, 2300 * n * QUESTIONS_PER_TOPIC), 1)}


def _json(text: str) -> dict:
    try:
        data = extract.parse_reply(text or "", need_items=False)
    except ValueError:
        return {}
    return data if isinstance(data, dict) else {}


def one_question(subject: str, part: dict, ai, code: str) -> dict | None:
    """One checked question with its answers, or None if this part cannot be used."""
    ask = WRITE.format(subject=SUBJECTS[subject], marks=part["marks"], n=ANSWERS_ASKED, reasons="; ".join(bank.REASONS),
                       text=part["text"], scheme=part["scheme"])
    raw = _json(ai(TASK, [{"role": "user", "content": ask}], subject=subject, file=code, max_tokens=12000).get("text"))
    if raw.get("skip") or not isinstance(raw.get("points"), list) or len(raw["points"]) != part["marks"]:
        return None
    q = bank.clean_question({"id": part["id"], "text": part["text"], "points": raw["points"], "answers": raw.get("answers")})
    if not q:
        return None
    ask = CHECK.format(text=part["text"], points="\n".join(f"{p['label']}: {p['text']}" for p in q["points"]),
                       answers="\n\n".join(f"Answer {n}\n" + "\n".join(f"- {l['text']}" for l in a["lines"]) for n, a in enumerate(q["answers"], 1)))
    second = _json(ai(TASK, [{"role": "user", "content": ask}], subject=subject, file=code, max_tokens=6000).get("text")).get("marks")
    if not isinstance(second, list) or len(second) != len(q["answers"]):
        return None
    q["answers"] = [a for a, got in zip(q["answers"], second)
                    if isinstance(got, list) and [str(x or "") for x in got] == [l["mark"] for l in a["lines"]]]
    return q if q["answers"] else None


def make(lib: Library, codes: list[str], ai, progress=lambda t: None) -> dict:
    can = candidates(lib)
    objectives = {o["lo_code"]: o for o in lib.curriculum()["objectives"]}
    made = empty = 0
    for n, code in enumerate(codes, 1):
        o = objectives.get(code)
        if not o:
            continue
        questions = []
        for part in can.get(code, [])[:TRIES_PER_TOPIC]:
            progress(f"Topic {n} of {len(codes)}: {code}, question {len(questions) + 1}")
            q = one_question(o["subject"], part, ai, code)
            if q:
                questions.append(q)
            if len(questions) >= QUESTIONS_PER_TOPIC and sum(len(x["answers"]) for x in questions) >= bank.ROUND:
                break
        topic = bank.clean_topic({"subject": o["subject"], "questions": questions})
        if topic:
            lib.store.write("markhunter", code, {"lo": code, **topic, "made_at": now(), "failed": False, "deleted": False}, action="Mark Hunter answers made")
            made += 1
        else:
            lib.store.write("markhunter", code, {"lo": code, "failed": True, "deleted": False}, action="Mark Hunter: too few answers passed")
            empty += 1
    return {"made": made, "empty": empty}


def remove(lib: Library, code: str) -> None:
    if lib.store.get("markhunter", code):
        lib.store.write("markhunter", code, {"deleted": True}, action="Mark Hunter answers removed")


def to_publish(lib: Library) -> dict[str, dict]:
    """{server part: {topics}}: one part per subject, so no single row on the server gets too big."""
    out = {f"markhunter_{s.lower()}": {"topics": {}} for s in ("MATH", "ENG", "SCI")}
    for code, b in sorted(banks(lib).items()):
        out[f"markhunter_{b['subject'].lower()}"]["topics"][code] = b
    return out
