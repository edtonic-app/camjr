"""Quick reference sheets made by Studio itself (optional). Uploading or pasting one by hand works exactly as before.

The image AI gets the same brief a person would copy, a second AI checks the sheet against the textbook source, and a
sheet it doubts is held for a person. Nothing reaches learners until Publish lesson visuals.
"""
from __future__ import annotations

import json
import re

from app.studio import infograph, library, mapping, picprompt

# (model, name, US dollars for one 1K picture, list price December 2026)
MODELS = [("openai/gpt-image-2.6-sunburst", "GPT Image (OpenAI, as in ChatGPT)", 0.08),
          ("google/gemini-3.1-flash-image", "Nano Banana 2", 0.067),
          ("google/gemini-3.1-flash-lite-image", "Nano Banana 2 Lite (cheaper)", 0.034),
          ("google/gemini-3-pro-image", "Nano Banana Pro (dearer)", 0.134)]
DEFAULT = MODELS[0][0]
CHECKER = "anthropic/claude-sonnet-5.5"
CHECK_RUPEES = 1.5                      # the check and the plain words, roughly
RUPEES_PER_DOLLAR = 90


class QuickRefError(Exception):
    pass


def estimate(count: int, model: str = DEFAULT) -> int:
    price = next((p for m, _, p in MODELS if m == model), MODELS[0][2])
    return round(count * (price * RUPEES_PER_DOLLAR + CHECK_RUPEES))


def _context(lib, lo: str):
    cur = lib.curriculum()
    o = next((x for x in cur["objectives"] if x["lo_code"] == lo), None)
    if not o:
        raise QuickRefError("Choose a learning objective first.")
    chapter = next((c["name"] for c in cur["chapters"] if c["key"] == o["chapter"]), o["chapter"])
    return o, chapter, library.SUBJECTS.get(o["subject"], o["subject"])


def missing(lib, subject: str) -> dict:
    """Objectives with no sheet (and none held): those the AI can make, and how many have nothing to build from."""
    cur = lib.curriculum()
    names = {c["key"]: c["name"] for c in cur["chapters"]}
    have = set(lib.infographs()) | set(lib.held_all())
    # the library is gone through once, not once for every topic: that froze the screen on a real library
    books = any(r.get("type") in infograph.BOOKS and r.get("subject") == subject for r in lib.store.all("resource"))
    teaches = {lo for lo, pairs in mapping.usable_by_outcome(lib).items()
               if any(r.get("type") in infograph.BOOKS and i.get("type") in infograph.TEACHING and (i.get("text") or "").strip()
                      for r, i in pairs)} if books else set()
    ready, without = [], 0
    for o in cur["objectives"]:
        if o["subject"] != subject or o["lo_code"] in have:
            continue
        chapter = names.get(o["chapter"], o["chapter"])
        if o["lo_code"] in teaches:
            ready.append({"lo_code": o["lo_code"], "lo_text": o["lo_text"], "chapter": chapter})
        else:
            without += 1
    return {"ready": ready, "without": without}


def _verdict(text: str) -> list[str]:
    """[] when the checker passed the sheet, else what it found. An unreadable answer is never a pass."""
    found = re.search(r"\{.*\}", text or "", re.S)
    try:
        got = json.loads(found.group(0))
        ok, problems = got["ok"], [str(p)[:200] for p in got.get("problems") or []]
    except (AttributeError, ValueError, KeyError, TypeError):
        return ["The checking AI's answer could not be read."]
    return [] if ok is True and not problems else problems or ["The checking AI did not pass it."]


def make(lib, lo: str, ai, to_jpeg, model: str = DEFAULT) -> list[str]:
    """Make, check and save one sheet. Returns what the check found; [] means it was saved."""
    o, chapter, subject = _context(lib, lo)
    found = infograph.sources(lib, lo, o["subject"], o["chapter"], chapter)
    if not found["items"]:
        raise QuickRefError(found["reason"])
    source = infograph.source_text(found["items"])
    brief = infograph.build(o, chapter, subject, source, auto=True)
    got = ai("quick_ref", [{"role": "user", "content": brief}], subject=o["subject"], file=lo, model=model, max_tokens=8000)
    images = got.get("images") or []
    if not images:
        raise QuickRefError("The image AI sent no picture." if "images" in got else
                            "The server has not been updated for this yet. Run “Deploy credits server”, then try again.")
    jpeg = to_jpeg(images[0])
    ask = ("Check this quick reference sheet before students see it. It must teach only the objective below, using only "
           "the source material. Look for wrong facts, numbers, labels or worked steps; misspelt or garbled words; text "
           "too small or cut off; anything not in the source.\n\n"
           f"OBJECTIVE {o['lo_code']}: {o['lo_text']}\n\nSOURCE MATERIAL\n{source}\n\n"
           'Reply with one JSON object only: {"ok": true or false, "problems": ["short line", ...]}. '
           "ok is true only when you found no problem.")
    check = ai("quick_ref_check", [{"role": "user", "content": [{"type": "text", "text": ask},
               {"type": "image_url", "image_url": {"url": images[0]}}]}], subject=o["subject"], file=lo,
               model=CHECKER, max_tokens=1000)
    problems = _verdict(check.get("text", ""))
    if problems:
        lib.hold_infograph(lo, jpeg, problems)
    else:
        lib.discard_held(lo)
        lib.add_infograph(lo, jpeg, made="ai")
    return problems


def words(lib, lo: str, ai) -> None:
    """The plain words, only where there are none: what a person wrote is never replaced."""
    if lib.about(lo).strip():
        return
    o, chapter, subject = _context(lib, lo)
    got = ai("plain_words", [{"role": "user", "content": picprompt.build_words(o, chapter, subject, auto=True)}],
             subject=o["subject"], file=lo, max_tokens=600)
    if (got.get("text") or "").strip():
        lib.set_about(lo, got["text"])
