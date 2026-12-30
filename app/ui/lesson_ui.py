"""The lesson screen inside CamJr (0.18.0): chat with the tutor, paid with credits (learner's app).

The teaching brief is built on the credits server. This screen only shows the chat, sends the student's messages
(with the student's own records for the objective, see app/premium/lesson.py) and, at the end, asks the tutor for the
session report, which the app's own checker then accepts or rejects as before.

When the server says this computer is not linked, or consent is missing, the sign-in gate opens (a parent signs in with
Google) and the message is sent again afterwards.
"""
from __future__ import annotations

import time

from PySide6.QtCore import QEventLoop, Qt, QTimer, Signal
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QLabel, QPlainTextEdit, QVBoxLayout, QWidget

from app.core import chapter_pictures, lesson_tools, mistakes, powerplan, sessions
from app.logging_setup import get_logger
from app.premium import rupees
from app.ui.lesson_view import ChatView
from app.ui import web_api
from app.premium.client import PremiumError, client_for
from app.premium.lesson import GATE_CODES, LessonChat, LessonError, friendly, noted
from app.premium import ending, notebook, progress
from app.ui.widgets import ask, banner, button, clear_layout, hrow, label, run_responsive, show_error, toast, warn


class LessonPanel(QWidget):
    finished = Signal(object)          # the SubmitResult of the report

    def __init__(self, page):
        super().__init__()
        self.page = page
        self.ctx = page.ctx
        self.chat: LessonChat | None = None
        self.account = None
        self.busy = False
        v = QVBoxLayout(self)
        self.head = label("", "H2")
        self.head.setWordWrap(True)
        v.addWidget(self.head)
        self.sub = label("", "Muted")
        self.sub.setWordWrap(True)
        v.addWidget(self.sub)
        top = QHBoxLayout()
        # 0.19.3: no level box or credit line during a lesson (the level is chosen in the sidebar); both are still
        # kept up to date for the messages that need them
        self.level = QComboBox()
        self.level.currentIndexChanged.connect(self._level_changed)
        self.level.activated.connect(self._level_picked)
        self.level.setParent(self)
        self.level.hide()
        self.balance = label("", "Muted")
        self.balance.setParent(self)
        self.balance.hide()
        top.addStretch(1)
        self.topup_btn = button("Add credit...", None, self._topup)
        self.topup_btn.setVisible(False)
        top.addWidget(self.topup_btn)
        v.addLayout(top)
        self.note_box = QVBoxLayout()
        v.addLayout(self.note_box)
        self.view = ChatView(self.ctx.settings)
        self.view.setMinimumHeight(180)
        v.addWidget(self.view, 1)
        self.input = QPlainTextEdit()
        self.input.setPlaceholderText("Type your answer or question here. Ctrl+Enter sends.")
        self.input.setFixedHeight(64)
        v.addWidget(self.input)
        self.send_btn = button("Send", "Primary", self._send_clicked)
        self.end_btn = button("End session && save", None, self._end,
                              "The tutor writes the report of this session and the app records your progress.")
        self.later_btn = button("Exit", None, self._later, "Your work is saved. Carry on from Home when you like.")
        v.addLayout(hrow(self.later_btn, None, self.end_btn, self.send_btn))
        self.input.installEventFilter(self)
        self._picture = ""
        self.view.send.connect(self._web_send)
        self.view.end.connect(self._end)
        self.view.later.connect(self._later)
        self.view.chosen.connect(self._chosen)
        self.view.theme.connect(lambda t: self.page.window().set_ui_theme(t))
        self.view.marked.connect(self._marked)
        if self.view.web is not None:      # 0.19.4: the page has its own title, answer box and buttons
            v.setContentsMargins(0, 0, 0, 0)
            v.setSpacing(0)
            for w in (self.head, self.sub, self.input, self.send_btn, self.end_btn, self.later_btn):
                w.hide()

    # ------------------------------------------------------------ events
    def eventFilter(self, obj, ev):
        from PySide6.QtCore import QEvent
        if obj is self.input and ev.type() == QEvent.KeyPress and ev.key() in (Qt.Key_Return, Qt.Key_Enter) \
                and ev.modifiers() & Qt.ControlModifier:
            self._send_clicked()
            return True
        return super().eventFilter(obj, ev)

    def _marked(self, marks: dict) -> None:
        if self.chat and self.chat.started:
            self.chat.marks = marks
            self.chat.save()

    # ------------------------------------------------------------ opening
    def open(self, session_id: int) -> None:
        if self.busy:                    # a lesson is still being saved or answered: leave it alone
            return
        started = time.perf_counter()
        db = self.ctx.db
        s = sessions.get_session(db, session_id)
        self.session = s
        self.view.ending(None)
        self.view.power, self.view.plan = False, None
        title, wording = web_api.lesson_title(db, s)
        self.head.setText(f"{s['subject_name']}: {title}")
        self.view.title = f"{s['subject_name']} · {title}"
        self.sub.setText(wording)
        self.chat = LessonChat(db, self.ctx.settings, client_for(self.ctx), session_id)
        new = not self.chat.started
        self.view.loading(ending.opening(0, self.view.title, new))      # 0.31.0: say what is happening
        self.chat.level = web_api.tutor_level(self.ctx.settings)     # one level, chosen in the sidebar or here
        self.view.subject = s["subject_code"]
        self.view.levels = None if s.get("power_error_id") else \
            web_api.thinking_steps(db, s["subject_code"], s["objectives"][0]["lo_id"])
        self.view.tier = self.chat.level.capitalize()
        self.view.tools = lesson_tools.chosen(self.ctx.settings, s["subject_code"])
        self.view.pictures, self.view.picture, self._picture = True, "", ""
        self.view.set_quick(chapter_pictures.infograph(db.paths, s["objectives"][0]["lo_code"]) if "quick" in self.view.tools else "")
        self.view.set_marks(self.chat.marks)
        self._note("")
        self._render()
        drawn = time.perf_counter()
        try:
            self.view.loading(ending.opening(1, self.view.title, new))
            ready = self._load_account()
            loaded = time.perf_counter()
            first = ready and not self.chat.started and not self.busy
            if first:
                self.view.loading(ending.opening(2, self.view.title, new))
                self._exchange(lambda: self.chat.begin(self._net()), "Your tutor is getting ready...")
            if ready and self.chat.started:                  # everything is in: tick the last step, then show it
                self.view.loading(ending.opening(3, self.view.title, new))
                self._beat(450)
        finally:
            self.view.loading(None)
        get_logger().info("Lesson opened (%s): screen %.1f s, account %.1f s, first reply %s",
                          "new" if first else "resumed" if self.chat.started else "not ready",
                          drawn - started, loaded - drawn,
                          f"{time.perf_counter() - loaded:.1f} s" if first else "none")

    def _beat(self, ms: int) -> None:
        """Gives the page time to show a step as done before the next thing happens."""
        if self.view.web is not None:
            loop = QEventLoop()
            QTimer.singleShot(ms, loop.quit)
            loop.exec()

    def _net(self, busy_text: str | None = None):
        """How the chat reaches the server: the network call runs on a background thread (the window keeps drawing);
        everything that touches the database stays on this thread."""
        return lambda body: run_responsive(self.chat.deliver, body, busy_text=busy_text, parent=self.page)

    def _load_account(self) -> bool:
        """Credits and levels. False when the lesson cannot go on yet (and says why on screen)."""
        c = client_for(self.ctx)
        try:
            self.account = run_responsive(c.account, busy_text=None if self.view.web else "Getting your lesson ready...",
                                          parent=self.page)
        except PremiumError as exc:
            if exc.code in GATE_CODES:
                return self._through_gate()
            self._note(f"<b>Could not connect:</b> {friendly(exc)} Your lesson is saved; try again in a moment.", "warn")
            self._enable(False)
            return False
        a = self.account
        progress.keep_rules(self.ctx.settings, a.progress)
        subject = self.session["subject_code"]
        self.level.blockSignals(True)
        self.level.clear()
        for lv in a.levels:
            if lv.ready and lv.serves(subject):
                self.level.addItem(f"{lv.name} (about {rupees(lv.estimate_paise)} a message)", lv.id)
        want = self.chat.level if self.chat else web_api.tutor_level(self.ctx.settings)
        self.level.setCurrentIndex(max(0, self.level.findData(want)))
        self.level.blockSignals(False)
        self._level_changed()
        self._show_balance()
        if a.blocked:
            self._note("This account is paused. Please tell the person who runs CamJr.", "warn")
            self._enable(False)
            return False
        if self.level.count() == 0:
            self._note("No tutor level is ready for this subject yet. Please tell the person who runs CamJr.", "warn")
            self._enable(False)
            return False
        if a.balance_paise <= 0:
            self._note("<b>You have no credit.</b> Add credit to start or carry on with the lesson. Your chat is saved.", "warn")
            self.topup_btn.setVisible(a.topup.enabled)
            self._enable(False)
            return False
        self._note("")
        self._enable(True)
        return True

    def _through_gate(self) -> bool:
        """The server says a parent has to link this computer or finish consent: open the sign-in gate."""
        from app.ui.account_ui import open_gate
        open_gate(self.page.window(), self.ctx)
        if client_for(self.ctx).is_linked():
            return self._load_account()
        self._note("This computer is not linked yet. A parent or guardian signs in with Google to link it.", "warn")
        self._enable(False)
        return False

    # ------------------------------------------------------------ the screen
    def _note(self, text: str, kind: str = "info") -> None:
        clear_layout(self.note_box)
        if text:
            self.note_box.addWidget(banner(text, kind))

    def _enable(self, on: bool) -> None:
        for w in (self.input, self.send_btn, self.level):
            w.setEnabled(on)
        self._enable_end(bool(self.chat and self.chat.started) and not self.busy)

    def _enable_end(self, on: bool) -> None:
        self.end_btn.setEnabled(on)
        self.view.set_controls(self.input.isEnabled(), on)

    def _show_balance(self, charge: int | None = None) -> None:
        if not self.account:
            return
        text = f"Credit left: <b>{rupees(self.account.balance_paise)}</b>"
        if charge:
            text += f" (that message cost {rupees(charge)})"
        self.balance.setText(text)

    def _to_lesson(self) -> None:
        """Power Up's one way out for a learner who can't do it: the whole lesson on that objective. The mistake stays
        on their list."""
        if not self.chat or not self.session.get("power_error_id"):
            return
        window = self.page.window()
        self.chat.save()
        window.power_plan = []
        self.page.session_id = None
        first = next((o for o in self.session["objectives"] if o["role"] == "primary"), self.session["objectives"][0])
        window.start_session(self.session["subject_code"], first["lo_id"], "tutoring")

    def _plan(self) -> dict | None:
        """A Power Up session's timeline: its parts in order, the one on screen, and whether that one is done."""
        error_id = getattr(self, "session", {}).get("power_error_id") if self.chat else None
        if not error_id:
            return None
        planned = getattr(self.page.window(), "power_plan", None) or []
        if error_id not in [p["id"] for p in planned]:      # one mistake, picked by the learner
            planned = [{"id": error_id, "single": "", "subject_name": ""}]
        ids = [p["id"] for p in planned]
        at = ids.index(error_id)

        def done(i):
            m = mistakes.get(self.ctx.db, i)
            return not m or m["stage"] in ("cracked", mistakes.CLEARED) or mistakes.proven_today(m)

        over = done(error_id) or notebook.screen(self.chat.messages)["finished"]
        parts = [{"label": " · ".join(x for x in (p["subject_name"], p["single"]) if x),
                  "done": i < at or (over if i == at else done(p["id"]))} for i, p in enumerate(planned)]
        later = [i for n, i in enumerate(ids) if n > at and not parts[n]["done"]]
        return {"parts": parts, "at": at, "offer": over, "next": later[0] if later else None}

    def _next_part(self) -> None:
        """The part on screen is done: show the timeline moving on, then open the next part or go back to Power Up."""
        plan = self._plan()
        if not plan or not plan["offer"]:
            return
        window = self.page.window()
        web = getattr(window, "web", None)
        self.chat.save()                     # this part stays on record; "Update my progress" counts it
        labels = [p["label"] for p in plan["parts"]]
        if plan["next"]:
            screen, pause = ending.next_part(labels, plan["at"], plan["at"] + 1), 2500
        else:
            planned = [p["id"] for p in getattr(window, "power_plan", None) or []]
            number = None
            if self.session["power_error_id"] in planned:
                number = powerplan.number(self.ctx.settings)
                powerplan.completed(self.ctx.settings)
                window.power_plan = []
            screen, pause = ending.session_over(number, labels if len(labels) > 1 else []), 3000
        self.busy = True                     # nothing else starts while it is on screen
        try:
            self.show_ending(screen)
            self._beat(pause)
        finally:
            self.busy = False
        self.view.ending(None)
        if not plan["next"]:
            window.lesson_from = "practice"
            self._later()
            if web is not None:
                window.show_web("practice", home=True)
            return
        self.page.session_id = None
        try:
            web.bridge.next_part(plan["next"])
        except Exception as exc:  # noqa: BLE001 - a part that will not open must not strand the learner
            toast(self, str(exc))
            self._leave()

    def show_ending(self, screen: dict) -> None:
        """An end screen, with its way out named after the menu the lesson was opened from."""
        back = getattr(self.page.window(), "lesson_back_label", None)
        buttons = [b if b["id"] != "home" or back is None else {**b, "label": back()} for b in screen.get("buttons", [])]
        self.view.ending({**screen, "buttons": buttons} if buttons else screen)

    def _leave(self) -> None:
        """Back to the menu the lesson was opened from (Home when that is not known)."""
        leave = getattr(self.page.window(), "leave_lesson", None)
        if leave is not None:
            leave()
        else:
            self.ctx.navigate.emit("home", None)
        self.page.go(0)

    def _render(self, pending: str | None = None, waiting: bool = False, animate: bool = False) -> None:
        self.view.power = bool(self.chat and self.session.get("power_error_id"))
        self.view.plan = self._plan()
        self.view.show_chat(self.chat.shown() if self.chat else [], pending, waiting, animate)

    def _level_picked(self, *_):
        """The student chose a level here: the sidebar shows the same one."""
        if self.level.currentData():
            self.ctx.settings.set("tutor_level", self.level.currentData())
            web = getattr(self.page.window(), "web", None)
            if web is not None:
                web.bridge.send("shell", web.bridge.api_shell())

    def use_level(self, level: str):
        """The sidebar changed the level while a lesson is open."""
        self.view.tier = str(level).capitalize()
        i = self.level.findData(level)
        if i >= 0:
            self.level.setCurrentIndex(i)

    def _level_changed(self, *_):
        if self.chat and self.level.currentData():
            self.chat.level = self.level.currentData()
            self.view.set_pictures(self._can_see(self.chat.level))

    def _can_see(self, level: str) -> bool:
        """Whether this tutor level can be shown a picture (True until the account says otherwise)."""
        levels = self.account.levels if self.account else []
        return next((bool(lv.images) for lv in levels if lv.id == level), True)

    def _topup(self) -> None:
        from app.ui.premium_learner_ui import TopupDialog
        if self.account is None:
            return
        TopupDialog(self.page, client_for(self.ctx), self.account).exec()
        self._load_account()
        if self.chat and not self.chat.started and self.input.isEnabled():
            self._exchange(lambda: self.chat.begin(self._net()), "Your tutor is getting ready...")

    # ------------------------------------------------------------ sending
    def _web_send(self, text: str) -> None:
        if self.input.isEnabled() and not self.busy:
            self.input.setPlainText(text)
            self._picture, self.view.picture = self.view.picture, ""
            self._send_clicked()

    def _send_clicked(self) -> None:
        text = self.input.toPlainText().strip()
        if not text or self.busy:
            return
        picture, self._picture = self._picture if self.chat and self._can_see(self.chat.level) else "", ""
        said = noted(text) if picture else text
        self.input.clear()
        if self._exchange(lambda: self.chat.send(text, self._net(), picture=picture), "Your tutor is thinking...", said):
            self.input.clear()
        else:
            self.input.setPlainText(text)                  # kept, so nothing typed is lost
            self.view.restore(text)

    def _exchange(self, fn, busy_text: str, said: str | None = None) -> bool:
        """One message to the tutor and its reply. True when it worked. Handles the sign-in gate, no credit and offline."""
        self.busy = True
        self._enable(False)
        self._render(pending=said, waiting=True)
        answered = False
        try:
            for attempt in (1, 2):
                try:
                    r = fn()
                except PremiumError as exc:
                    if exc.code in GATE_CODES and attempt == 1:
                        if self._through_gate():
                            continue
                        return False
                    if exc.code == "no_credits":
                        self._load_account()
                        return False
                    self._note(f"<b>The tutor did not answer.</b> {friendly(exc)} Your message is kept.", "warn")
                    return False
                except LessonError as exc:
                    self._note(str(exc), "warn")
                    return False
                if self.account:
                    self.account.balance_paise = r.balance_paise
                self._show_balance(r.charge_paise)
                self._render(animate=True)
                answered = True
                if r.finish == "length":
                    self._note("The tutor's last reply was cut short. You can ask it to carry on.", "info")
                else:
                    self._note("")
                return True
            return False
        finally:
            if not answered:
                self._render()
            self.busy = False
            on = bool(self.account and self.account.balance_paise > 0 and not self.account.blocked and self.level.count())
            self._enable(on)
            self._enable_end(bool(self.chat and self.chat.started))
            self.input.setFocus()

    # ------------------------------------------------------------ ending
    def _end(self) -> None:
        if not self.chat or not self.chat.started or self.busy:
            return
        # a real choice only when the student stops early; when the tutor has finished there is nothing to ask
        if notebook.screen(self.chat.messages).get("state") != "finished" and not ask(
                self, "Finish the lesson now?", "I'll save your results. You can't come back to this chat afterwards.",
                "Finish lesson", "Keep learning"):
            return
        self._finish()

    def _finish(self) -> None:
        self.busy = True
        self._enable(False)
        self.show_ending(ending.saving())
        busy_text = None if self.view.web else "Saving your lesson..."
        res = None

        def reached(n):
            self.show_ending(ending.saving(n))
            if n:
                self._beat(500)

        try:
            for attempt in (1, 2):
                try:
                    res = self.chat.finish(self._net(busy_text), reached)
                except PremiumError as exc:
                    if exc.code in GATE_CODES and attempt == 1 and self._through_gate():
                        continue
                    self._failed(friendly(exc))
                    return
                except LessonError as exc:
                    self._failed(str(exc))
                    return
                except Exception as exc:  # noqa: BLE001 - shown to the person, chat stays saved
                    self.view.ending(None)
                    show_error(self, "The lesson could not be finished. Your chat is saved.", exc)
                    return
                break
        finally:
            self.busy = False
            self._enable(bool(self.account and self.account.balance_paise > 0))
        if res is None:
            return
        self._render()
        self.busy = True                                       # nothing else starts while the last ticks show
        try:
            for n in (2, 3):
                self.show_ending(ending.saving(n))
                self._beat(500)
        finally:
            self.busy = False
        self.finished.emit(res)

    def _failed(self, why: str) -> None:
        if self.view.web is not None:
            self.show_ending(ending.failed(why))
        else:
            warn(self, "Lesson not finished", f"{why}\n\nNothing was lost: the chat is saved.")

    def _chosen(self, action: str) -> None:
        """A button on the end-of-lesson screen."""
        if self.busy:
            return
        self.view.ending(None)
        if action == "next_part":
            self._next_part()
        elif action == "lesson":
            self._to_lesson()
        elif action == "retry":
            self._finish()
        elif action == "home":
            self._leave()
            self.ctx.notify("session")
        elif action == "again":
            subject = self.session["subject_code"]
            self.page.go(0)
            self.page.open_with({"subject": subject})

    def _later(self) -> None:
        if self.chat:
            self.chat.save()                  # the session stays open: Home > Unfinished sessions brings the chat back
        self.page.session_id = None                   # left properly: starting another lesson asks nothing
        self._leave()                                 # back where the learner was, no questions
        self.ctx.notify("session")
        web = getattr(self.page.window(), "web", None)
        if web is not None and self.chat and self.chat.started:
            web.bridge.auto_progress()
