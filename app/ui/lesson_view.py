"""The lesson screen's view (0.19.4): a web page with the tutor's spoken line, the notebook, the answer box and the
lesson's buttons. Without the web engine (classic screens, unit tests) a plain text area is used and the panel keeps
its own answer box and buttons."""
from __future__ import annotations

import html
import json

from PySide6.QtCore import QObject, QSize, Qt, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QTextBrowser, QVBoxLayout, QWidget

from app.config import resource_path
from app.premium import notebook
from app.ui import voice, webshell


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


BACKGROUND = "#07090d"                        # must match --bg in app/web/lesson.css


class _Host(QObject):
    """What the page may ask the app to do - a short list, nothing else is reachable from the page."""
    started = Signal(int, int)
    done = Signal(int)
    silent = Signal(int)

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

    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.messages: list[dict] = []
        self.title = ""
        self._ready = False
        self._data: dict | None = None
        self._controls = {"canType": False, "canEnd": False}
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        self.web = None
        self.text = None
        self.speaker = None
        self._voice_offer = (False, 0)       # (the server has a voice, paise for a reply)
        self._voice_note = ""
        if webshell.usable() and not settings.get("classic_ui"):
            from PySide6.QtWebChannel import QWebChannel
            self.speaker = voice.Voice(self)
            self.host = _Host(self)
            self.speaker.started.connect(self.host.started)
            self.speaker.done.connect(self.host.done)
            self.speaker.silent.connect(self.host.silent)
            self.speaker.gave_up.connect(self._voice_gave_up)
            self.web = webshell.QWebEngineView()
            page = webshell._Page(self.web)
            page.setBackgroundColor(QColor(BACKGROUND))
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
        self._data = {**notebook.screen(messages), "title": self.title, "waiting": waiting, "speak": animate}
        self._push()

    def retheme(self):
        """The lesson screen is always dark, whatever the app's theme."""

    def set_voice(self, on_offer: bool, paise_per_reply: int, fetch) -> None:
        """What the server offers. Nothing is fetched unless the learner has switched the voice on."""
        self._voice_offer = (bool(on_offer), int(paise_per_reply))
        if self.speaker is not None:
            self.speaker.fetch = fetch if on_offer else None
            self._call("controls", self._voice_state())

    def _voice_state(self) -> dict:
        offered, paise = self._voice_offer
        offered = offered and self.speaker is not None and self.speaker.available()
        return {"voice": offered, "voiceOn": offered and bool(self.settings.get("tutor_voice")),
                "price": f"₹{paise / 100:.2f}", "voiceNote": self._voice_note}

    def _voice_gave_up(self, why: str) -> None:
        self.settings.set("tutor_voice", False)
        self._voice_note = {"slow": "The voice was too slow, so it is off.",
                            "credit": "Not enough credit for the voice, so it is off.",
                            "off": "The voice is not available just now."}.get(why, "The voice did not work, so it is off.")
        self._call("controls", self._voice_state())

    def set_controls(self, can_type: bool, can_end: bool) -> None:
        self._controls = {"canType": bool(can_type), "canEnd": bool(can_end)}
        self._call("controls", self._controls)

    def restore(self, text: str) -> None:
        """A message that did not get through goes back into the answer box."""
        self._call("restore", text)

    def handle(self, m: dict) -> None:
        kind = m.get("type")
        if kind == "send" and isinstance(m.get("text"), str):
            self.send.emit(m["text"][:4000])
        elif kind == "end":
            self.end.emit()
        elif kind == "later":
            self.later.emit()
        elif kind == "voice":
            self.settings.set("tutor_voice", bool(m.get("on")))
            self._voice_note = ""
            if m.get("on"):
                self.speaker.reset()
            else:
                self.speaker.stop()
        elif kind == "speak":
            ident = int(m.get("id") or 0)
            if not (self.settings.get("tutor_voice") and self._voice_offer[0] and self.isVisible()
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
        zoom = max(0.8, min(1.6, int(self.settings.get("font_size", 11)) / 11))
        self.web.setZoomFactor(zoom)
        self._push()

    def _call(self, name: str, arg=None) -> None:
        if self._ready:
            data = "" if arg is None else json.dumps(arg).replace("<", "\\u003c")
            self.web.page().runJavaScript(f"typeof Lesson === 'object' && Lesson.{name}({data})")

    def _push(self):
        if self._data is not None:
            self._call("set", {**self._data, **self._controls, **self._voice_state()})

    def toPlainText(self) -> str:  # noqa: N802 - the same call as the plain text area
        if self.text is not None:
            return self.text.toPlainText()
        return "\n".join(m["content"] for m in self.messages)
