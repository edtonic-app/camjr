"""The new screens (v0.8.0): a web view inside the app window, talking to Python through a QWebChannel bridge.

The web page (app/web) draws the sidebar, Today and Learn. Screens not rebuilt yet are the existing Qt pages,
shown over the content area to the right of the web sidebar, so the app stays complete during the move.
Nothing here touches the database directly: the bridge calls app.ui.web_api and the window's own methods.
"""
from __future__ import annotations

import json

from PySide6.QtCore import QObject, Qt, QUrl, Signal, Slot
from PySide6.QtGui import QColor, QDesktopServices

from app.config import resource_path
from app.logging_setup import log_error

try:  # the web engine is optional: without it the classic screens are used
    from PySide6.QtWebChannel import QWebChannel
    from PySide6.QtWebEngineCore import QWebEnginePage
    from PySide6.QtWebEngineWidgets import QWebEngineView
    AVAILABLE = True
except Exception:  # noqa: BLE001
    AVAILABLE = False
    QWebEngineView = object  # type: ignore[assignment,misc]
    QWebEnginePage = object  # type: ignore[assignment,misc]

def usable() -> bool:
    """The new screens need the web engine, prepared before the QApplication was made (app.main does that).
    CAMJR_CLASSIC_UI=1 forces the classic screens (the unit tests use it)."""
    import os
    from PySide6.QtCore import QCoreApplication
    if not AVAILABLE or os.environ.get("CAMJR_CLASSIC_UI") == "1":
        return False
    return QCoreApplication.testAttribute(Qt.AA_ShareOpenGLContexts)


SIDEBAR_WIDTH = 252                     # must match #side in app/web/styles.css
STUDIO_HEADER = 88                      # v0.16.3: --head + --pipe in app/web/studio.css
STUDIO_SIDE, STUDIO_TOP = 228, 60       # the side menu and header of app/web/studio2.css
BG = {"dark": "#090E1A", "light": "#F0E4CC", "hc": "#090E1A"}


SESSION_GAP = 30 * 60      # seconds: charges closer together than this are one session


def by_session(rows: list[dict]) -> list[dict]:
    """One line for each session (0.26.0). The server groups a lesson's charges under its reference; older charges
    carry none, so those made close together at the same level are put together here. Newest first, as sent."""
    out, last = [], None
    for r in rows:
        loose = r.get("kind") == "chat" and not r.get("lesson")
        if loose and last is not None and r.get("level") == last.get("level") and \
                0 <= (last["first"] - (r.get("at") or 0)) <= SESSION_GAP:
            last["amount"] += r.get("amount") or 0
            last["first"] = r.get("at") or 0
            continue
        r = {**r, "amount": r.get("amount") or 0}
        last = None
        if loose:
            r["first"] = r.get("at") or 0
            r["session"] = True
            last = r
        out.append(r)
    return out


class Notice(Exception):
    """Raised by a bridge action to tell the person something (shown as a toast), not logged as an error."""


class Bridge(QObject):
    """One entry point: call(method, json_args) -> json {ok, data | error}. Events go the other way."""
    event = Signal(str, str)
    _villain_done = Signal(object)         # a battle written by the AI, back to the window's thread
    _wallet_done = Signal(object)          # from the background thread back to the window's thread
    _qp_done = Signal(object)              # Generate QP work from a background thread

    def __init__(self, window):
        super().__init__()
        self.window = window
        self._wallet = None                 # last answer from the credits server
        self._wallet_busy = False
        self._wallet_done.connect(self._wallet_arrived)
        self._villain_done.connect(self._villain_arrived)
        self._qp_done.connect(self._qp_arrived)

    @Slot(str, str, result=str)
    def call(self, method: str, args: str) -> str:
        fn = getattr(self, "api_" + method, None)
        if fn is None:
            return json.dumps({"ok": False, "error": f"Unknown action {method}"})
        import time
        started = time.perf_counter()
        try:
            data = fn(**(json.loads(args or "{}") or {}))
            took = time.perf_counter() - started
            if took > 1.0:   # v0.16.4: slow screen actions go to the log, so a slow computer can be traced
                from app.logging_setup import get_logger
                get_logger().warning("Slow screen action: %s took %.1f s", method, took)
            return json.dumps({"ok": True, "data": data}, default=str)
        except Notice as exc:                    # a message for the person, not a fault
            return json.dumps({"ok": False, "error": str(exc)})
        except Exception as exc:  # noqa: BLE001 - a screen must never take the app down
            from app.core.repository import RepositoryError
            if isinstance(exc, RepositoryError):
                return json.dumps({"ok": False, "error": str(exc)})
            ref = log_error(f"Screen action {method} failed", exc)
            return json.dumps({"ok": False, "error": f"Something went wrong ({ref}). Details are in the log."})

    def send(self, name: str, payload=None) -> None:
        self.event.emit(name, json.dumps(payload, default=str) if payload is not None else "")

    # ---------------------------------------------------------------- data
    @property
    def ctx(self):
        return self.window.ctx

    def api_shell(self):
        from app.ui import web_api
        w = self.window
        upd = w.pending_update.version if getattr(w, "pending_update", None) else None
        cnt = w.pending_content.version if getattr(w, "pending_content", None) else None
        return web_api.shell(self.ctx, upd, cnt)

    def api_today(self):
        from app.ui import web_api
        return web_api.today(self.ctx)

    def api_learn(self, subject=None):
        from app.ui import web_api
        return web_api.learn(self.ctx, subject)

    def api_objective(self, lo_id):
        from app.ui import web_api
        return web_api.objective(self.ctx, int(lo_id))

    def api_infograph(self, lo_id):
        """The objective's quick reference sheet, fetched only when it is opened: it is a large picture."""
        from app.core import chapter_pictures, curriculum
        o = curriculum.objective(self.ctx.db, lo_id=int(lo_id))
        image = chapter_pictures.infograph(self.ctx.db.paths, o["lo_code"]) if o else ""
        if not image:
            raise Notice("The infographic for this topic is not on this computer yet.")
        return {"image": image}

    # ------------------------------------------------- 0.28.0 screens
    def api_overview(self):
        from app.ui import web_pages
        return web_pages.overview(self.ctx)

    def api_preparation(self):
        from app.ui import web_pages
        return web_pages.preparation_map(self.ctx)

    def api_progress_view(self):
        from app.ui import web_pages
        return web_pages.progress_view_data(self.ctx)

    # ------------------------------------------------- 0.39.0 Update my progress
    def api_update_progress(self, quiet=False):
        """Counts the new answers of every open lesson. Runs after this call returns; the screen hears how it went."""
        from app.premium import progress
        least = progress.AUTO_LEAST if quiet else 1
        ids = [w["session_id"] for w in progress.waiting(self.ctx.db) if w["new_answers"] >= least]
        return self._start_update(ids, bool(quiet))

    def _start_update(self, ids: list[int], quiet: bool, then=None):
        from PySide6.QtCore import QTimer
        if getattr(self.window, "updating_progress", False):
            raise Notice("Your progress is already updating.")
        if not ids:
            raise Notice("Nothing new to check yet. Answer a question first.")
        self.window.updating_progress = True
        try:
            from app.ui import web_pages
            web_pages.remember_steps(self.ctx)          # so My progress can say what moved forward
        except Exception as exc:  # noqa: BLE001 - never stop an update for this
            log_error("Could not keep the steps before an update", exc)
        self.send("progress", {"state": "busy"})
        QTimer.singleShot(0, lambda: self._update_progress(ids, quiet, then))
        return True

    def _update_progress(self, ids: list[int], quiet: bool = False, then=None):
        """One report for each lesson. A lesson that fails keeps its answers for the next time."""
        from app.premium import progress
        from app.premium.client import PremiumError, client_for
        from app.premium.lesson import LessonChat, LessonError, friendly
        from app.ui.widgets import run_responsive
        done, message = [], ""
        try:
            for session_id in ids:
                try:
                    chat = LessonChat(self.ctx.db, self.ctx.settings, client_for(self.ctx), session_id)
                    done.append(progress.update(chat, lambda body, chat=chat: run_responsive(
                        chat.deliver, body, busy_text=None, parent=self.window)))
                except PremiumError as exc:
                    message = friendly(exc)
                    break                                   # no credit or no network: the rest would fail too
                except LessonError as exc:
                    message = str(exc)
                except Exception as exc:  # noqa: BLE001 - the lesson and its answers stay saved
                    log_error("Progress could not be updated", exc)
                    message = "Your progress could not be updated just now. Nothing was lost."
        finally:
            self.window.updating_progress = False
        if done and len(done) < len(ids):
            message = f"{len(done)} of {len(ids)} lessons were updated. {message}"
        self.send("progress", {"state": "done" if done else "failed", "message": message, "quiet": quiet})
        if done:
            self.ctx.notify("evidence")
            if then:
                then(done[0])

    def _enough_answers(self) -> bool:
        """The one rule (owner, 19 Dec): answers are counted by themselves only once all lessons together hold `auto`
        (15) new ones. Only the Update now button counts fewer."""
        from app.premium import progress
        auto = progress.rules(self.ctx.settings)["auto"]
        return bool(auto) and sum(w["new_answers"] for w in progress.waiting(self.ctx.db)) >= auto

    def auto_progress(self):
        """After Exit: enough new answers, over all lessons, are counted without being asked."""
        from app.premium import progress
        auto = progress.rules(self.ctx.settings)["auto"]
        waiting = progress.waiting(self.ctx.db)
        if auto and not getattr(self.window, "updating_progress", False) \
                and sum(w["new_answers"] for w in waiting) >= auto \
                and any(w["new_answers"] >= progress.AUTO_LEAST for w in waiting):
            self.api_update_progress(quiet=True)

    def api_start_again(self, session_id):
        """A fresh lesson on the same objective. Enough new answers are counted first; fewer stay with the old lesson."""
        from app.core import sessions
        from app.premium import progress
        s = sessions.get_session(self.ctx.db, int(session_id))
        lo_id = next((o["lo_id"] for o in s["objectives"] if o["role"] == "primary"), s["objectives"][0]["lo_id"])
        subject, kind = s["subject_code"], s["session_type"]

        def fresh(old_id):
            if not progress.new_answers(self.ctx.db, old_id):
                sessions.abandon_session(self.ctx.db, old_id)          # nothing in it is uncounted
            self.window.start_session(subject, lo_id, kind, fresh=True)

        if progress.new_answers(self.ctx.db, s["session_id"]) and self._enough_answers():
            self._start_update([s["session_id"]], True, fresh)
        else:
            fresh(s["session_id"])
        return True

    def api_curriculum_map(self):
        from app.ui import web_pages
        return web_pages.curriculum_map(self.ctx)

    def api_practice(self):
        from app.ui import web_pages
        return web_pages.practice(self.ctx)

    def api_history(self):
        from app.ui import web_pages
        return web_pages.history(self.ctx)

    def api_family(self):
        from app.ui import web_pages
        return web_pages.family(self.ctx)

    def api_session_detail(self, session_id):
        from app.ui import web_pages
        return web_pages.session_detail(self.ctx, int(session_id))

    def api_session_open(self, session_id):
        from app.ui.pages_progress import SessionDialog
        SessionDialog(self.window, self.ctx, int(session_id)).exec()
        return True

    def api_session_delete(self, session_id):
        from app.core import sessions
        from app.ui.widgets import ask
        if not ask(self.window, "Delete session", "Delete this session? Progress is worked out again without it.",
                   "Delete", "Keep"):
            return False
        sessions.delete_session(self.ctx.db, int(session_id))
        self.ctx.notify("evidence")
        return True

    def api_objective_open(self, lo_id):
        from app.ui.pages_learn import ObjectiveDialog
        ObjectiveDialog(self.window, self.ctx, int(lo_id)).exec()
        return True

    # ------------------------------------------------- Settings: the page draws, the Settings page's actions do the work
    @property
    def _settings(self):
        return self.window.pages["settings"]

    def api_settings(self):
        from app.ui import web_pages
        return web_pages.settings_page(self.ctx)

    def api_plan(self, subject=None, session_type=None):
        from app.ui import web_pages
        return web_pages.plan(self.ctx, subject, session_type)

    def api_plan_save(self, subject, session_type, rows):
        from app.core import session_plan
        try:
            session_plan.save_plan(self.ctx.settings, subject, session_type, rows)
        except ValueError as exc:
            raise Notice(str(exc)) from None
        return self.api_plan(subject, session_type)

    def api_save_profile(self, name, font_size, date_format):
        from app.ui import web_pages
        p = self._settings
        p.name.setText(str(name))
        p.font.setValue(int(font_size))
        if date_format in [v for _, v in web_pages.DATE_FORMATS]:
            p.datefmt.setCurrentIndex(max(0, p.datefmt.findData(date_format)))
        p._apply_display()
        self.send("shell", self.api_shell())
        return True

    def api_save_planner(self, enabled, per_day):
        p = self._settings
        new = {"enabled": bool(enabled), "sessions_per_day": max(1, min(4, int(per_day)))}
        p._audit("planner", self.ctx.settings.get("planner"), new)
        self.ctx.settings.set("planner", new)
        p.pl_on.setChecked(new["enabled"])
        p.pl_n.setValue(new["sessions_per_day"])
        return True

    def api_save_tools(self, tools):
        from app.core import lesson_tools
        p = self._settings
        p._audit("lesson_tools", self.ctx.settings.get("lesson_tools"), tools)
        lesson_tools.save(self.ctx.settings, tools if isinstance(tools, dict) else {})
        return lesson_tools.screen(self.ctx.settings)

    def api_settings_action(self, name):
        p = self._settings
        if name == "updates":
            self.window.updates.check(manual=True, on_status=lambda text: self.send("update_status", text), quiet=True)
        elif name == "data_folder":
            p._open(self.ctx.paths.root)
        elif name == "log_folder":
            p._open(self.ctx.paths.logs)
        elif name == "terms":
            QDesktopServices.openUrl(QUrl("https://edtonic.com/terms"))
        elif name == "account" and p.learner_premium_card is not None:
            p.learner_premium_card.open_account()
        else:
            action = {"change_folder": p._change_dir, "integrity": p._check, "switch_data": p._toggle_demo,
                      "reset_demo": p._reset_demo, "export_logs": p._export_logs, "delete_all": p._delete_all,
                      "privacy": p._show_privacy, "tutor_note": p._show_tutor_note,
                      "version_tap": p._version_tapped}.get(name)
            if action is None:
                return False
            action()
        return True

    # ------------------------------------------------- credits (sidebar and Credit usage)
    def api_wallet(self):
        """Answers at once with what is known; the server is asked in the background and a "wallet" event follows."""
        from app.core import content
        from app.premium.client import client_for
        if content.role(self.ctx.settings) == "studio":
            return {"state": "off"}
        client = client_for(self.ctx)
        if not client.is_linked():
            return {"state": "off"}
        if not self._wallet_busy:
            import threading
            self._wallet_busy = True
            threading.Thread(target=self._fetch_wallet, args=(client,), daemon=True).start()
        return self._wallet or {"state": "loading"}

    def _fetch_wallet(self, client):
        """Background thread: network only, no database."""
        from app.premium.client import PremiumError
        try:
            a = client.account()
            out = {"state": "ok", "balance_paise": a.balance_paise, "blocked": a.blocked,
                   "topup": bool(a.topup.enabled and not a.blocked),
                   "amounts": [int(x) for x in a.topup.amounts_paise], "min": int(a.topup.min_paise), "max": int(a.topup.max_paise),
                   "recent": [{"at": r.get("at"), "kind": r.get("kind"), "amount": r.get("amount"),
                               "level": r.get("level"), "lesson": r.get("lesson") or r.get("progress"),
                               "progress": bool(r.get("progress"))} for r in a.recent]}
            out["rules"] = a.progress
            out["topups"] = a.topups
            out["recent"] = by_session(out["recent"])
        except PremiumError as exc:
            out = {"state": "error", "message": str(exc)}
        except Exception as exc:  # noqa: BLE001
            log_error("Credits could not be read", exc)
            out = {"state": "error", "message": "Credits could not be read just now."}
        try:
            self._wallet_done.emit(out)
        except RuntimeError:        # the window has closed
            pass

    def _wallet_arrived(self, out):
        from app.premium import progress
        self._wallet_busy = False
        progress.keep_rules(self.ctx.settings, out.pop("rules", None))
        self._name_lessons(out)
        self._wallet = out
        self.send("wallet", out)

    def _name_lessons(self, out):
        """Main thread: a charge is shown with its lesson's own name, from this computer's records."""
        from app.core import sessions
        from app.ui import web_api
        for r in out.get("recent") or []:
            if not r.get("lesson"):
                continue
            try:
                row = self.ctx.db.student.execute("SELECT session_id FROM learning_sessions WHERE session_ref=?",
                                                  (r["lesson"],)).fetchone()
                if row:
                    s = sessions.get_session(self.ctx.db, row[0])
                    r["title"] = web_api.lesson_title(self.ctx.db, s)[0]
            except Exception as exc:  # noqa: BLE001 - the line is still shown without a name
                log_error("A lesson's name could not be read", exc)

    # 0.66.0: the payment window is a web page (app.js openTopup), no longer a Qt dialog. Four calls: what may be topped up,
    # make the payment code, check it (answers at once; the server is asked in the background), open the payment page.
    def api_topup_info(self):
        from app.premium.client import PremiumError, client_for
        from app.ui.widgets import run_responsive
        client = client_for(self.ctx)
        try:
            account = run_responsive(client.account, busy_text="Checking credits...", parent=self.window)
        except PremiumError as exc:
            raise Notice(str(exc)) from None
        top = account.topup
        if not top.enabled or account.blocked:
            raise Notice("Topping up isn't available for this account right now.")
        self._note_topics()
        return {"account": str(account.account), "balance_paise": int(account.balance_paise), "amounts": [int(a) for a in top.amounts_paise],
                "min_paise": int(top.min_paise), "max_paise": int(top.max_paise)}

    def api_topup_start(self, amount_paise):
        """The payment code for an amount: {id, amount_paise, upi, url, qr (a picture of the code), seconds}."""
        from app.premium.client import PremiumError, client_for
        from app.ui.premium_learner_ui import qr_svg
        from app.ui.widgets import run_responsive
        client = client_for(self.ctx)
        try:
            link = run_responsive(client.start_topup, int(amount_paise), busy_text="Making the payment code...", parent=self.window)
        except PremiumError as exc:
            raise Notice(str(exc)) from None
        self._tp = {"id": str(link["id"]), "url": str(link.get("url") or ""), "pending": None}
        return {"id": self._tp["id"], "amount_paise": int(link.get("amount_paise") or amount_paise), "upi": bool(link.get("upi")),
                "url": bool(self._tp["url"]), "qr": qr_svg(link.get("upi") or link.get("url") or ""), "seconds": 3600}

    def api_topup_check(self, topup_id):
        """The state of a payment. The server is asked on a background thread, so this never makes the window wait:
        the first call answers {status: created, pending: true} and a later call carries the server's answer."""
        from concurrent.futures import ThreadPoolExecutor
        from app.premium.client import PremiumError, client_for
        tp = getattr(self, "_tp", None)
        if not tp or tp["id"] != str(topup_id):
            return {"status": "created", "pending": True}
        fut = tp["pending"]
        if fut is not None and fut.done():
            tp["pending"] = None
            try:
                return fut.result()
            except PremiumError as exc:
                return {"status": "created", "error": str(exc)}
        if fut is None:
            if not hasattr(self, "_tp_pool"):
                self._tp_pool = ThreadPoolExecutor(max_workers=1)
            tp["pending"] = self._tp_pool.submit(client_for(self.ctx).topup_status, tp["id"])
        return {"status": "created", "pending": True}

    def api_topup_open_page(self):
        tp = getattr(self, "_tp", None)
        if tp and tp.get("url"):
            QDesktopServices.openUrl(QUrl(tp["url"]))
        return True

    def _note_topics(self):
        """Remember how many topics she can use now, with the time, for the cost-benefit table (last 20 kept)."""
        import time
        from app.ui import web_pages
        try:
            n = web_pages.topics_usable(self.ctx.db, __import__("app.premium.progress", fromlist=["x"]).rules(self.ctx.settings))
        except Exception as exc:  # noqa: BLE001 - the table then shows "not recorded then"
            log_error("Topics she can use could not be counted", exc)
            return
        notes = (self.ctx.settings.get("topup_marks") or [])[-19:]
        self.ctx.settings.set("topup_marks", notes + [{"t": int(time.time()), "topics": n}])

    def api_topup_view(self, ats):
        from app.ui import web_pages
        return web_pages.topup_view(self.ctx, ats if isinstance(ats, list) else [])

    def api_set_show_level(self, show):
        """A parent's choice: whether the AI tutor level shows in the learner's menu. Hidden, she can't change it."""
        self.ctx.settings.set("show_tutor_level", bool(show))
        self.send("shell", self.api_shell())
        return True

    def api_set_level(self, level):
        if level not in ("lite", "standard", "premium"):
            return False
        self.ctx.settings.set("tutor_level", level)
        lesson = getattr(self.window.pages["session"], "lesson", None)
        if lesson is not None:
            lesson.use_level(level)
        self.send("shell", self.api_shell())
        return True

    def api_ready(self):
        self.window.web_ready = True
        return True

    # ------------------------------------------------------------- actions
    def api_show_web(self, screen="today"):
        self.window.show_web(screen, notify_web=False)
        return True

    def api_open_legacy(self, page, card=None):
        self.window.open_legacy(page, card)
        return True

    def api_start(self, subject, lo_id, session_type=None):
        self.window.start_session(subject, int(lo_id), session_type)
        return True

    # ------------------------------------------------- 0.57.0 Generate QP
    def _qp_arrived(self, out: dict) -> None:
        """Back on the window's thread. A mistake for Power Up is written to the database here, not in the thread."""
        found = out.pop("mistake", None)
        if found:
            from app.core import curriculum, mistakes, papers
            from app.db.connection import now_iso
            db = self.ctx.db
            try:
                lo = curriculum.objective(db, lo_code=found["code"])
                with db.tx(db.student):
                    mistakes.seen(db, curriculum.get_student(db)["student_id"], lo["lo_id"], None,
                                  {"error_type": found["description"].lower(), "kind": found["kind"], "description": found["description"]},
                                  now_iso(), where="a practice paper", example=(found["question"], found["answer"]))
                n = str(out["n"])
                papers.change(db.paths, out["key"], out["id"], lambda x: x.setdefault("power", {}).update({n: True}))
                self.ctx.notify("evidence")
            except papers.Stopped:
                pass
            except Exception as exc:  # noqa: BLE001
                log_error("A practice paper mistake could not be added to Power Up", exc)
                out["error"] = "That couldn't be added to Power Up just now. Try again."
        self.send("qp", out)

    def _qp_emit(self, out: dict) -> None:
        try:
            self._qp_done.emit(out)
        except RuntimeError:        # the window has closed
            pass

    def _qp_start(self, key: str, job: str, work, tag: str = "") -> None:
        """One background job at a time for each kind of paper. News arrives as a "qp" event."""
        import threading
        busy = self.__dict__.setdefault("_qp_busy", set())
        if (key, job, tag) in busy:
            return
        busy.add((key, job, tag))

        def run():
            from app.core import papers
            from app.premium.client import PremiumError
            error = ""
            try:
                work()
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
            finally:
                busy.discard((key, job, tag))
            self._qp_emit({"key": key, "job": job, "error": error, "finished": True})
        threading.Thread(target=run, daemon=True).start()

    def _qp_release(self, hold: str) -> None:
        """Give back whatever was kept aside for a paper. If the server can't be reached, it gives it back itself in 14 days."""
        import threading
        from app.premium.client import client_for
        if not hold:
            return

        def run():
            try:
                client_for(self.ctx).release(hold)
            except Exception as exc:  # noqa: BLE001
                log_error("Credits kept for a practice paper could not be given back yet", exc)
        threading.Thread(target=run, daemon=True).start()

    def _qp_resume(self, p: dict | None) -> None:
        from app.core import papers
        from app.premium.client import client_for
        if not p:
            return
        paths, key = self.ctx.db.paths, p["key"]
        hold = p.get("hold") or ""
        send = lambda *a: client_for(self.ctx).send(*a, **({"hold_id": hold} if hold else {}))  # noqa: E731

        def mark():
            papers.mark_paper(send, paths, key)
            self._qp_release(hold)
        if p["status"] == "sitting" and any(q is None for q in p["questions"]):
            self._qp_start(key, "write", lambda: papers.write_paper(send, paths, key, lambda: self._qp_emit({"key": key, "job": "write"})))
        elif p["status"] == "marking":
            self._qp_start(key, "mark", mark)

    def api_qp_home(self):
        import threading
        from app.core import papers
        from app.premium.client import client_for
        paths = self.ctx.db.paths

        def fetch():
            before = papers.blueprints(paths)
            try:
                papers.sync(client_for(self.ctx), paths)
            except Exception:  # noqa: BLE001 - offline, or an older server: what is here is used
                return
            if papers.blueprints(paths) != before:
                self._qp_emit({"job": "blueprints"})
        threading.Thread(target=fetch, daemon=True).start()
        out = []
        have = papers.blueprints(paths)
        for code, name in (("MATH", "Maths"), ("SCI", "Science"), ("ENG", "English")):
            for n in ("1", "2"):
                key = f"{code}-{n}"
                b = have.get(key)
                p = papers.load(paths, key)
                item = {"key": key, "subject": name, "paper": n, "ready": bool(b),
                        "minutes": b["minutes"] if b else None, "calculator": bool(b and b.get("calculator")),
                        "credits": b.get("credits") if b else None, "saved": None}
                if p and p.get("status") in ("sitting", "marking", "done"):
                    item["saved"] = {"status": p["status"], "question": p["at"] + 1, "left": p["left"]}
                out.append(item)
        return {"papers": out, "results": papers.results(paths)}

    def api_qp_results(self):
        from app.core import papers
        return papers.results(self.ctx.db.paths)

    def api_qp_past(self, key, id):
        from app.core import papers
        p = papers.past(self.ctx.db.paths, str(key), str(id))
        if not p:
            raise Notice("That paper isn't here any more.")
        return papers.public(p) | {"past": True}

    def api_qp_start(self, key):
        from app.core import papers
        from app.premium.client import PremiumError, client_for
        from app.ui.web_api import tutor_level
        paths = self.ctx.db.paths
        bp = papers.blueprints(paths).get(str(key))
        if not bp:
            raise Notice("This paper isn't ready yet.")
        if any(b[0] == str(key) for b in self.__dict__.get("_qp_busy", ())):
            raise Notice("Give it a few seconds and press Generate again.")
        need = int(bp.get("credits") or 0)
        client, hold = client_for(self.ctx), ""
        old = papers.load(paths, str(key))
        if old and old.get("hold"):
            self._qp_release(old["hold"])
        try:
            hold = client.hold(max(1, need) * 100)
        except PremiumError as exc:
            if exc.code == "no_credits":
                free = int((getattr(exc, "data", None) or {}).get("free_paise") or 0)
                raise Notice(f"This paper needs {need} credits and you have {free / 100:.0f} free. Ask for a top-up first.") from None
            if exc.code != "not_found":
                raise Notice(str(exc)) from None
            try:        # a server from before 0.58.0: only check that she has enough
                balance = client.account().balance_paise
            except PremiumError as again:
                raise Notice(str(again)) from None
            if balance < need * 100:
                raise Notice(f"This paper needs about {need} credits and you have {balance / 100:.0f}. Ask for a top-up first.") from None
        try:
            p = papers.create(paths, bp, tutor_level(self.ctx.settings), hold=hold)
        except Exception:
            self._qp_release(hold)          # no paper was made, so nothing may stay kept aside
            raise
        self._qp_resume(p)
        return papers.public(p)

    def api_qp_get(self, key):
        from app.core import papers
        p = papers.load(self.ctx.db.paths, str(key))
        if not p:
            raise Notice("That paper isn't here any more.")
        self._qp_resume(p)
        return papers.public(p)

    def api_qp_peek(self, key):
        from app.core import papers
        p = papers.load(self.ctx.db.paths, str(key))
        return papers.public(p) if p else None

    def api_qp_keep(self, key, id, data):
        from app.core import papers
        try:
            papers.keep(self.ctx.db.paths, str(key), str(id), data if isinstance(data, dict) else {})
        except papers.Stopped:
            return False
        return True

    def api_qp_hand_in(self, key, id, data, timed_out=False):
        from app.core import papers
        paths = self.ctx.db.paths
        try:
            papers.keep(paths, str(key), str(id), data if isinstance(data, dict) else {})
            p = papers.hand_in(paths, str(key), str(id), bool(timed_out))
        except papers.Stopped:
            raise Notice("That paper isn't here any more.") from None
        self._qp_resume(p)
        return papers.public(p)

    def api_qp_discard(self, key):
        from app.core import papers
        p = papers.load(self.ctx.db.paths, str(key))
        papers.discard(self.ctx.db.paths, str(key))
        if p and p["status"] != "done":
            self._qp_release(p.get("hold") or "")
        return True

    def api_qp_power(self, key, id, n):
        """Add one question's mistake to Power Up: her choice for marked answers, automatic for drawings marked by code."""
        import threading
        from app.core import curriculum, papers
        from app.premium.client import client_for
        paths, key, pid = self.ctx.db.paths, str(key), str(id)
        p = papers.load(paths, key)
        if not p or p["id"] != pid or p["status"] != "done" or type(n) is not int or not 0 <= n < len(p["questions"]):
            raise Notice("That paper isn't here any more.")
        if p.get("power", {}).get(str(n)):
            return True
        points = [(o["lo_code"], o.get("lo_text") or "") for o in curriculum.objectives(self.ctx.db, p["subject"])]
        if not points:
            raise Notice("Power Up needs this subject's topics on this computer first.")
        busy = self.__dict__.setdefault("_qp_busy", set())
        tag = (key, "power", str(n))
        if tag in busy:
            return True
        busy.add(tag)

        def run():
            out = {"key": key, "id": pid, "job": "power", "n": n, "finished": True}
            try:
                out["mistake"] = papers.mistake_of(client_for(self.ctx).send, paths, p, n, points)
            except Exception as exc:  # noqa: BLE001
                log_error("Generate QP: a mistake could not be filed for Power Up", exc)
                out["error"] = "That couldn't be added to Power Up just now. Try again."
            finally:
                busy.discard(tag)
            self._qp_emit(out)
        threading.Thread(target=run, daemon=True).start()
        return True

    def api_qp_remark(self, key, id, n, reason=""):
        from app.core import papers
        from app.premium.client import client_for
        paths, key = self.ctx.db.paths, str(key)

        def work():
            client = client_for(self.ctx)
            p = papers.remark(client.send, paths, key, str(id), n, str(reason))
            try:
                got = p["remarked"].get(str(n)) or {}
                client.report_wrong(p["subject"], "", f"Generate QP re-mark ({'+' + str(got.get('gained')) if got.get('gained') else 'mark unchanged'}): "
                                    f"{p['questions'][n]['text']} | Scheme: {' / '.join(p['questions'][n]['scheme'])} | Student wrote: {p['work'].get(str(n), '')} | {p['ans'].get(str(n), '')} | Why: {str(reason)[:300]}")
            except Exception as exc:  # noqa: BLE001 - the re-mark stands even if Studio can't be told
                log_error("A re-mark could not be reported to Studio", exc)
        self._qp_start(key, "remark", work, str(n))
        return True

    # ------------------------------------------------- 0.61.0 Mark Hunter in Power Up
    def api_markhunter_card(self):
        from app.core import curriculum, markhunter, preparation, villains
        from app.premium import progress
        from app.ui.web_api import lesson_mode, short_title
        if not lesson_mode():
            return None
        db = self.ctx.db
        cells = preparation.cells(db, rules=progress.rules(self.ctx.settings))
        objectives = curriculum.objectives(db)
        by_code = {o["lo_code"]: cells.get(o["lo_id"]) or {} for o in objectives}
        out = markhunter.card(db.paths, markhunter.unlocked(by_code), {o["lo_code"]: short_title(o) for o in objectives})
        out["rank"] = villains.standing(db.paths)["rank"]
        return out

    def api_markhunter_start(self):
        from app.core import markhunter
        return markhunter.start(self.ctx.db.paths)

    def api_markhunter_mark(self, picks):
        from app.core import markhunter
        return markhunter.mark(self.ctx.db.paths, picks)

    def api_markhunter_next(self):
        from app.core import markhunter
        return markhunter.next_answer(self.ctx.db.paths)

    # ------------------------------------------------- 0.52.0 villains in Power Up
    def api_villain_card(self):
        from app.core import villains
        from app.ui.web_api import lesson_mode
        if not lesson_mode():
            return None
        out = villains.card(self.ctx.db.paths)
        v = villains.current(self.ctx.db.paths)
        if out and v and not out.get("villain", {}).get("art") and not getattr(self, "_villain_art_busy", False):
            import threading
            self._villain_art_busy = True
            threading.Thread(target=self._villain_work, args=(v, False), daemon=True).start()
        elif v:
            from app.core import villain3d
            villain3d.prepare(self.ctx.db.paths, v, log_error)
        if out:
            out["dot"] = out["state"] == "ready" and not (out["tried"] and self._remedial_done())
        return out

    def _remedial_done(self) -> bool:
        """True once today's Remedial Plan has had at least one session, or there is no plan today."""
        from app.core import mistakes, powerplan
        try:
            return powerplan.number(self.ctx.settings) > 1 or not powerplan.build(mistakes.every(self.ctx.db))
        except Exception as exc:  # noqa: BLE001 - the dot must never break Power Up
            log_error("The Power Up dot could not be worked out", exc)
            return True

    def api_villain_deck(self, subject, kind):
        from app.core import villains
        return villains.deck(self.ctx.db.paths, str(subject), str(kind))

    def api_villain_tackle(self, vid=None):
        """Starts, or comes back to, a battle: today's villain, or a rematch with one that got away.
        The answer arrives as a "villain" event."""
        import threading

        from app.core import villains
        paths = self.ctx.db.paths
        rematch = bool(vid)
        v = villains.rematchable(paths, str(vid)) if rematch else villains.current(paths)
        if not v:
            raise Notice("That villain isn't waiting any more.")
        if not rematch:
            villains.mark_tried(paths)
        battle = villains.battle_for(paths, v["id"], rematch)
        if battle and battle.get("game") == villains.GAME:
            return {"id": v["id"], "ready": self._battle_payload(v, battle, rematch)}
        busy = self.__dict__.setdefault("_villain_busy_ids", set())
        if v["id"] not in busy:
            busy.add(v["id"])
            threading.Thread(target=self._villain_work, args=(v, True, rematch), daemon=True).start()
        return {"id": v["id"], "ready": None}

    def _battle_payload(self, v, battle, rematch):
        from app.core import villain3d, villains
        villain3d.prepare(self.ctx.db.paths, v, log_error)      # his cut-out and depth, in the background
        return {"id": v["id"], "name": v["name"], "note": v.get("note") or "",
                "content": battle["content"], "lives": battle.get("lives", villains.LIVES), "rematch": rematch,
                "level": battle.get("level", 1), "levels": villains.LEVELS, "xp": villains.xp_for(v, rematch), "art": villains.art(self.ctx.db.paths, v), "art3d": villain3d.art(self.ctx.db.paths, v)}

    def _villain_work(self, v, battle, rematch=False):
        """Background thread: network and the villains' own files only."""
        from app.core import villains
        from app.premium.client import PremiumError, client_for
        from app.ui.web_api import tutor_level
        paths, out = self.ctx.db.paths, {"id": v["id"], "battle": battle}
        try:
            client = client_for(self.ctx)
            try:
                villains.fetch_art(client, paths, v)
                from app.core import villain3d
                villain3d.prepare(paths, v, log_error)
            except PremiumError:
                if not battle:
                    raise
            if battle:
                game, content = villains.write_battle(client, v, tutor_level(self.ctx.settings))
                villains.keep_battle(paths, v["id"], game, content, rematch)
                kept = villains.battle_for(paths, v["id"], rematch)
                if kept:
                    out["ready"] = self._battle_payload(v, kept, rematch)
                else:
                    out["error"] = "That villain isn't waiting any more."
        except PremiumError as exc:
            out["error"] = "Your credits are used up." if exc.code == "no_credits" else str(exc)
        except villains.CutShort as exc:
            log_error("A villain's game was cut short", exc)
            out["error"] = "This game was too long to finish, so CamJr stopped to save your credits. You can try again."
        except villains.BadContent as exc:
            log_error("A villain's game could not be played", exc)
            out["error"] = "The villain's game didn't come out right. Try again."
        except Exception as exc:  # noqa: BLE001
            log_error("A villain battle could not be prepared", exc)
            out["error"] = "The battle couldn't start just now. Try again."
        try:
            self._villain_done.emit(out)
        except RuntimeError:        # the window has closed
            pass

    def _villain_arrived(self, out):
        if out.pop("battle"):
            self.__dict__.setdefault("_villain_busy_ids", set()).discard(out["id"])
            self.send("villain", out)
        else:
            self._villain_art_busy = False
            if "error" not in out:
                self.send("villain_art", {})

    def api_villain_miss(self, vid, rematch=False):
        from app.core import villains
        villains.lose_life(self.ctx.db.paths, str(vid), bool(rematch))
        return True

    def api_villain_level(self, vid, level, rematch=False):
        from app.core import villains
        return villains.level_won(self.ctx.db.paths, str(vid), level if type(level) is int else 0, bool(rematch))

    def api_villain_end(self, vid, won, rematch=False):
        from app.core import villains
        villains.finish(self.ctx.db.paths, str(vid), bool(won), bool(rematch))
        return self.api_villain_card()

    def api_villain_report(self, vid, reason):
        """"Something's wrong": the villain, the game, the reason and what was on screen go to Studio's reports."""
        import json
        import threading

        from app.core import villains
        from app.premium.client import client_for
        paths = self.ctx.db.paths
        v = villains.all_villains(paths).get(str(vid))
        if not v:
            return False
        battle = villains.battle_for(paths, v["id"]) or villains.battle_for(paths, v["id"], True) or {}
        text = f"Villain: {v['name']} | {battle.get('game', '')} | {str(reason)[:120]} | {json.dumps(villains.on_screen(battle), ensure_ascii=False)}"
        client = client_for(self.ctx)

        def run():
            try:
                client.report_wrong(v["subject"], "VILLAIN", text)
            except Exception as exc:  # noqa: BLE001 - a report that can't be sent must not spoil the game
                log_error("A villain report could not be sent", exc)
        threading.Thread(target=run, daemon=True).start()
        return True

    def api_power_up(self, error_id):
        """Power Up, on one mistake the learner picked."""
        self.window.power_plan = []
        return self._power_up(error_id)

    def api_power_plan(self):
        """Power Up: the next session, one mistake after another, in the order of what matters most."""
        from app.ui import web_pages
        self.window.power_plan = web_pages.practice(self.ctx)["plan"]  # the parts, in order
        if not self.window.power_plan:
            raise Notice("There is nothing to do right now.")
        return self._power_up(self.window.power_plan[0]["id"])

    def next_part(self, error_id):
        """The lesson screen's "Next part": the same session goes on with its next mistake."""
        return self._power_up(error_id)

    def _power_up(self, error_id):
        """Carry on the session on this mistake, or start one."""
        from app.core import sessions
        from app.premium import lesson, notebook, progress
        if not lesson.lesson_mode():
            raise Notice("Power Up sessions run inside CamJr's tutor.")
        error_id = int(error_id)
        old = lesson.power_up_open(self.ctx.db, error_id)

        def fresh(old_id=None):
            if old_id is not None and not progress.new_answers(self.ctx.db, old_id):
                sessions.abandon_session(self.ctx.db, old_id)          # nothing in it is uncounted
            try:
                sid = lesson.power_up_session(self.ctx.db, self.ctx.settings, error_id)
            except lesson.LessonError as exc:
                raise Notice(str(exc)) from None
            self.window.show_page("session", {"resume": sid})

        if old is None:
            fresh()
            return True
        chat = sessions.kept_chat(self.ctx.db, old)
        if not chat or not notebook.screen(chat)["finished"]:
            self.window.show_page("session", {"resume": old})
        elif progress.new_answers(self.ctx.db, old) and self._enough_answers():
            self._start_update([old], True, fresh)             # the finished session is counted, then a new one
        else:
            fresh(old)
        return True

    def api_resume(self, session_id):
        self.window.show_page("session", {"resume": int(session_id)})
        return True

    def api_end_later(self, session_id):
        from app.core import sessions
        sessions.end_without_report(self.ctx.db, int(session_id))
        self.ctx.notify()
        return True

    def api_abandon(self, session_id):
        from app.core import sessions
        sessions.abandon_session(self.ctx.db, int(session_id))
        self.ctx.notify()
        return True

    def api_set_theme(self, theme):
        self.window.set_ui_theme("light" if theme == "light" else "dark")
        return True

    def api_play_video(self, kind="student"):
        """0.38.0: Help > Play. Opened after this call returns, so the screen is not left waiting on it."""
        from PySide6.QtCore import QTimer
        from app.ui import intro_ui
        QTimer.singleShot(0, lambda: intro_ui.play(self.window, self.ctx.settings, kind,
                                                   name=str(self.ctx.settings.get("display_name") or "").split(" ")[0]))
        return True

    def api_set_data(self, demo):
        self.window._switch_data(bool(demo))
        return True

    def api_set_role(self, role):
        self.window._switch_role(role)
        return True

    def api_open_update(self):
        # no dialog: the Settings card carries the text and the button
        self.send("go", {"screen": "settings"})
        return True

    def api_install_update(self):
        w = self.window
        rel = getattr(w, "pending_update", None)
        if rel is None:
            return False
        w.updates.install(rel, lambda info: self.send("update_progress", info))
        return True

    def api_open_content(self):
        self.window._open_content()
        return True

    # ------------------------------------------------- v0.16.3: CamJr Studio command center (studio.html)
    def api_studio_link(self, key, code=None):
        from app.ui import studio_api
        return studio_api.link_view(self.ctx, key, code)

    def api_studio_page(self, key, page):
        from app.ui import studio_api
        return studio_api.page_image(self.ctx, key, page)

    # ---------------------------------------------------------------- the new Studio (10 Dec 2026)
    def _studio2(self):
        from app.premium.client import server_url
        api = getattr(self, "_studio2_api", None)
        if api is None or api.client.server != server_url(self.ctx.settings).rstrip("/"):
            from app.studio.qthost import QtHost, make_api
            self._studio2_host = QtHost(self.window, self.send)
            self._studio2_api = make_api(self.ctx, self._studio2_host)
        return self._studio2_api

    def api_studio2(self, action, args=None):
        from app.studio.qthost import answer
        got = answer(self._studio2(), action, args or {})
        if not got["ok"]:
            raise Notice(got["error"])
        return got["data"]

    def api_studio2_slow(self, ticket, action, args=None):
        from app.studio.qthost import SLOW, answer
        if action not in SLOW:
            raise Notice("Unknown request.")
        api, host = self._studio2(), self._studio2_host
        host.run(lambda: host.emit("done", {"ticket": ticket, **answer(api, action, args or {})}))
        return True

    def api_studio_home(self):
        self.window.studio_home()
        return True

    def api_studio_cockpit(self):
        from app.ui import studio_api
        return studio_api.cockpit(self.ctx)

    def api_studio_triage(self):
        from app.ui import studio_api
        return studio_api.triage(self.ctx)

    def api_studio_detail(self, id):  # noqa: A002 - name used by the page
        from app.ui import studio_api
        return studio_api.triage_detail(self.ctx, id)

    def api_studio_decide(self, id, action, note=""):  # noqa: A002
        from app.ui import studio_api
        out = studio_api.triage_decide(self.ctx, id, action, note)
        self.ctx.notify("repository")
        return out

    def api_studio_correct(self, id, note=""):  # noqa: A002
        """Correct opens the same dialogs as the classic Verification page; a reason is required."""
        from PySide6.QtWidgets import QInputDialog
        from app.core import repository
        from app.ui.pages_review import ItemEditDialog, MappingEditDialog
        typ, _, rest = id.partition(":")
        kind, _, sid = rest.partition(":")
        if typ != "v" or kind not in ("item", "mapping"):
            return {"done": False}
        reason = (note or "").strip()
        if not reason:
            reason, ok = QInputDialog.getText(self.window, "Reason for the correction", "Why is this being corrected?")
            reason = (reason or "").strip()
            if not ok or not reason:
                return {"done": False}
        who = self.ctx.settings.get("display_name") or "Studio"
        if kind == "item":
            d = ItemEditDialog(self.window, repository.get_item(self.ctx.db, item_id=int(sid)))
            if not d.exec():
                return {"done": False}
            repository.review_item(self.ctx.db, int(sid), "correct", who, reason, d.value())
        else:
            d = MappingEditDialog(self.window, self.ctx)
            if not d.exec():
                return {"done": False}
            code, bloom = d.value()
            repository.review_mapping(self.ctx.db, int(sid), "correct", who, reason, code, bloom)
        self.ctx.notify("repository")
        return {"done": True}

    def api_studio_same(self, id):  # noqa: A002
        """Same document: the Duplicates page's own flow (confirmation, backup, keeps the processed copy)."""
        from app.ui import studio_api
        pair = studio_api._find_pair(self.ctx.db, id.partition(":")[2])
        if pair is None:
            return {"done": True}
        if pair.to_delete() is None:                 # both processed: decide on the Duplicates page
            self.window.open_legacy("duplicates")
            return {"done": False}
        self.window.pages["duplicates"].same(pair)
        return {"done": studio_api._find_pair(self.ctx.db, pair.key) is None}

    def api_studio_files(self, subject="", query=""):
        from app.ui import studio_api
        return studio_api.vault_files(self.ctx, subject or None, query)

    def api_studio_items(self, subject="", query=""):
        from app.ui import studio_api
        return studio_api.vault_items(self.ctx, subject or None, query)

    def api_studio_search(self, subject="", query=""):
        from app.ui import studio_api
        return studio_api.vault_search(self.ctx, subject or None, query)

    def api_studio_inspector(self, source_id):
        from app.ui import studio_api
        return studio_api.inspector(self.ctx, int(source_id))

    def api_studio_curriculum(self, subject=""):
        from app.ui import studio_api
        return studio_api.curriculum_matrix(self.ctx, subject or None)

    def api_studio_point(self, code):
        from app.ui import studio_api
        return studio_api.point(self.ctx, code)

    def api_studio_cartoon(self, code):
        from app.ui import studio_api
        return studio_api.cartoon(self.ctx, code)

    def api_studio_cartoon_file(self, code):
        """Add the picture from a file the person chooses."""
        from PySide6.QtGui import QImage
        from PySide6.QtWidgets import QFileDialog
        from app.ui import studio_api
        path, _ = QFileDialog.getOpenFileName(self.window, "Choose the cartoon picture", "", "Pictures (*.png *.jpg *.jpeg *.webp *.bmp)")
        if not path:
            return None
        image = QImage(path)
        if image.isNull():
            raise Notice("That file could not be read as a picture.")
        studio_api.cartoon_store(self.ctx, code, image)
        return studio_api.cartoon(self.ctx, code)

    def api_studio_cartoon_paste(self, code):
        """Add the picture that was copied (right-click > Copy image in the browser, or a screenshot)."""
        from PySide6.QtGui import QGuiApplication
        from app.ui import studio_api
        image = QGuiApplication.clipboard().image()
        if image.isNull():
            raise Notice("There is no picture on the clipboard. Copy the picture first (right-click it > Copy image).")
        studio_api.cartoon_store(self.ctx, code, image)
        return studio_api.cartoon(self.ctx, code)

    def api_studio_cartoon_text(self, code, about="", alt=""):
        from app.core import cartoons
        from app.ui import studio_api
        cartoons.save_text(self.ctx.paths, code, about, alt)
        return studio_api.cartoon(self.ctx, code)

    def api_studio_cartoon_remove(self, code):
        from app.core import cartoons
        from app.ui import studio_api
        cartoons.remove(self.ctx.paths, code)
        return studio_api.cartoon(self.ctx, code)

    def api_studio_copy(self, text):
        from PySide6.QtGui import QGuiApplication
        QGuiApplication.clipboard().setText(str(text))
        return True

    def api_studio_open_original(self, source_id=None, source_key=None):
        from app.core import duplicates
        from app.ui.duplicates_ui import open_original
        doc = next((d for d in duplicates.documents(self.ctx.db)
                    if (source_id is not None and d.source_id == int(source_id)) or (source_key and d.source_key == source_key)),
                   None)
        if doc is None or not open_original(self.ctx.paths, doc, self.ctx.db, self.ctx.settings):
            raise Notice("The original file isn't on this computer. Use Documents > Find missing files.")
        return {"done": True}

    def api_studio_run_ai(self, source_id=None):
        """The AI step goes through the copy-paste window, as before (Jane has no AI key)."""
        from app.core import repository
        page = self.window.pages["repository"]
        if source_id is None:
            page._next_ai()
            return {"done": True}
        row = next((r for r in repository.list_sources(self.ctx.db, None, None, None, None, None)
                    if r["source_id"] == int(source_id)), None)
        if row:
            page.open_ai(row)
        return {"done": True}

    def api_studio_map_pages(self, source_id=None):
        """1b: which textbook / workbook pages teach each objective - the same copy-paste window style."""
        from app.ui.pagemap_ui import open_pagemap
        open_pagemap(self.window, self.ctx, int(source_id) if source_id is not None else None)
        return {"done": True}

    def api_studio_link_reports(self):
        from app.ui.lessonprompt_ui import open_reportmap
        open_reportmap(self.window, self.ctx)
        return {"done": True}

    def api_studio_lesson_prompts(self):
        from app.ui.lessonprompt_ui import open_lessonprompts
        open_lessonprompts(self.window, self.ctx)
        return {"done": True}

    def api_studio_page_decide(self, id, decision):  # noqa: A002
        from app.core import pagemap
        pagemap.decide(self.ctx.db, int(id), decision)
        self.ctx.notify("repository")
        return {"done": True}

    def api_studio_read_text(self, source_id=None):
        k = getattr(self.ctx, "knowledge", None)
        ok, why = k.allowed() if k else (False, "Text reading isn't available here.")
        if not ok:
            raise Notice(why)
        k.start(manual=True)
        return {"done": True}


class _Page(QWebEnginePage):  # type: ignore[misc]
    """Links to websites open in the browser; the app's own pages stay inside. Script errors go to the log."""
    errors: list

    def javaScriptConsoleMessage(self, level, message, line, source):  # noqa: N802 - Qt name
        if level == QWebEnginePage.JavaScriptConsoleMessageLevel.ErrorMessageLevel:
            if not hasattr(self, "errors"):
                self.errors = []
            self.errors.append(f"{message} (line {line})")
            from app.logging_setup import get_logger
            get_logger().warning("Screen script error: %s (%s:%s)", message, source.rsplit("/", 1)[-1], line)

    def acceptNavigationRequest(self, url, nav_type, is_main_frame):  # noqa: N802 - Qt name
        if url.scheme() in ("http", "https", "mailto"):
            QDesktopServices.openUrl(url)
            return False
        return super().acceptNavigationRequest(url, nav_type, is_main_frame)


class WebShell(QWebEngineView):  # type: ignore[misc]
    def __init__(self, window, theme: str = "dark", page_file: str = "index.html"):
        super().__init__()
        self.bridge = Bridge(window)
        page = _Page(self)
        page.setBackgroundColor(QColor(BG.get(theme, BG["dark"])))
        self.setPage(page)
        self.channel = QWebChannel(page)
        self.channel.registerObject("bridge", self.bridge)
        page.setWebChannel(self.channel)
        self.setContextMenuPolicy(Qt.NoContextMenu)
        self.load(QUrl.fromLocalFile(str(resource_path(f"web/{page_file}"))))

    def set_background(self, theme: str) -> None:
        self.page().setBackgroundColor(QColor(BG.get(theme, BG["dark"])))
