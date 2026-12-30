"""The lesson screen's view (0.19.4): a web page with the tutor's spoken line, the notebook, the answer box and the
lesson's buttons. Without the web engine (classic screens, unit tests) a plain text area is used and the panel keeps
its own answer box and buttons."""
from __future__ import annotations

import html
import json
import re
import threading

from PySide6.QtCore import QObject, QSize, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QTextBrowser, QVBoxLayout, QWidget

from app.config import resource_path
from app.premium import notebook
from app.speech import pack
from app.ui import ink, voice, webshell
from app.ui.widgets import ask


def bubble(role: str, text: str) -> str:
    """Plain-view message: plain text only, no fixed colours, so it reads in light and dark."""
    who = "You" if role == "user" else "Tutor"
    return f"<p><b>{who}</b><br>{html.escape(text).replace(chr(10), '<br>')}</p>"


def readable(messages: list[dict]) -> list[dict]:
    """What the learner should read: not the app's own requests to the tutor, and not the report meant for the app."""
    out = []
    for m in messages:
        text = m["content"]
        if m["role"] == "user" and (text == "END SESSION" or text.startswith("<correction_request")):
            continue
        if m["role"] == "assistant":
            text = notebook.as_text(text)
            if not text:
                continue
        out.append({"role": m["role"], "content": text})
    return out


BACKGROUND = {"dark": "#090e1a", "light": "#f0e4cc"}      # must match --bg in app/web/lesson.css
MAX_MARKS = 400_000                                      # characters of saved writing in one lesson
MAX_PICTURE = 1_200_000                                  # characters of the notebook picture sent to the tutor
_PICTURE = re.compile(r"data:image/(?:png|jpeg);base64,[A-Za-z0-9+/]+={0,2}")


class _Host(QObject):
    """What the page may ask the app to do - a short list, nothing else is reachable from the page."""
    started = Signal(int, int)
    done = Signal(int)
    silent = Signal(int)
    read = Signal(str, str)          # handwriting: (words, what went wrong)

    def __init__(self, view):
        super().__init__(view)
        self.view = view

    @Slot(str)
    def post(self, message: str) -> None:
        try:
            m = json.loads(message)
        except ValueError:
            return
        if isinstance(m, dict):
            # later, not inside the page's call: sending a message runs for as long as the tutor takes
            QTimer.singleShot(0, self.view, lambda: self.view.handle(m))


class ChatView(QWidget):
    send = Signal(str)
    end = Signal()
    later = Signal()
    theme = Signal(str)
    marked = Signal(object)
    chosen = Signal(str)             # a button on the end-of-lesson screen

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.messages: list[dict] = []
        self.title = ""
        self.tier = ""
        self.subject = ""
        self.levels: dict | None = None
        self.power = False              # Power Up: answer, or go to the lesson
        self.plan: dict | None = None   # Power Up: the session's timeline, and whether this part is done
        self.tools: list | None = None  # the lesson tools chosen in Settings
        self.pictures = True            # False: the chosen tutor level cannot see drawings
        self.quick = ""                 # the objective's one-page reference (a data URL), "" when it has none
        self._quick_sent = False
        self.picture = ""               # the notebook picture that came with the message being sent
        self.marks: dict = {}
        self.end_screen: dict | None = None
        self.load_screen: dict | None = None
        self.draft = False              # True: a new lesson is on show, so the answer box and marks start fresh
        self._ready = False
        self._data: dict | None = None
        self._controls = {"canType": False, "canEnd": False}
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        self.web = None
        self.text = None
        self.speaker = None
        self._voice_note = ""
        self.voice_folder = pack.folder(settings.path.parent)    # beside the records: updates leave it
        self.downloads = voice.downloads()
        if webshell.usable() and not settings.get("classic_ui"):
            from PySide6.QtWebChannel import QWebChannel
            self.speaker = voice.Voice(self)
            self.host = _Host(self)
            self.speaker.started.connect(self.host.started)
            self.speaker.done.connect(self.host.done)
            self.speaker.silent.connect(self.host.silent)
            self.speaker.gave_up.connect(self._voice_gave_up)
            self.downloads.progress.connect(self._download_progress)
            self.downloads.finished.connect(self._download_finished)
            self.web = webshell.QWebEngineView()
            page = webshell._Page(self.web)
            page.setBackgroundColor(QColor(BACKGROUND[self._theme()]))
            self.channel = QWebChannel(page)
            self.channel.registerObject("lesson", self.host)
            page.setWebChannel(self.channel)
            self.web.setPage(page)
            self.web.setContextMenuPolicy(Qt.NoContextMenu)
            self.web.loadFinished.connect(self._loaded)
            self.web.load(QUrl.fromLocalFile(str(resource_path("web/lesson.html"))))
            v.addWidget(self.web)
        else:
            self.text = QTextBrowser()
            self.text.setOpenLinks(False)
            v.addWidget(self.text)

    def sizeHint(self):  # noqa: N802 - Qt name: ask for little, take what the window leaves
        return QSize(600, 200)

    def show_chat(self, messages: list[dict], pending: str | None = None, waiting: bool = False, animate: bool = False):
        self.messages = readable(messages)
        shown = self.messages + ([{"role": "user", "content": pending}] if pending else [])
        if self.text is not None:
            self.text.setHtml("".join(bubble(m["role"], m["content"]) for m in shown) or "<p>Your lesson starts here.</p>")
            bar = self.text.verticalScrollBar()
            bar.setValue(bar.maximum())
            return
        self._data = {**notebook.screen(messages + ([{"role": "user", "content": pending}] if pending else [])), "title": self.title, "tier": self.tier, "maths": self.subject == "MATH",
                      "subject": self.subject, "levels": self.levels, "power": self.power, "plan": self.plan, "tools": self.tools, "pictures": self.pictures, "quick": bool(self.quick),
                      "waiting": waiting, "speak": animate}
        self._push()

    def ending(self, screen: dict | None) -> None:
        """The end-of-lesson screen over the lesson (None takes it away)."""
        self.end_screen = screen
        if self.web is not None:
            self._call("ending", screen or False)

    def loading(self, screen: dict | None) -> None:
        """The loading screen over the lesson (None: the lesson is ready to be seen)."""
        self.load_screen = screen
        if self.web is not None:
            self._call("loading", screen or False)

    def _theme(self) -> str:
        return "dark" if self.settings.get("ui_theme") == "dark" else "light"

    def retheme(self):
        """The lesson follows the learner's light or dark choice (0.23.0)."""
        if self.web is not None:
            self.web.page().setBackgroundColor(QColor(BACKGROUND[self._theme()]))
            self._call("controls", {"theme": self._theme()})

    def set_marks(self, marks: dict) -> None:
        """The writing saved with the lesson being opened."""
        self.marks = dict(marks or {})
        self.draft = True

    def _read_ink(self, strokes) -> None:
        good = isinstance(strokes, list) and 0 < len(strokes) <= 1500 and all(
            isinstance(s, list) and all(isinstance(p, list) and len(p) == 2
                                        and all(isinstance(n, (int, float)) for n in p) for p in s) for s in strokes)
        if not good:
            self.host.read.emit("", ink.NOTHING)
            return
        host = self.host

        def work():
            try:
                result = (ink.recognise(strokes), "")
            except ink.InkError as exc:
                result = ("", str(exc))
            try:
                host.read.emit(*result)
            except RuntimeError:        # the window has closed
                pass

        threading.Thread(target=work, daemon=True).start()

    # ------------------------------------------------------------ the voice
    def voice_possible(self) -> bool:
        return self.speaker is not None and voice.QAudioSink is not None

    def _voice_on(self) -> bool:
        return bool(self.voice_possible() and self.settings.get("tutor_voice") and pack.installed(self.voice_folder))

    def _voice_state(self) -> dict:
        if self._voice_on():
            self.speaker.use(voice.engine_for(self.voice_folder))
        note = self._voice_note
        if self.downloads.running():
            note = f"Downloading the voice: {self.downloads.percent}%"
        return {"voice": self.voice_possible(), "voiceOn": self._voice_on(),
                "downloading": self.downloads.running(), "voiceNote": note}

    def _voice_changed(self) -> None:
        self._call("controls", self._voice_state())

    def _turn_voice(self, on: bool) -> None:
        self._voice_note = ""
        if not on:
            if self.downloads.running():
                self.downloads.cancel()
                self.settings.set("tutor_voice", False)
            else:
                self.settings.set("tutor_voice", False)
                self.speaker.stop()
        elif pack.installed(self.voice_folder):
            self.settings.set("tutor_voice", True)
            self.speaker.reset()
        elif not self.downloads.running() and self.confirm_download():
            self.settings.set("tutor_voice", True)       # it starts speaking once the download is in
            self.downloads.start(self.voice_folder)
        self._voice_changed()

    def confirm_download(self) -> bool:
        return ask(self, "Shall I read the lesson aloud?",
                   f"I need to download my voice once (about {pack.DOWNLOAD_MB} MB). It stays on this computer, also "
                   "after updates. The lesson also works in text.", "Download voice", "Not now")

    def _download_progress(self, _percent: int) -> None:
        self._voice_changed()

    def _download_finished(self, result: str) -> None:
        if result:
            self.settings.set("tutor_voice", False)
            self._voice_note = "" if result == "cancelled" else result
        else:
            if self.speaker is not None:
                self.speaker.reset()
            self._voice_note = "The voice is ready."
        self._voice_changed()

    def _voice_gave_up(self, why: str) -> None:
        self.settings.set("tutor_voice", False)
        self._voice_note = ("This computer is too slow for the voice, so it is off." if why == "slow"
                            else "The voice did not work, so it is off.")
        self._voice_changed()

    def set_controls(self, can_type: bool, can_end: bool) -> None:
        self._controls = {"canType": bool(can_type), "canEnd": bool(can_end)}
        self._call("controls", self._controls)

    def set_quick(self, url: str) -> None:
        self.quick, self._quick_sent = url or "", False

    def set_pictures(self, on: bool) -> None:
        self.pictures = bool(on)
        if self._data is not None:
            self._data["pictures"] = self.pictures
        self._call("controls", {"pictures": self.pictures})

    def restore(self, text: str) -> None:
        """A message that did not get through goes back into the answer box."""
        self._call("restore", text)

    def handle(self, m: dict) -> None:
        kind = m.get("type")
        if kind == "send" and isinstance(m.get("text"), str):
            p = m.get("picture")
            self.picture = p if isinstance(p, str) and len(p) <= MAX_PICTURE and _PICTURE.fullmatch(p) else ""
            self.send.emit(m["text"][:4000])
        elif kind == "ending" and m.get("action") in ("again", "home", "retry", "back"):
            self.chosen.emit(m["action"])
        elif kind == "next_part":
            self.chosen.emit("next_part")
        elif kind == "lesson":
            self.chosen.emit("lesson")
        elif kind == "end":
            self.end.emit()
        elif kind == "later":
            self.later.emit()
        elif kind == "theme" and m.get("theme") in BACKGROUND:
            self.theme.emit(m["theme"])
        elif kind == "marks" and isinstance(m.get("marks"), dict) and len(json.dumps(m["marks"])) <= MAX_MARKS:
            self.marks = m["marks"]
            self.marked.emit(self.marks)
        elif kind == "ink":
            self._read_ink(m.get("strokes"))
        elif kind == "voice":
            self._turn_voice(bool(m.get("on")))
        elif kind == "speak":
            ident = int(m.get("id") or 0)
            if not (self._voice_on() and self.isVisible()
                    and self.speaker.say(ident, str(m.get("text") or "")[:600], str(m.get("next") or "")[:600])):
                self.host.silent.emit(ident)
        elif kind == "hush":
            self.speaker.stop()
        elif kind == "ready":
            self._push()

    def hideEvent(self, ev):  # noqa: N802 - Qt name: the tutor stops talking when the lesson is not on show
        if self.speaker is not None:
            self.speaker.stop()
            self._call("hush")
        super().hideEvent(ev)

    def _loaded(self, ok):
        self._ready = bool(ok)
        if self._data is not None:
            self.draft = True
        zoom = max(0.8, min(1.6, int(self.settings.get("font_size", 11)) / 11))
        self.web.setZoomFactor(zoom)
        self._push()

    def _call(self, name: str, arg=None) -> None:
        if self._ready:
            data = "" if arg is None else json.dumps(arg).replace("<", "\\u003c")
            self.web.page().runJavaScript(f"typeof Lesson === 'object' && Lesson.{name}({data})")

    def _push(self):
        if self._data is not None:
            extra = {"theme": self._theme()}
            if self.draft:
                extra.update(marks=self.marks, fresh_lesson=True)
                self.draft = False
            self._call("set", {**self._data, **self._controls, **self._voice_state(), **extra})
        if self.quick and not self._quick_sent and self._ready:       # the big picture is sent once, not with every message
            self._quick_sent = True
            self._call("quickImage", self.quick)
        self._call("ending", self.end_screen or False)
        self._call("loading", self.load_screen or False)

    def toPlainText(self) -> str:  # noqa: N802 - the same call as the plain text area
        if self.text is not None:
            return self.text.toPlainText()
        return "\n".join(m["content"] for m in self.messages)
