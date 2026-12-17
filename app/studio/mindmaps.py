"""Mind maps: one per learning objective, drawn on the learner's curriculum map (0.60.0).

Made by AI from the objective's lesson notes and nothing else, kept in Studio, and sent to learners with
Publish lesson visuals. Nothing is made by itself, and nothing is made at the learner's end.
The call uses the short-text job the server already has ("plain_words"), so no server change is needed.
"""
from __future__ import annotations

import hashlib

from app.core.chapter_pictures import BRANCHES, clean_mindmap
from app.studio import extract, modelchoice, notes
from app.studio.library import SUBJECTS, Library
from app.studio.store import now

ASK = """Make a mind map of one Cambridge Lower Secondary Stage 9 {subject} topic for a 14-year-old, using only the \
lesson notes below.

Objective {code}: {text}

Reply with one JSON object and nothing else, with exactly these keys:
- "ideas": the 2 or 3 ideas the student must hold
- "methods": 2 or 3 methods or steps they use
- "asked": 2 or 3 ways Checkpoint asks about it
- "marks": 2 or 3 things that earn full marks
- "villains": 2 or 3 common mistakes, each named as the mistake itself

Each value is a list of labels. Each label is 2 to 6 plain words, at most 38 characters, no full stop, no numbering. \
Write maths in ordinary characters (a² + b² = c²), never LaTeX. British spelling.

== LESSON NOTES ==
{notes}"""


class MindMapError(Exception):
    pass


def _mark(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]


def get(lib: Library, lo: str) -> dict:
    rec = lib.store.get("mindmap", lo)
    return clean_mindmap(rec.get("branches")) if rec and not rec.get("deleted") else {}


def all_maps(lib: Library) -> dict[str, dict]:
    out = {}
    for rec in lib.store.all("mindmap"):
        kept = clean_mindmap(rec.get("branches"))
        if kept and rec.get("lo"):
            out[rec["lo"]] = kept
    return out


def shown(lib: Library, lo: str) -> list[dict]:
    have = get(lib, lo)
    return [{"name": name, "leaves": have[key]} for key, name in BRANCHES if key in have]


def plan(lib: Library) -> dict:
    """Which topics can have a mind map made now: they have lesson notes, and no mind map or older notes than today's."""
    ready, rupees, done, without = [], 0.0, 0, 0
    choice = modelchoice.get(lib)
    for o in lib.curriculum()["objectives"]:
        text = notes.text_of(lib, o["lo_code"])
        have = get(lib, o["lo_code"])
        done += bool(have)
        if not text:
            without += not have
            continue
        rec = lib.store.get("mindmap", o["lo_code"]) or {}
        if not have or rec.get("notes") != _mark(text):
            ready.append(o["lo_code"])
            rupees += modelchoice.rupees(choice, "plain_words", o["subject"], len(text) // 4 + 250, 350)
    return {"ready": ready, "done": done, "without_notes": without, "total": len(lib.curriculum()["objectives"]),
            "cost": round(rupees, 1), "last": lib.store.get("config", "last_mindmaps") or {}}


def make(lib: Library, lo: str, ai) -> float:
    """Make and keep one topic's mind map. Returns what it cost in rupees. An unusable reply keeps the old map."""
    o = next((o for o in lib.curriculum()["objectives"] if o["lo_code"] == lo), None)
    if not o:
        raise MindMapError("That objective is not in the syllabus list.")
    text = notes.text_of(lib, lo)
    if not text:
        raise MindMapError("Write this topic's lesson notes first: the mind map is made from them.")
    messages = [{"role": "user", "content": ASK.format(subject=SUBJECTS[o["subject"]], code=lo, text=o["lo_text"], notes=text)}]
    cost = 0.0
    for _ in (1, 2):
        reply = ai("plain_words", messages, subject=o["subject"], file=lo, max_tokens=4000)
        cost += reply.get("cost_inr") or 0
        try:
            found = clean_mindmap(extract.parse_reply(reply.get("text") or "", need_items=False))
        except ValueError:
            found = {}
        if len(found) >= 3:
            lib.store.write("mindmap", lo, {"lo": lo, "branches": found, "notes": _mark(text), "made_at": now(),
                                            "deleted": False}, action="mind map made")
            return cost
    raise MindMapError("The AI's reply could not be read as a mind map. Try again.")


def remove(lib: Library, lo: str) -> None:
    if lib.store.get("mindmap", lo):
        lib.store.write("mindmap", lo, {"deleted": True}, action="mind map removed")
