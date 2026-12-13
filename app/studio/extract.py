"""Reading uploaded PDFs with AI, checking what came back, and keeping it as items a person can review.

Three layers, none overwriting another: the original file (library.py), what the AI read (`ai` on each item, plus the
raw replies beside the original), and the current text, which people correct. Reading a file again never overwrites a
person's work. Clean items are auto-accepted; anything doubtful is flagged for a person.

The checks here that do not trust the AI: marks must add up to the paper's total, question numbers must have no gaps,
every question needs its mark-scheme entry with the same marks, and numbers in the extracted text are looked for in
the PDF's own text.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone

from app.studio.library import SUBJECTS, Library
from app.studio.store import now

PAGES_PER_CALL = 2          # small requests: fewer reading mistakes, and Haiku costs 5x over 100k tokens
MAX_TOKENS = 16000
USABLE = ("auto", "approved")
STALE_AFTER = timedelta(minutes=45)

STATUS_WORDS = {"not_processed": "Not processed", "processing": "Processing", "review_required": "Review required",
                "expert_reviewing": "Expert reviewing", "approved": "Approved",
                "approved_doubts": "Approved with unresolved doubts", "auto_accepted": "Auto-accepted", "failed": "Failed"}

_MATHS = ("Write mathematics as plain text, with no LaTeX and no backslashes: powers as x^2, fractions as 3/4 or "
          "(x+1)/(x-2), roots as √(5), and use × ÷ − ≤ ≥ π °. Copy every number, sign, fraction, power and unit exactly. "
          "Never correct, complete or solve anything.")
_RULES = ("You read scanned or printed school pages and copy them out. Reply with one JSON object and nothing else. "
          "Where anything cannot be read for certain write [unclear] there and set \"uncertain\": true. " + _MATHS)

QP_PROMPT = """These are pages {pages} of a question paper ({subject}).
List every question and sub-question that appears on them, in order.
{{"total_marks": <total for the whole paper if these pages print it, else null>,
 "items": [{{"number": "3", "sub": "b(ii)" or "", "text": "<exact wording, including any shared stem when it is its own entry with sub \\"\\">",
   "marks": <marks printed for this part, else null>, "diagram": "<what a figure, graph or table shows, with every value on it, or \\"\\">",
   "page": <page number from the list above>, "uncertain": false}}]}}
If a question carries on from the page before, give only the part you see under the same number and sub."""

MS_PROMPT = """These are pages {pages} of the MARK SCHEME for a question paper ({subject}).
The paper's questions are: {numbers}.
{{"items": [{{"number": "3", "sub": "b(ii)" or "", "answer": "<the expected answer exactly>",
   "marking_points": ["<each marking point exactly, with its code such as M1, A1, B1>"], "marks": <total marks for this part, else null>,
   "page": <page number>, "uncertain": false}}]}}"""

BOOK_PROMPT = """These are pages {pages} of a {kind} chapter ({subject}: {title}).
Copy out what is taught and what is asked, in order.
{{"items": [{{"type": "explanation" | "example" | "question" | "activity", "number": "<printed question or exercise number, else \\"\\">",
   "sub": "", "text": "<exact wording>", "answer": "<printed answer or worked solution, else \\"\\">",
   "diagram": "<what a figure, graph or table shows, with every value on it, or \\"\\">", "page": <page number>, "uncertain": false}}]}}
Leave out page headers, footers and page numbers."""

INSERT_PROMPT = """These are pages {pages} of the INSERT (the reading texts) of a question paper ({subject}).
Copy out every text the questions are about, whole and in the printed order, keeping its paragraphs.
{{"items": [{{"title": "<the text's title or label, else \\"\\">", "text": "<exact wording>", "page": <page number>, "uncertain": false}}]}}
Leave out page headers, footers, line numbers and instructions to the candidate."""

GENERATE_PROMPT = """Below is what a {kind} chapter teaches ({subject}: {title}).
Write {count} NEW practice questions on it, none copied from it. Solve each one carefully and give the marking points.
{{"items": [{{"text": "<question>", "answer": "<answer>", "marking_points": ["..."], "marks": 2}}]}}

{content}"""


class ProcessError(Exception):
    pass


def parse_reply(text: str, need_items: bool = True) -> dict:
    """The JSON object in a reply, tolerating code fences and stray backslashes from maths."""
    t = (text or "").strip()
    start, end = t.find("{"), t.rfind("}")
    if start < 0 or end <= start:
        raise ValueError("no JSON")
    body = t[start:end + 1]
    for candidate in (body, re.sub(r'\\(?!["\\/]|n(?![a-z])|u[0-9a-fA-F]{4})', r"\\\\", body)):
        try:
            data = json.loads(candidate, strict=False)
        except ValueError:
            continue
        if isinstance(data, dict) and (not need_items or isinstance(data.get("items"), list)):
            return data
    raise ValueError("unreadable JSON")


def _clean(v) -> str:
    if isinstance(v, list):
        return "\n".join(_clean(x) for x in v if x not in (None, ""))
    return str(v).strip() if v not in (None, "") else ""


def _number(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return int(f) if f == int(f) and 0 <= f <= 1000 else None


def label(number: str, sub: str) -> str:
    return f"{number}{'(' + sub + ')' if sub and '(' not in sub else sub}"


def key_of(number: str, sub: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", f"q{number} {sub}".lower()).strip("-")


def _sub(v) -> str:
    return re.sub(r"\s+", "", _clean(v)).strip(".)").lstrip("(")


# ------------------------------------------------------------------ asking the AI, a few pages at a time
def _ask(ai, task, prompt, images, first_page, subject, file, model):
    content = [{"type": "text", "text": prompt}]
    for i, url in enumerate(images):
        content += [{"type": "text", "text": f"Page {first_page + i}:"}, {"type": "image_url", "image_url": {"url": url}}]
    messages = [{"role": "system", "content": _RULES}, {"role": "user", "content": content}]
    problem = ""
    for _ in range(2):
        reply = ai(task, messages, subject=subject, file=file, pages=len(images), max_tokens=MAX_TOKENS, model=model)
        try:
            return parse_reply(reply["text"]), reply
        except ValueError:
            problem = "the reply was cut off" if reply.get("finish_reason") == "length" else "the reply could not be read"
    raise ProcessError(f"Page {first_page}: {problem}, twice.")


def _read_file(ai, render, path, make_prompt, subject, name, model, progress, replies):
    images = render(path)
    if not images:
        raise ProcessError(f"{name} could not be opened as a PDF.")
    for start in range(0, len(images), PAGES_PER_CALL):
        batch = images[start:start + PAGES_PER_CALL]
        pages = ", ".join(str(start + 1 + i) for i in range(len(batch)))
        progress(f"{name}: page {pages} of {len(images)}")
        data, reply = _ask(ai, "extract", make_prompt(pages), batch, start + 1, subject, name, model)
        replies.append({"file": name, "pages": pages, "model": reply.get("model", ""), "text": reply["text"],
                        "cost_inr": reply.get("cost_inr", 0)})
        yield data, start + 1


def _merge(into: dict, key: str, item: dict) -> None:
    """A question that runs over a page break arrives twice: join the two halves."""
    old = into.get(key)
    if not old:
        into[key] = item
        return
    for f in ("text", "answer", "mark_scheme", "diagram"):
        if item.get(f) and item[f] not in (old.get(f) or ""):
            old[f] = f"{old.get(f) or ''}\n{item[f]}".strip()
    if old.get("marks") is None:
        old["marks"] = item.get("marks")
    old["uncertain"] = old.get("uncertain") or item.get("uncertain")


def read_paper(ai, render, lib: Library, r: dict, model, progress, replies) -> tuple[list[dict], dict]:
    files = r.get("files") or {}
    subject = SUBJECTS[r["subject"]]
    items: dict[str, dict] = {}
    total = None
    if files.get("qp"):
        make = lambda pages: QP_PROMPT.format(pages=pages, subject=subject)      # noqa: E731
        for data, first in _read_file(ai, render, lib.path(files["qp"]["path"]), make, r["subject"], files["qp"]["name"],
                                      model, progress, replies):
            total = total or _number(data.get("total_marks"))
            for raw in data["items"]:
                number, sub = _clean(raw.get("number")), _sub(raw.get("sub"))
                if not number or not _clean(raw.get("text")) and not _clean(raw.get("diagram")):
                    continue
                _merge(items, key_of(number, sub), {
                    "type": "question", "number": number, "sub": sub, "text": _clean(raw.get("text")),
                    "marks": _number(raw.get("marks")), "diagram": _clean(raw.get("diagram")),
                    "page": _number(raw.get("page")) or first, "uncertain": bool(raw.get("uncertain"))})
    scheme: dict[str, dict] = {}
    if files.get("ms"):
        numbers = ", ".join(label(i["number"], i["sub"]) for i in items.values()) or "not known"
        make = lambda pages: MS_PROMPT.format(pages=pages, subject=subject, numbers=numbers)      # noqa: E731
        for data, first in _read_file(ai, render, lib.path(files["ms"]["path"]), make, r["subject"], files["ms"]["name"],
                                      model, progress, replies):
            for raw in data["items"]:
                number, sub = _clean(raw.get("number")), _sub(raw.get("sub"))
                if not number:
                    continue
                _merge(scheme, key_of(number, sub), {
                    "number": number, "sub": sub, "answer": _clean(raw.get("answer")),
                    "mark_scheme": _clean(raw.get("marking_points")), "marks": _number(raw.get("marks")),
                    "page": _number(raw.get("page")) or first, "uncertain": bool(raw.get("uncertain"))})
    unmatched = []
    for key, m in scheme.items():
        q = items.get(key)
        if not q:
            unmatched.append(label(m["number"], m["sub"]))
            continue
        q.update(answer=m["answer"], mark_scheme=m["mark_scheme"], ms_marks=m["marks"], ms_page=m["page"])
        q["uncertain"] = q["uncertain"] or m["uncertain"]
    out = list(items.values())
    for q in out:
        q["key"] = key_of(q["number"], q["sub"])
    out += read_insert(ai, render, lib, r, model, progress, replies)
    return out, {"total": total, "unmatched": unmatched}


def read_insert(ai, render, lib: Library, r: dict, model, progress, replies) -> list[dict]:
    """The reading texts that come with a paper. Without them a question about "the writer" means nothing."""
    f = (r.get("files") or {}).get("insert")
    if not f:
        return []
    make = lambda pages: INSERT_PROMPT.format(pages=pages, subject=SUBJECTS[r["subject"]])      # noqa: E731
    out: list[dict] = []
    for data, first in _read_file(ai, render, lib.path(f["path"]), make, r["subject"], f["name"], model, progress, replies):
        for raw in data["items"]:
            text = _clean(raw.get("text"))
            if not text:
                continue
            n = len(out) + 1
            out.append({"key": f"passage-{n}", "type": "passage", "number": "", "sub": _clean(raw.get("title"))[:80],
                        "text": text, "marks": None, "diagram": "", "page": _number(raw.get("page")) or first,
                        "uncertain": bool(raw.get("uncertain"))})
    return out


def read_book(ai, render, lib: Library, r: dict, model, progress, replies) -> list[dict]:
    f = r["files"]["chapter"]
    make = lambda pages: BOOK_PROMPT.format(pages=pages, kind=r["type"], subject=SUBJECTS[r["subject"]], title=r["title"])  # noqa: E731
    out, counts = [], {}
    for data, first in _read_file(ai, render, lib.path(f["path"]), make, r["subject"], f["name"], model, progress, replies):
        for raw in data["items"]:
            text, diagram = _clean(raw.get("text")), _clean(raw.get("diagram"))
            if not text and not diagram:
                continue
            kind = raw.get("type") if raw.get("type") in ("explanation", "example", "question", "activity") else "explanation"
            page = _number(raw.get("page")) or first
            n = counts[(page, kind)] = counts.get((page, kind), 0) + 1
            out.append({"key": f"p{page}-{kind}-{n}", "type": kind, "number": _clean(raw.get("number")), "sub": _sub(raw.get("sub")),
                        "text": text, "answer": _clean(raw.get("answer")), "diagram": diagram, "marks": None, "page": page,
                        "uncertain": bool(raw.get("uncertain"))})
    return out


# ------------------------------------------------------------------ checks
_NUM = re.compile(r"\d+(?:\.\d+)?")


def _digits(text: str) -> set[str]:
    return set(_NUM.findall(re.sub(r"(?<=\d)[,  ](?=\d{3}\b)", "", text or "")))


def numbers_not_in_pdf(item: dict, page_texts: list[str]) -> list[str]:
    """Numbers (2+ digits or decimals) in the extracted wording that the PDF's own text does not have nearby."""
    p = (item.get("page") or 0) - 1
    if not 0 <= p < len(page_texts):
        return []
    around = " ".join(page_texts[max(0, p - 1):p + 2])
    if len(page_texts[p].strip()) < 80:           # a scanned page: nothing to compare with
        return []
    have = _digits(around)
    squeezed = re.sub(r"\s+", "", around)
    return sorted(n for n in _digits(item.get("text", "")) if len(n) >= 2 and n not in have and n not in squeezed)


def item_flags(item: dict, *, paper: bool, has_ms: bool, stems: set[str], page_texts: list[str]) -> list[dict]:
    flags = []
    blob = " ".join(str(item.get(f) or "") for f in ("text", "answer", "mark_scheme", "diagram"))
    if item.get("uncertain") or "[unclear]" in blob.lower():
        flags.append({"code": "unclear", "text": "Some of this could not be read for certain."})
    missing = numbers_not_in_pdf(item, page_texts)
    if missing:
        flags.append({"code": "number", "text": f"Check these numbers against the page: {', '.join(missing[:8])}."})
    if paper and item.get("type") != "passage":
        stem = not item.get("sub") and item.get("number") in stems and item.get("marks") is None
        if not stem:
            if item.get("marks") is None:
                flags.append({"code": "no_marks", "text": "No marks were found for this part."})
            if has_ms and not (item.get("mark_scheme") or item.get("answer")):
                flags.append({"code": "no_ms", "text": "No mark-scheme entry was found for this question."})
            if not has_ms:
                flags.append({"code": "no_ms_file", "text": "There is no mark scheme for this paper."})
            if item.get("ms_marks") is not None and item.get("marks") is not None and item["ms_marks"] != item["marks"]:
                flags.append({"code": "marks_differ", "text": f"The paper says {item['marks']} marks, the mark scheme {item['ms_marks']}."})
    return flags


def paper_checks(r: dict, items: list[dict], unmatched: list[str], total_read) -> list[dict]:
    checks = []
    files = r.get("files") or {}
    if not files.get("qp"):
        checks.append({"code": "no_qp", "text": "The question paper is missing."})
    if not files.get("ms"):
        checks.append({"code": "no_ms_file", "text": "The mark scheme is missing."})
    if unmatched:
        checks.append({"code": "unmatched", "text": f"Mark-scheme entries with no question: {', '.join(unmatched[:12])}."})
    total = r.get("total_marks") or total_read
    got = sum(i["marks"] for i in items if i.get("marks") is not None and i.get("origin") != "generated")
    if files.get("qp"):
        if not total:
            checks.append({"code": "no_total", "text": f"The paper total was not found. The parts add up to {got}: type the total to check it."})
        elif got != total:
            checks.append({"code": "total", "text": f"Marks add up to {got}, but the paper total is {total}."})
        numbers = sorted({int(m.group()) for i in items if (m := re.match(r"\d+", i.get("number") or ""))})
        if numbers:
            gaps = sorted(set(range(1, numbers[-1] + 1)) - set(numbers))
            if gaps:
                checks.append({"code": "gaps", "text": f"Question numbers missing: {', '.join(map(str, gaps[:20]))}."})
    return checks


# ------------------------------------------------------------------ items in the store
def items_of(lib: Library, rid: str) -> list[dict]:
    found = lib.store.all("item", resource=rid)
    return sorted(found, key=lambda i: (i.get("origin") == "generated", i.get("seq", 0), i["id"]))


def _person_touched(item: dict) -> bool:
    return bool(item.get("reviewed_by"))


_FIELDS = ("type", "number", "sub", "text", "answer", "mark_scheme", "diagram", "marks", "ms_marks", "page", "ms_page")


def save_items(lib: Library, r: dict, found: list[dict], origin: str, auto_accept: bool) -> None:
    store, rid = lib.store, r["id"]
    old = {i["id"]: i for i in store.all("item", include_deleted=True, resource=rid) if i.get("origin") != "generated"}
    for seq, item in enumerate(found, start=1):
        iid = f"{rid}.{item['key']}"
        fresh = {f: item.get(f) for f in _FIELDS}
        have = old.pop(iid, None)
        if have and _person_touched(have) and not have.get("deleted"):
            changed = any((have.get("ai") or {}).get(f) != fresh[f] for f in ("text", "answer", "mark_scheme", "marks"))
            flags = [x for x in have.get("flags") or [] if x["code"] != "reread"]
            if changed:
                flags.append({"code": "reread", "text": "The AI read this differently this time. Your version was kept."})
            store.write("item", iid, {"ai": fresh, "flags": flags, "seq": seq})
            continue
        flags = item.get("flags") or []
        store.write("item", iid, {**fresh, "resource": rid, "seq": seq, "origin": origin, "ai": fresh, "flags": flags,
                                  "status": "auto" if auto_accept and not flags else "review", "deleted": False},
                    action="read by AI")
    for iid, have in old.items():
        if have.get("deleted"):
            continue
        if _person_touched(have):
            flags = [x for x in have.get("flags") or [] if x["code"] != "reread"]
            flags.append({"code": "reread", "text": "The AI did not find this when it read the file again."})
            store.write("item", iid, {"flags": flags})
        else:
            store.write("item", iid, {"deleted": True}, action="not found when read again")


def process(lib: Library, rid: str, ai, render, page_texts, *, model: str | None = None, progress=lambda t: None,
            auto_accept: bool = True) -> dict:
    """Read one resource. `ai(task, messages, ...)` talks to the server; `render(path)` gives page pictures."""
    r = lib.require(rid)
    if r.get("state") == "processing" and not _stale(r):
        raise ProcessError(f"This is already being read by {r.get('processing_by') or 'someone'}.")
    store = lib.store
    store.write("resource", rid, {"state": "processing", "processing_by": store.user, "processing_at": now(), "error": ""},
                action="processing started")
    replies: list[dict] = []
    try:
        files = r.get("files") or {}
        extra = {"unmatched": [], "total": None}
        if r["type"] == "qp":
            found, extra = read_paper(ai, render, lib, r, model, progress, replies)
            texts = page_texts(lib.path(files["qp"]["path"])) if files.get("qp") else []
        else:
            found = read_book(ai, render, lib, r, model, progress, replies)
            texts = page_texts(lib.path(files["chapter"]["path"]))
        if not found:
            raise ProcessError("Nothing could be read from this file.")
        stems = {i["number"] for i in found if i.get("sub")}
        for i in found:
            i["flags"] = item_flags(i, paper=r["type"] == "qp", has_ms=bool(files.get("ms")), stems=stems, page_texts=texts)
        checks = paper_checks(r, found, extra["unmatched"], extra["total"]) if r["type"] == "qp" else []
        with store.batch():
            save_items(lib, r, found, "paper" if r["type"] == "qp" else "book", auto_accept)
            _keep_replies(lib, rid, replies)
            store.write("resource", rid, {
                "state": "done", "checks": checks, "dismissed": [], "verdict": "", "reviewer": "",
                "unmatched": extra["unmatched"], "read_total": extra["total"], "model": replies[-1]["model"],
                "cost_inr": round(sum(x["cost_inr"] or 0 for x in replies) + (r.get("cost_inr") or 0), 2)},
                action="processed")
    except Exception as exc:
        _keep_replies(lib, rid, replies)
        store.write("resource", rid, {"state": "failed", "error": str(exc)[:300],
                                      "cost_inr": round(sum(x["cost_inr"] or 0 for x in replies) + (r.get("cost_inr") or 0), 2)},
                    action="processing failed")
        raise
    return lib.require(rid)


def _keep_replies(lib: Library, rid: str, replies: list[dict]) -> None:
    """The AI's own words, kept beside the originals: never edited."""
    if not replies:
        return
    folder = lib.root / "originals" / rid
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    (folder / f"ai-reading-{stamp}.json").write_text(json.dumps(replies, ensure_ascii=False, indent=1), encoding="utf-8")


def _stale(r: dict) -> bool:
    try:
        return datetime.now(timezone.utc) - datetime.fromisoformat(r["processing_at"]) > STALE_AFTER
    except (KeyError, ValueError, TypeError):
        return True


def generate(lib: Library, rid: str, ai, count: int = 8, *, model: str | None = None) -> int:
    """New practice questions from a chapter: drafts only, kept apart from the book's own, never auto-accepted."""
    r = lib.require(rid)
    items = items_of(lib, rid)
    content = "\n".join(i["text"] for i in items if i.get("origin") != "generated" and i.get("status") != "rejected")[:20000]
    if not content:
        raise ProcessError("Read the chapter first.")
    prompt = GENERATE_PROMPT.format(kind=r["type"], subject=SUBJECTS[r["subject"]], title=r["title"], count=int(count), content=content)
    reply = ai("generate", [{"role": "system", "content": "Reply with one JSON object and nothing else. " + _MATHS},
                            {"role": "user", "content": prompt}],
               subject=r["subject"], file=r["title"], pages=0, max_tokens=MAX_TOKENS, model=model)
    try:
        data = parse_reply(reply["text"])
    except ValueError as exc:
        raise ProcessError("The AI's questions could not be read. Try again.") from exc
    stamp = datetime.now(timezone.utc).strftime("%y%m%d%H%M%S")
    made = 0
    with lib.store.batch():
        for n, raw in enumerate(data["items"][:int(count)], start=1):
            text = _clean(raw.get("text"))
            if not text:
                continue
            lib.store.write("item", f"{rid}.g{stamp}-{n}", {
                "resource": rid, "seq": n, "origin": "generated", "type": "question", "number": str(n), "sub": "", "text": text,
                "answer": _clean(raw.get("answer")), "mark_scheme": _clean(raw.get("marking_points")),
                "marks": _number(raw.get("marks")), "diagram": "", "page": None, "flags": [], "status": "review",
                "ai": {"text": text}}, action="drafted by AI")
            made += 1
    return made


# ------------------------------------------------------------------ review
def document_status(r: dict, items: list[dict]) -> str:
    state = r.get("state") or "new"
    if state == "processing":
        return "failed" if _stale(r) else "processing"
    if state == "failed":
        return "failed"
    if state == "new":
        return "not_processed"
    if r.get("verdict"):
        return r["verdict"]
    waiting = any(i.get("status") == "review" and i.get("origin") != "generated" for i in items) or open_checks(r)
    if r.get("reviewer"):
        return "expert_reviewing"
    return "review_required" if waiting or state == "changed" else "auto_accepted"


def open_checks(r: dict) -> list[dict]:
    done = set(r.get("dismissed") or [])
    return [c for c in r.get("checks") or [] if c["code"] not in done]


def _recheck(lib: Library, rid: str) -> None:
    """After a person's correction, the arithmetic checks are done again."""
    r = lib.require(rid)
    if r["type"] != "qp" or r.get("state") != "done":
        return
    live = [i for i in items_of(lib, rid) if i.get("status") != "rejected"]
    checks = paper_checks(r, live, r.get("unmatched") or [], r.get("read_total"))
    lib.store.write("resource", rid, {"checks": checks})


def _touch(lib: Library, rid: str) -> None:
    lib.store.write("resource", rid, {"reviewer": lib.store.user, "verdict": ""})


def edit_item(lib: Library, iid: str, changes: dict, *, approve: bool = False, note: str = "") -> dict:
    item = lib.store.get("item", iid)
    if not item:
        raise ProcessError("That item is gone.")
    data = {k: v for k, v in changes.items() if k in ("number", "sub", "text", "answer", "mark_scheme", "diagram", "marks", "type")}
    if "marks" in data:
        data["marks"] = _number(data["marks"])
    changed = any(item.get(k) != v for k, v in data.items())
    data.update(reviewed_by=lib.store.user, status="approved" if approve else ("review" if changed else item.get("status")),
                note=note or item.get("note", ""))
    if approve:
        data["flags"] = []
    with lib.store.batch():
        out = lib.store.write("item", iid, data, action="approved" if approve else "saved", note=note)
        _touch(lib, item["resource"])
        _recheck(lib, item["resource"])
    return out


def set_item_status(lib: Library, iid: str, status: str, note: str = "") -> dict:
    if status not in ("approved", "doubt", "rejected", "review"):
        raise ProcessError("Unknown status.")
    item = lib.store.get("item", iid)
    if not item:
        raise ProcessError("That item is gone.")
    if status == "doubt" and not (note or item.get("note")):
        raise ProcessError("Write a short note saying what the doubt is.")
    data = {"status": status, "reviewed_by": lib.store.user, "note": note or item.get("note", "")}
    if status == "approved":
        data["flags"] = []
    with lib.store.batch():
        out = lib.store.write("item", iid, data, action=status, note=note)
        _touch(lib, item["resource"])
        _recheck(lib, item["resource"])
    return out


def set_total(lib: Library, rid: str, total) -> dict:
    value = _number(total)
    if not value:
        raise ProcessError("Type the paper's total marks as a whole number.")
    lib.store.write("resource", rid, {"total_marks": value}, action="paper total typed")
    _recheck(lib, rid)
    return lib.require(rid)


def dismiss_check(lib: Library, rid: str, code: str, note: str = "") -> dict:
    r = lib.require(rid)
    done = sorted(set(r.get("dismissed") or []) | {code})
    return lib.store.write("resource", rid, {"dismissed": done}, action=f"check seen: {code}", note=note)


def approve_document(lib: Library, rid: str, note: str = "") -> dict:
    r = lib.require(rid)
    if r.get("state") != "done":
        raise ProcessError("Process this file first.")
    items = [i for i in items_of(lib, rid) if i.get("origin") != "generated"]
    waiting = [i for i in items if i.get("status") == "review"]
    if waiting:
        raise ProcessError(f"{len(waiting)} item(s) still need a look. Approve, mark as doubt or reject each one first.")
    doubts = any(i.get("status") == "doubt" for i in items) or open_checks(r)
    if r["type"] == "qp" and not (r.get("files") or {}).get("ms"):
        doubts = True                          # a paper is not fully verified until its mark scheme is
    with lib.store.batch():
        for i in items:
            if i.get("status") == "auto":
                lib.store.write("item", i["id"], {"status": "approved", "reviewed_by": lib.store.user}, action="approved with the document")
        return lib.store.write("resource", rid, {"verdict": "approved_doubts" if doubts else "approved", "reviewer": lib.store.user},
                               action="document approved", note=note)
