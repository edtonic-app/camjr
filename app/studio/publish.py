"""Putting what Studio approved onto the server for learners.

Per objective: new auto-accepted or approved material replaces the old library's; an objective with none keeps what it
had, so nothing a learner gets today disappears. Approved prompts and objective pictures go with it.
"""
from __future__ import annotations

import copy
from pathlib import Path

from app.studio import mapping, prompts
from app.studio.library import Library
from app.studio.store import Store

MAX_EXAMPLES = 8
MAX_SCOPE = 6
MAX_TEXT = 4000


class PublishError(Exception):
    pass


def _example(item: dict) -> dict:
    return {"item_key": item["id"], "checked": item.get("status") == "approved", "question_label": item.get("number") or "",
            "subpart_label": item.get("sub") or "", "max_marks": item.get("marks"), "bloom_level": "",
            "body_text": (item.get("text") or "")[:MAX_TEXT], "answer_text": (item.get("answer") or "")[:MAX_TEXT],
            "mark_schemes": [item["mark_scheme"][:MAX_TEXT]] if item.get("mark_scheme") else [],
            "assets": [{"kind": "figure", "description": item["diagram"][:1500], "content": ""}] if item.get("diagram") else []}


def merge(lib: Library, objectives: list[dict]) -> tuple[list[dict], dict, dict]:
    """(objectives to send, extra for publish_lessons, counts). `objectives` come from lesson_export.build_export."""
    by_code = mapping.usable_by_outcome(lib)
    prompt_map, shared = prompts.published(lib)
    note_map = prompts.published_notes(lib)
    out, new_content, with_prompt, with_notes = [], 0, 0, 0
    for o in objectives:
        o = copy.deepcopy(o)
        found = by_code.get(o["lo_code"], [])
        examples = [_example(i) for r, i in found if r["type"] == "qp" or i.get("type") == "question"][:MAX_EXAMPLES]
        scope = [{"item_key": i["id"], "source_type": r["type"], "body_text": (i.get("text") or "")[:MAX_TEXT]}
                 for r, i in found if r["type"] != "qp" and i.get("type") != "question"][:MAX_SCOPE]
        if examples:
            o["examples"] = examples
        if scope:
            o["scope"] = scope
        new_content += bool(examples or scope)
        if o["lo_code"] in prompt_map:
            o["studio"] = prompt_map[o["lo_code"]]
            with_prompt += 1
        if o["lo_code"] in note_map:
            o["notes"] = note_map[o["lo_code"]]
            with_notes += 1
        out.append(o)
    pictures = pictures_for(lib, {o["lo_code"] for o in out})
    extra = {"shared": {"parts": shared}, "pictures": pictures}
    counts = {"studio_content": new_content, "studio_prompts": with_prompt, "pictures": len(pictures["files"]),
              "notes": with_notes}
    return out, extra, counts


def for_local(settings) -> Library | None:
    """This computer's shared Studio folder, for publishing from the old screen. None if Studio was never used."""
    studio = settings.get("studio") or {}
    chosen = studio.get("mirror") if studio.get("drive") else studio.get("folder")
    master = (settings.get("content") or {}).get("folder")
    folder = Path(chosen) if chosen else Path(master) / "Studio" if master else None
    if folder is None or not (folder / "records").is_dir():
        if chosen:
            raise PublishError("The shared Studio folder cannot be reached. Start Google Drive, then publish again.")
        return None
    return Library(Store(folder))


def pictures_for(lib: Library, codes: set[str]) -> dict:
    """One group of pictures for each objective that is going out. The learner's app looks a picture up by objective code,
    so the group's name is the code itself."""
    groups: dict[str, list] = {}
    files: dict[str, str] = {}
    for p in lib.pictures():
        path = lib.path(p["file"])
        if p["lo"] in codes and path.exists():
            groups.setdefault(p["lo"], []).append({"id": p["id"], "alt": p.get("alt", "")})
            files[p["id"]] = str(path)
    about = {c: t for c, t in lib.abouts().items() if c in codes}
    infographs = {}
    for lo, r in lib.infographs().items():
        path = lib.path(r["file"])
        if lo in codes and path.exists():
            infographs[lo] = r["image"]
            files[r["image"]] = str(path)
    return {"index": {"chapters": groups, "topics": {c: c for c in groups}, "about": about, "infographs": infographs}, "files": files}
