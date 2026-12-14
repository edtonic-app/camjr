"""Compare (13 Dec 2026): the same student messages taught four ways, side by side, so the owner can judge by reading.

  today      what a learner gets now
  notes      the lean lesson with the lesson notes
  textbook   the lean lesson with the textbook pieces linked to the objective
  both       the lean lesson with both

Nothing here changes what learners get.
"""
from __future__ import annotations

from app.studio import notes, prompts
from app.studio.library import Library

MAX_TEXTBOOK = 24_000       # characters of textbook pieces sent with every message
MAX_MESSAGES = 6
LABELS = {"today": "Old lesson (seven steps)", "notes": "Lean: lesson notes", "textbook": "Lean: textbook", "both": "Lean: textbook and notes"}


def textbook(lib: Library, lo_code: str) -> str:
    """The pieces of the textbooks linked to this objective, in book order. '' when none are linked."""
    ix = notes.index(lib)
    matches = {m["id"]: m for m in lib.store.all("mapping")}
    out, size = [], 0
    books = sorted((ix["resources"][r] for r in ix["books_for"].get(lo_code, ())), key=lambda r: str(r.get("title") or ""))
    for book in books:
        if book["type"] != "textbook":
            continue
        for item in ix["pieces"].get(book["id"], []):
            if lo_code not in notes._linked(matches.get(item["id"])) or item.get("origin") == "generated":
                continue
            text = (item.get("text") or "").strip()
            if item.get("diagram"):
                text = f"{text}\n[Figure: {item['diagram']}]".strip()
            if not text or size + len(text) > MAX_TEXTBOOK:
                continue
            out.append(text)
            size += len(text)
    if not out:
        return ""
    return ("<textbook>\nFor you only; the student cannot see it. This is the textbook for this lesson. Teach from it in your own "
            "words and add what you know. Never ask its questions word for word.\n\n" + "\n\n".join(out) + "\n</textbook>")


def bodies(lib: Library, lo_code: str, mode: str, session_type: str) -> list[tuple[str, dict | None, str]]:
    """[(key, preview request or None, why not)] for the four ways."""
    o = prompts.objective_of(lib, lo_code)
    base = {"lo_code": lo_code, "subject": o["subject"], "lo_text": o["lo_text"]}
    for k in ("before", "after"):
        if o.get(k):
            base[k] = list(o[k])
    book, written = textbook(lib, lo_code), notes.block(lib, lo_code)

    def body(objective: dict, style: str, shared: dict | None = None) -> dict:
        return {"objective": objective, "shared": {"parts": shared or {}}, "mode": mode, "session_type": session_type, "style": style}

    live = dict(base)
    prompt_map, shared = prompts.published(lib)
    if lo_code in prompt_map:
        live["studio"] = prompt_map[lo_code]
    published = prompts.published_notes(lib).get(lo_code)
    if published:
        live["notes"] = published
    no_notes, no_book = "No lesson notes for this objective yet.", "No textbook piece is linked to this objective."
    return [("today", body(live, "full", shared), ""),
            ("notes", body({**base, "notes": written}, "lean") if written else None, no_notes),
            ("textbook", body({**base, "notes": book}, "lean") if book else None, no_book),
            ("both", body({**base, "notes": f"{book}\n\n{written}"}, "lean") if book and written else None,
             no_book if not book else no_notes)]


def run(lib: Library, lo_code: str, mode: str, session_type: str, messages: list[str], client, *, model: str = "",
        thinking: str = "", max_tokens: int = 2000, level: str = "", progress=lambda text: None,
        stop_on=lambda exc: False) -> dict:
    """Plays the messages against each way. An error ends that column only, unless stop_on says it would end them all."""
    said = [str(m).strip()[:2000] for m in messages if str(m).strip()][:MAX_MESSAGES]
    subject = prompts.objective_of(lib, lo_code)["subject"]
    columns, cost, stopped = [], 0.0, ""
    for key, request, why in bodies(lib, lo_code, mode, session_type):
        column = {"key": key, "label": LABELS[key], "chars": 0, "turns": [], "error": "" if request else why}
        columns.append(column)
        if not request or stopped:
            column["error"] = column["error"] or "Not tried: the run stopped before it."
            continue
        try:
            system = client.preview(request)["text"]
            column["chars"] = len(system)
            history: list[dict] = []
            for n, text in enumerate(said, start=1):
                progress(f"{LABELS[key]}: message {n} of {len(said)}")
                history.append({"role": "user", "content": text})
                reply = client.ai("prompt_test", [{"role": "system", "content": system}] + history, subject=subject,
                                  file=lo_code, max_tokens=max_tokens, model=model or None, thinking=thinking)
                history.append({"role": "assistant", "content": reply["text"]})
                cost += float(reply.get("cost_inr") or 0)
                column["turns"].append({"you": text, "tutor": reply["text"]})
        except Exception as exc:  # noqa: BLE001 - one way failing must not lose the others
            column["error"] = str(exc)[:400]
            if stop_on(exc):
                stopped = str(exc)[:400]
    return {"lo_code": lo_code, "mode": mode, "model": model, "level": level, "messages": said, "columns": columns, "cost_inr": round(cost, 2)}
