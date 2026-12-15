"""Cambridge end of series reports: one PDF per exam series, several subjects in it (15 Dec 2026).

* **Splitting** is done by code, from the report's own headings ("3.1 Cambridge Lower Secondary Checkpoint
  Mathematics 0862 - Component 01"). Only 0861, 0862 and 0893 are kept. No AI, no cost.
* **Reading** is one AI call for each paper: every question comment becomes short points (what went wrong, what earned
  the marks), and the paper-wide advice is kept apart.
* **Which topic** a point belongs to is worked out when it is used, not stored: from the question paper of the same
  series if it is in the library (its questions are already matched), otherwise from the AI's own match. A paper
  uploaded later therefore corrects the matches without reading the report again.
* **In the prompt**: points go to the lesson-notes writer for their topic (notes.py); paper-wide advice goes into the
  subject's exam style. The tutor only ever sees the notes.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

from app.studio import extract
from app.studio.dashboard import _SESSION_NAMES
from app.studio.library import SUBJECTS, Library, LibraryError, sha256
from app.studio.store import new_id, now

SYLLABUS = {"0861": "ENG", "0862": "MATH", "0893": "SCI"}
SERIES = ("March", "April", "May", "October")
MAX_TOKENS = 16000
MAX_POINT = 220             # characters of one mistake
MAX_PER_QUESTION = 4
MAX_IN_PROMPT = 4_000       # characters of points given to the notes writer for one topic
MAX_WIDE = 3_000            # characters of paper-wide advice added to a subject's exam style

def _loose(words: str) -> str:
    """A pattern for `words` as a PDF may hand them over: "Secondar y", "Ch eckpoint", or wrapped onto two lines."""
    return r"\s*".join(map(re.escape, words.replace(" ", "")))


_NAME = _loose("Cambridge Lower Secondary Checkpoint")
# "3.1 Cambridge Lower Secondary Checkpoint Mathematics 0862 - Component 01"; the line may break anywhere in it
_HEADING = re.compile(rf"^[ \t]*\d\.\d\s+{_NAME}[^\d]{{0,80}}?(\d{{4}})\s*[–—-]?\s*"
                      rf"(?:{_loose('Component')}|{_loose('Paper')})\s*0?\s*(\d)", re.M)
# the heading over a subject's papers, "2. Cambridge ... English 0861"
_CHAPTER = re.compile(rf"^[ \t]*\d\.?[ \t]+{_NAME}", re.M)
_QUESTION = re.compile(rf"^[ \t]*{_loose('Question')}[ \t]+(\d{{1,2}})[ \t]*(?:{_loose('Writing Task')})?[ \t]*$", re.M)
# the notice some reports print after the last paper
_NOTICE = re.compile(_loose("We are committed to making our documents accessible"))

READER = """These are the pages of a Cambridge Checkpoint examiner's report about {subject} paper {paper}, {series}.
Turn every question comment into short points a teacher can act on.

- "questions": one entry for each question or part commented on. "q" is its number as printed, such as "3" or "8(a)".
  "mistakes": what students did wrong, one short sentence each, at most {most}, at most {limit} characters.
  "full_marks": what a successful answer did, at most 2 sentences, or [] if the report does not say.
  "codes": the syllabus objective(s) it tests, only from the list below, [] if none fits.
  "page": the number in the "=== PAGE n ===" line.
- "paper_wide": advice about the whole paper (key messages, writing, showing working, reading instructions), one short
  sentence each, at most 10.
- Only what the report says, in your own words. Never add your own. Say what the student did, such as "added the two
  sides instead of squaring". A comment that only says which option letter was chosen, or only that many or few got it
  right, tells a teacher nothing: leave it out, unless the question below shows what that choice means.
- The text was copied from a PDF, so fractions and powers may be broken up. Where you are not sure of a number,
  describe the mistake in words.

Reply with one JSON object and nothing else:
{{"questions": [{{"q": "8(a)", "codes": ["<code>"], "page": 3, "mistakes": ["..."], "full_marks": ["..."]}}],
  "paper_wide": ["..."]}}

OBJECTIVES
{objectives}

{paper_text}

REPORT PAGES
{body}"""


# ------------------------------------------------------------------ splitting, no AI
def _clean_page(text: str) -> str:
    """A page without its running header."""
    return "\n".join(line for line in (text or "").splitlines() if not line.lstrip().startswith("© Cambridge")).strip()


def split(texts: list[str]) -> dict:
    """{"parts": [{subject, paper, first, last, questions, text}], "skipped": [syllabus codes left out],
    "missing": [papers the contents page lists whose section was not found]}."""
    pages = [_clean_page(t) for t in texts]
    body, starts, listed = "", [], set()
    for n, page in enumerate(pages, start=1):
        if "......" in page:                 # the contents page lists every heading
            listed |= {(m[1], m[2]) for m in _HEADING.finditer(page) if m[1] in SYLLABUS}
            continue
        starts.append((len(body), n))
        body += page + "\n"
    heads = list(_HEADING.finditer(body))
    chapters = [m.start() for m in _CHAPTER.finditer(body)]
    page_of = lambda at: next(n for pos, n in reversed(starts) if pos <= at)       # noqa: E731
    parts, skipped = [], []
    for i, m in enumerate(heads):
        code, paper = m[1], m[2]
        if code not in SYLLABUS:
            skipped.append(code)
            continue
        end = heads[i + 1].start() if i + 1 < len(heads) else len(body)
        notice = _NOTICE.search(body, m.end(), end)
        end = min([end] + [c for c in chapters if m.end() < c < end] + ([notice.start()] if notice else []))
        marked, last = f"=== PAGE {page_of(m.start())} ===\n", page_of(m.start())
        at = m.start()
        for pos, n in starts:
            if m.start() < pos < end:
                marked += body[at:pos] + f"=== PAGE {n} ===\n"
                at, last = pos, n
        marked += body[at:end]
        numbers = sorted({int(q) for q in _QUESTION.findall(body[m.start():end])})
        parts.append({"subject": SYLLABUS[code], "paper": paper, "first": page_of(m.start()), "last": last,
                      "questions": numbers, "text": marked.strip()})
    found = {(m[1], m[2]) for m in heads}
    return {"parts": parts, "skipped": sorted(set(skipped)),
            "missing": [f"{SUBJECTS[SYLLABUS[c]]} paper {p}" for c, p in sorted(listed - found)]}


def guess_series(filename: str, first_page: str = "") -> dict:
    """{series, year} from the file name, else the cover. Cambridge's cover can carry the month it was printed
    ("June 2026" on the May 2026 report), so the file name wins and the person confirms."""
    out = {"series": "", "year": ""}
    for text in (filename, first_page[:600]):
        low = text.lower()
        month = re.search(r"(?<![a-z])(march|april|may|june|october|november)(?![a-z])", low)
        year = re.search(r"20[2-4]\d", low)
        if month and not out["series"]:
            out["series"] = {"june": "May", "november": "October"}.get(month[1], month[1].capitalize())
        if year and not out["year"]:
            out["year"] = year[0]
    return out


# ------------------------------------------------------------------ the uploaded files
def title(r: dict) -> str:
    return f"Examiner report {r['series']} {r['year']}"


def all_reports(lib: Library) -> list[dict]:
    return sorted(lib.store.all("exreport"), key=lambda r: (r["year"], SERIES.index(r["series"])), reverse=True)


def require(lib: Library, xid: str) -> dict:
    r = lib.store.get("exreport", xid)
    if not r or r.get("deleted"):
        raise LibraryError("That report is gone.")
    return r


def add(lib: Library, pdf: str, series: str, year, texts: list[str]) -> dict:
    if series not in SERIES or not str(year).isdigit() or not 2023 <= int(year) <= 2040:
        raise LibraryError("Choose the series and the year of the exam.")
    year = int(year)
    src = Path(pdf)
    if not src.is_file() or src.suffix.lower() != ".pdf":
        raise LibraryError(f"{src.name} is not a PDF.")
    digest = sha256(src)
    for r in all_reports(lib):
        if r["files"]["report"]["sha"] == digest:
            raise LibraryError(f"{src.name} is already uploaded, as “{title(r)}”.")
        if (r["series"], r["year"]) == (series, year):
            raise LibraryError(f"There is already a report for {series} {year}. Remove it first.")
    found = split(texts)
    if not found["parts"]:
        raise LibraryError("No Mathematics, English or Science section was found in this PDF. It may be a scan, or laid "
                           "out differently from the reports Studio knows.")
    if found["missing"]:
        raise LibraryError(f"The contents page lists {', '.join(found['missing'])}, but Studio could not find that part. "
                           "Nothing was uploaded.")
    xid = new_id("X")
    return lib.store.write("exreport", xid, {
        "series": series, "year": year, "files": {"report": lib._copy(xid, "report", pdf)},
        "parts": [{k: p[k] for k in ("subject", "paper", "first", "last", "questions")} for p in found["parts"]],
        "skipped": found["skipped"], "added_by": lib.store.user, "deleted": False}, action="uploaded")


def remove(lib: Library, xid: str) -> None:
    r = require(lib, xid)
    lib.store.write("exreport", xid, {"deleted": True}, action="removed")
    lib._delete_file(r["files"]["report"]["path"])


# ------------------------------------------------------------------ the question paper of the same series
def _papers(lib: Library) -> dict:
    """The official papers' questions by (subject, year, session, paper number), sorted once for each change: every
    report asks about every paper, and copying the whole library each time would freeze the window."""
    key = lib.store.revision("resource", "item")
    cached = getattr(lib, "_paper_index", None)
    if cached and cached[0] == key:
        return cached[1]
    where = {r["id"]: (r.get("subject"), str(r.get("year")), r.get("session"), str(r.get("paper") or "")[:1])
             for r in lib.store.all("resource") if r.get("type") == "qp" and r.get("origin") != "school"}
    out: dict[tuple, list] = {}
    for i in lib.store.all("item"):
        if i["resource"] in where and i.get("type") != "passage" and i.get("status") != "rejected":
            out.setdefault(where[i["resource"]], []).append(i)
    lib._paper_index = (key, out)
    return out


def paper_items(lib: Library, report: dict, subject: str, paper: str) -> list[dict]:
    """The questions of that exam paper, if it has been uploaded and read."""
    ix = _papers(lib)
    return [i for session in _SESSION_NAMES[report["series"]] for i in ix.get((subject, str(report["year"]), session, paper), [])]


def _label(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", str(text).lower().replace("question", ""))


def _number(label: str) -> str:
    m = re.match(r"\d+", label)
    return m[0] if m else ""


def codes_from_paper(items: list[dict], q: str, linked: dict) -> list[str]:
    """The objectives of question `q` on the paper. "8" takes every part of 8; "8(b)" takes 8b, 8b(i)..."""
    want = _label(q)
    out: list[str] = []
    for i in items:
        have = _label(f"{i.get('number')}{i.get('sub') or ''}")
        if _number(have) == _number(want) and (want == _number(want) or have.startswith(want)):
            out += [c for c in sorted(linked.get(i["id"], ())) if c not in out]
    return out


# ------------------------------------------------------------------ reading, one AI call for each paper
def _lines(value, most: int) -> list[str]:
    value = [value] if isinstance(value, str) else value if isinstance(value, list) else []
    out = [" ".join(str(v).split())[:MAX_POINT] for v in value if isinstance(v, str)]
    return [v for v in out if v][:most]


def _paper_text(items: list[dict]) -> str:
    if not items:
        return "The question paper is not in the library."
    rows = [f"{i.get('number')}{'(' + i['sub'] + ')' if i.get('sub') else ''}: {(i.get('text') or '')[:300]}"
            f" | marking: {(i.get('mark_scheme') or i.get('answer') or '')[:150]}" for i in items]
    return "THE QUESTIONS ON THIS PAPER\n" + "\n".join(rows)[:30_000]


def read_part(lib: Library, report: dict, part: dict, ai) -> dict:
    subject, paper = part["subject"], part["paper"]
    objectives = [o for o in lib.curriculum()["objectives"] if o["subject"] == subject]
    if not objectives:
        raise LibraryError("The syllabus is not in the shared folder yet. Open Studio once on the computer that holds your library.")
    items = paper_items(lib, report, subject, paper)
    series = f"{report['series']} {report['year']}"
    ask = READER.format(subject=SUBJECTS[subject], paper=paper, series=series, most=MAX_PER_QUESTION, limit=MAX_POINT,
                        objectives="\n".join(f"{o['lo_code']}: {o['lo_text']}" for o in objectives),
                        paper_text=_paper_text(items), body=part["text"])
    problem = ""
    for _ in range(2):
        reply = ai("exam_report", [{"role": "user", "content": ask}], subject=subject,
                   file=f"{title(report)} {SUBJECTS[subject]} paper {paper}", max_tokens=MAX_TOKENS)
        try:
            data = extract.parse_reply(reply["text"], need_items=False)
            if isinstance(data.get("questions"), list):
                break
        except ValueError:
            pass
        problem = "the reply was cut off" if reply.get("finish_reason") == "length" else "the reply could not be read"
    else:
        raise LibraryError(f"{SUBJECTS[subject]} paper {paper}: {problem}, twice.")
    valid = {o["lo_code"] for o in objectives}
    points = []
    for e in data["questions"]:
        if not isinstance(e, dict) or _number(_label(e.get("q") or "")) == "":
            continue
        mistakes, full = _lines(e.get("mistakes"), MAX_PER_QUESTION), _lines(e.get("full_marks"), 2)
        if not mistakes and not full:
            continue
        page = e.get("page")
        points.append({"q": str(e["q"]).strip()[:12], "codes": [c for c in e.get("codes") or [] if c in valid][:3],
                       "page": page if isinstance(page, int) and part["first"] <= page <= part["last"] else part["first"],
                       "mistakes": mistakes, "full_marks": full})
    if not points:
        raise LibraryError(f"{SUBJECTS[subject]} paper {paper}: the AI found nothing to keep.")
    lib.store.write("exreading", f"{report['id']}:{subject}-{paper}", {
        "report": report["id"], "subject": subject, "paper": paper, "points": points,
        "wide": _lines(data.get("paper_wide"), 10), "with_paper": bool(items), "model": reply.get("model", ""),
        "read_at": now(), "cost_inr": reply.get("cost_inr") or 0, "deleted": False}, action="report read")
    return {"points": len(points), "cost_inr": reply.get("cost_inr") or 0}


def read(lib: Library, xid: str, ai, page_texts, *, progress=lambda t: None, again: bool = False) -> dict:
    """Read every paper of one report that has not been read yet (all of them with `again`)."""
    report = require(lib, xid)
    parts = split(page_texts(lib.path(report["files"]["report"]["path"])))["parts"]
    done = {(r["subject"], r["paper"]) for r in readings(lib, xid)}
    todo = [p for p in parts if again or (p["subject"], p["paper"]) not in done]
    points, failed = 0, []
    for n, part in enumerate(todo, start=1):
        progress(f"{n} of {len(todo)}: {SUBJECTS[part['subject']]} paper {part['paper']}")
        try:
            points += read_part(lib, report, part, ai)["points"]
        except LibraryError as exc:
            failed.append(str(exc))
    return {"read": len(todo) - len(failed), "points": points, "failed": failed}


def readings(lib: Library, xid: str = "") -> list[dict]:
    return [r for r in lib.store.all("exreading") if not xid or r.get("report") == xid]


# ------------------------------------------------------------------ what the rest of Studio asks
def placed(lib: Library, linked_of) -> list[dict]:
    """Every point of every report with its objectives now. `linked_of(item_id)` gives an item's objectives."""
    out = []
    reports = {r["id"]: r for r in all_reports(lib)}
    cache: dict = {}
    for reading in readings(lib):
        report = reports.get(reading.get("report"))
        if not report:
            continue
        key = (report["id"], reading["subject"], reading["paper"])
        if key not in cache:
            items = paper_items(lib, report, reading["subject"], reading["paper"])
            cache[key] = (items, {i["id"]: linked_of(i["id"]) for i in items})
        items, linked = cache[key]
        for p in reading["points"]:
            codes = codes_from_paper(items, p["q"], linked)
            out.append(p | {"codes": codes or p["codes"], "how": "paper" if codes else "ai", "report": report["id"],
                            "series": f"{report['series']} {report['year']}", "subject": reading["subject"],
                            "paper": reading["paper"], "order": (report["year"], SERIES.index(report["series"]))})
    return sorted(out, key=lambda p: (-p["order"][0], -p["order"][1], p["paper"], int(_number(_label(p["q"])) or 0)))


def prompt_block(points: list[dict]) -> str:
    """For the lesson-notes writer: what examiners said about this topic, newest series first."""
    lines, size = [], 0
    for p in points:
        line = f"- {p['series']}, paper {p['paper']}:"
        if p["mistakes"]:
            line += " went wrong: " + " ".join(p["mistakes"])
        if p["full_marks"]:
            line += " | earned the marks: " + " ".join(p["full_marks"])
        if size + len(line) > MAX_IN_PROMPT:
            break
        lines.append(line)
        size += len(line)
    if not lines:
        return ""
    return ("== WHAT CAMBRIDGE EXAMINERS SAID ABOUT THIS OBJECTIVE ==\n"
            "These are real students' mistakes. Under \"Common mistakes\" put these first, each with how the tutor can "
            "catch it and put it right. Test one with a model question of your own. Never mention examiners, reports, "
            "exam series or question numbers in the notes.\n" + "\n".join(lines))


def paper_wide(lib: Library, subject: str) -> list[str]:
    """Advice about whole papers, newest series first, without repeats."""
    reports = all_reports(lib)
    order = {r["id"]: n for n, r in enumerate(reports)}
    out, size = [], 0
    for reading in sorted(readings(lib), key=lambda r: (order.get(r.get("report"), 99), r["paper"])):
        if reading["subject"] != subject or reading.get("report") not in order:
            continue
        for line in reading.get("wide") or []:
            if line not in out and size + len(line) <= MAX_WIDE:
                out.append(line)
                size += len(line)
    return out


def digest(points: list[dict]) -> str:
    text = "\x1e".join(f"{p['q']}|{'|'.join(p['mistakes'])}|{'|'.join(p['full_marks'])}" for p in points)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:20]
