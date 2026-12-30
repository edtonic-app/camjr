"""Everything the Studio screens can ask for, in one place and without Qt, so it can be tested.

`host` supplies what needs the real window: file pickers, page pictures, the clipboard, background jobs. Each action
names the permission it needs; the server enforces its own part (AI, publishing, users, money) again.
"""
from __future__ import annotations

import re
import threading
import time
from pathlib import Path
from urllib.parse import urlencode

from app.config import APP_VERSION, GITHUB_REPO
from app.premium.client import PremiumError
from app.studio import accounting, extract, infograph, library, mapping, mindmaps, mathstest, modelchoice, notes, picprompt
from app.studio import blueprints, markhunter, dashboard, examiner, instructions, prompts, quickref, sync, villains, visuals
from app.studio.store import Store, StoreError, now

ALL = ("upload", "process", "review", "approve", "map", "prompts_edit", "prompts_approve", "persona_edit",
       "persona_approve", "publish", "manage_users", "accounting", "settings")
ERRORS = (library.LibraryError, extract.ProcessError, mapping.MappingError,
          StoreError, PremiumError, notes.NotesError, quickref.QuickRefError, mindmaps.MindMapError, modelchoice.ChoiceError, instructions.InstructionsError)


# what OpenRouter says when the key or the account has no money left
_KEY_LIMIT = re.compile(r"(?i)key limit|limit exceeded|insufficient (credits|funds)|more credits")


class ApiError(Exception):
    """A plain-words message for the person."""


def needs(*permissions):
    def wrap(fn):
        fn.needs = permissions
        return fn
    return wrap


SYNC_EVERY = 45                      # seconds between looks for other people's work
NO_FOLDER_NEEDED = ("usage", "accounting_excel", "users", "save_user", "conf", "save_conf", "invite", "copy", "gmail",
                    "connect_drive")


class StudioApi:
    def __init__(self, settings, db, client, host, mirror: Path | None = None, auto_sync: bool = False):
        self.settings = settings
        self.db = db                 # this computer's own library (may be empty on another user's computer)
        self.client = client
        self.host = host
        self.lib: library.Library | None = None
        self._me: dict | None = None
        self._job_lock = threading.Lock()
        self.job: dict | None = None
        self.mirror = Path(mirror) if mirror else None       # this computer's copy of the owner's shared Drive
        self.sync: sync.Sync | None = None
        self.sync_state = {"state": "", "message": ""}
        self._sync_lock = threading.Lock()
        self._sync_wanted = threading.Event()
        self._syllabus: dict = {}
        self._connect()
        if auto_sync:
            threading.Thread(target=self._sync_forever, daemon=True).start()

    # ------------------------------------------------------------- setting up
    def _saved(self) -> dict:
        return dict(self.settings.get("studio") or {})

    def _remember(self, **changes) -> None:
        data = self._saved()
        data.update(changes)
        self.settings.set("studio", data)

    def uses_drive(self) -> bool:
        return bool(self.mirror and self._saved().get("drive"))

    def folder(self) -> str:
        if self.uses_drive():
            return str(self.mirror)
        chosen = self._saved().get("folder")
        if chosen:
            return chosen
        master = (self.settings.get("content") or {}).get("folder")
        return str(Path(master) / "Studio") if master else ""

    def _identity(self) -> str:
        if self.client.has_key():
            return self._saved().get("owner_name") or "owner"
        return self.client.session().get("email") or "not signed in"

    def _connect(self) -> None:
        self.lib = None
        self.sync = None
        folder = self.folder()
        if not folder or not Path(folder).parent.is_dir():
            return
        try:
            Path(folder).mkdir(parents=True, exist_ok=True)
            self.lib = library.Library(Store(Path(folder), user=self._identity()))
        except OSError:
            return
        if self.uses_drive():
            self.sync = sync.Sync(self.mirror, self.client)
            self.lib.fetch = self.sync.fetch
        self._share_curriculum()

    def _share_curriculum(self) -> None:
        """The computer that has the syllabus puts a copy in the shared folder for everyone else."""
        if self.lib is None or self.db is None:
            return
        try:
            self._syllabus = library.curriculum_snapshot(self.db)
        except Exception:  # noqa: BLE001 - empty or odd library, or not the window's thread: use what was read before
            pass
        try:
            self.lib.write_curriculum(self._syllabus)
        except OSError:
            pass

    # ------------------------------------------------------------- the shared Drive
    def _learn_drive(self, me: dict) -> str:
        """Switch to the shared Drive once the owner has connected it. Returns the Google account it is in."""
        info = me.get("drive")
        if self.client.has_key():
            try:
                info = self.client.me().get("drive")
            except PremiumError:
                info = None                      # offline or an older server: carry on as last time
        if not info or not info.get("connected") or self.mirror is None:
            return self._saved().get("drive_email", "")
        if not self._saved().get("drive"):
            old = self.folder()
            self._remember(drive=True, mirror=str(self.mirror), old_folder=old if old and Path(old).is_dir() else "")
            self._connect()
        self._remember(drive_email=info.get("email", ""))
        return info.get("email", "")

    def sync_once(self, progress=lambda text: None) -> None:
        """One exchange with the Drive, with the outcome shown at the top of the screen."""
        with self._sync_lock:
            if self.sync is None or self.lib is None:
                return
            first = not self.sync.ever_finished

            def say(text):
                self._tell("busy", text)
                progress(text)
            try:
                old = self._saved().get("old_folder")
                if old:
                    sync.import_old(Path(old), self.mirror, say)
                    self._remember(old_folder="")
                    self.lib.store.refresh()
                self._share_curriculum()
                if first:
                    say("Getting the shared files")
                got = self.sync.run(say)
                self.lib.store.refresh()
                problem = self.sync.problem()
                self._tell("warn" if problem else "ok", problem or "All saved to the shared Drive", first=first, got=got["got"])
            except (PremiumError, library.LibraryError) as exc:
                self._tell("error", str(exc))
                raise
            except OSError as exc:
                self._tell("error", "Could not save on this computer. Is the disk full?")
                raise PremiumError("disk", self.sync_state["message"]) from exc

    def _tell(self, state: str, message: str, **more) -> None:
        self.sync_state = {"state": state, "message": message}
        self.host.emit("sync", {**self.sync_state, **more})

    def _sync_forever(self) -> None:
        last = 0.0
        while True:
            asked = self._sync_wanted.wait(5)
            self._sync_wanted.clear()
            try:
                if self.sync is None or not (self.client.has_key() or self.client.session()):
                    continue
                if asked or time.monotonic() - last >= SYNC_EVERY or (self.sync_state["state"] != "error" and self.sync.waiting()):
                    last = time.monotonic()
                    self.sync_once()
            except Exception:  # noqa: BLE001 - shown on screen already; try again later
                pass

    def do_sync(self):
        """Sync now."""
        if self.sync is None:
            return False

        def work():
            try:
                self.sync_once()
            except (PremiumError, library.LibraryError):
                pass                     # already shown
        self.host.run(work)
        return True

    @needs("publish")
    def do_sync_wait(self):
        """Before publishing: what everyone has approved, not only what has arrived."""
        if self.sync is not None:
            self.sync_once()
        return True

    @needs("settings")
    def do_connect_drive(self):
        if not self.client.has_key():
            raise ApiError("Only the owner can connect the Google Drive.")

        def work(progress):
            progress("Say yes in the browser window that opens")
            email = self.client.connect_drive(self.host.open_url)
            self._learn_drive({})
            self.sync_once(progress)
            return f"Connected to {email}. You can now invite people."
        return self._start("Connecting Google Drive", work)

    # ------------------------------------------------------------- inviting
    @needs("manage_users")
    def do_invite(self, email: str, name: str = ""):
        """The message to send to someone who has just been added."""
        email = email.strip().lower()
        link = f"https://github.com/{GITHUB_REPO}/releases/download/v{APP_VERSION}/CamJrStudio-Setup-{APP_VERSION}.exe"
        hello = f"Hi {name.strip().split()[0]}," if name.strip() else "Hi,"
        body = (f"{hello}\n\nYou have been added to CamJr Studio. On a Windows computer:\n\n"
                f"1. Download and open this file:\n{link}\n"
                "   If Windows shows a blue warning, click “More info”, then “Run anyway”.\n"
                f"2. Open CamJr Studio and click “Sign in with Google”.\n"
                f"   Use this account: {email}\n\nThat is all.")
        return {"email": email, "subject": "Your invitation to CamJr Studio", "body": body}

    @needs("manage_users")
    def do_copy(self, text: str):
        self.host.copy_text(text)
        return True

    @needs("manage_users")
    def do_gmail(self, email: str, subject: str, body: str):
        self.host.open_url("https://mail.google.com/mail/?" + urlencode({"view": "cm", "fs": "1", "to": email, "su": subject, "body": body}))
        return True

    def me(self, refresh: bool = False) -> dict:
        if self.client.has_key():
            return {"email": "owner", "name": "Owner", "roles": ["administrator"], "permissions": list(ALL), "owner": True}
        if not self.client.session():
            return {}
        if refresh or self._me is None:
            try:
                self._me = self.client.me()
                self._remember(me=self._me)
            except PremiumError as exc:
                if exc.code in ("not_a_member", "studio_signed_out"):
                    self.client.sign_out()
                    self._remember(me=None)
                    return {}
                self._me = self._saved().get("me") or {}       # offline: carry on with what was allowed last time
        return {**self._me, "owner": False}

    def call(self, action: str, args: dict | None = None):
        fn = getattr(self, f"do_{action}", None)
        if fn is None:
            raise ApiError("Unknown request.")
        wanted = getattr(fn, "needs", None)
        if wanted is not None:
            mine = set(self.me().get("permissions") or [])
            if not mine:
                raise ApiError("Sign in first.")
            if wanted and not mine & set(wanted):
                raise ApiError("Your role does not allow this.")
            if self.lib is None and action not in NO_FOLDER_NEEDED:
                raise ApiError("Choose the shared CamJr folder first.")
        try:
            return fn(**(args or {}))
        except ERRORS as exc:
            raise ApiError(str(exc)) from exc

    # ------------------------------------------------------------- long jobs, one at a time
    def _start(self, label: str, work) -> dict:
        with self._job_lock:
            if self.job and self.job["running"]:
                raise ApiError(f"Wait for this to finish first: {self.job['label']}.")
            job = self.job = {"label": label, "running": True, "progress": "Starting", "error": "", "done": ""}

        def run():
            try:
                def progress(text):
                    job["progress"] = text
                    self.host.emit("job", dict(job))
                job["done"] = work(progress) or "Done"
            except ERRORS + (ApiError,) as exc:
                job["error"] = str(exc)
            except Exception as exc:  # noqa: BLE001 - say what happened instead of vanishing
                job["error"] = f"Unexpected problem: {exc}"
            finally:
                job["running"] = False
                self.host.emit("job", dict(job))

        self.host.run(run)
        return dict(job)

    def do_job(self):
        return dict(self.job) if self.job else None

    # ------------------------------------------------------------- start screen
    def do_boot(self):
        me = self.me(refresh=True)
        drive_email = self._learn_drive(me) if me else ""
        if self.lib is None or str(self.lib.store.root) != str(Path(self.folder())):
            self._connect()          # the folder may have been set on the app's settings page since we started
        if self.lib:
            self.lib.store.user = self._identity()
            self.lib.store.refresh()
        if self.sync and not self.sync.ever_finished:
            self._sync_wanted.set()
        cur = self.lib.curriculum() if self.lib else {"chapters": [], "objectives": []}
        return {"me": me, "folder": self.folder(), "folder_ok": self.lib is not None, "subjects": library.SUBJECTS,
                "drive": self.uses_drive(), "drive_email": drive_email, "sync": self.sync_state,
                # only a computer with nothing yet waits; one that holds work shows it even if sending has not finished
                "arriving": bool(self.sync and not self.sync.ever_finished and not self.lib.store.all("resource")),
                "chapters": cur["chapters"], "objectives": [{k: o[k] for k in ("lo_code", "lo_text", "subject", "chapter")}
                                                            for o in cur["objectives"]],
                "sessions": library.SESSIONS, "words": {"status": extract.STATUS_WORDS, "mapping": mapping.STATUS_WORDS},
                "job": self.do_job(),
                "maths_test": (self.lib.store.get("config", "maths_test") or {}) if self.lib else {}}

    def do_sign_in(self):
        def work(progress):
            progress("Waiting for you to sign in in the browser")
            email = self.client.sign_in(self.host.open_url)
            self._me = None
            if self.lib:
                self.lib.store.user = email
            return f"Signed in as {email}"
        return self._start("Signing in", work)

    def do_sign_out(self):
        self.client.sign_out()
        self._me = None
        self._remember(me=None)
        return True

    def do_choose_folder(self):
        picked = self.host.choose_folder("Choose the shared CamJr folder (in Google Drive)")
        if not picked:
            return False
        p = Path(picked)
        if p.name != "Studio" and not (p / "records").is_dir():
            p = p / "Studio"
        self._remember(folder=str(p))
        self._connect()
        return True

    # ------------------------------------------------------------- the library
    def _summary(self, r: dict, items: list[dict]) -> dict:
        own = [i for i in items if i.get("origin") != "generated"]
        files = r.get("files") or {}
        checks = extract.open_checks(r)
        return {k: r.get(k) for k in ("id", "type", "origin", "subject", "title", "year", "session", "paper", "variant", "book",
                                      "chapter", "chapter_no", "chapter_name", "assigned", "added_by", "created_at",
                                      "updated_at", "cost_inr", "error", "model")} | {
            "status": extract.document_status(r, items), "items": len(own), "generated": len(items) - len(own),
            "waiting": sum(i.get("status") == "review" for i in own), "doubts": sum(i.get("status") == "doubt" for i in own),
            "checks": [c["text"] for c in checks], "has_qp": bool(files.get("qp")), "has_ms": bool(files.get("ms")),
            "has_insert": bool(files.get("insert"))}

    def _items_by_resource(self) -> dict:
        out: dict = {}
        for i in self.lib.store.all("item"):
            out.setdefault(i["resource"], []).append(i)
        return out

    def _all_summaries(self) -> list[dict]:
        self.lib.store.refresh()
        items = self._items_by_resource()
        return [self._summary(r, items.get(r["id"], [])) for r in self.lib.store.all("resource")]

    @needs()
    def do_resources(self, type: str = "", subject: str = ""):
        out = [r for r in self._all_summaries() if (not type or r["type"] == type) and (not subject or r["subject"] == subject)]
        return sorted(out, key=lambda r: r["created_at"], reverse=True)

    @needs()
    def do_dashboard(self, subject: str = "", type: str = "", status: str = "", assigned: str = "", since: str = ""):
        rows = self.do_resources(type, subject)
        if assigned:
            rows = [r for r in rows if (r["assigned"] or "") == assigned]
        if since:
            rows = [r for r in rows if r["updated_at"][:10] >= since]
        counts = {k: sum(r["status"] == k for r in rows) for k in extract.STATUS_WORDS}
        ids = {r["id"] for r in rows}
        matches = [m for m in self.lib.store.all("mapping") if m.get("resource") in ids and m.get("status") in ("verify", "suggested")]
        lists = {"missing_ms": [r for r in rows if r["type"] == "qp" and not r["has_ms"]],
                 "matches_to_check": [r for r in rows if any(m["resource"] == r["id"] for m in matches)]}
        return {"counts": counts, "rows": [r for r in rows if not status or r["status"] == status],
                "missing_ms": lists["missing_ms"], "matches_to_check": lists["matches_to_check"], "matches": len(matches),
                "clashes": self.do_clashes(), "people": sorted({r["assigned"] for r in rows if r["assigned"]})}

    @needs()
    def do_counts(self):
        """The numbers beside the side menu."""
        rows = self._all_summaries()
        out = {kind: sum(r["type"] == kind for r in rows) for kind in library.TYPES}
        out["review"] = sum(r["status"] == "review_required" for r in rows)
        out["reports"] = len(examiner.all_reports(self.lib))
        return out

    @needs()
    def do_overview(self):
        """Everything at a glance. Only what is on this computer: the screen asks for money and what is live itself."""
        rows = self._all_summaries()
        ids = {r["id"] for r in rows}
        maps = [m for m in self.lib.store.all("mapping") if m.get("resource") in ids]
        topics = notes.overview(self.lib)
        unread = self._unread()
        todo = [t for t in topics if t["state"] != "current"]
        codes = {t["lo_code"] for t in topics}
        pictured = {p["lo"] for p in self.lib.pictures()} & codes
        last = self.lib.store.get("config", "last_run") or {}
        return {
            "files": len(rows), "not_read": len(unread), "read": sum(r["status"] not in ("not_processed", "processing", "failed") for r in rows),
            "to_look": sum(r["status"] == "review_required" for r in rows),
            "matched": sum(bool(m.get("outcomes")) and m.get("status") != "rejected" for m in maps),
            "to_match": sum(m.get("status") in ("verify", "suggested") for m in maps),
            "topics": [{k: t[k] for k in ("lo_code", "subject", "state", "written")} for t in topics],
            "needs": {"clashes": len(self.lib.store.clashes()), "reports": len(self.lib.store.all("report")),
                      "rejected": sum(t["state"] == "failed" for t in topics),
                      "no_ms": sum(r["type"] == "qp" and not r["has_ms"] for r in rows),
                      "matches": sum(m.get("status") in ("verify", "suggested") for m in maps),
                      "held": len(set(self.lib.held_all()) & codes)},
            "visuals": {"pictures": len(pictured), "infographics": len(set(self.lib.infographs()) & codes),
                        "about": len(set(self.lib.abouts()) & codes)},
            "run": {"notes": len(todo), "files": len(unread),
                    "cost": notes.estimate(todo, unread, modelchoice.get(self.lib))["total"] if todo or unread else 0,
                    "last_at": last.get("at", ""), "last": last.get("summary", "")},
            "counts": self.do_counts()}

    @needs()
    def do_gaps(self):
        """What is missing: exam series by series, then everything else that needs plugging."""
        rows = self._all_summaries()
        topics = notes.overview(self.lib)
        codes = {t["lo_code"] for t in topics}
        unread = self._unread()
        by = lambda kind: {s: sum(r["type"] == kind and r["subject"] == s for r in rows) for s in library.SUBJECTS}    # noqa: E731
        return {**dashboard.coverage(self.lib.store.all("resource")),
                "unread": {s: sum(f["subject"] == s for f in unread) for s in library.SUBJECTS},
                "no_ms": sum(r["type"] == "qp" and not r["has_ms"] for r in rows),
                "no_qp": sum(r["type"] == "qp" and not r["has_qp"] for r in rows),
                "textbooks": by("textbook"), "workbooks": by("workbook"),
                "topics": len(topics), "no_notes": sum(not t["written"] for t in topics),
                "no_sheet": len(codes - set(self.lib.infographs())),
                "exam_reports": [f"{r['series']} {r['year']}" for r in examiner.all_reports(self.lib)]}

    @needs()
    def do_clashes(self):
        out = []
        for c in self.lib.store.clashes():
            rec = self.lib.store.get(c["kind"], c["rid"]) or {}
            name = rec.get("title") or rec.get("text", "")[:80] or c["rid"]
            out.append({**c, "name": name})
        return out

    @needs("review", "approve", "prompts_edit", "persona_edit")
    def do_settle(self, kind: str, rid: str, field: str, change: str):
        rec = self.lib.store.get(kind, rid) or {}
        pick = next((c for c in (rec.get("clashes") or {}).get(field, []) if c["id"] == change), None)
        if pick is None:
            raise ApiError("That clash has already been settled.")
        self.lib.store.resolve(kind, rid, field, pick["value"])
        return True

    @needs("upload")
    def do_pick_papers(self):
        files = self.host.choose_files("Choose question papers and their mark schemes", "PDF files (*.pdf)", True)
        return library.pair_files(files)

    @needs("upload")
    def do_add_papers(self, papers: list):
        done, problems, joined = [], [], 0
        for p in papers:
            try:
                r, was_joined = self.lib.add_or_join(p.get("qp", ""), p.get("ms", ""), origin=p.get("origin", "official"),
                                       subject=p.get("subject", ""), year=p.get("year"), session=p.get("session", ""),
                                       paper=p.get("paper", ""), variant=p.get("variant", ""), title=p.get("title", ""),
                                       chapter=p.get("chapter", ""), source_link=p.get("source_link", ""), insert=p.get("insert", ""))
                done.append(r["id"])
                joined += was_joined
            except (library.LibraryError, OSError, ValueError) as exc:
                problems.append(f"{Path(p.get('qp') or p.get('ms') or p.get('insert') or '?').name}: {exc}")
        return {"added": done, "problems": problems, "joined": joined}

    @needs("upload")
    def do_pick_pdf(self):
        files = self.host.choose_files("Choose the PDF", "PDF files (*.pdf)", False)
        if not files:
            return None
        name = Path(files[0]).stem
        m = re.match(r"\D*?(\d{1,2})[ _.-]+(.*)", name)
        return {"path": files[0], "name": Path(files[0]).name, "chapter_no": str(int(m[1])) if m else "",
                "chapter_name": re.sub(r"[_]+", " ", m[2]).strip() if m else name}

    @needs("upload")
    def do_add_chapter(self, path: str, kind: str, subject: str, book: str, chapter_no: str, chapter_name: str, chapter: str = ""):
        return self.lib.add_chapter(path, kind=kind, subject=subject, book=book, chapter_no=chapter_no,
                                    chapter_name=chapter_name, chapter=chapter)["id"]

    @needs("upload")
    def do_join_candidates(self, rid: str):
        return self.lib.join_candidates(rid)

    @needs("upload")
    def do_join_papers(self, rid: str, other: str):
        self.lib.join_papers(rid, other)
        return True

    @needs("upload")
    def do_add_qp(self, rid: str):
        files = self.host.choose_files("Choose the question paper", "PDF files (*.pdf)", False)
        if files:
            self.lib.add_side(rid, "qp", files[0])
        return bool(files)

    @needs("upload")
    def do_add_ms(self, rid: str):
        files = self.host.choose_files("Choose the mark scheme", "PDF files (*.pdf)", False)
        if files:
            self.lib.add_mark_scheme(rid, files[0])
        return bool(files)

    @needs("upload")
    def do_add_insert(self, rid: str):
        files = self.host.choose_files("Choose the insert (the reading texts)", "PDF files (*.pdf)", False)
        if files:
            self.lib.add_side(rid, "insert", files[0])
        return bool(files)

    @needs("upload")
    def do_edit_details(self, rid: str, changes: dict):
        before = self.lib.require(rid)["subject"]
        r = self.lib.edit_details(rid, changes)
        return {"title": r["title"], "subject_changed": before != r["subject"]}

    @needs("upload")
    def do_remove(self, rid: str, reason: str = ""):
        self.lib.remove(rid, reason)
        return True

    @needs("upload", "review", "approve")
    def do_assign(self, rid: str, email: str = ""):
        self.lib.require(rid)
        self.lib.store.write("resource", rid, {"assigned": email.strip().lower()}, action="assigned")
        return True

    @needs()
    def do_resource(self, rid: str):
        self.lib.store.refresh()
        r = self.lib.require(rid)
        items = extract.items_of(self.lib, rid)
        for i in items:
            i["mapping"] = mapping.of(self.lib, i["id"])
        files = {k: {"name": f["name"], "pages": f["pages"]} for k, f in (r.get("files") or {}).items() if f}
        return {**self._summary(r, items), "origin": r.get("origin"), "files": files, "items": items, "total_marks": r.get("total_marks") or r.get("read_total"),
                "checks": extract.open_checks(r), "source_link": r.get("source_link", ""),
                "history": self.lib.store.history("resource", rid)[-40:]}

    @needs()
    def do_page(self, rid: str, role: str, page: int):
        f = (self.lib.require(rid).get("files") or {}).get(role)
        if not f:
            raise ApiError("There is no such file.")
        return self.host.page_image(self.lib.path(f["path"]), int(page))

    @needs()
    def do_item_history(self, iid: str):
        return self.lib.store.history("item", iid)

    @needs("process")
    def do_process(self, rids: list, model: str = ""):
        titles = {rid: self.lib.require(rid)["title"] for rid in rids}

        def work(progress):
            failed = []
            for n, rid in enumerate(rids, start=1):
                head = f"{n} of {len(rids)}: " if len(rids) > 1 else ""
                try:
                    extract.process(self.lib, rid, self._ai(), self.host.render, self.host.page_texts, model=model or None,
                                    progress=lambda t: progress(head + t))
                    mapping.suggest(self.lib, rid, self._ai(), progress=lambda t: progress(head + t))
                except PremiumError as exc:
                    if exc.code in ("cap_reached", "offline", "studio_signed_out", "not_a_member"):
                        raise
                    failed.append(f"{titles[rid]}: {exc}")
                except ERRORS as exc:
                    failed.append(f"{titles[rid]}: {exc}")
            if failed:
                raise ApiError("; ".join(failed[:5]))
            return "Read. Check anything flagged."
        return self._start("Reading " + (next(iter(titles.values())) if len(rids) == 1 else f"{len(rids)} files"), work)

    @needs("process")
    def do_match(self, rid: str):
        r = self.lib.require(rid)

        def work(progress):
            got = mapping.suggest(self.lib, rid, self._ai(), progress=progress)
            return f"{got['mapped']} matched, {got['check']} to check"
        return self._start(f"Matching {r['title']}", work)

    @needs("process")
    def do_generate(self, rid: str, count: int = 8):
        r = self.lib.require(rid)
        return self._start(f"Drafting questions for {r['title']}",
                           lambda progress: f"{extract.generate(self.lib, rid, self._ai(), max(1, min(20, int(count))))} drafts to check")

    # ------------------------------------------------------------- examiner reports
    def _report_cost(self, lib_report: dict, unread: list[dict]) -> float:
        """Rupees, roughly: about 700 tokens of report a page, plus the syllabus list and the paper."""
        choice = modelchoice.get(self.lib)
        return round(sum(modelchoice.rupees(choice, "exam_report", p["subject"], 700 * (p["last"] - p["first"] + 1) + 6000, 4000)
                         for p in unread), 1)

    @needs()
    def do_exam_reports(self):
        self.lib.store.refresh()
        linked = {m["id"]: notes._linked(m) for m in self.lib.store.all("mapping")}
        points = examiner.placed(self.lib, lambda iid: linked.get(iid, set()))
        out = []
        for r in examiner.all_reports(self.lib):
            read = {(x["subject"], x["paper"]): x for x in examiner.readings(self.lib, r["id"])}
            parts, unread = [], []
            for p in r["parts"]:
                got = read.get((p["subject"], p["paper"]))
                if not got:
                    unread.append(p)
                held = bool(examiner.paper_items(self.lib, r, p["subject"], p["paper"]))
                parts.append({"subject": p["subject"], "paper": p["paper"], "pages": f"{p['first']}-{p['last']}",
                              "questions": len(p["questions"]), "has_paper": held, "read": bool(got),
                              "points": len(got["points"]) if got else 0, "wide": got["wide"] if got else [],
                              "stale": bool(got) and held and not got["with_paper"]})
            mine = [{k: p[k] for k in ("subject", "paper", "q", "codes", "mistakes", "full_marks", "how", "page")}
                    for p in points if p["report"] == r["id"]]
            out.append({"id": r["id"], "title": examiner.title(r), "file": r["files"]["report"]["name"], "parts": parts,
                        "skipped": r["skipped"], "unread": len(unread), "cost": self._report_cost(r, unread or r["parts"]),
                        "points": mine, "unplaced": sum(not p["codes"] for p in mine)})
        return out

    @needs("upload")
    def do_pick_exam_report(self):
        files = self.host.choose_files("Choose the end of series report", "PDF files (*.pdf)", False)
        if not files:
            return None
        first = (self.host.page_texts(Path(files[0])) or [""])[0]
        return {"path": files[0], "name": Path(files[0]).name, **examiner.guess_series(Path(files[0]).name, first),
                "choices": list(examiner.SERIES)}

    @needs("upload")
    def do_add_exam_report(self, path: str, series: str, year: str):
        r = examiner.add(self.lib, path, series, str(year).strip(), self.host.page_texts(Path(path)))
        return {"id": r["id"], "title": examiner.title(r), "parts": len(r["parts"])}

    @needs("process")
    def do_read_exam_report(self, rid: str, again: bool = False):
        r = examiner.require(self.lib, rid)

        def work(progress):
            try:
                got = examiner.read(self.lib, rid, self._ai(), self.host.page_texts, progress=progress, again=again)
            except PremiumError as exc:
                if exc.code == "bad_task":
                    raise ApiError("The server has not been updated for examiner reports yet. Run “Deploy credits server”, then try again.") from exc
                raise
            if got["failed"]:
                raise ApiError(f"{got['read']} paper(s) read. " + "; ".join(got["failed"][:3]))
            return f"{got['read']} paper(s) read, {got['points']} questions kept. Run Updates to put them into the lesson notes."
        return self._start(f"Reading {examiner.title(r)}", work)

    @needs("upload")
    def do_remove_exam_report(self, rid: str):
        examiner.remove(self.lib, rid)
        return True

    # ------------------------------------------------------------- blueprints for Generate QP
    @needs()
    def do_blueprints(self):
        self.lib.store.refresh()
        out = blueprints.screen(self.lib)
        choice = modelchoice.get(self.lib)
        out["models"], out["model"] = modelchoice.MODELS, modelchoice.of(choice, "blueprint").get("model") or ""
        live, why = self._live()
        have = (live or {}).get("blueprints")
        now_ = have["body"]["blueprints"] if have else []
        ready = blueprints.to_publish(self.lib)["blueprints"]
        out["offline"] = why or ("" if "blueprints" in (live or {}) else "The server has not been updated yet. Run “Deploy credits server”, then try again.")
        out["live"] = [b["key"] for b in now_]
        out["changed"] = ready != now_
        return out

    def _send_blueprints(self) -> None:
        live = self._require_live()
        if "blueprints" not in live:
            raise ApiError("The server has not been updated yet. Run “Deploy credits server”, then press Send to students.")
        self.client.publish_part("blueprints", blueprints.to_publish(self.lib))

    @needs("process")
    def do_build_blueprint(self, key: str):
        if key not in blueprints.PAPERS:
            raise ApiError("Choose a paper.")

        def work(progress):
            def split(rid):
                extract.process(self.lib, rid, self._ai(), self.host.render, self.host.page_texts, progress=progress)
            try:
                bp = blueprints.build(self.lib, key, self._ai(), split, progress)
            except PremiumError as exc:
                if exc.code == "bad_task":
                    raise ApiError("The server has not been updated for blueprints yet. Run “Deploy credits server”, then try again.") from exc
                raise
            head = f"Blueprint built from {len(bp['papers'])} paper(s)."
            if not bp["test"]["ok"]:
                return f"{head} A held-back paper was {bp['test']['worst']} marks away from it, so it was not sent to students. Look at the grid first."
            if "publish" not in ((self.me() or {}).get("permissions") or []):
                return head
            try:
                self._send_blueprints()
            except (ApiError, PremiumError) as exc:
                return f"{head} It could not be sent to students yet: {exc}"
            return f"{head} Students have it."
        return self._start("Building the blueprint", work)

    @needs("publish")
    def do_publish_blueprints(self):
        if not blueprints.to_publish(self.lib)["blueprints"]:
            raise ApiError("Build a blueprint first.")

        def work(progress):
            progress("Sending")
            self._send_blueprints()
            return "Students have the blueprints."
        return self._start("Sending blueprints", work)

    @needs("approve")
    def do_save_blueprint_cell(self, key: str, strand: str, level: str, marks):
        blueprints.set_cell(self.lib, str(key), str(strand), str(level), marks)
        return True

    @needs("approve")
    def do_reset_blueprint(self, key: str):
        blueprints.reset(self.lib, str(key))
        return True

    @needs("approve")
    def do_save_blueprint_credits(self, key: str, credits):
        blueprints.set_credits(self.lib, str(key), credits)
        return True

    @needs("settings")
    def do_save_blueprint_model(self, model: str):
        jobs = modelchoice.get(self.lib)
        jobs["blueprint"] = modelchoice.of(jobs, "blueprint") | {"model": str(model)}
        modelchoice.save(self.lib, jobs)
        return True

    # ------------------------------------------------------------- Mark Hunter
    @needs()
    def do_markhunter(self):
        self.lib.store.refresh()
        out = markhunter.screen(self.lib)
        live, why = self._live()
        parts = markhunter.to_publish(self.lib)
        out["offline"] = why or ("" if "markhunter_math" in (live or {}) else "The server has not been updated yet. Run “Deploy credits server”, then try again.")
        now_ = {k: ((live or {}).get(k) or {}).get("body") or {"topics": {}} for k in parts}
        out["live"] = sum(len(b["topics"]) for b in now_.values())
        out["changed"] = parts != now_
        return out

    @needs("process")
    def do_make_markhunter(self):
        codes = markhunter.screen(self.lib)["next"]
        if not codes:
            raise ApiError("No topic is waiting. A topic needs question papers with mark schemes that are matched to it.")

        def work(progress):
            got = markhunter.make(self.lib, codes, self._ai(), progress)
            out = f"Answers made for {got['made']} topic(s)."
            if got["empty"]:
                out += f" {got['empty']} topic(s) had too few questions that passed the check."
            return out + (" Press Send to students when you are happy with them." if got["made"] else "")
        return self._start("Making answers to mark", work)

    @needs("approve")
    def do_remove_markhunter(self, code: str):
        markhunter.remove(self.lib, str(code))
        return True

    @needs("publish")
    def do_publish_markhunter(self):
        if not markhunter.banks(self.lib):
            raise ApiError("Make some answers first.")

        def work(progress):
            live = self._require_live()
            if "markhunter_math" not in live:
                raise ApiError("The server has not been updated yet. Run “Deploy credits server”, then try again.")
            for part, body in markhunter.to_publish(self.lib).items():
                progress("Sending")
                self.client.publish_part(part, body)
            return "Students have the Mark Hunter answers."
        return self._start("Sending Mark Hunter", work)

    # ------------------------------------------------------------- villain cards
    @needs()
    def do_villains(self):
        self.lib.store.refresh()
        out = villains.screen(self.lib)
        choice = modelchoice.get(self.lib)
        out["models"], out["model"] = modelchoice.MODELS, modelchoice.of(choice, "villain").get("model") or ""
        out["find_cost"] = round(sum(modelchoice.rupees(choice, "villain", "", 75 * n + 600, 45 * n + 1500)
                                     for n in out["mistakes"].values()), 1)
        waiting = sum(v["status"] == "kept" and not v["card"] for v in out["villains"])
        out["write_cost"] = round(modelchoice.rupees(choice, "villain", "", 350 * waiting + 500, 220 * waiting), 1)
        return out

    def _villain_job(self, label: str, run, say):
        def work(progress):
            try:
                got = run(progress)
            except PremiumError as exc:
                if exc.code == "bad_task":
                    raise ApiError("The server has not been updated for villain cards yet. Run “Deploy credits server”, then try again.") from exc
                raise
            if got["failed"]:
                raise ApiError(f"{say(got)} " + "; ".join(got["failed"][:3]))
            return say(got)
        return self._start(label, work)

    @needs("process")
    def do_find_villains(self):
        return self._villain_job("Finding traps", lambda p: villains.find(self.lib, self._ai(), progress=p),
                                 lambda got: f"{got['new']} new villain(s).")

    @needs("process")
    def do_write_villain_cards(self):
        return self._villain_job("Writing villain cards", lambda p: villains.write_cards(self.lib, self._ai(), progress=p),
                                 lambda got: f"{got['written']} card(s) written and approved.")

    @needs("approve")
    def do_decide_villain(self, vid: str, status: str):
        villains.decide(self.lib, vid, status)
        return True

    @needs()
    def do_villain_art(self, vid: str):
        out = {}
        for kind, name in (villains.require(self.lib, vid).get("art") or {}).items():
            path = self.lib.path(name)
            if path and path.exists():
                out[kind] = self.host.data_url(path)
        return out

    @needs("upload")
    def do_paste_villain_art(self, vid: str, kind: str):
        data = self.host.clipboard_infograph()
        if not data:
            raise ApiError("There is no picture on the clipboard. Copy the picture first.")
        villains.set_art(self.lib, vid, kind, data)
        return True

    @needs("upload")
    def do_add_villain_art(self, vid: str, kind: str):
        files = self.host.choose_files("Choose the villain's picture", "Pictures (*.png *.jpg *.jpeg *.webp *.bmp)", False)
        if not files:
            return None
        villains.set_art(self.lib, vid, kind, self.host.infograph_jpeg(files[0]))
        return True

    @needs("upload")
    def do_remove_villain_art(self, vid: str, kind: str):
        villains.remove_art(self.lib, vid, kind)
        return True

    @needs("upload")
    def do_copy_villain_batch(self, fresh: bool = False):
        self.host.copy_text(villains.batch_prompt(villains.batch(self.lib, bool(fresh))))
        return True

    @needs("upload")
    def do_paste_villain_sheet(self, sheet: int):
        cells = self.host.clipboard_sheet()
        if not cells:
            raise ApiError("There is no picture on the clipboard. In ChatGPT, copy the sheet first.")
        return villains.set_sheet(self.lib, int(sheet), cells)

    @needs("upload")
    def do_add_villain_sheet(self, sheet: int):
        files = self.host.choose_files("Choose the character sheet", "Pictures (*.png *.jpg *.jpeg *.webp *.bmp)", False)
        if not files:
            return None
        return villains.set_sheet(self.lib, int(sheet), self.host.sheet_jpegs(files[0]))

    @needs("approve")
    def do_save_villain_game(self, vid: str, game: str):
        villains.set_game(self.lib, vid, str(game))
        return True

    @needs("process")
    def do_pick_villain_games(self):
        return self._villain_job("Choosing a game for each villain", lambda p: villains.pick_games(self.lib, self._ai(), progress=p), lambda got: f"Game chosen for {got['done']} villain(s).")

    @needs()
    def do_villains_status(self):
        found = villains.to_publish(self.lib)
        live, why = self._live()
        have = (live or {}).get("villains")
        now_ = have["body"]["villains"] if have else []
        return {"offline": why, "ready": len(found["index"]["villains"]), "live": len(now_),
                "changed": found["index"]["villains"] != now_}

    @needs("publish")
    def do_publish_villains(self):
        found = villains.to_publish(self.lib)
        if not found["index"]["villains"]:
            raise ApiError("No villain is ready yet. A villain needs a card and its pictures.")
        live = self._require_live()
        if "villains" not in live:
            raise ApiError("The server has not been updated yet. Run “Deploy credits server”, then try again.")
        held = set(live.get("picture_files") or [])
        send = {pid: path for pid, path in found["files"].items() if pid not in held}

        def work(progress):
            self.client.publish_villains(found["index"], send, progress)
            return f"Published {len(found['index']['villains'])} villain(s) to students ({len(send)} new picture(s) sent)"
        return self._start("Publishing villains", work)

    @needs("settings")
    def do_save_villain_model(self, model: str):
        jobs = modelchoice.get(self.lib)
        jobs["villain"] = modelchoice.of(jobs, "villain") | {"model": str(model)}
        modelchoice.save(self.lib, jobs)
        return True

    @needs("approve")
    def do_save_villain_card(self, vid: str, card: dict):
        villains.save_card(self.lib, vid, card)
        return True

    @needs("approve")
    def do_save_villain_bands(self, rare: str, legendary: str):
        return villains.save_bands(self.lib, rare, legendary)

    # ------------------------------------------------------------- updates: what changed, what it costs, run
    def _ai(self):
        return modelchoice.chosen_ai(self.client.ai, modelchoice.get(self.lib))

    def _page_picture(self, path, page: int) -> str:
        return (self.host.page_image(path, page) or {}).get("image", "") if hasattr(self.host, "page_image") else ""

    def _unread(self) -> list[dict]:
        """Files that are new, have changed, or could not be read."""
        out = []
        items = self._items_by_resource()
        for r in self.lib.store.all("resource"):
            status = extract.document_status(r, items.get(r["id"], []))
            why = {"not_processed": "New", "failed": "Reading failed"}.get(status) or ("Changed" if r.get("state") == "changed" else "")
            if why:
                out.append({"rid": r["id"], "title": r["title"], "subject": r["subject"], "type": r["type"], "why": why,
                            "pages": sum((f or {}).get("pages") or 0 for f in (r.get("files") or {}).values())})
        return sorted(out, key=lambda x: (x["subject"], x["type"], x["title"]))

    def _fetch_reports(self) -> None:
        """What learners reported as wrong, copied into the library. No AI, no cost."""
        try:
            got = self.client.reports()
        except (PremiumError, AttributeError):
            return                                   # offline, or a server not updated yet
        have = {r["id"] for r in self.lib.store.all("report", include_deleted=True)}
        with self.lib.store.batch():
            for r in got:
                rid = f"P{r.get('id')}"
                if rid not in have:
                    self.lib.store.write("report", rid, {k: r.get(k) for k in ("at", "lo_code", "subject", "question", "said")},
                                         action="reported by a learner")

    @needs("process")
    def do_updates(self):
        self.lib.store.refresh()
        self._fetch_reports()
        try:
            usage = self.client.studio_usage(0)
        except (PremiumError, AttributeError):
            usage = {}
        reports = sorted(self.lib.store.all("report"), key=lambda r: str(r.get("at")), reverse=True)
        return {"files": self._unread(), "rows": notes.overview(self.lib), "ai": modelchoice.screen(self.lib),
                "spent": usage.get("spent_inr"), "cap": usage.get("cap_inr"), "reports": reports[:50],
                "maths_test": self.lib.store.get("config", "maths_test") or {}, "last_run": self.lib.store.get("config", "last_run") or {},
                "job": dict(self.job) if self.job and "items" in self.job else None}

    @needs("process")
    def do_estimate(self, rids: list, los: list):
        rows = [r for r in notes.overview(self.lib) if r["lo_code"] in set(los)]
        files = [f for f in self._unread() if f["rid"] in set(rids)]
        return notes.estimate(rows, files, modelchoice.get(self.lib))

    @needs("process", "settings")
    def do_save_ai_choice(self, jobs: dict):
        modelchoice.save(self.lib, jobs)
        return True

    @needs("process")
    def do_run_updates(self, rids: list, los: list):
        """Nothing is sent to the AI until this is pressed. Notes reach learners only when the owner publishes.

        Every file and objective gets a line saying what happened to it; the last run is kept so it can be read later."""
        titles = {rid: self.lib.require(rid)["title"] for rid in rids}
        if not rids and not los:
            raise ApiError("Tick what you want to run.")
        names = {o["lo_code"]: o["lo_text"] for o in self.lib.curriculum()["objectives"]}
        items = [{"id": rid, "kind": "file", "name": titles[rid], "state": "waiting", "why": ""} for rid in rids]
        items += [{"id": code, "kind": "notes", "name": f"{code} {names.get(code, '')}"[:140], "state": "waiting", "why": ""}
                  for code in los]
        stop = ("cap_reached", "offline", "studio_signed_out", "not_a_member")

        def work(progress):
            job = self.job
            job["items"] = items
            ai, stopped = self._ai(), ""
            for n, item in enumerate(items, start=1):
                key = item["id"]
                head = f"{n} of {len(items)}: "
                job["at"] = n - 1
                item["state"] = "working"
                progress(head + key if item["kind"] == "notes" else head + "reading " + item["name"])
                try:
                    if item["kind"] == "file":
                        extract.process(self.lib, key, ai, self.host.render, self.host.page_texts, progress=lambda t: progress(head + t))
                        mapping.suggest(self.lib, key, ai, progress=lambda t: progress(head + t))
                        item["state"] = "done"
                        continue
                    had = bool(notes.text_of(self.lib, key))
                    got = notes.write(self.lib, key, ai, page_picture=self._page_picture, progress=lambda t: progress(head + t))
                    if got["ok"]:
                        item["state"] = "done"
                    else:
                        item["state"] = "rejected"
                        item["why"] = ("The checking AI found: " + " ".join(got["problems"]) +
                                       (" The older notes are kept." if had else " Nothing was saved."))[:700]
                except PremiumError as exc:
                    if exc.code == "bad_task":
                        stopped = "The server has not been updated for lesson notes yet. Run “Deploy credits server”, then try again."
                    elif _KEY_LIMIT.search(str(exc)):
                        stopped = ("Your OpenRouter key has reached its limit. Raise it at openrouter.ai, under Keys, then press "
                                   "Run again. Lessons use the same key, so they stop too.")
                    elif exc.code in stop:
                        stopped = str(exc)
                    item["state"], item["why"] = "failed", stopped or str(exc)[:400]
                    if stopped:
                        break
                except ERRORS as exc:
                    item["state"], item["why"] = "failed", str(exc)[:400]
                except Exception as exc:  # noqa: BLE001 - one bad item must not lose the report of the rest
                    item["state"], item["why"] = "failed", f"Unexpected problem: {exc}"[:400]
            for item in items:
                if item["state"] in ("waiting", "working"):
                    item["state"], item["why"] = "skipped", "Not tried: the run stopped before it."
            job["at"] = len(items)
            count = lambda kind, state: sum(1 for i in items if i["kind"] == kind and i["state"] == state)      # noqa: E731
            bits = [f"{count('notes', 'done')} set(s) of notes written"]
            if rids:
                bits.insert(0, f"{count('file', 'done')} file(s) read")
            for state, words in (("rejected", "rejected by the check"), ("failed", "failed"), ("skipped", "not tried")):
                got = sum(1 for i in items if i["state"] == state)
                if got:
                    bits.append(f"{got} {words}")
            summary = ", ".join(bits) + "."
            self.lib.store.write("config", "last_run", {"at": now(), "items": items, "summary": summary, "stopped": stopped},
                                 action="AI run", note=summary)
            if stopped:
                raise ApiError(f"Stopped. {stopped} So far: {summary}")
            return summary
        return self._start("Running the AI", work)

    @needs()
    def do_notes(self, lo_code: str):
        o = instructions.objective_of(self.lib, lo_code)
        found = notes.sources(self.lib, o)
        have = notes.get(self.lib, lo_code) or {}
        return {"text": have.get("text", ""), "version": have.get("version"), "built_at": have.get("built_at"),
                "model": have.get("model", ""), "cost_inr": have.get("cost_inr", 0), "failed": have.get("failed"),
                "versions": [{k: v[k] for k in ("n", "at", "by", "model")} for v in have.get("versions") or []],
                "built_from": [{"title": s["title"], "type": s["type"]} for s in notes.fingerprint(found).values()],
                **notes.changes(self.lib, o, found)}

    @needs("prompts_edit")
    def do_restore_notes(self, lo_code: str, n: int):
        notes.restore(self.lib, lo_code, int(n))
        return True

    @needs("process", "settings")
    def do_run_maths_test(self):
        """Studio draws a sheet with known maths and checks what the reading model copies from it."""
        if not hasattr(self.host, "maths_sheet"):
            raise ApiError("The test sheet can only be drawn in the Studio window.")
        picture = self.host.maths_sheet(mathstest.sheet_html())          # drawn on the window's thread
        choice = modelchoice.of(modelchoice.get(self.lib), "extract", "MATH")

        def work(progress):
            progress("Reading the test sheet")
            got = mathstest.run(self._ai(), picture, choice.get("model") or None)
            note = "" if got["passed"] else f"Lines read wrongly: {', '.join(map(str, got['wrong']))}"
            self.lib.store.write("config", "maths_test", {"passed": got["passed"], "model": got["model"][:100], "note": note,
                                                          "by": "automatic"}, action="maths test", note=note)
            if not got["passed"]:
                return f"Not passed. {note}. Choose Sonnet for reading Maths."
            return "Passed: every line was read correctly."
        return self._start("Maths test", work)

    # ------------------------------------------------------------- review
    @needs("review", "approve")
    def do_save_item(self, iid: str, changes: dict, approve: bool = False, note: str = ""):
        if approve and "approve" not in self.me()["permissions"]:
            raise ApiError("Your role can correct but not approve.")
        return extract.edit_item(self.lib, iid, changes, approve=approve, note=note)

    @needs("approve", "review")
    def do_item_status(self, iid: str, status: str, note: str = ""):
        if status == "approved" and "approve" not in self.me()["permissions"]:
            raise ApiError("Your role can review but not approve.")
        return extract.set_item_status(self.lib, iid, status, note)

    @needs("approve")
    def do_approve_document(self, rid: str, note: str = ""):
        return extract.approve_document(self.lib, rid, note)["verdict"]

    @needs("review", "approve")
    def do_set_total(self, rid: str, total):
        extract.set_total(self.lib, rid, total)
        return True

    @needs("approve")
    def do_dismiss_check(self, rid: str, code: str, note: str = ""):
        extract.dismiss_check(self.lib, rid, code, note)
        return True

    @needs("map")
    def do_map(self, iid: str, action: str, outcomes: list | None = None, reason: str = ""):
        return mapping.decide(self.lib, iid, action, outcomes, reason)

    # ------------------------------------------------------------- pictures for each learning objective
    @needs()
    def do_pictures(self, lo: str = ""):
        counts: dict = {}
        for p in self.lib.pictures():
            counts[p["lo"]] = counts.get(p["lo"], 0) + 1
        shown = []
        for p in self.lib.pictures(lo) if lo else []:
            path = self.lib.path(p["file"])
            shown.append({"id": p["id"], "alt": p.get("alt", ""), "image": self.host.data_url(path) if path.exists() else ""})
        return {"counts": counts, "pictures": shown, "about": self.lib.about(lo) if lo else "", "written": sorted(self.lib.abouts()),
                "with_infograph": sorted(self.lib.infographs()), "infograph": self._infograph_shown(lo),
                "mindmap": mindmaps.shown(self.lib, lo) if lo else [], "held": self._held_shown(lo)}

    def _held_shown(self, lo: str):
        r = self.lib.held(lo) if lo else None
        path = self.lib.path(r["file"]) if r else None
        return {"image": self.host.data_url(path), "problems": r.get("problems") or []} if path and path.exists() else None

    def _infograph_shown(self, lo: str):
        r = self.lib.infograph(lo) if lo else None
        path = self.lib.path(r["file"]) if r else None
        return {"image": self.host.data_url(path)} if path and path.exists() else None

    def _objective(self, lo: str):
        cur = self.lib.curriculum()
        o = next((x for x in cur["objectives"] if x["lo_code"] == lo), None)
        if not o:
            raise ApiError("Choose a learning objective first.")
        chapter = next((c["name"] for c in cur["chapters"] if c["key"] == o["chapter"]), o["chapter"])
        return o, chapter

    @needs()
    def do_infograph_prompt(self, lo: str):
        o, chapter = self._objective(lo)
        found = infograph.sources(self.lib, lo, o["subject"], o["chapter"], chapter)
        if not found["items"]:
            return {"text": None, "reason": found["reason"], "sources": []}
        text = infograph.build(o, chapter, library.SUBJECTS.get(o["subject"], o["subject"]), infograph.source_text(found["items"]))
        return {"text": text, "reason": "", "sources": [f"{r['title']}" + (f", page {i['page']}" if i.get("page") else "") for r, i in found["items"]][:12],
                "count": len(found["items"])}

    @needs("upload")
    def do_copy_infograph_prompt(self, lo: str):
        brief = self.do_infograph_prompt(lo)
        if not brief["text"]:
            raise ApiError(brief["reason"])
        self.host.copy_text(brief["text"])
        return True

    @needs("upload")
    def do_add_infograph(self, lo: str):
        files = self.host.choose_files("Choose the infographic", "Pictures (*.png *.jpg *.jpeg *.webp *.bmp)", False)
        if not files:
            return None
        self.lib.add_infograph(lo, self.host.infograph_jpeg(files[0]))
        self.lib.discard_held(lo)
        return True

    @needs("upload")
    def do_paste_infograph(self, lo: str):
        data = self.host.clipboard_infograph()
        if not data:
            raise ApiError("There is no picture on the clipboard. Copy the infographic first.")
        self.lib.add_infograph(lo, data)
        self.lib.discard_held(lo)
        return True

    @needs("upload")
    def do_remove_infograph(self, lo: str):
        self.lib.remove_infograph(lo)
        return True

    # -- optional: let Studio make the sheets. Upload, paste and copy brief above stay as they were.
    @needs("process", "upload")
    def do_quickref_plan(self, subject: str):
        plan = quickref.missing(self.lib, subject)
        return plan | {"held": self.lib.held_all(), "models": [[m, n] for m, n, _ in quickref.MODELS],
                       "cost": {m: quickref.estimate(1, m) for m, _, _ in quickref.MODELS},
                       "last": self.lib.store.get("config", "last_sheets") or {}}

    @needs("process", "upload")
    def do_make_quickrefs(self, los: list, model: str = ""):
        """Only what is ticked (or the one open topic) is sent. A sheet is replaced only when its own topic is asked for."""
        if not los:
            raise ApiError("Tick the topics you want sheets for.")
        model = model if model in {m for m, _, _ in quickref.MODELS} else quickref.DEFAULT

        def work(progress):
            ai, made, held, failed, stopped = self._ai(), 0, 0, [], ""
            for n, lo in enumerate(los, start=1):
                progress(f"{n} of {len(los)}: {lo}")
                try:
                    if quickref.make(self.lib, lo, ai, self.host.infograph_from_url, model):
                        held += 1
                    else:
                        made += 1
                    quickref.words(self.lib, lo, ai)
                except PremiumError as exc:
                    if exc.code == "bad_task":
                        stopped = "The server has not been updated for this yet. Run “Deploy credits server”, then try again."
                    elif _KEY_LIMIT.search(str(exc)):
                        stopped = "Your OpenRouter key has reached its limit. Raise it at openrouter.ai, under Keys."
                    elif exc.code in ("cap_reached", "offline", "studio_signed_out", "not_a_member"):
                        stopped = str(exc)
                    failed.append(f"{lo}: {stopped or exc}"[:300])
                    if stopped:
                        break
                except ERRORS as exc:
                    failed.append(f"{lo}: {exc}"[:300])
                except Exception as exc:  # noqa: BLE001 - one bad topic must not stop the rest
                    failed.append(f"{lo}: unexpected problem: {exc}"[:300])
            summary = f"{made} sheet(s) made, {held} held for a look, {len(failed)} failed."
            self.lib.store.write("config", "last_sheets", {"at": now(), "summary": summary, "failed": failed[:40]},
                                 action="AI run", note=summary)
            if stopped:
                raise ApiError(f"Stopped. {stopped} So far: {summary}")
            return summary
        return self._start("Making quick reference sheets", work)

    # -- mind maps for the learner's curriculum map, made from the lesson notes (0.60.0)
    @needs("process", "upload")
    def do_mindmap_plan(self):
        return mindmaps.plan(self.lib)

    @needs("process", "upload")
    def do_make_mindmaps(self, los: list | None = None):
        """With no list: every topic that has notes and no up-to-date mind map. With a list: those topics, again."""
        los = list(los or mindmaps.plan(self.lib)["ready"])
        if not los:
            raise ApiError("Every topic with lesson notes already has its mind map.")

        def work(progress):
            ai, made, failed, stopped = self._ai(), 0, [], ""
            for n, lo in enumerate(los, start=1):
                progress(f"{n} of {len(los)}: {lo}")
                try:
                    mindmaps.make(self.lib, lo, ai)
                    made += 1
                except PremiumError as exc:
                    if _KEY_LIMIT.search(str(exc)):
                        stopped = "Your OpenRouter key has reached its limit. Raise it at openrouter.ai, under Keys."
                    elif exc.code in ("cap_reached", "offline", "studio_signed_out", "not_a_member", "bad_task"):
                        stopped = str(exc)
                    failed.append(f"{lo}: {stopped or exc}"[:300])
                    if stopped:
                        break
                except ERRORS as exc:
                    failed.append(f"{lo}: {exc}"[:300])
                except Exception as exc:  # noqa: BLE001 - one bad topic must not stop the rest
                    failed.append(f"{lo}: unexpected problem: {exc}"[:300])
            summary = f"{made} mind map(s) made, {len(failed)} failed."
            self.lib.store.write("config", "last_mindmaps", {"at": now(), "summary": summary, "failed": failed[:40]},
                                 action="AI run", note=summary)
            if stopped:
                raise ApiError(f"Stopped. {stopped} So far: {summary}")
            return summary
        return self._start("Making mind maps", work)

    @needs("upload")
    def do_remove_mindmap(self, lo: str):
        mindmaps.remove(self.lib, lo)
        return True

    @needs("upload")
    def do_accept_held(self, lo: str):
        r = self.lib.held(lo)
        path = self.lib.path(r["file"]) if r else None
        if not path or not path.exists():
            raise ApiError("There is no held sheet for this topic on this computer.")
        self.lib.add_infograph(lo, path.read_bytes(), made="ai")
        self.lib.discard_held(lo)
        return True

    @needs("upload")
    def do_discard_held(self, lo: str):
        self.lib.discard_held(lo)
        return True

    @needs("upload")
    def do_save_about(self, lo: str, text: str = ""):
        self.lib.set_about(lo, text)
        return True

    def _picture_brief(self, lo: str, angle: int) -> str:
        cur = self.lib.curriculum()
        o = next((x for x in cur["objectives"] if x["lo_code"] == lo), None)
        if not o:
            raise ApiError("Choose a learning objective first.")
        chapter = next((c["name"] for c in cur["chapters"] if c["key"] == o["chapter"]), o["chapter"])
        return picprompt.build(o, chapter, library.SUBJECTS.get(o["subject"], o["subject"]), angle)

    @needs("upload")
    def do_copy_words_prompt(self, lo: str):
        cur = self.lib.curriculum()
        o = next((x for x in cur["objectives"] if x["lo_code"] == lo), None)
        if not o:
            raise ApiError("Choose a learning objective first.")
        chapter = next((c["name"] for c in cur["chapters"] if c["key"] == o["chapter"]), o["chapter"])
        self.host.copy_text(picprompt.build_words(o, chapter, library.SUBJECTS.get(o["subject"], o["subject"])))
        return True

    @needs()
    def do_picture_prompt(self, lo: str, angle: int = 0):
        n = picprompt.count()
        angle = int(angle) % n
        return {"text": self._picture_brief(lo, angle), "angle": angle, "angles": n, "way": picprompt.ANGLES[angle][0]}

    @needs("upload")
    def do_copy_picture_prompt(self, lo: str, angle: int = 0):
        self.host.copy_text(self._picture_brief(lo, int(angle) % picprompt.count()))
        return True

    @needs("upload")
    def do_add_pictures(self, lo: str, alt: str = ""):
        files = self.host.choose_files("Choose pictures for this objective", "Pictures (*.png *.jpg *.jpeg *.webp *.bmp)", True)
        for f in files:
            self.lib.add_picture(lo, self.host.jpeg(f), alt)
        return len(files)

    @needs("upload")
    def do_paste_picture(self, lo: str, alt: str = ""):
        data = self.host.clipboard_jpeg()
        if not data:
            raise ApiError("There is no picture on the clipboard. Copy one first.")
        self.lib.add_picture(lo, data, alt)
        return True

    @needs("upload")
    def do_remove_picture(self, pid: str):
        self.lib.remove_picture(pid)
        return True

    # ------------------------------------------------------------- what the tutor is told: each part has its own Publish
    def _live(self) -> tuple[dict | None, str]:
        """What the server has published for these parts, or (None, why it cannot be read)."""
        try:
            return self.client.instructions(), ""
        except PremiumError as exc:
            if exc.code == "not_found":
                return None, "The server has not been updated yet. Run “Deploy credits server”, then try again."
            if exc.code == "not_allowed":
                return None, "Only someone allowed to publish can see what is live."
            return None, f"What is live could not be read: {exc}"

    def _require_live(self) -> dict:
        live, why = self._live()
        if live is None:
            raise ApiError(why)
        return live

    @needs()
    def do_instructions(self):
        self.lib.store.refresh()
        rules = instructions.draft(self.lib)
        live, why = self._live()
        have = (live or {}).get("rules")
        sent = (have or {}).get("body") or {}
        return {"draft": rules, "fields": instructions.FIELDS, "page": instructions.PAGE_OF, "problem": instructions.problem(rules), "offline": why,
                "differs": [k for k, _, _ in instructions.FIELDS if live and str(sent.get(k, "")) != rules[k].strip()],
                "live": {k: have[k] for k in ("version", "published_at", "kept")} if have else None,
                "changed": bool(live) and not instructions.same(rules, have and have["body"])}

    @needs("prompts_edit")
    def do_save_instructions(self, data: dict):
        instructions.save(self.lib, data)
        return True

    @needs("publish")
    def do_publish_instructions(self, safety_confirmed: bool = False):
        rules = instructions.draft(self.lib)
        why = instructions.problem(rules)
        if why:
            raise ApiError(f"Not published. {why}")
        have = self._require_live().get("rules")
        # the safety rules can be edited in Studio, so any change to them is asked about before it goes to children
        keys = ("safety", "power_safety")
        if not safety_confirmed and (not have or any(have["body"].get(k) != rules[k].strip() for k in keys)):
            shown = rules["safety"]
            if rules["power_safety"] != rules["safety"]:
                shown += f"\n\nIn Power Up lessons:\n{rules['power_safety']}"
            return {"confirm_safety": shown, "first": not have}
        done = self.client.publish_part("rules", {**rules, "uses_general": True})
        return {"version": done["version"]}

    @needs()
    def do_papers(self):
        self.lib.store.refresh()
        words = instructions.paper_draft(self.lib)
        live, why = self._live()
        have = (live or {}).get("papers")
        sent = (have or {}).get("body") or {}
        differs = [k for k, _, _ in instructions.PAPER_FIELDS if live and str(sent.get(k, "")) != words[k].strip()]
        return {"draft": words, "fields": instructions.PAPER_FIELDS, "offline": why, "differs": differs,
                "page": {k: instructions.paper_page(k) for k, _, _ in instructions.PAPER_FIELDS},
                "general": instructions.general(self.lib),
                "live": {k: have[k] for k in ("version", "published_at", "kept")} if have else None, "changed": bool(differs)}

    @needs("prompts_edit")
    def do_save_papers(self, data: dict):
        instructions.save_papers(self.lib, data)
        return True

    @needs("publish")
    def do_publish_papers(self):
        words = instructions.paper_draft(self.lib)
        why = instructions.paper_problem(words)
        if why:
            raise ApiError(f"Not published. {why}")
        self._require_live()
        return {"version": self.client.publish_part("papers", words)["version"]}

    @needs()
    def do_general(self):
        self.lib.store.refresh()
        text = instructions.general(self.lib)
        live, why = self._live()
        have = (live or {}).get("general")
        return {"text": text, "offline": why,
                "live": {k: have[k] for k in ("version", "published_at", "kept")} if have else None,
                "changed": bool(have) and have["body"]["general"] != text.strip()}

    @needs("prompts_edit")
    def do_save_general(self, text: str):
        instructions.save_general(self.lib, text)
        return True

    @needs("publish")
    def do_publish_general(self):
        text = instructions.general(self.lib).strip()
        if len(text) < instructions.MIN_SAFETY:
            raise ApiError("Not published. The General text is too short.")
        self._require_live()
        return {"version": self.client.publish_part("general", {"general": text})["version"]}

    @needs()
    def do_voice(self):
        self.lib.store.refresh()
        text = instructions.voice(self.lib)
        live, why = self._live()
        have = (live or {}).get("persona")
        return {"text": text, "offline": why, "rules_live": bool((live or {}).get("rules")),
                "live": {k: have[k] for k in ("version", "published_at", "kept")} if have else None,
                "changed": bool(live) and (not have or have["body"]["text"] != text.strip())}

    @needs("persona_edit")
    def do_save_voice(self, text: str):
        instructions.save_voice(self.lib, text)
        return True

    @needs("publish")
    def do_publish_voice(self):
        text = instructions.voice(self.lib).strip()
        if not text:
            raise ApiError("Not published. The tutor's voice is empty.")
        self._require_live()
        return {"version": self.client.publish_part("persona", {"text": text})["version"]}

    # shared pieces and task pages: one tab each (29 Dec 2026)
    @needs()
    def do_prompts(self):
        self.lib.store.refresh()
        live, why = self._live()
        found = prompts.screen(self.lib, live or {})
        found["offline"] = why
        return found

    @needs()
    def do_prompt_today(self, task: str):
        return prompts.today(self.lib, task)

    @needs("prompts_edit")
    def do_save_prompt(self, part: str, data: dict):
        prompts.save(self.lib, part, data)
        return True

    @needs("publish")
    def do_publish_prompt(self, part: str):
        why = prompts.problem(self.lib, part)
        if why:
            raise ApiError(f"Not published. {why}")
        self._require_live()
        return {"version": self.client.publish_part(part, prompts.draft(self.lib, part))["version"]}

    @needs("prompts_edit")
    def do_forget_prompts(self):
        return {"dropped": prompts.forget(self.lib)}

    @needs("publish")
    def do_publish_prompts(self):
        """Every new prompt in one go. Nothing is sent when any of them has a fault."""
        self.lib.store.refresh()
        live = self._require_live()
        if "prompts_all" not in live:
            raise ApiError("The server has not been updated yet. Run “Deploy credits server”, then try again.")
        send = prompts.to_publish(self.lib, live)
        if not send:
            raise ApiError("The new prompts on the server are already up to date.")
        for part in send:
            why = prompts.problem(self.lib, part)
            if why:
                raise ApiError(f"Nothing was published. {prompts.title(part)}: {why}")
        return {"published": self.client.publish_prompts(send)}

    @needs("publish")
    def do_undo_prompts(self):
        return {"undone": self.client.undo_prompts()}

    @needs("publish")
    def do_undo_part(self, part: str):
        return self.client.undo_part(part)

    @needs()
    def do_topic(self, lo_code: str):
        return instructions.topic(self.lib, lo_code)

    @needs("prompts_edit")
    def do_save_topic(self, lo_code: str, top: str = "", add: str = ""):
        instructions.save_topic(self.lib, lo_code, top, add)
        return True

    @needs()
    def do_notes_status(self):
        self.lib.store.refresh()
        live, why = self._live()
        found = instructions.topic_changes(self.lib, (live or {}).get("topics") or {})
        return {"offline": why, "waiting": len(found["send"]) if live else 0,
                "published": len((live or {}).get("topics") or {}), "rules_live": bool((live or {}).get("rules")),
                "can_undo": bool((live or {}).get("topics_undo")),
                "with_notes": found["with_notes"], "without_notes": found["without_notes"]}

    @needs("publish")
    def do_publish_notes(self):
        self.lib.store.refresh()
        send = instructions.topic_changes(self.lib, self._require_live().get("topics") or {})["send"]
        if not send:
            raise ApiError("The lesson notes on the server are already up to date.")

        def work(progress):
            return f"Published notes and settings for {self.client.publish_topics(send, progress)} topic(s)"
        return self._start("Publishing lesson notes", work)

    @needs("publish")
    def do_undo_notes(self):
        return self.client.undo_topics()

    def _preview(self, lo_code: str) -> dict:
        """What a lesson on this topic would be stitched from ("text") and what is added later ("later"), using the
        unpublished wording."""
        o = instructions.objective_of(self.lib, lo_code)
        return self.client.preview({
            "objective": {"lo_code": lo_code, "subject": o["subject"], "lo_text": o["lo_text"]}, "session_type": "tutoring",
            "instructions": {"rules": {**instructions.draft(self.lib), "uses_general": True},
                             "general": instructions.general(self.lib), "persona": {"text": instructions.voice(self.lib)},
                             "topic": instructions.topic_body(self.lib, lo_code)}})

    @needs("prompts_edit")
    def do_preview_instructions(self, lo_code: str):
        got = self._preview(lo_code)
        return "\n\n".join(x for x in (got["text"], got.get("later")) if x)

    @needs("prompts_edit")
    def do_try_lesson(self, lo_code: str, history: list):
        """Talk to the unpublished wording as a learner would. Costs AI credit; nothing live changes."""
        messages = [{"role": m["role"], "content": str(m["content"])[:4000]} for m in history[-20:]
                    if m.get("role") in ("user", "assistant") and str(m.get("content", "")).strip()]
        if not messages:
            raise ApiError("Type what the learner says.")
        reply = self.client.ai("prompt_test", [{"role": "system", "content": self._preview(lo_code)["text"]}] + messages,
                               subject=instructions.objective_of(self.lib, lo_code)["subject"], file=lo_code, max_tokens=2000)
        return {"text": reply["text"], "cost_inr": reply.get("cost_inr", 0)}

    # ------------------------------------------------------------- lesson visuals
    def _visuals(self) -> dict:
        self.lib.store.refresh()
        return visuals.pictures_for(self.lib, {o["lo_code"] for o in self.lib.curriculum()["objectives"]})

    @needs()
    def do_visuals_status(self):
        found = self._visuals()
        live, why = self._live()
        have = (live or {}).get("pictures")
        return {"offline": why, "missing": found["missing"], "pictures": sum(map(len, found["index"]["chapters"].values())),
                "infographs": len(found["index"]["infographs"]), "about": len(found["index"]["about"]),
                "mindmaps": len(found["index"]["mindmaps"]),
                "live": {k: have[k] for k in ("version", "published_at", "kept")} if have else None,
                "changed": bool(live) and visuals.changed(found["index"], have and have["body"])}

    @needs("publish")
    def do_publish_visuals(self):
        found = self._visuals()
        if found["missing"]:
            raise ApiError(f"{found['missing']} picture file(s) have not arrived on this computer yet. Try again in a minute.")
        live = self._require_live()
        have = live.get("pictures")
        if not visuals.changed(found["index"], have and have["body"]):
            raise ApiError("The lesson visuals on the server are already up to date.")
        held = set(live.get("picture_files") or [])
        send = {pid: path for pid, path in found["files"].items() if pid not in held}

        def work(progress):
            self.client.publish_visuals(found["index"], send, progress)
            return f"Published lesson visuals ({len(send)} new image(s) sent)"
        return self._start("Publishing lesson visuals", work)

    # ------------------------------------------------------------- money, people, settings
    @needs()
    def do_usage(self, month: int = 0):
        return self.client.studio_usage(month)

    @needs("accounting")
    def do_accounting_excel(self):
        path = self.host.save_file("CamJr accounts.xlsx", "Excel workbook (*.xlsx)")
        if not path:
            return ""
        names = {o["lo_code"]: o["lo_text"][:60] for o in self.lib.curriculum()["objectives"]} if self.lib else {}

        def work(progress):
            progress("Fetching the accounts")
            learner, rate = self.client.accounting("learner")
            topups, _ = self.client.accounting("topups")
            studio, rate2 = self.client.accounting("studio")
            try:
                accounting.workbook(learner, topups, studio, rate or rate2 or 90, names).save(path)
            except PermissionError as exc:
                raise ApiError("Close the file in Excel first, then download again.") from exc
            return f"Saved to {path}"
        return self._start("Making the Excel file", work)

    @needs("manage_users")
    def do_users(self):
        return self.client.users()

    @needs("manage_users")
    def do_save_user(self, email: str, name: str = "", roles: list | None = None, active: bool = True):
        return self.client.save_user(email, name, roles or [], active)

    @needs("settings")
    def do_conf(self):
        return self.client.conf()

    @needs("settings")
    def do_save_conf(self, changes: dict):
        return self.client.conf(changes)

    # ------------------------------------------------------------- the topic list
    def _topic_list(self):
        from app.core import content, lesson_export
        if self.db is None:
            raise ApiError("Publish the topic list from the computer that holds your library.")
        objectives = lesson_export.topic_list(self.db)
        if not objectives:
            raise ApiError("This computer's library has no syllabus. Publish from the computer that holds your library.")
        self._share_curriculum()
        return objectives, content.menu_export(self.db)

    @needs("publish")
    def do_publish_summary(self):
        objectives, _ = self._topic_list()
        return {"objectives": len(objectives)}

    @needs("publish")
    def do_publish(self):
        # the local library is read here, on the window's thread; only the sending runs in the background
        objectives, menu = self._topic_list()

        from app.core import content
        pack = None
        try:                                    # the newest student pack in the master folder goes to the website too
            pack = content.latest(content.config(self.settings).get("folder") or "")
        except (OSError, ValueError):
            pack = None

        def work(progress):
            done = self.client.publish_topic_list(objectives, menu, progress)
            text = f"Published the topic list: {done['objectives']} objectives"
            if pack is None:
                return text + ". No student pack was found to send to the website: publish the student pack first."
            sent = self.client.publish_pack(pack.path, progress)
            return text + f", and the lessons for the website (pack {pack.version}, {sent['size'] / 1e6:.1f} MB)"
        return self._start("Publishing the topic list", work)

    # ------------------------------------------------------------- the old library
    @needs("upload")
    def do_bring_in(self):
        """Copy the PDFs already in this computer's old library into the new one. They are read again by AI."""
        plan = old_library(self.db, self.settings) if self.db is not None else []
        if not plan:
            raise ApiError("No original PDFs were found in this computer's old library.")

        def work(progress):
            added = skipped = 0
            for n, p in enumerate(plan, start=1):
                progress(f"Copying {n} of {len(plan)}")
                try:
                    if p["type"] == "qp":
                        self.lib.add_paper(**p["args"])
                    else:
                        self.lib.add_chapter(p["pdf"], **p["args"])
                    added += 1
                except (library.LibraryError, OSError):
                    skipped += 1
            return f"{added} brought in, {skipped} already there or unreadable"
        return self._start("Bringing in the old library", work)


def old_library(db, settings) -> list[dict]:
    """What the old library can give: books and papers whose original PDF is still on disk."""
    from app.core import repository
    from app.core.attachments import locate_original
    books, papers = [], {}
    for s in repository.list_sources(db):
        subject = s.get("subject_code")
        if subject not in library.SUBJECTS:
            continue
        path = locate_original(db.paths, s.get("stored_path"), None, db, settings)
        if path is None or path.suffix.lower() != ".pdf":
            continue
        if s.get("source_type") in ("textbook", "workbook"):
            m = re.search(r"(?:unit|chapter|ch)?[ _.-]*(\d{1,2})\b", s["title"], re.I)
            books.append({"type": "book", "pdf": str(path), "args": {
                "kind": s["source_type"], "subject": subject, "book": s.get("edition") or f"{library.SUBJECTS[subject]} {s['source_type']}",
                "chapter_no": str(int(m[1])) if m else "-", "chapter_name": s["title"]}})
        elif s.get("resource_role") in ("question", "mark_scheme"):
            papers[str(path)] = {**s, "subject": subject}
    out = list(books)
    renamed = {}
    for path, s in papers.items():
        stem = Path(s.get("original_filename") or path).stem
        if s.get("resource_role") == "mark_scheme" and library.guess_paper(stem + ".pdf").get("role") != "ms":
            stem += " ms"
        renamed[str(Path(path).with_name(stem + ".pdf"))] = path
    for pair in library.pair_files(list(renamed)):
        qp, ms = renamed.get(pair["qp"], ""), renamed.get(pair["ms"], "")
        s, g = papers[qp or ms], pair["guess"]
        year = g.get("year") or s.get("year")
        number = g.get("paper") or str(s.get("paper") or "")
        official = bool(year and number)
        out.append({"type": "qp", "args": {
            "qp": qp, "ms": ms, "subject": s["subject"], "origin": "official" if official else "school",
            "year": year if official else None, "session": g.get("session") or ("Not recorded" if official else ""),
            "paper": number if official else "", "variant": g.get("variant", ""), "title": "" if official else s["title"]}})
    return out
