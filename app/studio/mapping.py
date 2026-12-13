"""Which learning objectives each item belongs to: suggested by AI, checked by people.

A confident suggestion is auto-accepted (shown apart from a person's approval). A doubtful one waits for a person and
is not used until then. A person's choice is never overwritten by the AI.
"""
from __future__ import annotations

from app.studio import extract
from app.studio.library import SUBJECTS, Library

STATUS_WORDS = {"pending": "Pending", "suggested": "Suggested", "verify": "Verification required", "auto": "Auto-accepted",
                "approved": "Approved", "rejected": "Rejected", "manual": "Manually mapped"}
USABLE = ("auto", "approved", "manual")
_HUMAN = ("approved", "rejected", "manual")
PER_CALL = 30

PROMPT = """Match each item to the learning objective(s) it teaches or tests, from this {subject} list only.
{objectives}

Reply with one JSON object: {{"items": [{{"id": "<item id>", "outcomes": ["<code>"], "confidence": "high" | "medium" | "low",
"why": "<a few words>"}}]}}
Use "high" only when the match is plain. Give an empty list when none fits.

ITEMS
{items}"""


class MappingError(Exception):
    pass


def of(lib: Library, iid: str) -> dict:
    return lib.store.get("mapping", iid) or {"id": iid, "status": "pending", "outcomes": []}


def suggest(lib: Library, rid: str, ai, *, model: str | None = None, auto_accept: bool = True, progress=lambda t: None) -> dict:
    r = lib.require(rid)
    objectives = [o for o in lib.curriculum()["objectives"] if o["subject"] == r["subject"]]
    if not objectives:
        raise MappingError("The syllabus is not in the shared folder yet. Open Studio once on the computer that holds your library.")
    codes = {o["lo_code"] for o in objectives}
    todo = [i for i in extract.items_of(lib, rid)
            if i.get("status") != "rejected" and i.get("type") != "passage" and of(lib, i["id"])["status"] not in _HUMAN]
    if not todo:
        return {"mapped": 0, "check": 0}
    listing = "\n".join(f"{o['lo_code']}: {o['lo_text']}" for o in objectives)
    mapped = check = 0
    for start in range(0, len(todo), PER_CALL):
        batch = todo[start:start + PER_CALL]
        progress(f"Matching {start + len(batch)} of {len(todo)} to the syllabus")
        short = {f"i{n}": i for n, i in enumerate(batch, start=1)}
        text = "\n".join(f"[{k}] {(i.get('text') or i.get('diagram') or '')[:700]}" for k, i in short.items())
        reply = ai("mapping", [{"role": "system", "content": "You match school material to syllabus objectives."},
                               {"role": "user", "content": PROMPT.format(subject=SUBJECTS[r["subject"]], objectives=listing, items=text)}],
                   subject=r["subject"], file=r["title"], pages=0, max_tokens=8000, model=model)
        try:
            data = extract.parse_reply(reply["text"])
        except ValueError as exc:
            raise MappingError("The AI's matches could not be read. Try again.") from exc
        answers = {str(a.get("id", "")).strip("[]"): a for a in data["items"] if isinstance(a, dict)}
        with lib.store.batch():
            for k, item in short.items():
                a = answers.get(k) or {}
                given = [str(c).strip() for c in a.get("outcomes") or []]
                good = [c for c in dict.fromkeys(given) if c in codes]
                sure = a.get("confidence") == "high" and good and len(good) == len(set(given))
                status = ("auto" if auto_accept else "suggested") if sure else "verify"
                lib.store.write("mapping", item["id"], {
                    "resource": rid, "outcomes": good, "ai_outcomes": good, "status": status,
                    "confidence": a.get("confidence") or "low", "why": str(a.get("why") or "")[:200]}, action="matched by AI")
                mapped += 1
                check += status != "auto"
    return {"mapped": mapped, "check": check}


def decide(lib: Library, iid: str, action: str, outcomes: list[str] | None = None, reason: str = "") -> dict:
    """approve | reject | set (choose the objectives by hand; say why)."""
    item = lib.store.get("item", iid)
    if not item:
        raise MappingError("That item is gone.")
    have = of(lib, iid)
    if action == "approve":
        if not have.get("outcomes"):
            raise MappingError("There is no objective to approve. Choose one.")
        data = {"status": "approved"}
    elif action == "reject":
        data = {"status": "rejected"}
    elif action == "set":
        known = {o["lo_code"] for o in lib.curriculum()["objectives"]}
        chosen = [c for c in dict.fromkeys(outcomes or []) if c in known]
        if not chosen:
            raise MappingError("Choose at least one objective.")
        if have.get("ai_outcomes") and sorted(chosen) != sorted(have["ai_outcomes"]) and not reason.strip():
            raise MappingError("Say in a few words why you changed the suggestion.")
        data = {"status": "manual", "outcomes": chosen}
    else:
        raise MappingError("Unknown choice.")
    data.update(resource=item["resource"], reason=reason.strip()[:300], by=lib.store.user)
    return lib.store.write("mapping", iid, data, action=data["status"], note=reason)


def usable_by_outcome(lib: Library) -> dict[str, list[tuple[dict, dict]]]:
    """{lo_code: [(resource, item)]} - only items and matches good enough to teach from."""
    resources = {r["id"]: r for r in lib.store.all("resource")}
    items = {i["id"]: i for i in lib.store.all("item")}
    out: dict[str, list] = {}
    for m in lib.store.all("mapping"):
        item = items.get(m["id"])
        if not item or item.get("status") not in extract.USABLE or m.get("status") not in USABLE:
            continue
        r = resources.get(item["resource"])
        if r:
            for code in m.get("outcomes") or []:
                out.setdefault(code, []).append((r, item))
    return out
