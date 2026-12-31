"""The learner screens without Qt: runs in the browser (Pyodide) and answers the same calls as the Windows app.

The Windows window talks to the web screens through app/ui/webshell.py (class Bridge). That file needs Qt only for
its window, dialogs and threads. Here Qt is replaced by inert stand-ins, Bridge is reused as it is, and the few
calls that open a Windows dialog or a thread are replaced by `WebBridge` below.

JavaScript (bridge.js) calls `call(method, json)` and receives events through `set_push`.
"""
from __future__ import annotations

import json
import logging
import sys
import types
from pathlib import Path


# ---------------------------------------------------------------- Qt stand-in (before anything imports PySide6)
class _Any:
    def __init__(self, *a, **k): pass
    def __call__(self, *a, **k): return _Any()
    def __getattr__(self, n): return _Any()
    def connect(self, *a, **k): pass
    def emit(self, *a, **k): pass


class _Signal:
    """A Qt signal: what is connected runs when it is emitted (right away; there is only one thread here)."""
    def __init__(self, *a, **k): self._name = None
    def __set_name__(self, owner, name): self._name = "_signal_" + name
    def __get__(self, obj, owner=None):
        if obj is None:
            return self
        bound = obj.__dict__.get(self._name)
        if bound is None:
            bound = obj.__dict__[self._name] = _BoundSignal()
        return bound


class _BoundSignal:
    def __init__(self): self._slots = []
    def connect(self, fn, *a, **k): self._slots.append(fn)
    def disconnect(self, *a, **k): self._slots.clear()
    def emit(self, *a):
        for fn in list(self._slots):
            fn(*a)


class _QObject:
    def __init__(self, *a, **k): pass


_later: list = []          # work that the Windows app starts on a thread or a timer; here it runs right after the call


def _defer(fn, *args, **kwargs) -> None:
    _later.append((fn, args, kwargs))


class _QTimer:
    @staticmethod
    def singleShot(ms, fn, *a):
        _defer(fn)


class _InlineThread:
    """threading.Thread stand-in: start() queues the work; run_deferred() runs it (the worker has no threads)."""
    def __init__(self, group=None, target=None, name=None, args=(), kwargs=None, *, daemon=None):
        self._t, self._a, self._k = target, args, kwargs or {}

    def start(self):
        if self._t:
            _defer(self._t, *self._a, **self._k)

    def join(self, timeout=None): pass
    def is_alive(self): return False


def run_one() -> bool:
    """Run one piece of queued work. True while more is waiting. The page calls this between messages, so a screen
    that asks "how far is it?" is answered between the pieces instead of after the whole paper is written."""
    if not _later:
        return False
    fn, a, k = _later.pop(0)
    try:
        fn(*a, **k)
    except Exception as exc:  # noqa: BLE001 - the screen already has its reply
        from app.logging_setup import log_error
        log_error("Background work failed", exc)
    return bool(_later)


def run_deferred() -> int:
    """Run everything queued, including what that work queues in turn (used by the tests)."""
    n = 0
    while _later:
        n += 1
        run_one()
    return n


class _MoreToDo(Exception):
    """A piece of background work finished one step and asks to be run again."""


class _Mod(types.ModuleType):
    def __getattr__(self, name):
        if name == "QTimer": return _QTimer
        if name == "QObject": return _QObject
        if name == "Signal": return _Signal
        if name == "Slot": return lambda *a, **k: (lambda f: f)
        if name.startswith("__"): raise AttributeError(name)
        return _Any


def install_qt_stand_in() -> None:
    for n in ("PySide6", "PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets", "PySide6.QtWebChannel",
              "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets"):
        sys.modules.setdefault(n, _Mod(n))


install_qt_stand_in()

import threading as _threading  # noqa: E402
_threading.Thread = _InlineThread  # type: ignore[misc,assignment]

# app.ui.widgets is a Qt module; only run_responsive (run this now, with a "please wait") is needed here
_widgets = types.ModuleType("app.ui.widgets")
_widgets.run_responsive = lambda fn, *a, **k: fn(*a, **{x: y for x, y in k.items() if x not in ("busy_text", "parent")})
_widgets.ask = lambda *a, **k: True
sys.modules["app.ui.widgets"] = _widgets

from app.config import Paths, Settings  # noqa: E402
from app.db.connection import Database  # noqa: E402
from app.ui import webshell  # noqa: E402
from app.ui.webshell import Bridge, Notice  # noqa: E402

WEBSITE_ONLY = "That part is not on the website yet."


# ---------------------------------------------------------------- the server, from the browser's own sign-in
class _Reply:
    def __init__(self, body: bytes, status: int):
        self._b, self.status = body, status

    def read(self): return self._b
    def __enter__(self): return self
    def __exit__(self, *a): return False


def _xhr_open(req, timeout=None):
    """urllib's opener, answered by the browser (a worker may wait for the server). The browser adds the child's cookie."""
    import io
    import urllib.error
    from js import XMLHttpRequest
    x = XMLHttpRequest.new()
    x.open(req.get_method(), req.full_url, False)
    for k, v in req.header_items():
        if k.lower() not in ("user-agent", "content-length", "host"):
            x.setRequestHeader(k, v)
    x.setRequestHeader("X-CamJr-Web", "1")
    data = req.data
    try:
        x.send(data.decode("utf-8") if data else None)
    except Exception as exc:  # noqa: BLE001 - offline
        raise urllib.error.URLError(str(exc)) from None
    status, text = int(x.status), str(x.responseText or "")
    if status == 0:
        raise urllib.error.URLError("no answer")
    if status >= 400:
        raise urllib.error.HTTPError(req.full_url, status, "error", {}, io.BytesIO(text.encode("utf-8")))
    return _Reply(text.encode("utf-8"), status)


def install_web_client(origin: str, name: str = "") -> None:
    from app.premium import client as pc

    class WebClient(pc.PremiumClient):
        """Signed in by the browser's cookie, not by a saved token."""
        def __init__(self):
            super().__init__(origin, Path("/data/premium.json"), "web", opener=_xhr_open, hashes={"web": "1"})

        def is_linked(self): return True
        def saved_account(self): return name or "your child"
        def student_name(self): return name
        def _authed(self, method, path, body=None): return self._call(method, path, body, None)

    pc.client_for = lambda ctx: WebClient()


class _Page:
    lesson = None


class Window:
    """What Bridge reads from the Windows main window; nothing here draws anything."""
    bridge = None

    def __init__(self, ctx):
        self.ctx = ctx
        self.pending_update = None
        self.pending_content = None
        self.updating_progress = False
        self.web_ready = False
        self.pages = {"session": _Page()}

    # The two ways the app's own code opens a lesson. On the website the lesson is its own page (/study/).
    def start_session(self, subject: str, lo_id: int, session_type: str | None, fresh: bool = False):
        from app.core import sessions
        paused = None if fresh else sessions.open_session_for(self.ctx.db, lo_id, session_type)
        self.bridge.open_lesson(paused if paused is not None else self.bridge.new_lesson(subject, lo_id, session_type))

    def show_page(self, key: str, args=None):
        if key == "session" and (args or {}).get("resume"):
            self.bridge.open_lesson(int(args["resume"]))


class Ctx:
    """The app context without Qt: paths, settings, database and a notify that tells the screens."""

    def __init__(self, paths, settings, db):
        self.paths, self.settings, self.db = paths, settings, db
        self.closing = False
        self.on_change = None

    @property
    def hc(self) -> bool:
        return False

    def fmt_date(self, iso, with_time: bool = False) -> str:
        from datetime import datetime
        if not iso:
            return "-"
        try:
            dt = datetime.fromisoformat(str(iso))
        except ValueError:
            return str(iso)
        return dt.strftime(self.settings.get("datetime_format" if with_time else "date_format"))

    def notify(self, what: str = "data") -> None:
        if self.on_change:
            self.on_change(what)


# ------------------------------------------------------------------ a copy of the child's records for the server
# What is copied: the learner database (progress, sessions, marks, mistakes) without the lesson prompts, drafts and
# event log, the Power Up and practice paper files, and a few settings. What is never copied: the chat.
SNAP_DROP = ("session_prompts", "session_drafts", "app_events")
SNAP_FOLDERS = ("villains", "papers")
SNAP_SETTINGS = ("planner", "wellbeing", "power_sessions", "theme", "level", "lesson_tools", "per_day")
SNAP_MAX_FILES = 200


def export_snapshot(data_dir="/data") -> str:
    import base64, sqlite3, zlib
    from pathlib import Path
    root = Path(data_dir)
    out = {"v": 1, "db": "", "files": {}, "settings": {}}
    path = root / "student.db"
    if path.exists():
        src = sqlite3.connect(str(path)); mem = sqlite3.connect(":memory:")
        try:
            src.backup(mem)
        finally:
            src.close()
        for t in SNAP_DROP:
            try:
                mem.execute(f"DELETE FROM {t}")
            except sqlite3.Error:
                pass
        mem.commit(); mem.execute("VACUUM")
        out["db"] = base64.b64encode(zlib.compress(mem.serialize(), 9)).decode()
        mem.close()
    n = 0
    for folder in SNAP_FOLDERS:
        for f in sorted((root / folder).glob("*.json")) if (root / folder).is_dir() else []:
            if n >= SNAP_MAX_FILES:
                break
            out["files"][f"{folder}/{f.name}"] = f.read_text(encoding="utf-8")
            n += 1
    sf = root / "settings.json"
    if sf.exists():
        try:
            cur = json.loads(sf.read_text(encoding="utf-8"))
            out["settings"] = {k: cur[k] for k in SNAP_SETTINGS if k in cur}
        except ValueError:
            pass
    return json.dumps(out)


def restore_snapshot(data_dir, text) -> bool:
    """Put a copy made by export_snapshot back. Run before start(): it replaces the learner database."""
    import base64, zlib
    from pathlib import Path
    root = Path(data_dir)
    snap = json.loads(text)
    if snap.get("v") != 1:
        return False
    root.mkdir(parents=True, exist_ok=True)
    if snap.get("db"):
        for ext in ("", "-wal", "-shm"):
            q = root / ("student.db" + ext)
            if q.exists():
                q.unlink()
        (root / "student.db").write_bytes(zlib.decompress(base64.b64decode(snap["db"])))
    for rel, body in (snap.get("files") or {}).items():
        folder, _, name = rel.partition("/")
        if folder not in SNAP_FOLDERS or "/" in name or ".." in name or not name.endswith(".json"):
            continue
        (root / folder).mkdir(exist_ok=True)
        (root / folder / name).write_text(body, encoding="utf-8")
    sf = root / "settings.json"
    cur = {}
    if sf.exists():
        try:
            cur = json.loads(sf.read_text(encoding="utf-8"))
        except ValueError:
            cur = {}
    cur.update({k: v for k, v in (snap.get("settings") or {}).items() if k in SNAP_SETTINGS})
    sf.write_text(json.dumps(cur), encoding="utf-8")
    return True


class WebBridge(Bridge):
    """Bridge with the window, dialog and thread parts replaced."""

    def __init__(self, ctx):
        super().__init__(Window(ctx))
        self._push = None
        ctx.on_change = lambda what: self.send("data", what)

    def run_deferred(self) -> int:
        return run_deferred()

    def run_one(self) -> bool:
        return run_one()

    def has_more(self) -> bool:
        return bool(_later)

    # A practice paper is written a batch at a time; between batches the page can ask how far it is.
    def _qp_start(self, key, job, work, tag=""):
        from app.core import papers
        from app.premium.client import PremiumError
        from app.logging_setup import log_error
        busy = self.__dict__.setdefault("_qp_busy", set())
        if (key, job, tag) in busy:
            return
        busy.add((key, job, tag))

        def step():
            error = ""
            try:
                work()
            except _MoreToDo:
                _defer(step)
                return
            except papers.Stopped:
                pass
            except PremiumError as exc:
                error = "Your credits are used up. Top up and press Try again. Nothing you typed is lost." if exc.code == "no_credits" else str(exc)
            except papers.CutShort:
                error = ("Some questions were too long to finish, so CamJr stopped to save your credits. Press Try again for the rest." if job == "write"
                         else "The marking was too long to finish, so CamJr stopped to save your credits. Press Try again. Your answers are safe.")
            except papers.BadReply:
                error = "Some questions didn't come out right. Press Try again." if job == "write" else "The marking didn't come out right. Press Try again. Your answers are safe."
            except Exception as exc:  # noqa: BLE001
                log_error(f"Generate QP: {job} failed", exc)
                error = "That didn't work just now. Press Try again. Nothing you typed is lost."
            busy.discard((key, job, tag))
            self._qp_emit({"key": key, "job": job, "error": error, "finished": True})
        _defer(step)

    def _qp_resume(self, p):
        from app.core import papers
        from app.premium.client import client_for
        if not p:
            return
        paths, key = self.ctx.db.paths, p["key"]
        hold = p.get("hold") or ""
        send = lambda *a: client_for(self.ctx).send(*a, **({"hold_id": hold} if hold else {}))  # noqa: E731

        def changed():
            self._qp_emit({"key": key, "job": "write"})
            raise _MoreToDo()           # one batch written: let the page ask how far it is, then carry on

        def mark():
            papers.mark_paper(send, paths, key)
            self._qp_release(hold)
        if p["status"] == "sitting" and any(q is None for q in p["questions"]):
            self._qp_start(key, "write", lambda: papers.write_paper(send, paths, key, changed))
        elif p["status"] == "marking":
            self._qp_start(key, "mark", mark)

    # events go to JavaScript
    def set_push(self, fn) -> None:
        self._push = fn

    def send(self, name: str, payload=None) -> None:
        if self._push is not None:
            self._push(name, json.dumps(payload, default=str) if payload is not None else "")

    # ------------------------------------------------- lessons: made and kept by the app's own code, shown on /study/
    def new_lesson(self, subject, lo_id, session_type=None) -> int:
        """The same record the Windows app makes before a lesson (pages_learn._create)."""
        from app.core import curriculum, session_plan, sessions
        from app.core.prompts import ENGLISH_SPEC_DEFAULT
        from app.premium.lesson import LESSON_PROVIDER
        kind = session_type or "tutoring"
        return sessions.create_session(
            self.ctx.db, subject, kind, [int(lo_id)], LESSON_PROVIDER, session_plan.get_plan(self.ctx.settings, subject, kind),
            dict(ENGLISH_SPEC_DEFAULT) if subject == "ENG" else None, "Chosen by the student.")

    def open_lesson(self, session_id: int) -> None:
        """Hand the lesson page everything it needs: the child's records, the plan, the level and any chat so far."""
        from app.core import curriculum, sessions
        from app.premium import lesson
        from app.premium.client import client_for
        from app.ui import web_api
        db = self.ctx.db
        chat = lesson.LessonChat(db, self.ctx.settings, client_for(self.ctx), int(session_id))
        if chat.record is None:
            chat.record = lesson.snapshot(db, chat.session_id)
        chat.level = web_api.tutor_level(self.ctx.settings)
        chat.save()
        s = sessions.get_session(db, chat.session_id)
        body = lesson.lesson_body(db, chat.session_id, chat.level, [], chat.record)
        first = s["objectives"][0]
        o = curriculum.objective(db, lo_id=first["lo_id"]) or first
        self.send("navigate", {"lesson": {
            "subject": body["subject"], "lo": ",".join(body["lo_codes"]), "title": web_api.short_title(o),
            "lo_id": first["lo_id"], "body": body, "chat": chat.messages, "marks": chat.marks, "owner": _owner(self.ctx)}})

    def api_start(self, subject, lo_id, session_type=None):
        self.window.start_session(subject, int(lo_id), session_type)
        return True

    def api_resume(self, session_id):
        self.open_lesson(int(session_id))
        return True

    def api_lesson_saved(self, ref, chat=None, marks=None, level="lite", owner=""):
        """What the lesson page kept while the child worked: save it, then count answers as after Exit on Windows."""
        from app.core import mistakes, sessions
        from app.premium import lesson
        from app.premium.client import client_for
        db = self.ctx.db
        if owner and owner != _owner(self.ctx):
            return False                                    # another child's lesson: not ours to record
        row = db.student.execute("SELECT session_id FROM learning_sessions WHERE session_ref=?", (str(ref),)).fetchone()
        messages = [m for m in (chat or []) if isinstance(m, dict) and m.get("role") in ("user", "assistant")
                    and isinstance(m.get("content"), str)]
        if not row or not messages:
            return False
        talk = lesson.LessonChat(db, self.ctx.settings, client_for(self.ctx), row[0])
        if len(messages) <= len(talk.messages):
            return True                                     # already saved
        talk.messages, talk.level = messages, str(level)
        talk.marks = marks if isinstance(marks, dict) else {}
        sessions.note_lesson_brief(db, talk.session_id)
        talk.save()
        error_id = sessions.get_session(db, talk.session_id).get("power_error_id")
        if error_id:
            mistakes.follow(db, error_id, talk.messages)
        self.ctx.notify("session")
        try:
            self.auto_progress()
        except Notice:
            pass
        return True

    # ------------------------------------------------- credits a paper kept aside and no longer needs
    def api_release_orphans(self):
        """Give back credits kept aside for a paper this browser no longer has (a paper that failed or was lost)."""
        from app.core import papers
        from app.premium.client import client_for
        keep = []
        for subject in ("MATH", "SCI", "ENG"):
            for n in "12":
                p = papers.load(self.ctx.db.paths, f"{subject}-{n}")
                if p and p.get("hold") and p.get("status") != "done":
                    keep.append(p["hold"])
        try:
            client_for(self.ctx)._authed("POST", "/v1/holds/release", {"keep": keep})
        except Exception:  # noqa: BLE001 - offline: they stay, and end by themselves after 14 days
            return False
        return True

    def api_qp_start(self, key):
        self.api_release_orphans()
        return super().api_qp_start(key)

    def api_snapshot_export(self):
        return export_snapshot(str(self.ctx.db.student_path.parent))

    def api_qr(self, text):
        import segno
        text = str(text or "")
        return segno.make(text, error="m").svg_data_uri(scale=6, border=2) if text else ""

    def api_start_again(self, session_id):
        from app.core import sessions
        s = sessions.get_session(self.ctx.db, int(session_id))
        lo_id = next((o["lo_id"] for o in s["objectives"] if o["role"] == "primary"), s["objectives"][0]["lo_id"])
        return self.api_start(s["subject_code"], lo_id, s["session_type"])

    def api_resume(self, session_id):
        return self.api_start_again(session_id)

    def api_show_web(self, screen="today"):
        return True

    def api_open_legacy(self, page, card=None):
        raise Notice(WEBSITE_ONLY)

    # ------------------------------------------------- dialogs become plain actions
    def api_session_open(self, session_id):
        return True            # the screen shows the detail itself (api_session_detail)

    def api_session_delete(self, session_id):
        from app.core import sessions
        sessions.delete_session(self.ctx.db, int(session_id))
        self.ctx.notify("evidence")
        return True

    def api_objective_open(self, lo_id):
        return True

    # ------------------------------------------------- settings, without the Settings page
    def _audit(self, key, old, new):
        pass

    def api_save_profile(self, name, font_size, date_format):
        from app.ui import web_pages
        s = self.ctx.settings
        s.set("display_name", str(name))
        s.set("font_size", int(font_size))
        if date_format in [v for _, v in web_pages.DATE_FORMATS]:
            s.set("date_format", date_format)
        self.send("shell", self.api_shell())
        return True

    def api_save_planner(self, enabled, per_day):
        self.ctx.settings.set("planner", {"enabled": bool(enabled), "sessions_per_day": max(1, min(4, int(per_day)))})
        return True

    def api_save_tools(self, tools):
        from app.core import lesson_tools
        lesson_tools.save(self.ctx.settings, tools if isinstance(tools, dict) else {})
        return lesson_tools.screen(self.ctx.settings)

    def api_settings_action(self, name):
        if name == "terms":
            self.send("navigate", {"url": "https://edtonic.com/terms"})
            return True
        raise Notice(WEBSITE_ONLY)

    def api_set_theme(self, theme):
        self.ctx.settings.set("ui_theme", "light" if theme == "light" else "dark")
        self.send("shell", self.api_shell())
        return True

    def api_set_level(self, level):
        if level not in ("lite", "standard", "premium"):
            return False
        self.ctx.settings.set("tutor_level", level)
        self.send("shell", self.api_shell())
        return True

    # ------------------------------------------------- credits come from the server (bridge.js), the rest is kept here
    def api_wallet_in(self, out):
        from app.premium import progress
        progress.keep_rules(self.ctx.settings, out.pop("rules", None))
        self._name_lessons(out)
        return out

    # ------------------------------------------------- the content pack (questions, topics, cartoons)
    def install_pack(self, folder: str) -> dict:
        """Put an unpacked content pack in place: the repository, the curriculum and the cartoons."""
        from app.core import cartoons, curriculum
        folder = Path(folder)
        manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
        cur = json.loads((folder / "curriculum.json").read_text(encoding="utf-8"))
        db, paths = self.ctx.db, self.ctx.paths
        db.replace_repository(folder / "repository.db")
        if (folder / "cartoons").is_dir():
            cartoons.install(paths, folder / "cartoons", replace=True)
        if cur.get("subjects"):
            curriculum.load_curriculum(db, cur, edition=cur.get("edition") or None)
        (paths.root / "pack_version").write_text(str(manifest.get("version") or 0), encoding="utf-8")
        return {"version": manifest.get("version")}

    # ------------------------------------------------- things that belong to Windows or to the Studio
    def api_set_data(self, demo): raise Notice(WEBSITE_ONLY)
    def api_set_role(self, role): raise Notice(WEBSITE_ONLY)
    def api_open_update(self): return True
    def api_install_update(self): return False
    def api_open_content(self): return True


def _owner(ctx) -> str:
    f = ctx.paths.root / "owner"
    return f.read_text(encoding="utf-8").strip() if f.exists() else ""


def start(data_dir: str = "/data", demo: bool = False, origin: str = "", name: str = "") -> WebBridge:
    if origin:
        install_web_client(origin, name)
    paths = Paths(Path(data_dir))
    paths.ensure()
    settings = Settings(paths.settings)
    db = Database(paths)
    db.open()
    ctx = Ctx(paths, settings, db)
    try:   # answers the old zero rules scored 0 get their score back
        from app.core import recount
        recount.undo_zero_rules(db, paths, settings)
        recount.drop_scores(db, paths, settings)
    except Exception:  # noqa: BLE001 - tried again next time; the page must open
        logging.getLogger("camjr").warning("Zeroed answers could not be restored", exc_info=True)
    from app.core import content
    if content.role(settings) != "student":          # the website is always the learner's app
        content.save(settings, role="student")
    if name:
        settings.set("display_name", name)
    if demo:
        from app.core import demo as demo_data
        demo_data.load_demo(db, settings)
    bridge = WebBridge(ctx)
    bridge.window.ctx, bridge.window.bridge = ctx, bridge
    return bridge
