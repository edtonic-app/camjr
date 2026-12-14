"""What has been uploaded: question papers (with mark schemes), textbook and workbook chapters, pictures of learning objectives.

Originals are copied into the shared folder once and never overwritten or edited; removing a file deletes it. Everything about them is a record
(store.py). Paths in records are relative to the shared folder, because Drive has a different letter on each computer.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
from pathlib import Path

from app.studio.store import Store, new_id

ORIGINALS = "originals"
PICTURES = "pictures"
CURRICULUM = "curriculum.json"
SUBJECTS = {"MATH": "Mathematics", "ENG": "English", "SCI": "Science"}
TYPES = {"qp": "Question paper", "textbook": "Textbook", "workbook": "Workbook"}
SESSIONS = ("March", "April", "May", "May/June", "October", "Oct/Nov", "Feb/March", "Specimen")


class LibraryError(Exception):
    """A plain-words reason, shown to the person."""


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _safe(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9 ._()-]", "_", name).strip()[:120] or "file.pdf"


# ------------------------------------------------------------------ reading what an official file name says
_CAIE = re.compile(r"(?P<code>\d{4})[_ -](?P<s>[msw])(?P<yy>\d{2})[_ -](?P<kind>qp|ms|in)[_ -](?P<paper>\d)(?P<variant>\d)?", re.I)
_CODE_SUBJECT = {"0862": "MATH", "0861": "ENG", "0893": "SCI", "1112": "MATH", "1111": "ENG", "1113": "SCI"}


def guess_paper(filename: str) -> dict:
    """What a Cambridge-style name such as 0862_s24_qp_11.pdf says. Empty when the name says nothing."""
    out: dict = {}
    low = filename.lower()
    m = _CAIE.search(low)
    if m:
        out.update(year=2000 + int(m["yy"]), session={"m": "Feb/March", "s": "May/June", "w": "Oct/Nov"}[m["s"].lower()],
                   paper=m["paper"], variant=m["variant"] or "", role={"in": "insert"}.get(m["kind"].lower(), m["kind"].lower()))
        if m["code"] in _CODE_SUBJECT:
            out["subject"] = _CODE_SUBJECT[m["code"]]
        return out
    if _INSERT.search(low):
        out["role"] = "insert"
    elif _MS_SCHEME.search(low):
        out["role"] = "ms"
    elif _QP_NAMED.search(low):
        out["role"] = "qp"
    elif _MS_WORDS.search(low):
        out["role"] = "ms"
    elif _QP_WORDS.search(low):
        out["role"] = "qp"
    y = re.search(r"(20[12]\d)", low)
    if y:
        out["year"] = int(y.group(1))
    return out


# words that say which half of a pair a file is (and that are left out when comparing two names)
_MS_SCHEME = re.compile(r"mark(ing)?[ _-]*(scheme|guide)")
_INSERT = re.compile(r"(^|[^a-z])(insert|reading[ _-]*(booklet|passage|text)s?)([^a-z]|$)")
_QP_NAMED = re.compile(r"question[ _-]*paper|(^|[^a-z])qp([^a-z]|$)")
_MS_WORDS = re.compile(r"(^|[^a-z])(ms|memo|answers?|solutions?)([^a-z]|$)")
_QP_WORDS = re.compile(r"question|paper|exam|(^|[^a-z])qp([^a-z]|$)")
_ROLE_NOISE = re.compile(r"mark(ing)?[ _-]*(scheme|guide)|question[ _-]*paper|(?<![a-z])(qp|ms|memo|answers?|solutions?|insert)(?![a-z])")


def _name_key(name: str) -> str:
    """A file name without the words that only say question paper or mark scheme, and without copy numbers."""
    key = _ROLE_NOISE.sub(" ", Path(name).stem.lower())
    key = re.sub(r"\(\d+\)|[ _-]copy( \d+)?$", " ", key)
    return re.sub(r"[ _.()-]+", " ", key).strip()


def _similar(a: str, b: str) -> float:
    """How alike two cleaned names are, from 0 to 1 (shared words)."""
    x, y = set(a.split()), set(b.split())
    return len(x & y) / len(x | y) if x and y else 0.0


def pair_files(paths: list[str]) -> list[dict]:
    """Chosen files, sorted into question paper + mark scheme pairs by their names.

    Exact matches first. Then a question paper and a mark scheme that are left over are paired when their names are
    alike, or when they are the only two left. Whatever still has no partner stays single (the screen lets a person pair it)."""
    groups: dict[str, dict] = {}
    inserts = [p for p in paths if guess_paper(Path(p).name).get("role") == "insert"]
    paths = [p for p in paths if p not in inserts]
    for p in paths:
        name = Path(p).name
        g = guess_paper(name)
        key = _name_key(name)
        slot = groups.setdefault(key, {"qp": "", "ms": "", "guess": {}})
        role = g.get("role") or "qp"
        if slot[role]:
            slot = groups.setdefault(key + "\x00" + name, {"qp": "", "ms": "", "guess": {}})
        slot[role] = p
        slot["guess"].update({k: v for k, v in g.items() if k != "role"})
    out = list(groups.items())
    lone_qp = [i for i, (_, s) in enumerate(out) if s["qp"] and not s["ms"]]
    lone_ms = [i for i, (_, s) in enumerate(out) if s["ms"] and not s["qp"]]
    joined: set[int] = set()
    for m in lone_ms:
        best, score = None, 0.0
        for q in lone_qp:
            if q in joined:
                continue
            s = _similar(out[m][0].split("\x00")[0], out[q][0].split("\x00")[0])
            g1, g2 = out[m][1]["guess"], out[q][1]["guess"]
            if g1.get("year") and g1.get("year") == g2.get("year") and g1.get("paper") == g2.get("paper"):
                s += 0.5
            if s > score:
                best, score = q, s
        if best is None and len([q for q in lone_qp if q not in joined]) == 1 and len(lone_ms) == 1:
            best = next(q for q in lone_qp if q not in joined)          # the only two left over belong together
            score = 1
        if best is not None and score >= 0.5:
            out[best][1]["ms"] = out[m][1]["ms"]
            out[best][1]["guess"] = {**out[m][1]["guess"], **out[best][1]["guess"]}
            joined.add(m)
            joined.add(best)
            out[m][1]["ms"] = ""
            out[m][1]["_gone"] = True
    pairs = [s for _, s in out if not s.get("_gone")]
    for s in pairs:
        s["insert"] = ""
    for path in inserts:
        g, key = guess_paper(Path(path).name), _name_key(Path(path).name)
        free = [s for s in pairs if not s["insert"]]

        def fit(s):
            score = _similar(key, _name_key(Path(s["qp"] or s["ms"]).name))
            want = tuple(g.get(k) for k in ("year", "session", "paper", "variant"))
            if g.get("year") and want == tuple(s["guess"].get(k) for k in ("year", "session", "paper", "variant")):
                score += 1
            return score
        best = max(free, key=fit, default=None)
        if best is not None and (fit(best) >= 0.5 or len(pairs) == len(inserts) == 1):
            best["insert"] = path
        else:
            pairs.append({"qp": "", "ms": "", "insert": path, "guess": {k: v for k, v in g.items() if k != "role"}})
    return pairs


class Library:
    def __init__(self, store: Store, page_count=None):
        self.store = store
        self.root = store.root
        self._page_count = page_count or _pdf_pages
        self.fetch = None                  # set when files come through the server (sync.py)

    def path(self, relative: str) -> Path:
        p = (self.root / relative).resolve()
        if self.root.resolve() not in p.parents:
            raise LibraryError("That file is not inside the shared folder.")
        if self.fetch and not p.exists():
            self.fetch(relative)
        return p

    def _copy(self, rid: str, role: str, source: str) -> dict:
        src = Path(source)
        if not src.is_file():
            raise LibraryError(f"{src.name} cannot be opened.")
        if src.suffix.lower() != ".pdf":
            raise LibraryError(f"{src.name} is not a PDF.")
        digest = sha256(src)
        folder = self.root / ORIGINALS / rid
        folder.mkdir(parents=True, exist_ok=True)
        dest = folder / f"{role}-{digest[:8]}-{_safe(src.name)}"
        if not dest.exists():
            tmp = dest.with_name(dest.name + ".partial")
            shutil.copy2(src, tmp)
            os.replace(tmp, dest)
        return {"name": src.name, "path": dest.relative_to(self.root).as_posix(), "sha": digest,
                "pages": self._page_count(dest), "source_folder": str(src.parent)}

    def same_file(self, digest: str) -> dict | None:
        for r in self.store.all("resource"):
            if any(f and f.get("sha") == digest for f in (r.get("files") or {}).values()):
                return r
        return None

    def add_paper(self, qp: str = "", ms: str = "", *, origin: str = "official", subject: str, year=None, session="",
                  paper="", variant="", title="", chapter="", source_link="", insert="") -> dict:
        if subject not in SUBJECTS:
            raise LibraryError("Choose the subject.")
        if not qp and not ms:
            raise LibraryError("Choose the question paper file.")
        if origin == "official":
            if not (year and session and paper):
                raise LibraryError("An official paper needs the year, session and paper number.")
            title = title or f"{SUBJECTS[subject]} {year} {session} paper {paper}{variant}"
        elif origin == "school":
            if not title.strip():
                raise LibraryError("Give the school paper a title.")
            year = session = paper = variant = None
        else:
            raise LibraryError("Say whether it is an official or a school paper.")
        for f in (qp, ms, insert):
            if f:
                found = self.same_file(sha256(Path(f)))
                if found:
                    raise LibraryError(f"{Path(f).name} is already uploaded, as “{found['title']}”. "
                                       "Open that file and use Join, or remove it first.")
        rid = new_id("R")
        files = {"qp": self._copy(rid, "qp", qp) if qp else None, "ms": self._copy(rid, "ms", ms) if ms else None}
        if insert:
            files["insert"] = self._copy(rid, "insert", insert)
        return self.store.write("resource", rid, {
            "type": "qp", "origin": origin, "subject": subject, "year": int(year) if year else None, "session": session or "",
            "paper": str(paper or ""), "variant": str(variant or ""), "title": title.strip(), "chapter": chapter,
            "source_link": source_link or (files["qp"] or files["ms"])["source_folder"], "files": files,
            "state": "new", "assigned": "", "added_by": self.store.user}, action="uploaded")

    def add_mark_scheme(self, rid: str, ms: str) -> dict:
        return self.add_side(rid, "ms", ms)

    def add_side(self, rid: str, role: str, path: str) -> dict:
        """Put the missing half (question paper or mark scheme) into a paper that has only the other half."""
        r = self.require(rid)
        if r["type"] != "qp":
            raise LibraryError("Only a question paper has a mark scheme.")
        found = self.same_file(sha256(Path(path)))
        if found and found["id"] != rid:
            raise LibraryError(f"{Path(path).name} is already uploaded, as “{found['title']}”. "
                               "Open that file and use Join, or remove it first.")
        files = dict(r.get("files") or {})
        files[role] = self._copy(rid, role, path)
        added = {"ms": "mark scheme added", "qp": "question paper added", "insert": "insert added"}[role]
        return self.store.write("resource", rid, {"files": files, "state": "new" if r["state"] == "new" else "changed",
                                                  "verdict": ""}, action=added)

    def _partner(self, role: str, kw: dict) -> dict | None:
        """The paper already in the library that has everything but this half, and is the same paper."""
        origin = kw.get("origin", "official")
        for r in self.store.all("resource"):
            if r["type"] != "qp" or r["origin"] != origin or r["subject"] != kw.get("subject") or (r.get("files") or {}).get(role):
                continue
            if origin == "official":
                same = (str(r.get("year") or ""), r.get("session") or "", str(r.get("paper") or ""), str(r.get("variant") or "")) == \
                    (str(kw.get("year") or ""), kw.get("session") or "", str(kw.get("paper") or ""), str(kw.get("variant") or ""))
            else:
                same = bool(kw.get("title")) and r["title"].strip().casefold() == str(kw["title"]).strip().casefold()
            if same:
                return r
        return None

    def add_or_join(self, qp: str = "", ms: str = "", insert: str = "", **kw) -> tuple[dict, bool]:
        """Add a paper. A file chosen alone goes into the same paper if the library already holds it without that half,
        so a paper and its mark scheme stay one record even when they are uploaded on different days."""
        if insert and not qp and not ms:                # an insert uploaded later goes to its paper
            partner = self._partner("insert", kw)
            if not partner:
                raise LibraryError("Upload the question paper first, or together with its insert.")
            return self.add_side(partner["id"], "insert", insert), True
        if bool(qp) != bool(ms):
            role, path = ("qp", qp) if qp else ("ms", ms)
            partner = self._partner(role, kw)
            if partner:
                got = self.add_side(partner["id"], role, path)
                return (self.add_side(partner["id"], "insert", insert) if insert else got), True
        return self.add_paper(qp, ms, insert=insert, **kw), False

    def join_candidates(self, rid: str) -> list[dict]:
        """Papers that hold the half this one lacks (and nothing else), best guess first."""
        r = self.require(rid)
        files = r.get("files") or {}
        if r["type"] != "qp" or bool(files.get("qp")) == bool(files.get("ms")):
            return []
        want = "ms" if files.get("qp") else "qp"
        mine = _name_key(files["qp" if want == "ms" else "ms"]["name"]) + " " + r["title"].lower()
        out = []
        for o in self.store.all("resource"):
            of = o.get("files") or {}
            if o["id"] == rid or o["type"] != "qp" or o["subject"] != r["subject"] or not of.get(want) or of.get("qp" if want == "ms" else "ms"):
                continue
            score = _similar(mine, _name_key(of[want]["name"]) + " " + o["title"].lower())
            if r.get("year") and o.get("year") == r.get("year") and o.get("paper") == r.get("paper"):
                score += 0.5
            out.append({"id": o["id"], "title": o["title"], "name": of[want]["name"], "pages": of[want].get("pages"), "score": round(score, 2)})
        return sorted(out, key=lambda x: -x["score"])

    def join_papers(self, rid: str, other: str) -> dict:
        """Make two records that are really one paper and its mark scheme into one. The hidden record keeps its history and
        the file moves to the joined record; whatever was read from the hidden half is hidden with it (read the paper again)."""
        r = self.require(rid)
        if other not in {c["id"] for c in self.join_candidates(rid)}:
            raise LibraryError("Those two do not fit together: one needs a question paper and the other a mark scheme, in the same subject.")
        o = self.require(other)
        role = "ms" if (o.get("files") or {}).get("ms") else "qp"
        files = dict(r.get("files") or {})
        files[role] = o["files"][role]
        if (o.get("files") or {}).get("insert") and not files.get("insert"):
            files["insert"] = o["files"]["insert"]
        with self.store.batch():
            for kind in ("item", "mapping"):
                for x in self.store.all(kind, resource=other):
                    self.store.write(kind, x["id"], {"deleted": True}, action="joined into another record")
            self.store.write("resource", other, {"deleted": True}, action="joined into another record", note=f"joined with {r['title']}")
            return self.store.write("resource", rid, {"files": files, "state": "new" if r["state"] == "new" else "changed", "verdict": ""},
                                    action="joined", note=f"joined with {o['title']}")

    def add_chapter(self, pdf: str, *, kind: str, subject: str, book: str, chapter_no: str, chapter_name: str,
                    chapter: str = "") -> dict:
        if kind not in ("textbook", "workbook"):
            raise LibraryError("Say whether it is a textbook or a workbook.")
        if subject not in SUBJECTS:
            raise LibraryError("Choose the subject.")
        if not (book.strip() and str(chapter_no).strip() and chapter_name.strip()):
            raise LibraryError("A chapter needs the book name, chapter number and chapter name.")
        found = self.same_file(sha256(Path(pdf)))
        if found:
            raise LibraryError(f"{Path(pdf).name} is already uploaded, as “{found['title']}”.")
        rid = new_id("R")
        return self.store.write("resource", rid, {
            "type": kind, "origin": "book", "subject": subject, "book": book.strip(), "chapter_no": str(chapter_no).strip(),
            "chapter_name": chapter_name.strip(), "chapter": chapter,
            "title": f"{book.strip()} - {str(chapter_no).strip()} {chapter_name.strip()}",
            "files": {"chapter": self._copy(rid, "chapter", pdf)}, "state": "new", "assigned": "",
            "added_by": self.store.user}, action="uploaded")

    def edit_details(self, rid: str, changes: dict) -> dict:
        """Correct what was typed at upload. Nothing is read again.

        A new subject makes the old syllabus matches meaningless (they point at the other subject's objectives), so
        they go back to "not matched", including ones a person made."""
        r = self.require(rid)
        text = {k: str(v if v is not None else "").strip() for k, v in changes.items()}
        subject = text.get("subject", r["subject"])
        if subject not in SUBJECTS:
            raise LibraryError("Choose the subject.")
        new = {"subject": subject, "chapter": text.get("chapter", r.get("chapter") or "")}
        if subject != r["subject"] and not new["chapter"].startswith(subject + ":"):
            new["chapter"] = ""
        if r["type"] == "qp":
            origin = text.get("origin", r["origin"])
            get = lambda k: text.get(k, str(r.get(k) or ""))                          # noqa: E731
            if origin == "official":
                year, session, paper, variant = get("year"), get("session"), get("paper"), get("variant")
                if not (year.isdigit() and session and paper):
                    raise LibraryError("An official paper needs the year, session and paper number.")
                new |= {"origin": origin, "year": int(year), "session": session, "paper": paper, "variant": variant,
                        "title": f"{SUBJECTS[subject]} {year} {session} paper {paper}{variant}"}
            elif origin == "school":
                title = text.get("title") or r["title"]
                new |= {"origin": origin, "year": None, "session": "", "paper": "", "variant": "", "title": title}
            else:
                raise LibraryError("Say whether it is an official or a school paper.")
        else:
            book, number, name = (text.get(k, str(r.get(k) or "")) for k in ("book", "chapter_no", "chapter_name"))
            if not (book and number and name):
                raise LibraryError("A chapter needs the book name, chapter number and chapter name.")
            new |= {"book": book, "chapter_no": number, "chapter_name": name, "title": f"{book} - {number} {name}"}
        with self.store.batch():
            if subject != r["subject"]:
                for m in self.store.all("mapping", resource=rid):
                    self.store.write("mapping", m["id"], {"outcomes": [], "ai_outcomes": [], "status": "pending"},
                                     action="subject changed")
            return self.store.write("resource", rid, new, action="details changed")

    def require(self, rid: str) -> dict:
        r = self.store.get("resource", rid)
        if not r or r.get("deleted"):
            raise LibraryError("That file is no longer in the library.")
        return r

    def remove(self, rid: str, reason: str = "") -> None:
        """Removed means gone: the record is hidden and its PDF files are deleted from the shared folder."""
        r = self.require(rid)
        paths = [f["path"] for f in (r.get("files") or {}).values() if f and f.get("path")]
        self.store.write("resource", rid, {"deleted": True}, action="removed", note=reason)
        for rel in paths:
            self._delete_file(rel)

    def _delete_file(self, rel: str) -> None:
        f = self.path(rel)
        try:
            f.unlink(missing_ok=True)
            if f.parent != self.root / ORIGINALS and not any(f.parent.iterdir()):
                f.parent.rmdir()
        except OSError:
            pass            # a locked file is not worth failing the removal; it can be deleted by hand

    # ------------------------------------------------------------- pictures, one set for each learning objective
    def add_picture(self, lo: str, jpeg: bytes, alt: str = "") -> dict:
        objective = next((o for o in self.curriculum()["objectives"] if o["lo_code"] == lo), None)
        if not objective:
            raise LibraryError("Choose the learning objective first.")
        if not jpeg or len(jpeg) > 400_000:
            raise LibraryError("The picture is too large after shrinking. Try another.")
        digest = hashlib.sha256(lo.encode() + jpeg).hexdigest()[:24]
        dest = self.root / PICTURES / f"{digest}.jpg"
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            dest.write_bytes(jpeg)
        return self.store.write("picture", digest, {"lo": lo, "chapter": objective["chapter"], "file": f"{PICTURES}/{digest}.jpg",
                                                    "alt": " ".join(alt.split())[:300], "deleted": False}, action="added")

    def pictures(self, lo: str = "") -> list[dict]:
        """Pictures of one objective, or all of them. Chapter pictures from before objectives were used are not shown."""
        return [p for p in self.store.all("picture", **({"lo": lo} if lo else {})) if p.get("lo")]

    def add_infograph(self, lo: str, jpeg: bytes, made: str = "uploaded") -> dict:
        """One infographic for each objective: a new one replaces the old, and the old file is deleted."""
        objective = next((o for o in self.curriculum()["objectives"] if o["lo_code"] == lo), None)
        if not objective:
            raise LibraryError("Choose the learning objective first.")
        if not jpeg or len(jpeg) > 440_000:
            raise LibraryError("The infographic is too large after shrinking. Try a smaller image.")
        old = self.infograph(lo)
        digest = hashlib.sha256(b"infograph" + lo.encode() + jpeg).hexdigest()[:24]
        dest = self.root / PICTURES / f"{digest}.jpg"
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists():
            dest.write_bytes(jpeg)
        rec = self.store.write("infograph", lo, {"lo": lo, "chapter": objective["chapter"], "image": digest,
                                                 "file": f"{PICTURES}/{digest}.jpg", "made": made, "deleted": False}, action="added")
        if old and old.get("file") and old["file"] != rec["file"]:
            self._delete_file(old["file"])
        return rec

    # a sheet the AI check doubted waits here: it is shown in Studio and never published
    def hold_infograph(self, lo: str, jpeg: bytes, problems: list[str]) -> None:
        if not jpeg or len(jpeg) > 440_000:
            raise LibraryError("The infographic is too large after shrinking.")
        self.discard_held(lo)
        digest = hashlib.sha256(b"held" + lo.encode() + jpeg).hexdigest()[:24]
        dest = self.root / PICTURES / f"{digest}.jpg"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(jpeg)
        self.store.write("infograph_held", lo, {"file": f"{PICTURES}/{digest}.jpg", "problems": problems[:8], "deleted": False},
                         action="held for a look")

    def held(self, lo: str) -> dict | None:
        r = self.store.get("infograph_held", lo)
        return None if not r or r.get("deleted") else r

    def held_all(self) -> list[str]:
        return sorted(r["id"] for r in self.store.all("infograph_held") if r.get("file"))

    def discard_held(self, lo: str) -> None:
        r = self.held(lo)
        if not r:
            return
        self.store.write("infograph_held", lo, {"deleted": True}, action="removed")
        self._delete_file(r["file"])

    def infograph(self, lo: str) -> dict | None:
        r = self.store.get("infograph", lo)
        return None if not r or r.get("deleted") else r

    def infographs(self) -> dict:
        return {r["id"]: r for r in self.store.all("infograph") if r.get("file")}

    def remove_infograph(self, lo: str) -> None:
        r = self.infograph(lo)
        self.store.write("infograph", lo, {"deleted": True}, action="removed")
        if r and r.get("file"):
            self._delete_file(r["file"])

    def about(self, lo: str) -> str:
        r = self.store.get("about", lo)
        return "" if not r or r.get("deleted") else str(r.get("text") or "")

    def abouts(self) -> dict:
        return {r["id"]: r["text"] for r in self.store.all("about") if (r.get("text") or "").strip()}

    def set_about(self, lo: str, text: str) -> None:
        """What an objective is about, in plain words: shown beside its picture on the learner's topic card."""
        if not any(o["lo_code"] == lo for o in self.curriculum()["objectives"]):
            raise LibraryError("Choose the learning objective first.")
        text = " ".join((text or "").split())[:600]
        self.store.write("about", lo, {"text": text}, action="written" if text else "cleared")

    def remove_picture(self, pid: str) -> None:
        p = self.store.get("picture", pid)
        self.store.write("picture", pid, {"deleted": True}, action="removed")
        if p and p.get("file"):
            self._delete_file(p["file"])

    # ------------------------------------------------------------- the syllabus, shared
    def curriculum(self) -> dict:
        """{"chapters": [...], "objectives": [...]} as the computer with the library last wrote it."""
        try:
            path = self.root / CURRICULUM
            stat = path.stat()
            key = (stat.st_mtime_ns, stat.st_size, stat.st_ino)
            cached = getattr(self, "_curriculum", None)
            if cached and cached[0] == key:                     # read once, not once per objective
                return cached[1]
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                self._curriculum = (key, data)
                return data
        except (OSError, ValueError):
            pass
        return {"chapters": [], "objectives": []}

    def write_curriculum(self, snapshot: dict) -> None:
        if not snapshot.get("objectives"):
            return                                     # never replace a good list with an empty one
        if snapshot == self.curriculum():
            return
        self.root.mkdir(parents=True, exist_ok=True)
        tmp = self.root / (CURRICULUM + ".partial")
        tmp.write_text(json.dumps(snapshot, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.root / CURRICULUM)


def _pdf_pages(path: Path) -> int:
    try:
        from pypdf import PdfReader
        return len(PdfReader(str(path)).pages)
    except Exception:                       # a damaged PDF still uploads; processing will say what is wrong
        return 0


def chapter_key(subject: str, topic_name: str) -> str:
    return f"{subject}:{topic_name}"


def curriculum_snapshot(db) -> dict:
    """The syllabus as this computer's library holds it (CamJr's own curriculum tables)."""
    from app.core import curriculum, repository
    from app.core.sessions import _strand_position
    chapters, objectives, seen = [], [], set()
    for o in curriculum.objectives(db):
        key = chapter_key(o["subject_code"], o.get("topic_name") or "Other")
        if key not in seen:
            seen.add(key)
            chapters.append({"key": key, "subject": o["subject_code"], "name": o.get("topic_name") or "Other"})
        pos = _strand_position(db, o)
        before, after = pos.get("before") or [], pos.get("after") or []
        objectives.append({
            "lo_code": o["lo_code"], "subject": o["subject_code"], "chapter": key, "lo_text": o.get("lo_text") or "",
            "plain": (o.get("plain_language") or "").strip(), "before": list(before), "after": list(after),
            "prerequisites": [p["prerequisite_lo_code"] for p in repository.prerequisites_for(db, o["lo_code"], verified_only=True)]})
    return {"chapters": chapters, "objectives": objectives}
