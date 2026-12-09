"""Topic cartoons (0.32.4): a short description and a newspaper-style cartoon for a syllabus point.

Made one at a time in Studio (copy the prompt, add the picture), published inside the content pack and shown on the
learner's topic card. Pictures live in `<data folder>/cartoons/` with an `index.json`; a few come built in with the app
(`app/web/cartoons/`). Pure functions, no screens."""
from __future__ import annotations

import base64
import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

from app.config import resource_path

INDEX = "index.json"
MAX_SIDE = 900                                    # pictures are kept about this wide: sharp enough, small to send
_SAFE = re.compile(r"[^A-Za-z0-9._-]")

STYLE = (
    "Draw one newspaper editorial cartoon: hand-drawn ink and watercolour comic look, like a newspaper's funny page, "
    "NOT a textbook diagram and NOT generic educational clip art. Funny characters with exaggerated expressions, one "
    "witty visual metaphor that explains the idea, a real-world humorous situation, and one or two short speech "
    "bubbles. Landscape, about 900 x 550. Keep any writing short and spelled correctly. Suitable for a 14-year-old."
)


def folder(paths) -> Path:
    return Path(paths.root) / "cartoons"


def _name(code: str) -> str:
    return _SAFE.sub("_", code or "") + ".jpg"


def _read(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _own(paths) -> dict:
    return _read(folder(paths) / INDEX)


def _seed() -> dict:
    try:
        return _read(Path(resource_path("web/cartoons")) / INDEX)
    except OSError:
        return {}


def _write(paths, index: dict) -> None:
    d = folder(paths)
    d.mkdir(parents=True, exist_ok=True)
    tmp = d / (INDEX + ".partial")
    tmp.write_text(json.dumps(index, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(d / INDEX)


def entry(paths, code: str) -> dict | None:
    """What there is for this point: {"about", "alt", "path" (Path or None), "built_in"}; None when nothing."""
    own, seed = _own(paths).get(code) or {}, _seed().get(code) or {}
    if own.get("hidden"):
        return None
    path = None
    if own.get("file") and (folder(paths) / own["file"]).exists():
        path = folder(paths) / own["file"]
    elif seed.get("img") and (Path(resource_path("web/cartoons")) / seed["img"]).exists():
        path = Path(resource_path("web/cartoons")) / seed["img"]
    about = (own.get("about") if "about" in own else seed.get("about")) or ""
    if not path and not about:
        return None
    return {"about": about.strip(), "alt": (own.get("alt") or seed.get("alt") or "").strip(), "path": path,
            "built_in": bool(path) and not (own.get("file") and path.parent == folder(paths))}


def _data_url(path: Path) -> str:
    try:
        return "data:image/jpeg;base64," + base64.b64encode(path.read_bytes()).decode("ascii")
    except OSError:
        return ""


def get(paths, code: str) -> dict | None:
    """For the learner's topic card."""
    e = entry(paths, code)
    if not e:
        return None
    return {"about": e["about"], "alt": e["alt"], "image": _data_url(e["path"]) if e["path"] else ""}


def save_image(paths, code: str, jpeg: bytes) -> None:
    d = folder(paths)
    d.mkdir(parents=True, exist_ok=True)
    name = _name(code)
    tmp = d / (name + ".partial")
    tmp.write_bytes(jpeg)
    tmp.replace(d / name)
    index = _own(paths)
    index[code] = {**(index.get(code) or {}), "file": name, "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    _write(paths, index)


def save_text(paths, code: str, about: str, alt: str | None = None) -> None:
    index = _own(paths)
    cur = index.get(code) or {}
    cur["about"] = " ".join((about or "").split())[:600]
    if alt is not None:
        cur["alt"] = " ".join(alt.split())[:300]
    cur["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    index[code] = cur
    _write(paths, index)


def remove(paths, code: str) -> None:
    index = _own(paths)
    cur = index.pop(code, None)
    if cur and cur.get("file"):
        (folder(paths) / cur["file"]).unlink(missing_ok=True)
    # a built-in one is hidden, not deleted, so "remove" always leaves the topic without it
    if (_seed().get(code) or {}):
        index[code] = {"about": "", "hidden": True, "updated_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    _write(paths, index)


def codes(paths) -> set[str]:
    """Points that have a cartoon picture (own or built in)."""
    have = {c for c, v in _seed().items() if v.get("img")} | {c for c, v in _own(paths).items() if v.get("file")}
    return {c for c in have if (entry(paths, c) or {}).get("path")}


def prompt(title: str, official: str, strand: str, subject: str) -> str:
    """The text the owner pastes into an image-making assistant: one picture and the short description."""
    return (
        f"Topic: {title}\nSubject: {subject} ({strand})\nSyllabus wording (for you only, do not copy it): {official}\n\n"
        f"{STYLE}\n\n"
        "After the picture, write the topic's short description for a Year 9 student: 2 or 3 sentences, plain everyday "
        "words, saying what the topic is about. No exam wording, no instructions to the student, do not repeat the "
        "topic title, no 'you should be able to'."
    )


# ---------------------------------------------------------------- publishing and installing
def stamp(paths) -> tuple[int, str]:
    idx = _own(paths)
    return len(idx), max((v.get("updated_at", "") for v in idx.values()), default="")


def export(paths) -> list[dict]:
    """The entries to put in a content pack: [{"code", "about", "alt", "file", "local"}]."""
    out = []
    for code, v in sorted(_own(paths).items()):
        if v.get("hidden"):
            out.append({"code": code, "about": "", "alt": "", "file": "", "local": None, "hidden": True})
            continue
        local = folder(paths) / v["file"] if v.get("file") else None
        if (local and local.exists()) or v.get("about"):
            out.append({"code": code, "about": v.get("about", ""), "alt": v.get("alt", ""), "file": v.get("file", "") if local and local.exists() else "",
                        "local": str(local) if local and local.exists() else None})
    return out


def pack_index(items: list[dict]) -> dict:
    return {i["code"]: {k: i[k] for k in ("about", "alt", "file") if i.get(k)} | ({"hidden": True} if i.get("hidden") else {}) for i in items}


def install(paths, unpacked: Path, replace: bool) -> int:
    """Take the cartoons out of an unpacked content pack. `replace`: the pack is the whole truth (learner computers)."""
    index = _read(unpacked / INDEX)
    if not index and not replace:
        return 0
    d = folder(paths)
    d.mkdir(parents=True, exist_ok=True)
    keep = {} if replace else _own(paths)
    for code, v in index.items():
        cur = dict(v)
        if v.get("file") and (unpacked / v["file"]).exists():
            shutil.copy2(unpacked / v["file"], d / v["file"])
        else:
            cur.pop("file", None)
        keep[code] = cur
    if replace:
        for f in d.glob("*.jpg"):
            if f.name not in {v.get("file") for v in keep.values()}:
                f.unlink(missing_ok=True)
    _write(paths, keep)
    return len(index)
