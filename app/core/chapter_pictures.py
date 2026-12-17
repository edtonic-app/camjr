"""Chapter pictures on the learner's computer (10 Dec 2026).

CamJr Studio publishes several pictures per syllabus chapter. This keeps a local copy in
`<data folder>/chapter_pictures/` and shows one of the topic's chapter pictures at random on the topic card.
Where a chapter has none, the topic keeps its cartoon. No database, no screens: safe on a background thread."""
from __future__ import annotations

import base64
import binascii
import json
import random
import re
from pathlib import Path

INDEX = "index.json"
_ID = re.compile(r"^[a-f0-9]{12,40}$")
MAX_BYTES = 500_000

# the branches of an objective's mind map, in the order they are drawn
BRANCHES = (("ideas", "Ideas"), ("methods", "Methods"), ("asked", "How it is asked"), ("marks", "Full marks"), ("villains", "Villains"))


def clean_mindmap(value) -> dict:
    """{branch key: [short leaves]} with only known branches and sane lengths; {} when nothing usable is left."""
    if not isinstance(value, dict):
        return {}
    out = {}
    for key, _ in BRANCHES:
        leaves = value.get(key)
        kept = []
        for leaf in leaves if isinstance(leaves, list) else []:
            text = " ".join(str(leaf).split())[:70] if isinstance(leaf, str) else ""
            if text and text not in kept:
                kept.append(text)
        if kept:
            out[key] = kept[:3]
    return out


def folder(paths) -> Path:
    return Path(paths.root) / "chapter_pictures"


def _read(paths) -> dict:
    try:
        data = json.loads((folder(paths) / INDEX).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def sync(client, paths) -> bool:
    """Bring this computer up to the published pictures. True when something changed.

    The list is saved only after every picture on it has arrived, so a lost connection leaves the old set."""
    answer = client.pictures()
    version = int(answer.get("version") or 0)
    have = _read(paths)
    index = answer.get("index") or {}
    chapters = index.get("chapters") or {}
    topics = index.get("topics") or {}
    about = {str(k): str(v)[:600] for k, v in (index.get("about") or {}).items() if str(v).strip()}
    infographs = {str(k): str(v) for k, v in (index.get("infographs") or {}).items() if _ID.match(str(v))}
    mindmaps = {str(k): m for k, v in (index.get("mindmaps") or {}).items() if (m := clean_mindmap(v))}
    wanted = {p["id"] for pics in chapters.values() for p in pics if _ID.match(str(p.get("id") or ""))} | set(infographs.values())
    d = folder(paths)
    if have.get("version") == version and all((d / f"{i}.jpg").exists() for i in wanted):
        return False
    if not wanted and not about and not mindmaps and not have:
        return False
    d.mkdir(parents=True, exist_ok=True)
    for pid in sorted(wanted):
        target = d / f"{pid}.jpg"
        if target.exists():                      # a picture's id is made from its bytes, so it never changes
            continue
        try:
            data = base64.b64decode(client.picture(pid)["data"], validate=True)
        except (KeyError, binascii.Error):
            continue
        if not data or len(data) > MAX_BYTES:
            continue
        tmp = d / f"{pid}.partial"
        tmp.write_bytes(data)
        tmp.replace(target)
    tmp = d / (INDEX + ".partial")
    tmp.write_text(json.dumps({"version": version, "chapters": chapters, "topics": topics, "about": about, "infographs": infographs, "mindmaps": mindmaps}), encoding="utf-8")
    tmp.replace(d / INDEX)
    for f in d.glob("*.jpg"):
        if f.stem not in wanted:
            f.unlink(missing_ok=True)
    return True


def about(paths, code: str) -> str:
    """What this topic is about, in plain words, as last published; "" when nobody has written it."""
    return str((_read(paths).get("about") or {}).get(code) or "")


def pick(paths, code: str, choose=random.choice) -> dict | None:
    """One picture of this topic, chosen at random: {"alt", "image" (data URL)}; None when there is none."""
    index = _read(paths)
    chapter = (index.get("topics") or {}).get(code)
    d = folder(paths)
    found = [p for p in (index.get("chapters") or {}).get(chapter, [])
             if _ID.match(str(p.get("id") or "")) and (d / f"{p['id']}.jpg").exists()]
    if not found:
        return None
    p = choose(found)
    try:
        data = (d / f"{p['id']}.jpg").read_bytes()
    except OSError:
        return None
    return {"alt": str(p.get("alt") or "")[:300], "image": "data:image/jpeg;base64," + base64.b64encode(data).decode("ascii")}


def mindmap(paths, code: str) -> list[dict]:
    """This objective's mind map as [{"name", "leaves"}]; [] when none has been published."""
    found = clean_mindmap((_read(paths).get("mindmaps") or {}).get(code))
    return [{"key": key, "name": name, "leaves": found[key]} for key, name in BRANCHES if key in found]


def has_infograph(paths, code: str) -> bool:
    pid = (_read(paths).get("infographs") or {}).get(code)
    return bool(pid and _ID.match(str(pid)) and (folder(paths) / f"{pid}.jpg").exists())


def infograph(paths, code: str) -> str:
    """The one-page quick reference for this objective as a data URL; "" when there is none."""
    pid = (_read(paths).get("infographs") or {}).get(code)
    if not pid or not _ID.match(str(pid)):
        return ""
    try:
        data = (folder(paths) / f"{pid}.jpg").read_bytes()
    except OSError:
        return ""
    return "data:image/jpeg;base64," + base64.b64encode(data).decode("ascii")
