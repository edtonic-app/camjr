"""Prompt engineering: Subject → Chapter → Learning objective → mode, built from ten kinds of part.

* **Shared parts** (persona, general rules, a subject's rules, a mode's rules ...) are written once and approved once.
  A newly approved version applies to every lesson that uses it.
* Each objective and mode has its **own parts** (curriculum context with the material, instructions for the objective,
  or an override of any shared part). The whole prompt can also be **edited by hand**; it is then kept as written.
* Only approved text is published. Changing something does not disturb the approved version until you approve again.

The assembled text here is exactly what the server sends (it adds only its own safety rules, the screen's writing
rules and the learner's record - "Show exactly what is sent" shows all of it).
"""
from __future__ import annotations

import difflib
import re

from app.studio import extract, mapping, notes
from app.studio.library import SUBJECTS, Library
from app.studio.store import now

# the order of the parts in the prompt
TYPES = [
    ("general", "General tutor instructions"), ("persona", "Tutor persona"), ("curriculum", "Curriculum context"),
    ("subject", "Subject-specific instructions"), ("objective", "Learning-objective instructions"),
    ("mode", "Learning-mode instructions"), ("resources", "How to use the material"), ("assessment", "Assessment instructions"),
    ("output", "Output format"), ("guardrails", "Guardrails"),
]
TYPE_NAMES = dict(TYPES)
SHARED = ("general", "persona", "subject", "mode", "resources", "assessment", "output", "guardrails")   # may be shared
OWN = ("curriculum", "objective")
MAX_PROMPT = 40000
MAX_MATERIAL = 9000
MAX_EXAMPLES = 6

DEFAULT_MODES = [
    {"id": "learn", "name": "Learn", "session_types": ["tutoring"], "material": True},
    {"id": "practise", "name": "Practise", "session_types": ["practice", "retrieval"], "material": True},
    {"id": "test", "name": "Test myself", "session_types": ["reassessment", "diagnosis"], "material": True},
]
SESSION_TYPES = ("tutoring", "practice", "retrieval", "reassessment", "diagnosis")


class PromptError(Exception):
    pass


# ------------------------------------------------------------------ modes
def modes(lib: Library) -> list[dict]:
    rec = lib.store.get("config", "modes")
    return rec["list"] if rec and rec.get("list") else [dict(m) for m in DEFAULT_MODES]


def save_modes(lib: Library, new: list[dict]) -> list[dict]:
    out, ids = [], set()
    for m in new:
        name = str(m.get("name") or "").strip()[:40]
        mid = re.sub(r"[^a-z0-9]+", "-", str(m.get("id") or name).lower()).strip("-")[:30]
        if not name or not mid or mid in ids:
            raise PromptError("Every learning mode needs its own name.")
        ids.add(mid)
        out.append({"id": mid, "name": name, "material": bool(m.get("material", True)),
                    "session_types": [s for s in m.get("session_types") or [] if s in SESSION_TYPES]})
    if not out:
        raise PromptError("Keep at least one learning mode.")
    lib.store.write("config", "modes", {"list": out}, action="modes changed")
    return out


# ------------------------------------------------------------------ versioned records (shared parts, prompts, persona)
def approve_record(lib: Library, kind: str, rid: str, content: dict, extra: dict | None = None) -> dict:
    rec = lib.store.get(kind, rid) or {}
    versions = list(rec.get("versions") or [])
    n = (versions[-1]["n"] if versions else 0) + 1
    version = {"n": n, "content": content, "by": lib.store.user, "at": now(), **(extra or {})}
    return lib.store.write(kind, rid, {"approved": n, "versions": versions + [version]}, action=f"approved version {n}")


def approved_version(rec: dict | None) -> dict | None:
    if not rec or not rec.get("approved"):
        return None
    return next((v for v in rec.get("versions") or [] if v["n"] == rec["approved"]), None)


def _as_text(content) -> str:
    if not content:
        return ""
    if "text" in content:
        return content["text"]
    if content.get("full"):
        return content["full"]
    return "\n\n".join(f"== {TYPE_NAMES.get(k, k)} ==\n{v}" for k, v in sorted(content.get("own", content).items()) if isinstance(v, str))


def compare(lib: Library, kind: str, rid: str, a: int, b: int) -> str:
    """Two versions side by side as a line list; 0 means the unapproved draft."""
    rec = lib.store.get(kind, rid) or {}

    def get(n):
        if n == 0:
            return _as_text(rec.get("draft"))
        v = next((v for v in rec.get("versions") or [] if v["n"] == n), None)
        if not v:
            raise PromptError("No such version.")
        return _as_text(v["content"])

    return "\n".join(difflib.unified_diff(get(a).splitlines(), get(b).splitlines(),
                                          f"version {a}" if a else "draft", f"version {b}" if b else "draft", lineterm="", n=2))


def restore(lib: Library, kind: str, rid: str, n: int) -> dict:
    """An old version becomes the draft again; approve it to make it live."""
    rec = lib.store.get(kind, rid) or {}
    v = next((v for v in rec.get("versions") or [] if v["n"] == n), None)
    if not v:
        raise PromptError("No such version.")
    return lib.store.write(kind, rid, {"draft": v["content"]}, action=f"restored version {n}")


# ------------------------------------------------------------------ shared parts
def shared_id(type_: str, subject: str = "", mode: str = "") -> str:
    return f"{type_}|{subject}|{mode}"


def save_shared(lib: Library, type_: str, subject: str, mode: str, text: str) -> dict:
    if type_ not in SHARED or type_ == "persona":
        raise PromptError("That part is not shared." if type_ != "persona" else "The persona is edited on its own tab.")
    if len(text) > 12000:
        raise PromptError("That part is too long (12,000 characters at most).")
    return lib.store.write("shared", shared_id(type_, subject, mode), {
        "type": type_, "subject": subject, "mode": mode, "draft": {"text": text.strip()}}, action="saved")


def approve_shared(lib: Library, rid: str) -> dict:
    rec = lib.store.get("shared", rid)
    if not rec or "draft" not in rec:
        raise PromptError("There is nothing to approve.")
    return approve_record(lib, "shared", rid, rec["draft"])


def shared_list(lib: Library) -> list[dict]:
    out = []
    for rec in lib.store.all("shared"):
        v = approved_version(rec)
        draft = (rec.get("draft") or {}).get("text", "")
        out.append({"id": rec["id"], "type": rec["type"], "subject": rec["subject"], "mode": rec["mode"], "text": draft,
                    "approved": rec.get("approved") or 0, "changed": not v or v["content"]["text"] != draft,
                    "versions": [{"n": x["n"], "by": x["by"], "at": x["at"]} for x in rec.get("versions") or []]})
    return out


def _shared_for(lib: Library, type_: str, subject: str, mode: str, approved: bool) -> tuple[str, str]:
    """(ref, text) of the most exact shared part; ('', '') when there is none."""
    if type_ == "persona":
        from app.studio import persona
        return persona.shared_part(lib, approved)
    for s, m in ((subject, mode), (subject, ""), ("", mode), ("", "")):
        rec = lib.store.get("shared", shared_id(type_, s, m))
        if not rec:
            continue
        if approved:
            v = approved_version(rec)
            if v:
                return (f"{rec['id']}@{v['n']}", v["content"]["text"]) if v["content"]["text"] else ("", "")
        else:
            text = (rec.get("draft") or {}).get("text", "")
            return (f"{rec['id']}@draft", text) if text else ("", "")
    return "", ""


# ------------------------------------------------------------------ the material of an objective
def _norm(text: str) -> str:
    return re.sub(r"\W+", "", (text or "").lower())[:200]


def _index(lib: Library) -> tuple[dict, dict, dict]:
    """The library sorted by objective, built once per change (not once per objective: there are hundreds).

    (resources, {lo_code: [(item, match)]}, {(subject, chapter): [(item, match)] that fit no objective})"""
    key = lib.store.revision("resource", "item", "mapping")
    cached = getattr(lib, "_by_objective", None)
    if cached and cached[0] == key:
        return cached[1]
    resources = {r["id"]: r for r in lib.store.all("resource")}
    matches = {m["id"]: m for m in lib.store.all("mapping")}
    by_code: dict = {}
    outside: dict = {}
    for item in sorted(lib.store.all("item"), key=lambda i: (i["resource"], i.get("seq", 0))):
        r, m = resources.get(item["resource"]), matches.get(item["id"])
        if not r or not m:
            continue
        for code in set(m.get("outcomes") or []) | set(m.get("ai_outcomes") or []):
            by_code.setdefault(code, []).append((item, m))
        if m.get("status") == "verify" and not m.get("outcomes"):
            outside.setdefault((r["subject"], r.get("chapter")), []).append((item, m))
    built = (resources, by_code, outside)
    lib._by_objective = (key, built)
    return built


def material(lib: Library, lo_code: str, mode: dict) -> dict:
    """What goes into the prompt for this objective, and what was left out and why."""
    resources, by_code, outside = _index(lib)
    used, unused, books, questions, seen, size = [], [], [], [], set(), 0
    o = objective_of(lib, lo_code)
    found = {i["id"]: (i, m) for i, m in by_code.get(lo_code, []) + outside.get((o["subject"], o["chapter"]), [])}

    def entry(r, item, reason=""):
        return {"item": item["id"], "resource": r["id"], "title": r["title"], "page": item.get("page"),
                "origin": item.get("origin"), "text": (item.get("text") or item.get("diagram") or "")[:140], "reason": reason}

    for item, m in sorted(found.values(), key=lambda x: (x[0]["resource"], x[0].get("seq", 0))):
        r = resources[item["resource"]]
        codes = m.get("outcomes") or []
        if lo_code not in codes:
            if lo_code in (m.get("ai_outcomes") or []):
                unused.append(entry(r, item, "Not relevant (a person took this match away)"))
            elif m.get("status") == "verify" and not codes:
                unused.append(entry(r, item, "Outside syllabus (no objective fits)"))
            continue
        if m.get("status") == "rejected":
            unused.append(entry(r, item, "Not relevant (match rejected)"))
        elif item.get("status") not in extract.USABLE or m.get("status") not in mapping.USABLE:
            unused.append(entry(r, item, "Not approved (waiting for a person)"))
        elif not mode.get("material", True):
            unused.append(entry(r, item, "Not appropriate for this mode"))
        elif _norm(item.get("text")) in seen:
            unused.append(entry(r, item, "Duplicate"))
        else:
            seen.add(_norm(item.get("text")))
            is_example = r["type"] == "qp" or item.get("type") == "question"
            body = item.get("text") or ""
            if item.get("diagram"):
                body += f"\n(Figure: {item['diagram']})"
            scheme = item.get("mark_scheme") or item.get("answer")
            if is_example and scheme:
                body += f"\nMarking: {scheme}"
            if is_example and len(questions) >= MAX_EXAMPLES:
                unused.append(entry(r, item, "Left out to keep the prompt short"))
            elif size + len(body) > MAX_MATERIAL:
                unused.append(entry(r, item, "Left out to keep the prompt short"))
            else:
                size += len(body)
                (questions if is_example else books).append(body)
                used.append(entry(r, item))
    chapter = lo_chapter(lib, lo_code)
    for r in resources.values():
        if r.get("chapter") == chapter and chapter and r.get("state") in (None, "new", "failed"):
            unused.append({"item": "", "resource": r["id"], "title": r["title"], "page": None, "origin": "", "text": "",
                           "reason": "Not processed"})
    return {"books": books, "questions": questions, "used": used, "unused": unused}


def objective_of(lib: Library, lo_code: str) -> dict:
    o = next((o for o in lib.curriculum()["objectives"] if o["lo_code"] == lo_code), None)
    if not o:
        raise PromptError("That objective is not in the syllabus list.")
    return o


def lo_chapter(lib, code):
    return objective_of(lib, code)["chapter"]


def curriculum_text(lib: Library, o: dict, mat: dict) -> str:
    lines = [f"<objective>\n{o['lo_code']}: {o['lo_text']}"]
    if o.get("plain"):
        lines.append(f"In plain words: {o['plain']}")
    if o.get("before"):
        lines.append("Comes after: " + "; ".join(o["before"]))
    if o.get("after"):
        lines.append("Leads to: " + "; ".join(o["after"]))
    lines.append("</objective>")
    written = notes.block(lib, o["lo_code"])
    if written:                      # lesson notes written from the whole material replace the pasted pieces
        lines.append(written)
        return "\n".join(lines)
    if mat["books"]:
        lines.append("<what_is_taught>\nFor you only. Teach this in your own words; do not read it out.\n\n"
                     + "\n\n".join(mat["books"]) + "\n</what_is_taught>")
    if mat["questions"]:
        lines.append("<how_it_is_asked>\nFor you only. Never ask these as they are; write new questions in the same style.\n\n"
                     + "\n\n".join(mat["questions"]) + "\n</how_it_is_asked>")
    return "\n".join(lines)


# ------------------------------------------------------------------ one objective, one mode
def prompt_id(lo_code: str, mode: str) -> str:
    return f"{lo_code}|{mode}"


def _mode(lib: Library, mode_id: str) -> dict:
    m = next((m for m in modes(lib) if m["id"] == mode_id), None)
    if not m:
        raise PromptError("No such learning mode.")
    return m


def assemble(lib: Library, lo_code: str, mode_id: str, *, approved_shared: bool = False, content: dict | None = None) -> list[dict]:
    """The parts in order: [{type, name, text, ref, own}]. `content` = {own: {...}, full: ""} (default: the draft)."""
    o = objective_of(lib, lo_code)
    mode = _mode(lib, mode_id)
    if content is None:
        content = (lib.store.get("prompt", prompt_id(lo_code, mode_id)) or {}).get("draft") or {}
    if content.get("full"):
        return [{"type": "full", "name": "Whole prompt, edited by hand", "text": content["full"], "ref": "", "own": True}]
    own = content.get("own") or {}
    parts = []
    for type_, name in TYPES:
        ref, text, mine = "", "", False
        if own.get(type_):
            text, mine = own[type_], True
        elif type_ == "curriculum":
            text = content.get("curriculum") or curriculum_text(lib, o, material(lib, lo_code, mode))
            mine = True
        elif type_ != "objective":
            ref, text = _shared_for(lib, type_, o["subject"], mode_id, approved_shared)
        if text:
            parts.append({"type": type_, "name": name, "text": text.strip(), "ref": ref, "own": mine})
    return parts


def joined(parts: list[dict]) -> str:
    return "\n\n".join(p["text"] for p in parts)


def save_draft(lib: Library, lo_code: str, mode_id: str, own: dict | None = None, full: str | None = None) -> dict:
    objective_of(lib, lo_code)
    _mode(lib, mode_id)
    rid = prompt_id(lo_code, mode_id)
    draft = dict((lib.store.get("prompt", rid) or {}).get("draft") or {})
    if own is not None:
        draft["own"] = {k: v.strip() for k, v in own.items() if k in TYPE_NAMES and str(v).strip()}
    if full is not None:
        draft["full"] = full.strip()
    if len(draft.get("full", "")) > MAX_PROMPT:
        raise PromptError("The prompt is too long.")
    return lib.store.write("prompt", rid, {"lo_code": lo_code, "mode": mode_id, "draft": draft}, action="saved")


def approve(lib: Library, lo_code: str, mode_id: str) -> dict:
    """Freeze this objective's own parts (and material) as they are now; shared parts must each be approved."""
    rid = prompt_id(lo_code, mode_id)
    o = objective_of(lib, lo_code)
    draft = dict((lib.store.get("prompt", rid) or {}).get("draft") or {})
    mode = _mode(lib, mode_id)
    waiting = [p["name"] for p in assemble(lib, lo_code, mode_id, content=draft)
               if p["ref"] and not _shared_for(lib, p["type"], o["subject"], mode_id, True)[0]]
    if waiting:
        raise PromptError(f"Approve these shared parts first: {', '.join(waiting)}.")
    content = {"own": draft.get("own") or {}, "full": draft.get("full") or ""}
    if not content["full"] and "curriculum" not in content["own"]:
        content["curriculum"] = curriculum_text(lib, o, material(lib, lo_code, mode))
    refs = {p["type"]: p["ref"] for p in assemble(lib, lo_code, mode_id, approved_shared=True,
                                                  content={**content, "full": ""}) if p["ref"]}
    parts = assemble(lib, lo_code, mode_id, approved_shared=True, content=content)
    if len(joined(parts)) > MAX_PROMPT:
        raise PromptError("The assembled prompt is too long.")
    lib.store.write("prompt", rid, {"lo_code": lo_code, "mode": mode_id}, action="")
    return approve_record(lib, "prompt", rid, content, {"refs": refs})


def state(lib: Library, lo_code: str, mode_id: str) -> dict:
    """none | draft | approved | changed (approved, but something differs from what is live)."""
    rec = lib.store.get("prompt", prompt_id(lo_code, mode_id))
    v = approved_version(rec)
    if not v:
        return {"state": "draft" if rec else "none", "why": []}
    why = []
    content, draft = v["content"], rec.get("draft") or {}
    if (draft.get("own") or {}) != content.get("own", {}) or (draft.get("full") or "") != content.get("full", ""):
        why.append("You have unapproved edits.")
    o, mode = objective_of(lib, lo_code), _mode(lib, mode_id)
    if content.get("curriculum") and content["curriculum"] != curriculum_text(lib, o, material(lib, lo_code, mode)):
        why.append("The material or syllabus wording changed since approval.")
    if content.get("full"):
        now_refs = {p["type"]: p["ref"] for p in assemble(lib, lo_code, mode_id, approved_shared=True,
                                                          content={**content, "full": ""}) if p["ref"]}
        if now_refs != v.get("refs", {}):
            why.append("A shared part changed after you edited this prompt by hand. Your text is still used as written.")
    return {"state": "changed" if why else "approved", "why": why, "version": v["n"]}


def published_notes(lib: Library) -> dict:
    """{lo_code: text} of lesson notes, for the server to add to whatever teaches that objective today.

    An approved Studio prompt already carries its notes; this is for every other lesson, which keeps the built-in
    teaching rules and gets the notes (and the approved persona) on top."""
    from app.studio import persona
    tutor = persona.shared_part(lib, True)[1]
    out = {}
    for o in lib.curriculum()["objectives"]:
        block = notes.block(lib, o["lo_code"])
        if block:
            out[o["lo_code"]] = f"{tutor}\n\n{block}" if tutor else block
    return out


def published(lib: Library) -> tuple[dict, dict]:
    """({lo_code: {default, modes}}, {ref: text}) of everything approved: what goes to the server."""
    shared: dict[str, str] = {}
    out: dict[str, dict] = {}
    mode_list = {m["id"]: m for m in modes(lib)}
    order = list(mode_list)
    objectives = {o["lo_code"]: o for o in lib.curriculum()["objectives"]}
    known = set(objectives)
    for rec in lib.store.all("prompt"):
        v = approved_version(rec)
        code, mid = rec.get("lo_code"), rec.get("mode")
        if not v or mid not in mode_list or code not in known:
            continue
        content = v["content"]
        if content.get("curriculum") and notes.text_of(lib, code):      # newer notes replace what was frozen at approval
            content = {**content, "curriculum": curriculum_text(lib, objectives[code], {"books": [], "questions": []})}
        parts = []
        for p in assemble(lib, code, mid, approved_shared=True, content=content):
            if p["ref"]:
                shared[p["ref"]] = p["text"]
                parts.append({"ref": p["ref"]})
            else:
                parts.append({"text": p["text"]})
        entry = out.setdefault(code, {"modes": {}})
        entry["modes"][mid] = {"session_types": mode_list[mid]["session_types"], "parts": parts}
    for entry in out.values():
        entry["default"] = min(entry["modes"], key=order.index)
    return out, shared


def overview(lib: Library, subject: str) -> list[dict]:
    """Every objective of a subject with the state of each mode's prompt."""
    recs = {r["id"]: r for r in lib.store.all("prompt")}
    out = []
    for o in lib.curriculum()["objectives"]:
        if o["subject"] != subject:
            continue
        states = {}
        for m in modes(lib):
            rec = recs.get(prompt_id(o["lo_code"], m["id"]))
            states[m["id"]] = state(lib, o["lo_code"], m["id"])["state"] if rec else "none"
        out.append({"lo_code": o["lo_code"], "lo_text": o["lo_text"], "chapter": o["chapter"], "states": states})
    return out


__all__ = ["SUBJECTS"]
