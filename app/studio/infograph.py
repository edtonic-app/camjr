"""The one-page infographic for a learning objective (11 Dec 2026).

Its facts come only from textbook and workbook content that has been read AND matched to this objective, so the sheet
stays inside the objective. When there is no such content nothing is offered and the reason is said plainly: a
brief built from nothing would only make the image AI invent."""
from __future__ import annotations

from app.studio import mapping
from app.studio.library import Library

BOOKS = ("textbook", "workbook")
TEACHING = ("explanation", "example")
WAITING = ("pending", "suggested", "verify")
LIMIT = 14000


def sources(lib: Library, lo: str, subject: str, chapter_key: str, chapter_name: str) -> dict:
    """{"items": [(resource, item)], "reason": ""} - reason says why there is nothing to build from."""
    books = [r for r in lib.store.all("resource") if r.get("type") in BOOKS and r.get("subject") == subject]
    if not books:
        return {"items": [], "reason": f"No textbook or workbook chapter has been uploaded for this subject yet. Upload the chapter in Library, read it, and match it to the syllabus."}
    matched = [(r, i) for r, i in mapping.usable_by_outcome(lib).get(lo, []) if r.get("type") in BOOKS]
    teaching = [(r, i) for r, i in matched if i.get("type") in TEACHING and (i.get("text") or "").strip()]
    if teaching:
        teaching.sort(key=lambda p: (p[0]["id"], p[1].get("seq", 0)))
        return {"items": teaching, "reason": ""}
    if matched:
        return {"items": [], "reason": "Only textbook questions are matched to this objective. There is no explanation or worked example to build a reference sheet from."}
    linked = [r for r in books if r.get("chapter") == chapter_key]
    if not linked:
        return {"items": [], "reason": f"No textbook chapter is linked to “{chapter_name}”. In Library, open the chapter that teaches it and choose this syllabus chapter, then read it."}
    unread = [r for r in linked if r.get("state") != "done"]
    if unread:
        names = ", ".join(f"“{r['title']}”" for r in unread[:3])
        return {"items": [], "reason": f"{names} {'is' if len(unread) == 1 else 'are'} uploaded but not read yet. Open it in Library and press Read."}
    book_ids = {r["id"] for r in books}
    items = {i["id"]: i for i in lib.store.all("item") if i.get("resource") in book_ids}
    waiting = sum(1 for m in lib.store.all("mapping") if lo in (m.get("outcomes") or []) and m.get("status") in WAITING and m["id"] in items)
    if waiting:
        return {"items": [], "reason": f"{waiting} textbook item{'s' if waiting != 1 else ''} may belong to this objective, but the match is waiting for approval. Approve them in Library, under Verification."}
    return {"items": [], "reason": "The textbook chapters are read, but nothing in them is matched to this objective yet. Run the syllabus matching on them in Library."}


def source_text(pairs: list) -> str:
    out, size = [], 0
    for r, i in pairs:
        where = f"{r.get('book') or r['title']}, chapter {r.get('chapter_no', '')} {r.get('chapter_name', '')}".strip()
        page = f", page {i['page']}" if i.get("page") else ""
        block = f"[{where}{page}] {i['type'].capitalize()}: {i['text'].strip()}"
        if (i.get("answer") or "").strip():
            block += f"\n  Worked answer: {i['answer'].strip()}"
        if (i.get("diagram") or "").strip():
            block += f"\n  Figure shows: {i['diagram'].strip()}"
        if size + len(block) > LIMIT:
            out.append("[More matched content was left out to keep this brief a sensible length.]")
            break
        out.append(block)
        size += len(block)
    return "\n\n".join(out)


def build(objective: dict, chapter: str, subject: str, content: str, auto: bool = False) -> str:
    """`auto`: Studio sends it itself, so it must not ask a question or wait for an answer."""
    near = [str(x) for x in (objective.get("before") or [])] + [str(x) for x in (objective.get("after") or [])]
    plain = (objective.get("plain") or "").strip()
    lines = [
        "Make ONE page: a single portrait infographic that works as a quick reference sheet for ONE learning objective. Students open it while they study, so it must be understood in under a minute.",
        "Follow this brief literally.",
        "",
        "WHO IT IS FOR",
        f"Students aged 13 to 14 (Cambridge Lower Secondary, Stage 9), subject: {subject}.",
        "",
        "THE LEARNING OBJECTIVE",
        f"Chapter: {chapter}",
        f"{objective['lo_code']}: {objective['lo_text']}",
    ]
    if plain:
        lines.append(f"In plain words: {plain}")
    if near:
        lines += ["", "NEIGHBOURING OBJECTIVES (the sheet must NOT teach any of these)"] + [f"- {x}" for x in near]
    lines += [
        "",
        "SOURCE MATERIAL (from the school's own textbook: the ONLY facts you may use)",
        content,
        "",
        "Rules for the source material:",
        "- Use only what is above. Do not add facts, rules, examples or terms from anywhere else. If the source does not cover part of the objective, leave that part out and say so in your reply. Never invent it.",
        "- Stay inside this objective. The same pages may also teach other things; leave those out.",
        "- Restate everything in short, plain words. Do not copy the textbook's sentences, and do not copy its pictures.",
        "",
        "STEP 1 - UNDERSTAND BEFORE YOU DRAW (think this through; do not write it out)" if auto else "STEP 1 - UNDERSTAND BEFORE YOU DRAW (write these first, in short lines)",
        "1. The ONE teaching idea of this objective, in a single sentence of your own words.",
        "2. Which parts of the objective the source material covers, and which parts it does not.",
        "3. How this objective differs from its neighbours, and what a student can do after it.",
        "4. The most common mistake or confusion a student has with it.",
        "Never ask a question: take the reading that stays closest to the source material." if auto else
        "If anything is unclear or could be read in two ways, ask me ONE short question and wait. If it is clear, carry on.",
        "",
        "STEP 2 - THE PAGE",
        "- Portrait, 2:3 (A4 shape), reading from top to bottom: a title (the objective in plain words), the big idea in one line, then 3 to 5 blocks.",
        "- Each block has a short label, a small visual, and at most one or two short lines. Use the blocks that fit this objective, for example: key words, how it works step by step, a worked example taken from the source, watch out for this mistake, a quick self-check.",
        "- The visuals carry the meaning: labelled diagrams, a worked example laid out step by step, before and after, arrows for the order of steps. Words only support them.",
        "- Accurate: every number, label, unit and step must be right. Re-do any worked example yourself and check it matches the source.",
        "- Short: no paragraph longer than two short lines. Large, clear text that stays readable on a phone when zoomed.",
        "- Not forced: no cartoon character holding a sign, no decoration that teaches nothing.",
        "- No logos, brands, famous characters or real people. Nothing unsuitable for 13-year-olds. No watermark, signature or page number.",
        "",
        "LOOK",
        "Clean modern design on a light background, at most 4 colours, consistent simple icons, high contrast, plenty of white space, one clear reading order. High resolution.",
        "",
        "STEP 3 - CHECK BEFORE YOU SHOW IT",
        "a. Does everything on the page come from the source material, and only from it?",
        "b. Does it teach exactly this objective and not a neighbour?",
        "c. Are all numbers, labels and worked steps correct?",
        "d. Could a student understand it in under a minute?",
        "",
        "Reply with the infographic image only." if auto else
        "Reply with: the lines from Step 1, then the infographic, then one line saying what you left out because the source did not cover it. If you could not meet any point above, say which one.",
    ]
    return "\n".join(lines)
