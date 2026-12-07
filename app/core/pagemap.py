"""Which textbook / workbook pages teach each objective (register item 1b).

A copy-paste AI step like classify.py, for books only, a few pages at a time:

  books(db)         every book with how many of its pages have been looked at
  plan_parts(...)   the pages split so one AI chat can really see all of them
  prompt(...)       the task for one part
  plan(...)         checks the answer strictly and lists the page -> objective links it proposes
  apply(...)        stores the ticked links; high / medium confidence is accepted, low waits for a person
  merge_scope(...)  what a lesson brief gets: per book, which pages, and one teaching note on HOW the book teaches
                    the objective (NOTE_FIELDS, agreed with the owner 7 Dec 2026) - never the page's own text

Stored in kg_edges (there since schema v2, so no database change and older learner apps still read content packs):
  from_type 'page', from_ref '<revision_id>:<page>', relation 'teaches' | 'practises',
  to_type 'objective', to_ref lo_code.
  The teaching note of one part of a book for one objective: from_type 'teaching', from_ref '<revision_id>:<first page>',
  relation 'note', evidence = JSON of NOTE_FIELDS.
Pages are numbered by their place in the file (the number the PDF viewer shows), not the number printed in the book.
Nothing is deleted: a link a later run no longer finds is 'retired', and a person's decision is never overwritten.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from app.config import SUBJECT_NAMES
from app.core import curriculum, repository
from app.core.repository import RepositoryError
from app.db.connection import Database, now_iso

TASK = "pagemap_v1"
RUN_KIND = "ai_pagemap"
RUN_PREFIX = "pagemap:v1:"
BOOK_TYPES = ("textbook", "workbook")     # not worksheets: in the real library they are mostly question papers
ROLES = ("teaches", "practises")
ROLE_ALIASES = {"teach": "teaches", "teaching": "teaches", "explains": "teaches", "explain": "teaches",
                "introduces": "teaches", "practise": "practises", "practice": "practises", "practices": "practises",
                "exercise": "practises", "exercises": "practises"}
PAGES_PER_PART = 20          # also keeps the attached PDF small enough to upload to a chat
PART_CHARS = 30000
# key, heading, most characters, what the AI is asked for
NOTE_FIELDS = (
    ("introduced", "How the idea is introduced", 200, "the first step the book takes: activity, question or explanation"),
    ("rule", "Rule and symbols", 200, "the rule, formula or convention with the SAME letters, symbols and notation as the book"),
    ("words", "Key words", 150, "the terms the book uses"),
    ("method", "Method", 300, "the steps the book shows, in its order"),
    ("order", "Order of difficulty", 200, "how the work gets harder"),
    ("limits", "How far it goes", 200, "size and kind of numbers, texts or contexts; accuracy asked; where the book stops"),
    ("problems", "Kinds of problem", 250, "the types of task, not the tasks themselves"),
)
SCOPE_BOOKS = 3              # books per objective in a lesson brief: every message resends it (it costs credits)
SCOPE_FIELD_FACTOR = 1.5     # a book mapped in two parts has two notes: how much room one heading then gets
PAGE_ENTRIES_BESIDE_ITEMS = 4


# ------------------------------------------------------------------ the books and their pages
def _source(db: Database, source_id: int) -> dict:
    r = db.repo.execute(
        "SELECT s.source_id, s.source_key, s.title, s.subject_code, s.source_type, r.revision_id, r.stored_path, "
        "r.page_count FROM sources s JOIN source_revisions r ON r.source_id=s.source_id AND r.is_current=1 "
        "WHERE s.source_id=?", (source_id,)).fetchone()
    if not r:
        raise RepositoryError("Document not found.")
    return dict(r)


def _unit(stored_path: str | None) -> str:
    p = (stored_path or "").lower()
    return "page" if not p or p.endswith((".pdf", ".pptx")) else "section"


def _has_words(text: str | None) -> bool:
    return bool(re.search(r"[A-Za-z]{2}", text or ""))


def page_texts(db: Database, source_id: int) -> list[tuple[str, bool]]:
    """(text, read_from_a_scan) for every page of the current file, in order. A page without text of its own uses
    what Windows read from it; a page nobody could read is ('', False)."""
    src = _source(db, source_id)
    own = [r[0] or "" for r in db.repo.execute(
        "SELECT body_text FROM content_items WHERE source_id=? AND revision_id=? AND item_type='passage' "
        "AND is_current=1 AND provenance='source_extracted' ORDER BY item_id", (source_id, src["revision_id"]))]
    ocr = {r[0]: r[1] or "" for r in db.repo.execute(
        "SELECT page_no, text FROM page_texts WHERE revision_id=? AND method='ocr' AND chars > 0",
        (src["revision_id"],))}
    n = max([len(own), src["page_count"] or 0, *ocr.keys()])
    out = []
    for i in range(1, n + 1):
        body = own[i - 1] if i <= len(own) else ""
        if _has_words(body):
            out.append((body, False))
        elif _has_words(ocr.get(i)):
            out.append((ocr[i], True))
        else:
            out.append(("", False))
    return out


def done_pages(db: Database, source_id: int | None = None) -> dict[int, set[int]]:
    """source_id -> pages of its current file that already have their page-mapping answer."""
    q = ("SELECT sr.source_id, ir.extractor_version FROM import_runs ir JOIN source_revisions sr "
         "ON sr.revision_id=ir.revision_id WHERE sr.is_current=1 AND ir.kind=?")
    args: list = [RUN_KIND]
    if source_id is not None:
        q += " AND sr.source_id=?"
        args.append(source_id)
    out: dict[int, set[int]] = {}
    for sid, ver in db.repo.execute(q, args):
        m = re.fullmatch(re.escape(RUN_PREFIX) + r"p(\d+)-(\d+)", ver or "")
        if m:
            out.setdefault(sid, set()).update(range(int(m.group(1)), int(m.group(2)) + 1))
    return out


def books(db: Database, subject: str | None = None) -> list[dict]:
    """Active textbooks and workbooks, with progress. 'why' says why one cannot be mapped."""
    marks = ",".join("?" * len(BOOK_TYPES))
    rows = db.repo.execute(
        "SELECT s.source_id, s.source_key, s.title, s.subject_code, s.source_type, r.page_count, r.stored_path "
        "FROM sources s JOIN source_revisions r ON r.source_id=s.source_id AND r.is_current=1 "
        f"WHERE s.lifecycle_status='active' AND s.source_type IN ({marks}) "
        "ORDER BY s.subject_code, CASE s.source_type WHEN 'textbook' THEN 0 ELSE 1 END, "
        "s.title, s.source_id", BOOK_TYPES).fetchall()
    done = done_pages(db)
    have_objectives = {code for code in SUBJECT_NAMES if curriculum.objectives(db, code)}
    out = []
    for r in rows:
        r = dict(r)
        if subject and r["subject_code"] != subject:
            continue
        n = r["page_count"] or 0
        got = len([p for p in done.get(r["source_id"], ()) if p <= n]) if n else 0
        why = ""
        if r["subject_code"] not in have_objectives:
            why = "no subject set" if not r["subject_code"] else "no syllabus points for its subject"
        elif not n:
            why = "no pages could be read from the file"
        out.append(r | {"pages": n, "pages_done": got, "why": why, "done": bool(n) and got >= n,
                        "unit": _unit(r["stored_path"])})
    return out


def set_subject(db: Database, source_id: int, subject: str) -> None:
    """A book filed without a subject cannot be mapped: the objectives to match it against are not known."""
    if subject not in SUBJECT_NAMES:
        raise RepositoryError(f"Unknown subject '{subject}'.")
    src = _source(db, source_id)
    with db.tx(db.repo):
        repository.update_source_meta(db, source_id, {"subject_code": subject})
        repository.log_change(db, "edit", "source", src["source_key"], "Subject set", "",
                              details={"before": src["subject_code"], "after": subject})


def progress(db: Database) -> dict:
    bs = books(db)
    ok = [b for b in bs if not b["why"]]
    return {"books": len(ok), "books_left": sum(1 for b in ok if not b["done"]),
            "pages": sum(b["pages"] for b in ok), "pages_done": sum(b["pages_done"] for b in ok),
            "skipped": len(bs) - len(ok)}


def plan_parts(db: Database, source_id: int, part_chars: int = PART_CHARS,
               max_pages: int = PAGES_PER_PART) -> list[tuple[int, int]]:
    """Consecutive page ranges. A part never has more text than fits in the prompt (nothing is cut off silently)
    and never more than max_pages, so scans, which have little or no text, are not lumped into one huge part."""
    parts, start, size = [], 1, 0
    pages = page_texts(db, source_id)
    for i, (text, _) in enumerate(pages, start=1):
        n = len(text) + 40
        if i > start and (size + n > part_chars or i - start >= max_pages):
            parts.append((start, i - 1))
            start, size = i, 0
        size += n
    if pages:
        parts.append((start, len(pages)))
    return parts


# ------------------------------------------------------------------ the task
def prompt(db: Database, source_id: int, page_from: int, page_to: int, attached: str = "") -> str:
    src = _source(db, source_id)
    unit = _unit(src["stored_path"]).upper()
    codes = "\n".join(f"{o['lo_code']}: {o['lo_text']}" for o in curriculum.objectives(db, src["subject_code"]))
    if not codes:
        raise RepositoryError("There are no syllabus points for this document's subject.")
    pages = page_texts(db, source_id)
    blocks = []
    for i in range(page_from, min(page_to, len(pages)) + 1):
        text, scanned = pages[i - 1]
        head = f"=== FILE {unit} {i} ==="
        if not text:
            blocks.append(f"{head}\n(no text could be read - look at the attached PDF)")
        else:
            blocks.append(head + (" (read from a scan - check it against the PDF)" if scanned else "")
                          + "\n" + text[:PART_CHARS])
    example = {"task": TASK, "document": src["source_key"], "pages": [
        {"page": page_from, "objectives": [{"code": "<code from the list>", "role": "teaches|practises",
                                            "confidence": "high|medium|low"}]},
        {"page": page_from + 1, "objectives": []}],
        "topics": [{"code": "<code from the list>"} | {k: "" for k, *_ in NOTE_FIELDS}]}
    headings = "\n".join(f'- "{k}" ({title.lower()}, at most {n} characters): {ask}.' for k, title, n, ask in NOTE_FIELDS)
    pdf_line = (f"\nATTACHED: \"{attached}\" holds these original {unit.lower()}s. Its FIRST page is FILE {unit} "
                f"{page_from}, the next is FILE {unit} {page_from + 1}, and so on. Look at it for diagrams, "
                "worked examples and anything the text is missing." if attached else "")
    return f"""You are recording which pages of a school book teach which syllabus objectives, for Cambridge Lower
Secondary Stage 9. Task id: {TASK}.

DOCUMENT
{src['title']}  |  {SUBJECT_NAMES.get(src['subject_code'], src['subject_code'])}, {src['source_type']}  |  id {src['source_key']}
These are FILE {unit}s {page_from} to {page_to}.

WHAT TO DO
PART 1, "pages": list EVERY {unit.lower()} from {page_from} to {page_to}, one entry each, in order. For each, name the objectives it covers:
- "teaches": the page explains the idea or shows a worked example.
- "practises": the page gives the student exercises or activities on it.
- Contents, covers, indexes, answer lists and pages on other things get "objectives": [].

PART 2, "topics": one teaching note for EVERY objective code you used in part 1. It tells another teacher HOW THIS
BOOK teaches it, so that their lesson matches the book and does not confuse the child:
{headings}
Write only what these pages show. Leave a heading "" when they do not show it - never fill it from your own
knowledge. Keep the book's symbols and terms exactly; otherwise use your own words. Do not copy sentences or
exercise questions from the book.

STRICT RULES
- "page" is the number in the "=== FILE {unit} n ===" line, NOT the page number printed in the book.
- Only objective codes from the list. A passing mention is not coverage.
- "confidence": high = certain, medium = very likely, low = unsure. High and medium are accepted without a person
  checking them, so use low whenever you are not sure.
- If you cannot read a page at all, give {{"page": n, "unreadable": true}}. Do not guess what is on it.
- Return ONE JSON object only, no commentary, shaped like this:
{json.dumps(example, indent=1)}
{pdf_line}

OBJECTIVE CODES
{codes}

BOOK PAGES
""" + "\n".join(blocks)


# ------------------------------------------------------------------ the plan
@dataclass
class PageLink:
    page: int
    lo_code: str
    role: str
    confidence: str
    selected: bool = True


@dataclass
class Plan:
    source_id: int
    part: tuple[int, int]
    pages: list[int] = field(default_factory=list)        # pages the AI answered for
    links: list[PageLink] = field(default_factory=list)
    notes: dict[str, dict[str, str]] = field(default_factory=dict)      # lo_code -> {field key: text}
    problems: list[str] = field(default_factory=list)

    @property
    def missing(self) -> list[int]:
        got = set(self.pages)
        return [p for p in range(self.part[0], self.part[1] + 1) if p not in got]


def _int(v) -> int | None:
    m = re.fullmatch(r"\s*(?:(?:file\s*)?(?:page|section|p\.?)\s*)?(\d+)\s*", str(v), re.I)
    return int(m.group(1)) if m else None


def plan(db: Database, source_id: int, part: tuple[int, int], answer: str) -> Plan:
    if "BOOK PAGES" in answer and "OBJECTIVE CODES" in answer:
        raise RepositoryError("That is the prompt, not the AI's answer. Copy the AI's reply instead.")
    data = repository._parse_json_blob(answer)
    if not isinstance(data.get("pages"), list):
        raise RepositoryError("This answer is not for the page-mapping task (it has no \"pages\" list).")
    if data.get("task") not in (None, TASK):
        raise RepositoryError(f"This answer is for another task ({data.get('task')}).")
    src = _source(db, source_id)
    doc = str(data.get("document") or "").strip()
    if doc and doc.upper() != src["source_key"].upper():
        raise RepositoryError(f"This answer is about document {doc}, not {src['source_key']} ({src['title']}).")
    valid = {o["lo_code"] for o in curriculum.objectives(db, src["subject_code"])}
    pl = Plan(source_id, part)
    seen_pages: set[int] = set()
    seen_links: set[tuple[int, str]] = set()
    for e in data["pages"]:
        if not isinstance(e, dict):
            continue
        page = _int(e.get("page"))
        if page is None or not part[0] <= page <= part[1]:
            pl.problems.append(f"Page {e.get('page')!r} is not one of pages {part[0]}-{part[1]} - left out.")
            continue
        if e.get("unreadable") is True:
            pl.problems.append(f"Page {page}: the AI could not read it - it stays to be done.")
            continue
        objs = e.get("objectives")
        if not isinstance(objs, list):
            pl.problems.append(f"Page {page}: no \"objectives\" list - it stays to be done.")
            continue
        seen_pages.add(page)
        for o in objs:
            if isinstance(o, str):
                o = {"code": o}
            if not isinstance(o, dict):
                continue
            code = str(o.get("code") or o.get("lo_code") or o.get("objective") or "").strip()
            if code not in valid:
                pl.problems.append(f"Page {page}: unknown objective code {code or '?'} - left out.")
                continue
            if (page, code) in seen_links:       # a page that teaches and practises counts as teaching
                for x in pl.links:
                    if (x.page, x.lo_code) == (page, code) and _role(o) == "teaches":
                        x.role = "teaches"
                continue
            role = _role(o)
            if role is None:
                pl.problems.append(f"Page {page}, {code}: unknown role {o.get('role')!r} - left out.")
                continue
            conf = str(o.get("confidence") or "").strip().lower()
            seen_links.add((page, code))
            pl.links.append(PageLink(page, code, role, conf if conf in ("high", "medium", "low") else "low"))
    pl.pages = sorted(seen_pages)
    pl.links.sort(key=lambda x: (x.page, x.lo_code))
    linked = {x.lo_code for x in pl.links}
    for t in data.get("topics") if isinstance(data.get("topics"), list) else []:
        if not isinstance(t, dict):
            continue
        code = str(t.get("code") or t.get("lo_code") or "").strip()
        if code not in linked:
            if code:
                pl.problems.append(f"Teaching note for {code}: no page is linked to it - left out.")
            continue
        note = {k: _clean(t.get(k), n) for k, _, n, _ in NOTE_FIELDS}
        note = {k: v for k, v in note.items() if v}
        if note:
            pl.notes[code] = note
    for code in sorted(linked - set(pl.notes)):
        pl.problems.append(f"{code}: no teaching note in the answer. Ask the AI to send the whole result again with "
                           "\"topics\", or save the pages only.")
    if not pl.pages:
        raise RepositoryError(f"The answer covers none of pages {part[0]}-{part[1]}. Is it the answer to this part?"
                              + (" " + pl.problems[0] if pl.problems else ""))
    return pl


def _clean(v, limit: int) -> str:
    if isinstance(v, list):
        v = ", ".join(str(x) for x in v)
    text = re.sub(r"\s+", " ", str(v or "")).strip()
    if text.startswith("<") and text.endswith(">"):
        return ""
    return text if len(text) <= limit else text[:limit - 3].rsplit(" ", 1)[0] + "..."


def _role(o: dict) -> str | None:
    r = str(o.get("role") or "teaches").strip().lower()
    r = ROLE_ALIASES.get(r, r)
    return r if r in ROLES else None


# ------------------------------------------------------------------ storing
def _ranges(pages: list[int]) -> list[tuple[int, int]]:
    out: list[tuple[int, int]] = []
    for p in sorted(pages):
        if out and p == out[-1][1] + 1:
            out[-1] = (out[-1][0], p)
        else:
            out.append((p, p))
    return out


def apply(db: Database, pl: Plan, auto: bool = True) -> dict:
    """Store the ticked links and remember which pages are done, in one transaction."""
    src = _source(db, pl.source_id)
    rev, ts = src["revision_id"], now_iso()
    counts = {"pages": len(pl.pages), "notes": 0, "links": 0, "accepted": 0, "needs_you": 0, "retired": 0}
    with db.tx(db.repo):
        for page in pl.pages:
            ref = f"{rev}:{page}"
            human = {r[0] for r in db.repo.execute(
                "SELECT to_ref FROM kg_edges WHERE from_type='page' AND from_ref=? AND set_by='human'", (ref,))}
            counts["retired"] += db.repo.execute(
                "UPDATE kg_edges SET status='retired', updated_at=? WHERE from_type='page' AND from_ref=? "
                "AND set_by!='human' AND status!='retired'", (ts, ref)).rowcount
            for x in pl.links:
                if x.page != page or not x.selected or x.lo_code in human:
                    continue
                status = "accepted" if auto and x.confidence in repository.AUTO_LEVELS else "proposed"
                db.repo.execute(
                    "INSERT INTO kg_edges(from_type, from_ref, relation, to_type, to_ref, confidence, evidence, "
                    "evidence_page, status, set_by, created_at, updated_at) VALUES ('page',?,?,'objective',?,?,?,?,?,"
                    "'ai',?,?) ON CONFLICT(from_type, from_ref, relation, to_type, to_ref) DO UPDATE SET "
                    "confidence=excluded.confidence, evidence=excluded.evidence, status=excluded.status, "
                    "updated_at=excluded.updated_at",
                    (ref, x.role, x.lo_code, x.confidence, "", str(page), status, ts, ts))
                counts["links"] += 1
                counts["accepted" if status == "accepted" else "needs_you"] += 1
        # the teaching notes: earlier notes for these pages are replaced; kept only for objectives still linked
        for page in pl.pages:
            db.repo.execute("UPDATE kg_edges SET status='retired', updated_at=? WHERE from_type='teaching' AND from_ref=?",
                            (ts, f"{rev}:{page}"))
        first = str(pl.part[0])
        for code in sorted({x.lo_code for x in pl.links if x.selected} & set(pl.notes)):
            db.repo.execute(
                "INSERT INTO kg_edges(from_type, from_ref, relation, to_type, to_ref, evidence, evidence_page, status, "
                "set_by, created_at, updated_at) VALUES ('teaching',?,'note','objective',?,?,?,'accepted','ai',?,?) "
                "ON CONFLICT(from_type, from_ref, relation, to_type, to_ref) DO UPDATE SET evidence=excluded.evidence, "
                "status='accepted', updated_at=excluded.updated_at",
                (f"{rev}:{first}", code, json.dumps(pl.notes[code], ensure_ascii=False), first, ts, ts))
            counts["notes"] += 1
        for a, b in _ranges(pl.pages):
            db.repo.execute("INSERT INTO import_runs(revision_id, kind, started_at, finished_at, status, items_created, "
                            "extractor_version) VALUES (?,?,?,?,'complete',0,?)",
                            (rev, RUN_KIND, ts, ts, f"{RUN_PREFIX}p{a}-{b}"))
    return counts


def decide(db: Database, edge_id: int, decision: str) -> None:
    """A person says the link is right ('accept') or wrong ('reject'). Later AI runs leave it alone."""
    status = {"accept": "accepted", "reject": "rejected"}.get(decision)
    if not status:
        raise RepositoryError(f"Unknown decision '{decision}'.")
    with db.tx(db.repo):
        n = db.repo.execute("UPDATE kg_edges SET status=?, set_by='human', updated_at=? WHERE edge_id=? "
                            "AND from_type='page'", (status, now_iso(), edge_id)).rowcount
    if not n:
        raise RepositoryError("That page link no longer exists.")


# ------------------------------------------------------------------ reading
def links(db: Database, codes: list[str] | None = None, statuses=("accepted", "proposed"),
          edge_id: int | None = None) -> list[dict]:
    """Page links of the current files of active books."""
    q = ("SELECT e.edge_id, e.relation AS role, e.to_ref AS lo_code, e.confidence, e.status, "
         "e.set_by, CAST(e.evidence_page AS INTEGER) AS page, s.source_id, s.source_key, s.title AS source_title, "
         "s.source_type, s.resource_role, r.revision_id, r.stored_path, r.file_hash "
         "FROM kg_edges e JOIN source_revisions r ON r.is_current=1 "
         "AND e.from_ref = r.revision_id || ':' || e.evidence_page "
         "JOIN sources s ON s.source_id=r.source_id "
         "WHERE e.from_type='page' AND e.to_type='objective' AND s.lifecycle_status='active' "
         f"AND e.status IN ({','.join('?' * len(statuses))})")
    args: list = list(statuses)
    if codes is not None:
        if not codes:
            return []
        q += f" AND e.to_ref IN ({','.join('?' * len(codes))})"
        args += codes
    if edge_id is not None:
        q += " AND e.edge_id=?"
        args.append(edge_id)
    return [dict(r) for r in db.repo.execute(q + " ORDER BY s.title, page", args)]


def _page_list(pages: list[int]) -> str:
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in _ranges(pages))


def teaching_note(db: Database, revision_id: int, lo_code: str) -> list[tuple[str, str]]:
    """[(heading, text)] for one book and objective. A book mapped in parts gets what each part adds."""
    rows = db.repo.execute(
        "SELECT evidence FROM kg_edges WHERE from_type='teaching' AND to_ref=? AND status='accepted' "
        "AND from_ref LIKE ? ORDER BY CAST(evidence_page AS INTEGER)", (lo_code, f"{revision_id}:%")).fetchall()
    notes = []
    for (raw,) in rows:
        try:
            notes.append(json.loads(raw))
        except (TypeError, ValueError):
            continue
    out = []
    for key, title, limit, _ in NOTE_FIELDS:
        seen: list[str] = []
        for n in notes:
            v = str(n.get(key) or "").strip()
            if v and v not in seen:
                seen.append(v)
        if seen:
            out.append((title, _clean("; ".join(seen), int(limit * SCOPE_FIELD_FACTOR))))
    return out


def scope_entries(db: Database, lo_code: str) -> list[dict]:
    """One entry per TEXTBOOK for the Scope section of a lesson brief: which pages, and how the book teaches it.
    Accepted page links only. A workbook is practice context, not scope (owner, 7 Dec 2026)."""
    by_book: dict[int, list[dict]] = {}
    for x in links(db, [lo_code], ("accepted",)):
        if x["source_type"] == "textbook":
            by_book.setdefault(x["source_id"], []).append(x)
    order = sorted(by_book.values(), key=lambda xs: (
        -sum(1 for x in xs if x["role"] == "teaches"),
        xs[0]["source_title"], xs[0]["source_id"]))
    out = []
    for xs in order[:SCOPE_BOOKS]:
        unit = _unit(xs[0]["stored_path"])
        where = {role: _page_list(sorted({x["page"] for x in xs if x["role"] == role})) for role in ROLES}
        pages = _page_list(sorted({x["page"] for x in xs}))
        lines = [f"How this book teaches it (a summary, not the book's own words). "
                 + "; ".join(f"{role.capitalize()} it on {unit}(s) {where[role]}" for role in ROLES if where[role]) + "."]
        lines += [f"{title}: {text}" for title, text in teaching_note(db, xs[0]["revision_id"], lo_code)]
        out.append({"item_key": f"PAGES-{xs[0]['source_key']}", "source_key": xs[0]["source_key"],
                    "source_title": xs[0]["source_title"], "source_type": xs[0]["source_type"],
                    "page_ref": pages if unit == "page" else f"section {pages}", "review_status": "verified",
                    "item_type": "explanation", "body_text": "\n".join(lines)})
    return out


def merge_scope(pages: list[dict], items: list[dict], limit: int) -> list[dict]:
    """Page entries first; text already extracted from books keeps its place after them."""
    keep = max(limit - len(items), min(PAGE_ENTRIES_BESIDE_ITEMS, limit))
    return (pages[:keep] + items)[:limit]
