"""Lesson visuals: what goes to the server with their own Publish and Undo (14 Dec 2026).

One group of pictures for each objective. The learner's app looks a picture up by objective code, so the group's name is
the code itself. Picture ids are made from the picture's bytes, so a file the server already holds is not sent again.
"""
from __future__ import annotations

from app.studio import mindmaps
from app.studio.library import Library


def pictures_for(lib: Library, codes: set[str]) -> dict:
    """{index: what the learner's app reads, files: {id: path}, missing: files that are not on this computer yet}."""
    groups: dict[str, list] = {}
    files: dict[str, str] = {}
    missing = 0
    for p in lib.pictures():
        if p["lo"] not in codes:
            continue
        path = lib.path(p["file"])
        if path.exists():
            groups.setdefault(p["lo"], []).append({"id": p["id"], "alt": p.get("alt", "")})
            files[p["id"]] = str(path)
        else:
            missing += 1
    about = {c: t for c, t in lib.abouts().items() if c in codes}
    infographs = {}
    for lo, r in lib.infographs().items():
        if lo not in codes:
            continue
        path = lib.path(r["file"])
        if path.exists():
            infographs[lo] = r["image"]
            files[r["image"]] = str(path)
        else:
            missing += 1
    return {"index": {"chapters": groups, "topics": {c: c for c in groups}, "about": about, "infographs": infographs,
                      "mindmaps": {c: m for c, m in mindmaps.all_maps(lib).items() if c in codes}},
            "files": files, "missing": missing}


def is_empty(index: dict) -> bool:
    return not (index.get("chapters") or index.get("about") or index.get("infographs") or index.get("mindmaps"))


def changed(index: dict, live: dict | None) -> bool:
    """Whether Publish would change what learners see."""
    if not live:
        return not is_empty(index)
    return index != {k: live.get(k) or {} for k in index}
