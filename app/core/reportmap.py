"""Which examiner / performance report comments belong to which objective.

A copy-paste AI step like pagemap.py. A Checkpoint end-of-series report covers several subjects, so its pages are
split by the section headings ("3.1 Cambridge Lower Secondary Checkpoint Mathematics 0862 ...") and each part is
matched only against that subject's objectives. English as a Second Language and other syllabuses are left out.

Stored in kg_edges (no database change): from_type 'report', from_ref '<revision_id>:<first page>', relation
'comment', to_type 'objective', to_ref lo_code, evidence = JSON [{"question": .., "page": .., "mistakes": [..]}].
Nothing is deleted: a later run of the same pages retires the earlier rows.
"""
from __future__ import annotations

import json
import re

from app.config import SUBJECT_NAMES
from app.core import curriculum, pagemap, repository
from app.core.repository import RepositoryError
from app.db.connection import Database, now_iso

TASK = "reportmap_v1"
RUN_KIND = "ai_reportmap"
RUN_PREFIX = "reportmap:v1:"
TITLE = re.compile(r"(examiner|performance|end[ -]of[ -]series)\b.*\breport|principal examiner", re.I)
HEADING = re.compile(r"(?m)^\s*\d(?:\.\d)?\s+Cambridge Lower Secondary Checkpoint[^\n]*?\b(\d{4})\b")
SYLLABUS = {"0861": "ENG", "0862": "MATH", "0893": "SCI"}
PART_CHARS = 30000
MISTAKE_CHARS = 220


def reports(db: Database) -> list[dict]:
    rows = db.repo.execute(
        "SELECT s.source_id, s.source_key, s.title, s.subject_code, r.revision_id, r.page_count FROM sources s "
        "JOIN source_revisions r ON r.source_id=s.source_id AND r.is_current=1 WHERE s.lifecycle_status='active' "
        "ORDER BY s.title, s.source_id").fetchall()
    return [dict(r) for r in rows if TITLE.search(r["title"] or "")]


def _subjects_by_page(texts: list[str], default: str | None) -> list[str | None]:
    """The subject each page is about. With section headings, a page belongs to the last heading seen; the contents
    page (dotted leaders) does not count. A report without such headings takes the document's own subject."""
    found = [None if "....." in t else HEADING.findall(t) for t in texts]
    if not any(found):
        return [default] * len(texts)
    out, current = [], None
    for codes in found:
        if codes:
            current = SYLLABUS.get(codes[-1])
        out.append(current)
    return out


def done_parts(db: Database, revision_id: int) -> set[str]:
    return {r[0] for r in db.repo.execute(
        "SELECT extractor_version FROM import_runs WHERE kind=? AND revision_id=?", (RUN_KIND, revision_id))}


def parts(db: Database) -> list[dict]:
    """Every (report, subject, page range) to run, in order, with whether it is done."""
    have = {s for s in SUBJECT_NAMES if curriculum.objectives(db, s)}
    out = []
    for rep in reports(db):
        texts = [t for t, _ in pagemap.page_texts(db, rep["source_id"])]
        subjects = _subjects_by_page(texts, rep["subject_code"])
        done = done_parts(db, rep["revision_id"])
        chunks: list[list] = []          # [subject, first, last, chars]
        for page, (text, subject) in enumerate(zip(texts, subjects), start=1):
            if subject not in have or not text:
                continue
            last = chunks[-1] if chunks else None
            if last and last[0] == subject and last[2] == page - 1 and last[3] + len(text) <= PART_CHARS:
                last[2], last[3] = page, last[3] + len(text)
            else:
                chunks.append([subject, page, page, len(text)])
        for subject, a, b, _ in chunks:
            out.append(rep | {"subject": subject, "first": a, "last": b,
                              "done": f"{RUN_PREFIX}p{a}-{b}" in done})
    return out


def progress(db: Database) -> dict:
    ps = parts(db)
    return {"reports": len(reports(db)), "parts": len(ps), "done": sum(1 for p in ps if p["done"])}


def prompt(db: Database, part: dict) -> str:
    texts = pagemap.page_texts(db, part["source_id"])
    codes = "\n".join(f"{o['lo_code']}: {o['lo_text']}" for o in curriculum.objectives(db, part["subject"]))
    body = "\n".join(f"=== PAGE {i} ===\n{texts[i - 1][0]}" for i in range(part["first"], part["last"] + 1))
    example = {"task": TASK, "document": part["source_key"], "comments": [
        {"code": "<code from the list>", "question": "Q5 paper 1", "page": part["first"],
         "mistakes": ["what students did wrong, in your own words"]}]}
    return f"""You are recording what an examiner report says students get wrong, for each syllabus objective.
Task id: {TASK}. Cambridge Lower Secondary Stage 9 {SUBJECT_NAMES[part['subject']]}.
REPORT: {part['title']}  |  id {part['source_key']}  |  pages {part['first']} to {part['last']}

WHAT TO DO
For every question comment on these pages, give the objective(s) it tests and the mistakes or difficulties the
examiner describes.
- Only mistakes the report states. Never add your own. A comment with no mistake or difficulty is left out.
- Your own words, one short sentence per mistake (at most {MISTAKE_CHARS} characters). Do not copy the question,
  its numbers or the report's sentences. Say what the student did, e.g. "added the two sides instead of squaring".
- Only objective codes from the list. If no code fits, leave the comment out.
- "page" is the number in the "=== PAGE n ===" line.
Return ONE JSON object only, no commentary, shaped like this:
{json.dumps(example, indent=1)}

OBJECTIVE CODES
{codes}

REPORT PAGES
{body}
"""


def parse(db: Database, part: dict, answer: str) -> dict:
    """{"comments": {code: [entry]}, "problems": [..]} from the AI's answer."""
    if "REPORT PAGES" in answer and "OBJECTIVE CODES" in answer:
        raise RepositoryError("That is the prompt, not the AI's answer. Copy the AI's reply instead.")
    data = repository._parse_json_blob(answer)
    if not isinstance(data.get("comments"), list) or data.get("task") not in (None, TASK):
        raise RepositoryError("This answer is not for the examiner-report task (it has no \"comments\" list).")
    doc = str(data.get("document") or "").strip()
    if doc and doc.upper() != part["source_key"].upper():
        raise RepositoryError(f"This answer is about document {doc}, not {part['source_key']}.")
    valid = {o["lo_code"] for o in curriculum.objectives(db, part["subject"])}
    out: dict[str, list[dict]] = {}
    problems = []
    for e in data["comments"]:
        if not isinstance(e, dict):
            continue
        code = str(e.get("code") or "").strip()
        if code not in valid:
            problems.append(f"Unknown objective code {code or '?'} - left out.")
            continue
        raw = e.get("mistakes")
        raw = [raw] if isinstance(raw, str) else raw if isinstance(raw, list) else []
        mistakes = [pagemap._clean(m, MISTAKE_CHARS) for m in raw]
        mistakes = [m for m in mistakes if m]
        if not mistakes:
            continue
        page = pagemap._int(e.get("page"))
        out.setdefault(code, []).append({
            "question": pagemap._clean(e.get("question"), 40), "mistakes": mistakes,
            "page": page if page and part["first"] <= page <= part["last"] else part["first"]})
    return {"comments": out, "problems": problems}


def apply(db: Database, part: dict, parsed: dict) -> int:
    rev, ts, ref = part["revision_id"], now_iso(), f"{part['revision_id']}:{part['first']}"
    n = 0
    with db.tx(db.repo):
        db.repo.execute("UPDATE kg_edges SET status='retired', updated_at=? WHERE from_type='report' AND from_ref=?",
                        (ts, ref))
        for code, entries in sorted(parsed["comments"].items()):
            db.repo.execute(
                "INSERT INTO kg_edges(from_type, from_ref, relation, to_type, to_ref, evidence, evidence_page, status, "
                "set_by, created_at, updated_at) VALUES ('report',?,'comment','objective',?,?,?,'accepted','ai',?,?) "
                "ON CONFLICT(from_type, from_ref, relation, to_type, to_ref) DO UPDATE SET evidence=excluded.evidence, "
                "status='accepted', updated_at=excluded.updated_at",
                (ref, code, json.dumps(entries, ensure_ascii=False), str(part["first"]), ts, ts))
            n += sum(len(e["mistakes"]) for e in entries)
        db.repo.execute("INSERT INTO import_runs(revision_id, kind, started_at, finished_at, status, items_created, "
                        "extractor_version) VALUES (?,?,?,?,'complete',0,?)",
                        (rev, RUN_KIND, ts, ts, f"{RUN_PREFIX}p{part['first']}-{part['last']}"))
    return n


def comments_for(db: Database, lo_code: str) -> list[dict]:
    """[{source_title, question, mistakes}] for one objective, newest report title last."""
    rows = db.repo.execute(
        "SELECT e.evidence, s.title FROM kg_edges e JOIN source_revisions r ON r.is_current=1 "
        "AND e.from_ref = r.revision_id || ':' || e.evidence_page JOIN sources s ON s.source_id=r.source_id "
        "WHERE e.from_type='report' AND e.to_ref=? AND e.status='accepted' AND s.lifecycle_status='active' "
        "ORDER BY s.title, CAST(e.evidence_page AS INTEGER)", (lo_code,)).fetchall()
    out = []
    for raw, title in rows:
        for e in json.loads(raw or "[]"):
            out.append({"source_title": title, "question": e.get("question") or "", "mistakes": e.get("mistakes") or []})
    return out
