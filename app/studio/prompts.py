"""Shared pieces and task pages (owner, 29 Dec 2026): each has its own tab, draft, Publish and Undo.

The server (server/src/pieces.js) joins them. A task changes over only when its page and every piece ticked for it are
published; until then it is built exactly as before, from the older pages."""
from __future__ import annotations

from app.studio import instructions
from app.studio.prompt_pages import BUTTONS, PAGES, PIECES

MAX_BOX = 30_000

# id: what Studio calls it, in the plan's order. The first 13 are built by the server.
TASKS = {"lesson": "Lesson", "powerup": "Power Up lesson", "report": "Lesson report", "writer": "Maths & Science questions",
         "passage": "English reading text", "reading": "English questions", "task": "English writing task",
         "solver": "Checker", "judge": "Judge", "marker": "Marker", "essay": "Writing marker", "filer": "Mistake filer",
         "game": "Mistake game writer", "copy_paper": "Copy a question paper", "copy_scheme": "Copy a mark scheme",
         "copy_chapter": "Copy a book chapter", "copy_insert": "Copy a reading insert",
         "draft_questions": "Draft practice questions", "match_items": "Match items to objectives",
         "examiner_report": "Read an examiner report", "exam_style": "Summarise exam style",
         "lesson_notes": "Write lesson notes", "check_notes": "Check lesson notes", "mind_map": "Mind map",
         "picture_words": "Words beside a picture", "quick_ref": "Quick reference sheet", "check_sheet": "Check the sheet",
         "tag_questions": "Tag questions for blueprints", "hunter_answers": "Mark Hunter: sample answers",
         "hunter_marker": "Mark Hunter: second marker", "villain_traps": "Villains: find traps",
         "villain_cards": "Villains: write cards", "villain_games": "Villains: choose the game",
         "maths_test": "Maths reading test"}
SERVER_TASKS = list(TASKS)[:13]


def _n(*numbers):
    ids = list(TASKS)
    return [ids[i - 1] for i in numbers]


_CHAT = _n(1, 2)
# the same ticks and locks as server/src/pieces.js (a test keeps them the same); in the order they are joined
TICKS = {
    "age": _n(1, 2, 4, 5, 6, 7, 8, 10, 11, 12, 13, 18, 22, 23, 24, 25, 26, 27, 29, 31, 32, 33),
    "csafe": _CHAT, "safe": _n(1, 2, 4, 5, 6, 7, 10, 11, 13, 18, 22, 24, 25, 26, 27, 29, 32),
    "british": _n(*range(1, 8), *range(10, 14), 18, 21, 22, 24, 25, 26, 29, 31, 32), "maths_write": _n(1, 2, 4, 8, 10, 13, 18, 22, 24, 29, 32),
    "science": _n(1, 2, 4, 8, 10, 13, 18, 22, 24, 29, 32), "maths_copy": _n(14, 15, 16, 17, 34), "copying": _n(14, 15, 16, 17), "json": _n(*range(4, 21), 23, 24, *range(27, 35)),
    "original": _n(4, 5, 6, 7, 18), "check": _n(1, 2, 4, 6, 13, 18, 22, 23, 29, 32), "exam": _n(4, 6, 7, 18), "marking": _n(10, 11),
    "data": _n(1, 2, 3, *range(10, 13), *range(14, 25), *range(26, 34)), "source": _n(24, 26),
    "voice": _CHAT, "reply": _CHAT, "marks": _CHAT, "miss": _CHAT, "screen": _CHAT, "notes": _CHAT, "buttons": _CHAT,
    "english": _CHAT,
}
LOCKED = {"csafe": _CHAT, "reply": _CHAT, "marks": _CHAT, "screen": _CHAT, "marking": _n(10, 11), "data": TICKS["data"]}

LABELS = {"text": "Wording", "who": "Who it is", "job": "Its job (words in {braces} are filled in: keep them)",
          "finish_line": "Added after the highest level", "additions_head": "Added above your topic additions",
          "power_used": "Added above the earlier questions", "power_back": "Added when a mistake has come back",
          "power_cracked": "Added when the mistake is cracked", "one_new": "New question", "one_hint": "Hint",
          "one_dunno": "I don't know this", "one_wrong": "Something is wrong", "one_stuck": "Stuck on one question"}

# which of the older boxes a task was told until now, to read beside the new wording
_OLD_RULES = {"lesson": ("safety", "teaching", "levels", "marks", "layout", "english"),
              "powerup": ("power_safety", "power_teaching", "power_marks", "power_layout", "power_english", "power_up"),
              "report": ("report_who", "report", "report_format")}


def parts() -> list[str]:
    return [f"piece_{k}" for k in TICKS] + [f"page_{k}" for k in SERVER_TASKS]


def title(part: str) -> str:
    kind, key = part.split("_", 1)
    if kind == "page":
        return TASKS[key]
    return "Button replies" if key == "buttons" else PIECES[key][0]


def default(lib, part: str) -> dict:
    kind, key = part.split("_", 1)
    if kind == "page":
        return dict(PAGES[key])
    if key == "buttons":
        return {**BUTTONS, "tasks": list(TICKS[key])}
    text = instructions.voice(lib) if key == "voice" else PIECES[key][1]     # his own voice, where he saved one
    return {"text": text, "tasks": list(TICKS[key])}


def draft(lib, part: str) -> dict:
    if part not in parts():
        raise instructions.InstructionsError("Unknown page.")
    saved = ((lib.store.get("instructions", "prompts") or {}).get("drafts") or {}).get(part) or {}
    return {k: saved.get(k, v) for k, v in default(lib, part).items()}


def save(lib, part: str, data: dict) -> dict:
    body = draft(lib, part)
    for k in body:
        if k not in data:
            continue
        if k == "tasks":
            chosen = set(data[k] or [])
            gone = [t for t in LOCKED.get(part[6:], []) if t not in chosen]
            if gone:
                raise instructions.InstructionsError(f"This piece cannot be taken off {TASKS[gone[0]]}.")
            body[k] = [t for t in TASKS if t in chosen]
        else:
            text = str(data[k] or "").strip()
            if len(text) > MAX_BOX:
                raise instructions.InstructionsError("Too long.")
            body[k] = text
    store = dict((lib.store.get("instructions", "prompts") or {}).get("drafts") or {})
    store[part] = body
    lib.store.write("instructions", "prompts", {"drafts": store}, action="saved")
    return body


def own(lib) -> list[str]:
    """Pages where wording saved here differs from Studio's own: the saved wording is what gets published."""
    return [p for p in parts() if draft(lib, p) != default(lib, p)]


def forget(lib) -> int:
    """Drop the saved wording of every page, so Studio's own is used again."""
    mine = own(lib)
    lib.store.write("instructions", "prompts", {"drafts": {}}, action="saved")
    return len(mine)


def problem(lib, part: str) -> str:
    empty = [LABELS[k] for k, v in draft(lib, part).items() if k != "tasks" and not str(v).strip()]
    return f"“{empty[0]}” is empty." if empty else ""


def waiting(live: dict, task: str) -> list[str]:
    """What still has to be published before a server task is built the new way."""
    have = lambda part: (live.get(part) or {}).get("body")                           # noqa: E731
    need = [f"page_{task}"] + [f"piece_{k}" for k, ticks in TICKS.items()
                               if task in (have(f"piece_{k}") or {}).get("tasks", ticks)]
    return [p for p in need if not have(p)]


def to_publish(lib, live: dict) -> dict:
    """{part: body} of every piece and page the server's jobs need that is not on the server as it is here."""
    out = {}
    for part in parts():
        body = draft(lib, part)
        if part.startswith("piece_") and not set(body["tasks"]) & set(SERVER_TASKS):
            continue                                  # only for Studio's own jobs, which have not moved over yet
        body = {k: v.strip() if isinstance(v, str) else v for k, v in body.items()}      # as the server keeps it
        if (live.get(part) or {}).get("body") != body:
            out[part] = body
    return out


def today(lib, task: str) -> str:
    """What this task is told until the new pages are in use: his own wording, from the older pages."""
    if task in _OLD_RULES:
        rules = instructions.draft(lib)
        said = [rules[k] for k in _OLD_RULES[task]]
        if task != "report":
            said.append(rules["power_persona"] if task == "powerup" else instructions.voice(lib))
    else:
        words = instructions.paper_draft(lib)
        said = [words[k] for k in (f"{task}_who", task) if k in words]
    return "\n\n".join([instructions.general(lib), *[s for s in said if s.strip()]])


def screen(lib, live: dict) -> dict:
    """Everything the tabs need."""
    out = []
    for part in parts():
        body = draft(lib, part)
        have = live.get(part)
        out.append({"id": part, "name": title(part), "draft": body, "locked": LOCKED.get(part[6:], []) if part.startswith("piece_") else [],
                    "live": {k: have[k] for k in ("version", "published_at", "kept")} if have else None,
                    "changed": bool(have) and have["body"] != {k: v.strip() if isinstance(v, str) else v for k, v in body.items()}})
    return {"parts": out, "labels": LABELS, "tasks": TASKS, "server_tasks": SERVER_TASKS,
            "to_publish": list(to_publish(lib, live)), "all": live.get("prompts_all"), "own": own(lib),
            "waiting": {t: [title(p) for p in waiting(live, t)] for t in SERVER_TASKS}}
