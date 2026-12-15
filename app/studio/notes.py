"""Lesson notes: what an expert teacher would prepare for one learning objective, written by AI from the whole material.

Owner, 13 Dec 2026:

* The textbook is what to teach, the workbook how it is practised, question papers and mark schemes how it is examined.
  The books are the source of truth and Cambridge Checkpoint is the goal, but the AI is not limited to them: where
  the material says nothing it uses its own knowledge.
* Nothing waits for a person. Everything read is used (only what a person rejected is left out); doubtful readings are
  marked so the writer can judge them. A second AI pass checks new notes; if they fail, the old notes stay.
* Nothing runs by itself. Each set of notes remembers what it was built from, so Studio can show what has changed.
* Notes reach learners only when the owner publishes.
"""
from __future__ import annotations

import hashlib
import re

from app.studio import examiner, extract, mapping, modelchoice
from app.studio.library import SUBJECTS, Library
from app.studio.store import now

MAX_SOURCE = 90_000          # characters of material sent for one objective
MAX_QUESTIONS = 25           # past questions of one objective
MAX_PASSAGE = 6_000          # characters of one insert text sent with its questions
MAX_NOTES = 9_000            # characters of notes sent with every lesson message
MAX_PICTURES = 4             # pages with figures sent again as pictures
MAX_STYLE = 4_000
KEPT_VERSIONS = 5

# goes to the tutor at the head of the notes
TUTOR_STANCE = (
    "Your job is to get this student ready for Cambridge Checkpoint on this objective. The objective and the notes "
    "below are your source of truth for what to teach: cover their ideas and use their terms and methods. Teach like "
    "an expert teacher who is not limited to them: use your own subject knowledge to explain, give fresh texts and "
    "examples, ask in the ways Checkpoint asks and fill gaps. Never ask a model question word for word, never refer "
    "to a text the student cannot see, and give everything needed to answer. Never contradict the syllabus.")

SECTIONS = ("What to teach", "Words and methods", "How it is practised, easy to hard", "How Checkpoint asks and marks",
            "Model questions", "Common mistakes", "From my own knowledge")

# Bloom's levels, lowest first; the writer says how far each objective can honestly go (owner, 14 Dec 2026)
LEVELS = ("Remember", "Understand", "Apply", "Analyse", "Evaluate", "Create")
_TOP = re.compile(r"\n[ \t*#_-]*Highest level[ \t*_]*:[ \t*_]*(" + "|".join(LEVELS) + r")[ \t*_.]*$", re.I)

WRITER = """You are preparing lesson notes for a tutor who teaches one Cambridge Lower Secondary Stage 9 {subject} \
learning objective to a 14-year-old getting ready for Cambridge Checkpoint.

The textbook pages below are what to teach. The workbook pages are how it is practised. Past questions and mark \
schemes are how it is examined and what earns the marks. Treat them as your source of truth, and use your judgement \
as an expert teacher: the reading may have mistakes, pieces may be cut off, and the material may cover other \
objectives too. Leave out what does not serve this objective. Where the material says nothing, use your own knowledge \
of the subject and of Checkpoint freely; never leave a gap because the books did.

Rules:
- Plain text, under {limit} characters, with exactly these headings: {headings}.
- Model questions: two or three of your OWN, each with any text or data it needs written out in full and a full-mark \
answer. Solve each yourself first. Only the expected answer may fit the clues you give.
- Never copy a past-paper question or its reading text. Never mention a page, figure or text the student cannot see.
- Under "From my own knowledge" list what you added that is not in the material, or write "Nothing".
- After that add one last line, exactly "Highest level: X", where X is the highest of Remember, Understand, Apply, \
Analyse, Evaluate and Create that this objective can honestly reach. Many cannot reach Create.

{objective}"""

CHECKER = """You check lesson notes before a tutor uses them with a 14-year-old. Objective: {objective}

Fail the notes only for a real fault: a wrong fact or wrong answer; a model question that cannot be answered from what \
it gives, or where another answer fits as well; a reference to a page, figure or text that is not written out; a past \
question copied; a sentence cut off; or notes that miss the objective.

Reply with one JSON object and nothing else: {{"ok": true or false, "problems": ["<one fault, plainly>"]}}

NOTES:
{notes}"""

STYLE = """You know Cambridge Checkpoint {subject} (Lower Secondary Stage 9). In under {limit} characters of plain \
text, say how its questions are asked and marked: the question forms, the command words and what each asks for, how \
many marks typically go with what, what a marker accepts and rejects, and the ways marks are commonly lost.
{basis}"""


class NotesError(Exception):
    pass


def split_top(text: str) -> tuple[str, str]:
    """(notes without the last "Highest level" line, that level or '')."""
    m = _TOP.search("\n" + text)
    if not m:
        return text, ""
    return ("\n" + text)[:m.start()].strip(), m[1].capitalize()


# ------------------------------------------------------------------ what an objective is built from
def _linked(m: dict | None) -> set[str]:
    """The objectives a piece belongs to. A person's choice wins; otherwise every suggestion counts, sure or not."""
    if not m or m.get("status") == "rejected":
        return set()
    if m.get("status") in ("approved", "manual"):
        return set(m.get("outcomes") or [])
    return set(m.get("outcomes") or []) | set(m.get("ai_outcomes") or [])


def index(lib: Library) -> dict:
    """The library sorted for this module, built once per change (there are hundreds of objectives)."""
    key = lib.store.revision("resource", "item", "mapping", "exreport", "exreading")
    cached = getattr(lib, "_notes_index", None)
    if cached and cached[0] == key:
        return cached[1]
    resources = {r["id"]: r for r in lib.store.all("resource")}
    matches = {m["id"]: m for m in lib.store.all("mapping")}
    pieces: dict[str, list] = {}
    for item in lib.store.all("item"):
        if item["resource"] in resources and item.get("status") != "rejected":
            pieces.setdefault(item["resource"], []).append(item)
    books_for: dict[str, set] = {}
    questions_for: dict[str, list] = {}
    for rid, items in pieces.items():
        items.sort(key=lambda i: (i.get("origin") == "generated", i.get("seq", 0), i["id"]))
        book = resources[rid]["type"] != "qp"
        for item in items:
            for code in _linked(matches.get(item["id"])):
                if book:
                    books_for.setdefault(code, set()).add(rid)
                elif item.get("type") != "passage":
                    questions_for.setdefault(code, []).append(item)
    reported: dict[str, list] = {}
    for p in examiner.placed(lib, lambda iid: _linked(matches.get(iid))):
        for code in p["codes"]:
            reported.setdefault(code, []).append(p)
    built = {"resources": resources, "pieces": pieces, "books_for": books_for, "questions_for": questions_for,
             "examiner_for": reported}
    lib._notes_index = (key, built)
    return built


def sources(lib: Library, o: dict) -> dict:
    """{books: [(resource, [items])], questions: [(resource, item)], passages: {rid: [items]}} for one objective.

    Books: every chapter with at least one piece linked to the objective, WHOLE and in order, so that a task never
    arrives without the text it is about. With none linked, the chapters uploaded under the same syllabus strand."""
    ix = index(lib)
    code, resources = o["lo_code"], ix["resources"]
    rids = ix["books_for"].get(code) or {
        rid for rid, r in resources.items() if r["type"] != "qp" and r.get("chapter") and r["chapter"] == o.get("chapter")}
    order = {"textbook": 0, "workbook": 1}
    books = [(resources[rid], ix["pieces"].get(rid, [])) for rid in
             sorted(rids, key=lambda x: (order.get(resources[x]["type"], 2), resources[x].get("title") or ""))]
    books = [(r, items) for r, items in books if items]
    questions = [(resources[i["resource"]], i) for i in ix["questions_for"].get(code, [])]
    questions.sort(key=lambda x: (-(x[0].get("year") or 0), x[0]["id"], x[1].get("seq", 0)))
    passages = {r["id"]: [i for i in ix["pieces"].get(r["id"], []) if i.get("type") == "passage"] for r, _ in questions}
    return {"books": books, "questions": questions[:MAX_QUESTIONS], "passages": passages,
            "examiner": ix["examiner_for"].get(code, [])}


def _hash(items: list[dict]) -> str:
    h = hashlib.sha256()
    for i in items:
        h.update("\x1f".join(str(i.get(f) or "") for f in ("type", "text", "answer", "mark_scheme", "diagram")).encode("utf-8"))
        h.update(b"\x1e")
    return h.hexdigest()[:20]


def fingerprint(found: dict) -> dict:
    """{resource id: {title, hash}}: what the notes were built from."""
    out = {r["id"]: {"title": r["title"], "type": r["type"], "hash": _hash(items)} for r, items in found["books"]}
    by_paper: dict[str, list] = {}
    for r, item in found["questions"]:
        by_paper.setdefault(r["id"], [r, []])[1].append(item)
    for rid, (r, items) in by_paper.items():
        items = sorted(items, key=lambda i: i["id"]) + found["passages"].get(rid, [])
        out[rid] = {"title": r["title"], "type": "qp", "hash": _hash(items)}
    by_report: dict[str, list] = {}
    for p in found["examiner"]:
        by_report.setdefault(p["report"], []).append(p)
    for xid, points in by_report.items():
        out[xid] = {"title": f"Examiner report {points[0]['series']}", "type": "report", "hash": examiner.digest(points)}
    return out


def _doubt(item: dict) -> str:
    return " [read with doubt]" if item.get("status") in ("review", "doubt") or item.get("flags") else ""


def _piece(item: dict) -> str:
    bits = [f"({item.get('type') or 'text'}{_doubt(item)}) {item.get('text') or ''}".strip()]
    if item.get("diagram"):
        bits.append(f"[Figure: {item['diagram']}]")
    if item.get("answer"):
        bits.append(f"Answer: {item['answer']}")
    return "\n".join(bits)


def source_text(found: dict) -> str:
    """The material as the writer gets it. Past questions first in the budget: they are short and say what is examined."""
    asked, shown = [], set()
    for r, q in found["questions"]:
        lines = []
        if r["id"] not in shown:
            shown.add(r["id"])
            for p in found["passages"].get(r["id"], []):
                lines.append(f"Reading text of this paper (do not copy it into the notes):\n{(p.get('text') or '')[:MAX_PASSAGE]}")
        label = f"{q.get('number') or ''}{'(' + q['sub'] + ')' if q.get('sub') else ''}"
        lines.append(f"{r['title']}, question {label}{_doubt(q)}, {q.get('marks') or '?'} marks: {q.get('text') or ''}")
        if q.get("diagram"):
            lines.append(f"[Figure: {q['diagram']}]")
        if q.get("mark_scheme") or q.get("answer"):
            lines.append(f"Marking: {q.get('mark_scheme') or q.get('answer')}")
        asked.append("\n".join(lines))
    exam = "\n\n".join(asked)[:MAX_SOURCE // 3]
    said = examiner.prompt_block(found["examiner"])
    room = MAX_SOURCE - len(exam) - len(said)
    books = []
    share = room // max(1, len(found["books"]))
    for r, items in found["books"]:
        body = "\n".join(_piece(i) for i in items if i.get("type") != "passage")
        if len(body) > share:
            body = body[:share] + "\n[the rest of this chapter was left out to keep within limits]"
        books.append(f"== {r['type'].upper()}: {r['title']} ==\n{body}")
    parts = books + ([f"== PAST QUESTIONS ==\n{exam}"] if exam else []) + ([said] if said else [])
    return "\n\n".join(parts) or "There is no material for this objective yet. Write from your own knowledge."


def figure_pages(found: dict) -> list[tuple[dict, int]]:
    """Pages whose figures are worth looking at again: [(resource, page)]."""
    out, seen = [], set()
    everything = [(r, i) for r, items in found["books"] for i in items] + found["questions"]
    for r, item in everything:
        key = (r["id"], item.get("page"))
        if item.get("diagram") and item.get("page") and key not in seen:
            seen.add(key)
            out.append((r, int(item["page"])))
    return out[:MAX_PICTURES]


def _pictures(lib: Library, found: dict, page_picture) -> list[dict]:
    content = []
    if page_picture is None:
        return content
    for r, page in figure_pages(found):
        files = r.get("files") or {}
        f = files.get("chapter") or files.get("qp")
        if not f:
            continue
        try:
            url = page_picture(lib.path(f["path"]), page)
        except Exception:  # noqa: BLE001 - a picture that cannot be drawn leaves the written description
            continue
        if url:
            content += [{"type": "text", "text": f"A page with a figure, from {r['title']}:"},
                        {"type": "image_url", "image_url": {"url": url}}]
    return content


# ------------------------------------------------------------------ the records
def get(lib: Library, lo_code: str) -> dict | None:
    rec = lib.store.get("notes", lo_code)
    return rec if rec and not rec.get("deleted") else None


def text_of(lib: Library, lo_code: str) -> str:
    return (get(lib, lo_code) or {}).get("text") or ""


def block(lib: Library, lo_code: str) -> str:
    """The notes as the tutor gets them, or ''."""
    text = text_of(lib, lo_code)
    return f"<lesson_notes>\nFor you only. {TUTOR_STANCE}\n\n{text}\n</lesson_notes>" if text else ""


def reports_for(lib: Library, lo_code: str) -> list[dict]:
    """What learners reported as wrong and no notes have taken into account yet."""
    seen = set((lib.store.get("notes", lo_code) or {}).get("reports_seen") or [])
    return [r for r in lib.store.all("report") if r.get("lo_code") == lo_code and r["id"] not in seen]


def changes(lib: Library, o: dict, found: dict | None = None) -> dict:
    """{state: current | changed | new | empty | failed, why: [...]}."""
    found = found or sources(lib, o)
    have = get(lib, o["lo_code"])
    now_is = fingerprint(found)
    reported = reports_for(lib, o["lo_code"])
    why = [f"{len(reported)} report(s) from learners"] if reported else []
    if not have or not have.get("text"):
        failed = (lib.store.get("notes", o["lo_code"]) or {}).get("failed")
        if failed:
            found_wrong = " ".join(failed.get("problems") or [])[:300]
            return {"state": "failed", "why": [f"The checking AI rejected the last draft. {found_wrong}".strip()] + why}
        if now_is:
            return {"state": "new", "why": ["Not written yet"] + why}
        return {"state": "empty", "why": ["No material: would be written from the syllabus and AI knowledge"] + why}
    before = have.get("sources") or {}
    for rid, s in now_is.items():
        if rid not in before:
            why.append(f"Added: {s['title']}")
        elif before[rid]["hash"] != s["hash"]:
            why.append(f"Changed: {s['title']}")
    why += [f"Removed: {s['title']}" for rid, s in before.items() if rid not in now_is]
    return {"state": "changed" if why else "current", "why": why}


def overview(lib: Library) -> list[dict]:
    """Every objective with whether its notes are up to date."""
    names = {c["key"]: c["name"] for c in lib.curriculum()["chapters"]}
    out = []
    for o in lib.curriculum()["objectives"]:
        found = sources(lib, o)
        out.append({"lo_code": o["lo_code"], "lo_text": o["lo_text"], "subject": o["subject"],
                    "chapter": names.get(o["chapter"], o["chapter"]), "chars": len(source_text(found)),
                    "pictures": len(figure_pages(found)), "written": bool(text_of(lib, o["lo_code"])), **changes(lib, o, found)})
    return out


# ------------------------------------------------------------------ exam style, once per subject
def _paper_questions(lib: Library, subject: str) -> list[tuple[dict, dict]]:
    ix = index(lib)
    out = [(r, i) for rid, r in ix["resources"].items() if r["type"] == "qp" and r["subject"] == subject
           for i in ix["pieces"].get(rid, []) if i.get("type") != "passage"]
    return sorted(out, key=lambda x: (-(x[0].get("year") or 0), x[0]["id"], x[1].get("seq", 0)))


def exam_style(lib: Library, subject: str, ai, *, progress=lambda t: None) -> str:
    """How Checkpoint asks and marks this subject: from the uploaded papers, or from the AI's knowledge without them.
    Written again only when the papers have changed."""
    found = _paper_questions(lib, subject)
    wide = examiner.paper_wide(lib, subject)
    mark = _hash([i for _, i in found] + [{"text": w} for w in wide])
    have = lib.store.get("examstyle", subject) or {}
    if have.get("text") and have.get("hash") == mark:
        return have["text"]
    if found:
        lines = [f"- [{i.get('marks') or '?'} marks] {(i.get('text') or '')[:300]} | marking: "
                 f"{(i.get('mark_scheme') or i.get('answer') or '')[:200]}" for _, i in found]
        basis = "Base it on these real questions and mark schemes, and on what you know:\n" + "\n".join(lines)[:40_000]
    else:
        basis = "No past papers have been uploaded: write it from what you know."
    if wide:
        basis += "\nExaminers' advice on whole papers, to include under how marks are lost:\n- " + "\n- ".join(wide)
    progress(f"Exam style, {SUBJECTS[subject]}")
    reply = ai("exam_style", [{"role": "user", "content": STYLE.format(subject=SUBJECTS[subject], limit=MAX_STYLE, basis=basis)}],
               subject=subject, file=f"Exam style {subject}", max_tokens=8000)
    text = (reply.get("text") or "").strip()[:MAX_STYLE]
    if not text:
        raise NotesError("The AI returned no exam style.")
    lib.store.write("examstyle", subject, {"text": text, "hash": mark, "papers": len({r['id'] for r, _ in found})},
                    action="exam style written")
    return text


# ------------------------------------------------------------------ writing
def _objective_lines(o: dict) -> str:
    lines = [f"Objective {o['lo_code']}: {o['lo_text']}"]
    if o.get("plain"):
        lines.append(f"In plain words: {o['plain']}")
    if o.get("before"):
        lines.append("Comes after: " + "; ".join(o["before"]))
    if o.get("after"):
        lines.append("Leads to: " + "; ".join(o["after"]))
    return "\n".join(lines)


def _check(ai, o: dict, text: str, check_ai) -> tuple[bool, list[str], float]:
    reply = check_ai("notes_check", [{"role": "user", "content": CHECKER.format(objective=f"{o['lo_code']}: {o['lo_text']}", notes=text)}],
                     subject=o["subject"], file=o["lo_code"], max_tokens=6000)
    cost = reply.get("cost_inr") or 0
    try:
        data = extract.parse_reply(reply["text"], need_items=False)
    except ValueError:
        return False, ["The check could not be read."], cost
    problems = [str(p)[:300] for p in data.get("problems") or []][:8]
    return bool(data.get("ok")), problems, cost


def write(lib: Library, lo_code: str, ai, *, check_ai=None, page_picture=None, progress=lambda t: None) -> dict:
    """Write one objective's notes, check them, and keep them only if they pass. Old notes stay when they do not."""
    check_ai = check_ai or ai
    o = next((o for o in lib.curriculum()["objectives"] if o["lo_code"] == lo_code), None)
    if not o:
        raise NotesError("That objective is not in the syllabus list.")
    found = sources(lib, o)
    mark = fingerprint(found)
    reported = reports_for(lib, lo_code)
    style = exam_style(lib, o["subject"], ai, progress=progress)
    ask = WRITER.format(subject=SUBJECTS[o["subject"]], limit=MAX_NOTES, headings=", ".join(SECTIONS), objective=_objective_lines(o))
    ask += f"\n\n== HOW CHECKPOINT ASKS AND MARKS THIS SUBJECT ==\n{style}\n\n{source_text(found)}"
    if reported:
        ask += "\n\n== LEARNERS REPORTED THESE AS WRONG: do not repeat the fault ==\n" + "\n".join(
            f"- {(r.get('question') or '')[:500]}" for r in reported[:10])
    content = [{"type": "text", "text": ask}, *_pictures(lib, found, page_picture)]
    messages = [{"role": "user", "content": content}]
    cost, problems, text, ok, model = 0.0, [], "", False, ""
    for attempt in (1, 2):
        progress(f"{lo_code}: writing" if attempt == 1 else f"{lo_code}: putting right what the check found")
        reply = ai("notes", messages, subject=o["subject"], file=lo_code, pages=0, max_tokens=16000)
        cost += reply.get("cost_inr") or 0
        model = reply.get("model") or model
        text, top = split_top((reply.get("text") or "").strip())
        if not text or reply.get("finish_reason") == "length":
            problems, ok = ["The reply was empty or cut off."], False
        elif len(text) > MAX_NOTES * 1.3:
            problems, ok = [f"Too long: keep it under {MAX_NOTES} characters."], False
        else:
            progress(f"{lo_code}: checking")
            ok, problems, spent = _check(ai, o, text, check_ai)
            cost += spent
        if ok:
            break
        messages = [{"role": "user", "content": content}, {"role": "assistant", "content": text or "(nothing)"},
                    {"role": "user", "content": "A check found these faults. Write the whole notes again, put right:\n- "
                                                + "\n- ".join(problems or ["Not good enough."])}]
    old = lib.store.get("notes", lo_code) or {}
    total = round((old.get("cost_inr") or 0) + cost, 2)
    if not ok:
        lib.store.write("notes", lo_code, {"failed": {"at": now(), "problems": problems}, "cost_inr": total, "deleted": False},
                        action="notes failed the check")
        return {"ok": False, "problems": problems, "cost_inr": round(cost, 2)}
    versions = list(old.get("versions") or [])
    n = (versions[-1]["n"] if versions else 0) + 1
    versions = (versions + [{"n": n, "text": text, "top": top, "at": now(), "model": model, "by": lib.store.user}])[-KEPT_VERSIONS:]
    lib.store.write("notes", lo_code, {
        "text": text, "top": top, "version": n, "versions": versions, "sources": mark, "model": model, "built_at": now(), "failed": None,
        "reports_seen": sorted(set(old.get("reports_seen") or []) | {r["id"] for r in reported}),
        "cost_inr": total, "deleted": False}, action="notes written")
    return {"ok": True, "problems": [], "cost_inr": round(cost, 2)}


def restore(lib: Library, lo_code: str, n: int) -> None:
    have = get(lib, lo_code)
    v = next((v for v in (have or {}).get("versions") or [] if v["n"] == n), None)
    if not v:
        raise NotesError("No such version.")
    lib.store.write("notes", lo_code, {"text": v["text"], "top": v.get("top", ""), "version": n}, action=f"restored version {n}")


# ------------------------------------------------------------------ what a run would cost, before it runs
def estimate(rows: list[dict], files: list[dict], choice: dict) -> dict:
    """Rupees, roughly, from the size of what would be sent. `rows`: overview() entries; `files`: {subject, pages}."""
    notes_rupees = 0.0
    for row in rows:
        sent = (row["chars"] + MAX_STYLE + 3000) // 4 + row.get("pictures", 0) * 2500
        notes_rupees += modelchoice.rupees(choice, "notes", row["subject"], sent, 4000)
        notes_rupees += modelchoice.rupees(choice, "notes_check", row["subject"], 3000, 700)
    for subject in {r["subject"] for r in rows}:
        notes_rupees += modelchoice.rupees(choice, "exam_style", subject, 9000, 2500)
    read_rupees = 0.0
    for f in files:
        read_rupees += modelchoice.rupees(choice, "extract", f["subject"], 2500 * f["pages"], 800 * f["pages"])
        read_rupees += modelchoice.rupees(choice, "mapping", f["subject"], 700 * f["pages"], 250 * f["pages"])
    return {"notes": round(notes_rupees, 1), "reading": round(read_rupees, 1), "total": round(notes_rupees + read_rupees, 1)}


__all__ = ["sources", "fingerprint", "changes", "overview", "write", "block", "estimate", "mapping", "NotesError"]
