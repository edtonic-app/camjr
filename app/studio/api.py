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
from app.studio import accounting, compare, extract, infograph, library, mapping, mathstest, modelchoice, notes, persona, picprompt
from app.studio import instructions, prompts, publish, sync
from app.studio.store import Store, StoreError, now

ALL = ("upload", "process", "review", "approve", "map", "prompts_edit", "prompts_approve", "persona_edit",
       "persona_approve", "publish", "manage_users", "accounting", "settings")
ERRORS = (library.LibraryError, extract.ProcessError, mapping.MappingError, prompts.PromptError, persona.PersonaError,
          StoreError, PremiumError, notes.NotesError, modelchoice.ChoiceError, instructions.InstructionsError)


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
                "sessions": library.SESSIONS, "modes": prompts.modes(self.lib) if self.lib else [],
                "types": [{"id": t, "name": n, "shared": t in prompts.SHARED and t != "persona"} for t, n in prompts.TYPES],
                "session_types": prompts.SESSION_TYPES, "words": {"status": extract.STATUS_WORDS, "mapping": mapping.STATUS_WORDS},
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
        prompt_changes = [{"lo_code": p["lo_code"], "mode": p["mode"], **prompts.state(self.lib, p["lo_code"], p["mode"])}
                          for p in self.lib.store.all("prompt") if p.get("lo_code")]
        return {"counts": counts, "rows": [r for r in rows if not status or r["status"] == status],
                "missing_ms": lists["missing_ms"], "matches_to_check": lists["matches_to_check"], "matches": len(matches),
                "prompts_waiting": [p for p in prompt_changes if p["state"] != "approved"][:200],
                "clashes": self.do_clashes(), "people": sorted({r["assigned"] for r in rows if r["assigned"]})}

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
                "maths_test": self.lib.store.get("config", "maths_test") or {}, "lesson_style": self._lesson_style(),
                "last_run": self.lib.store.get("config", "last_run") or {},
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
        o = prompts.objective_of(self.lib, lo_code)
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
                "with_infograph": sorted(self.lib.infographs()), "infograph": self._infograph_shown(lo)}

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
        return True

    @needs("upload")
    def do_paste_infograph(self, lo: str):
        data = self.host.clipboard_infograph()
        if not data:
            raise ApiError("There is no picture on the clipboard. Copy the infographic first.")
        self.lib.add_infograph(lo, data)
        return True

    @needs("upload")
    def do_remove_infograph(self, lo: str):
        self.lib.remove_infograph(lo)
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

    # ------------------------------------------------------------- prompts
    @needs()
    def do_prompts(self, subject: str):
        self.lib.store.refresh()
        return {"objectives": prompts.overview(self.lib, subject), "modes": prompts.modes(self.lib),
                "shared": prompts.shared_list(self.lib)}

    @needs()
    def do_prompt(self, lo_code: str, mode: str):
        rec = self.lib.store.get("prompt", prompts.prompt_id(lo_code, mode)) or {}
        draft = rec.get("draft") or {}
        parts = prompts.assemble(self.lib, lo_code, mode, content=draft)
        auto = prompts.assemble(self.lib, lo_code, mode, content={"own": draft.get("own") or {}})
        mat = prompts.material(self.lib, lo_code, next(m for m in prompts.modes(self.lib) if m["id"] == mode))
        return {"parts": parts, "text": prompts.joined(parts), "assembled": prompts.joined(auto), "own": draft.get("own") or {},
                "full": draft.get("full") or "", **prompts.state(self.lib, lo_code, mode),
                "versions": [{"n": v["n"], "by": v["by"], "at": v["at"]} for v in rec.get("versions") or []],
                "used": mat["used"], "unused": mat["unused"]}

    @needs("prompts_edit")
    def do_save_prompt(self, lo_code: str, mode: str, own: dict | None = None, full: str | None = None):
        prompts.save_draft(self.lib, lo_code, mode, own, full)
        return True

    @needs("prompts_approve")
    def do_approve_prompts(self, targets: list):
        """[[lo_code, mode], ...] - one or a whole chapter."""
        done, problems = 0, []
        with self.lib.store.batch():
            for lo_code, mode in targets:
                try:
                    prompts.approve(self.lib, lo_code, mode)
                    done += 1
                except prompts.PromptError as exc:
                    problems.append(f"{lo_code}: {exc}")
        return {"approved": done, "problems": problems[:10]}

    @needs("prompts_edit")
    def do_save_shared(self, type: str, subject: str, mode: str, text: str):
        return prompts.save_shared(self.lib, type, subject, mode, text)["id"]

    @needs("prompts_approve")
    def do_approve_shared(self, id: str):
        prompts.approve_shared(self.lib, id)
        return True

    @needs("prompts_edit")
    def do_seed_shared(self):
        """Start the shared parts from the lesson wording in use today (charter.json). Drafts only."""
        from app.core import charter
        try:
            ch = charter.load((self.settings.get("content") or {}).get("folder") or "")
        except charter.CharterError as exc:
            raise ApiError(str(exc)) from exc
        wanted = [("general", "", [ch.get("intro", "")] + [f"- {r}" for r in ch["rules"]["common"]])]
        wanted += [("subject", s, [f"- {r}" for r in ch["rules"].get(s, [])]) for s in library.SUBJECTS]
        wanted += [("assessment", "", [ch.get("methods_head", "")] + [f"- {m}" for m in ch.get("teaching_methods", [])]
                    + [ch.get("bloom_head", "")] + [f"- {m}" for m in ch.get("bloom_ladder", [])])]
        made = 0
        for type_, subject, lines in wanted:
            text = "\n".join(x for x in lines if x).strip()
            if text and not self.lib.store.get("shared", prompts.shared_id(type_, subject)):
                prompts.save_shared(self.lib, type_, subject, "", text[:12000])
                made += 1
        return made

    @needs("prompts_edit")
    def do_save_modes(self, modes: list):
        return prompts.save_modes(self.lib, modes)

    @needs("prompts_edit", "persona_edit")
    def do_compare(self, kind: str, rid: str, a: int, b: int):
        return prompts.compare(self.lib, kind, rid, int(a), int(b))

    @needs("prompts_edit", "persona_edit")
    def do_restore(self, kind: str, rid: str, n: int):
        want = "persona_edit" if kind == "persona" else "prompts_edit"
        if want not in self.me()["permissions"]:
            raise ApiError("Your role does not allow this.")
        prompts.restore(self.lib, kind, rid, int(n))
        return True

    def _preview_body(self, lo_code: str, mode: str, session_type: str = "") -> dict:
        o = prompts.objective_of(self.lib, lo_code)
        draft = (self.lib.store.get("prompt", prompts.prompt_id(lo_code, mode)) or {}).get("draft") or {}
        parts = prompts.assemble(self.lib, lo_code, mode, content=draft)
        m = next(m for m in prompts.modes(self.lib) if m["id"] == mode)
        session_type = session_type or (m["session_types"] or ["tutoring"])[0]
        return {"style": self._lesson_style() or "full", "objective": {"lo_code": lo_code, "subject": o["subject"], "lo_text": o["lo_text"],
                              "studio": {"default": mode, "modes": {mode: {"session_types": m["session_types"],
                                                                          "parts": [{"text": p["text"]} for p in parts]}}}},
                "shared": {"parts": {}}, "mode": mode, "session_type": session_type}

    @needs("prompts_edit")
    def do_exact_prompt(self, lo_code: str, mode: str):
        return self.client.preview(self._preview_body(lo_code, mode))["text"]

    def _lesson_style(self) -> str:
        """'lean' unless the owner has chosen the old lesson ('')."""
        chosen = self.lib.store.get("config", "lesson_style")
        return "lean" if chosen is None else chosen.get("style") or ""

    @needs("publish")
    def do_save_lesson_style(self, style: str):
        """Which lesson learners get from the next publish: '' (today's) or 'lean'."""
        if style not in ("", "lean"):
            raise ApiError("Choose a lesson style from the list.")
        self.lib.store.write("config", "lesson_style", {"style": style}, action="Lesson style changed",
                             note="lean" if style else "today's")
        return True

    @needs("prompts_edit")
    def do_ways_models(self, lo_code: str):
        """The choices for Compare: what learners get at each level for this subject, then the usual Studio ones."""
        subject = prompts.objective_of(self.lib, lo_code)["subject"]
        out, problem = [], ""
        try:
            for v in self.client.levels():
                if v["models"].get(subject):
                    out.append([f"level:{v['id']}", f"Learners on {v['name']}: {v['models'][subject]}"])
        except PremiumError as exc:
            problem = ("The server has not been updated yet, so learners' models cannot be listed." if exc.code == "not_found"
                       else f"Learners' models could not be listed: {exc}")
        out += [["", "Studio's usual test model"], ["anthropic/claude-haiku-5.5", "Haiku 5.5"],
                ["anthropic/claude-sonnet-5.5", "Sonnet 5.5"]]
        return {"models": out, "problem": problem}

    @needs("prompts_edit")
    def do_last_ways(self, lo_code: str):
        self.lib.store.refresh()
        return self.lib.store.get("compare", lo_code) or {}

    @needs("prompts_edit")
    def do_compare_ways(self, lo_code: str, mode: str, messages: list, model: str = ""):
        """The same messages taught four ways. Costs AI credit; changes nothing for learners."""
        level = None
        if model.startswith("level:"):
            level = next((v for v in self.client.levels() if v["id"] == model[6:]), None)
            if not level:
                raise ApiError("No such tutor level.")
        elif model and model not in modelchoice.PRICES:
            raise ApiError("Choose a model from the list.")
        if not any(str(m).strip() for m in messages or []):
            raise ApiError("Type at least one thing the student says.")
        subject = prompts.objective_of(self.lib, lo_code)["subject"]
        how = {}
        if level:
            model = level["models"].get(subject) or ""
            if not model:
                raise ApiError(f"{level['name']} has no model for this subject.")
            how = {"thinking": level.get("thinking") or "", "max_tokens": int(level.get("max_tokens") or 2000),
                   "level": level["name"]}
        m = next((m for m in prompts.modes(self.lib) if m["id"] == mode), None)
        if not m:
            raise ApiError("No such learning mode.")
        session_type = (m["session_types"] or ["tutoring"])[0]
        stop = ("cap_reached", "offline", "studio_signed_out", "not_a_member")

        def work(progress):
            def stops(exc):
                return bool(_KEY_LIMIT.search(str(exc))) or getattr(exc, "code", "") in stop
            got = compare.run(self.lib, lo_code, mode, session_type, messages, self.client, model=model, progress=progress, stop_on=stops, **how)
            self.lib.store.write("compare", lo_code, {**got, "at": now()}, action="Compare run", note=lo_code)
            failed = [c for c in got["columns"] if c["error"]]
            return f"Compare finished for {lo_code}" + (f": {len(failed)} of 4 not run" if failed else "") + "."
        return self._start("Comparing", work)

    @needs("prompts_edit")
    def do_test_prompt(self, lo_code: str, mode: str, history: list):
        """Talk to the draft as a learner would. Nothing live changes."""
        system = self.client.preview(self._preview_body(lo_code, mode))["text"]
        messages = [{"role": m["role"], "content": str(m["content"])[:4000]} for m in history[-20:]
                    if m.get("role") in ("user", "assistant") and str(m.get("content", "")).strip()]
        if not messages:
            raise ApiError("Type what the learner says.")
        reply = self.client.ai("prompt_test", [{"role": "system", "content": system}] + messages,
                               subject=prompts.objective_of(self.lib, lo_code)["subject"], file=lo_code, max_tokens=2000)
        return {"text": reply["text"], "cost_inr": reply.get("cost_inr", 0)}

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
        return {"draft": rules, "fields": instructions.FIELDS, "problem": instructions.problem(rules), "offline": why,
                "layout": (live or {}).get("layout", ""),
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
        if not safety_confirmed and (not have or have["body"].get("safety") != rules["safety"].strip()):
            return {"confirm_safety": rules["safety"], "first": not have}
        done = self.client.publish_part("rules", rules)
        return {"version": done["version"]}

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
        return {"offline": why, "waiting": len(found["send"]) if live else 0, "rules_live": bool((live or {}).get("rules")),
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

    @needs("prompts_edit")
    def do_preview_instructions(self, lo_code: str):
        """Exactly what a lesson on this topic would be stitched from, using the unpublished wording."""
        o = prompts.objective_of(self.lib, lo_code)
        return self.client.preview({
            "objective": {"lo_code": lo_code, "subject": o["subject"], "lo_text": o["lo_text"]}, "session_type": "tutoring",
            "instructions": {"rules": instructions.draft(self.lib), "persona": {"text": instructions.voice(self.lib)},
                             "topic": instructions.topic_body(self.lib, lo_code)}})["text"]

    # ------------------------------------------------------------- persona
    @needs()
    def do_persona(self):
        self.lib.store.refresh()
        return {**persona.info(self.lib), "sections": persona.SECTIONS}

    @needs("persona_edit")
    def do_save_persona(self, data: dict):
        persona.save(self.lib, data)
        return True

    @needs("persona_approve")
    def do_approve_persona(self):
        persona.approve(self.lib)
        return True

    @needs("persona_edit", "prompts_edit")
    def do_simulate(self, history: list):
        reply = persona.simulate(self.lib, self.client.ai, history)
        return {"text": reply["text"], "cost_inr": reply.get("cost_inr", 0)}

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

    # ------------------------------------------------------------- publishing
    def _build_publish(self):
        from app.core import charter, content, lesson_export, lessonprompt
        if self.db is None:
            raise ApiError("Publish from the computer that holds your library.")
        try:
            ch = charter.load((self.settings.get("content") or {}).get("folder") or "")
        except charter.CharterError as exc:
            raise ApiError(str(exc)) from exc
        ch.setdefault("lesson_rules", lessonprompt.SHARED_RULES)
        ch["lesson_style"] = self._lesson_style()
        exp = lesson_export.build_export(self.db, self.settings)
        if not exp["objectives"]:
            raise ApiError("This computer's library has no syllabus. Publish from the computer that holds your library.")
        self._share_curriculum()
        self.lib.store.refresh()
        objectives, extra, mine = publish.merge(self.lib, exp["objectives"])
        counts = lesson_export.short_counts(exp["counts"]) | mine
        counts["examples"] = sum(len(o.get("examples") or []) for o in objectives)
        counts["scope_items"] = sum(len(o.get("scope") or []) for o in objectives)
        return ch, objectives, counts, content.menu_export(self.db), extra

    @needs("publish")
    def do_publish_summary(self):
        _, objectives, counts, _, _ = self._build_publish()
        return {"objectives": len(objectives), **counts}

    @needs("publish")
    def do_publish(self):
        # the local library is read here, on the window's thread; only the sending runs in the background
        ch, objectives, counts, menu, extra = self._build_publish()

        def work(progress):
            done = self.client.publish_lessons(ch, objectives, counts, progress, menu=menu, studio=extra)
            return f"Published version {done['version']}: {done['objectives']} objectives"
        return self._start("Publishing to learners", work)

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
