"""The conversation area of a lesson (0.19.3): a web page that types the tutor's replies, in the app's theme.
Without the web engine (classic screens, unit tests) a plain text area is used."""
from __future__ import annotations

import html
import json
import re

from PySide6.QtCore import QSize, QUrl
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QTextBrowser, QVBoxLayout, QWidget

from app.config import resource_path
from app.ui import webshell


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
        if m["role"] == "assistant" and "<session_report>" in text:
            text = re.sub(r"<session_report>.*?(</session_report>|\Z)", "", text, flags=re.S).strip()
            if not text:
                continue
        out.append({"role": m["role"], "content": text})
    return out


class ChatView(QWidget):
    def __init__(self, settings):
        super().__init__()
        self.settings = settings
        self.messages: list[dict] = []
        self._ready = False
        self._data: dict | None = None
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        self.web = None
        self.text = None
        if webshell.usable() and not settings.get("classic_ui"):
            from PySide6.QtCore import Qt
            self.web = webshell.QWebEngineView()
            page = webshell._Page(self.web)
            page.setBackgroundColor(QColor(webshell.BG[self._theme()]))
            self.web.setPage(page)
            self.web.setContextMenuPolicy(Qt.NoContextMenu)
            self.web.loadFinished.connect(self._loaded)
            self.web.load(QUrl.fromLocalFile(str(resource_path("web/lesson.html"))))
            v.addWidget(self.web)
        else:
            self.text = QTextBrowser()
            self.text.setOpenLinks(False)
            v.addWidget(self.text)

    def sizeHint(self):  # noqa: N802 - Qt name: ask for little, take what the window leaves (so the answer box shows)
        return QSize(600, 200)

    def _theme(self) -> str:
        if self.settings.get("high_contrast"):
            return "hc"
        return "light" if self.settings.get("ui_theme") == "light" else "dark"

    def show_chat(self, messages: list[dict], pending: str | None = None, waiting: bool = False, animate: bool = False):
        self.messages = readable(messages)
        shown = self.messages + ([{"role": "user", "content": pending}] if pending else [])
        if self.text is not None:
            self.text.setHtml("".join(bubble(m["role"], m["content"]) for m in shown) or "<p>Your lesson starts here.</p>")
            bar = self.text.verticalScrollBar()
            bar.setValue(bar.maximum())
            return
        self._data = {"messages": self.messages,
                      "pending": pending, "waiting": waiting, "animate": animate}
        self._push()

    def retheme(self):
        if self.web is not None and self._data is not None:
            self._data["animate"] = False
            self.web.page().setBackgroundColor(QColor(webshell.BG[self._theme()]))
            self._push()

    def _loaded(self, ok):
        self._ready = bool(ok)
        zoom = max(0.8, min(1.6, int(self.settings.get("font_size", 11)) / 11))
        self.web.setZoomFactor(zoom)
        self._push()

    def _push(self):
        if self._ready and self._data is not None:
            data = json.dumps({**self._data, "theme": self._theme()}).replace("<", "\\u003c")
            self.web.page().runJavaScript(f"Lesson.set({data})")

    def toPlainText(self) -> str:  # noqa: N802 - the same call as the plain text area
        if self.text is not None:
            return self.text.toPlainText()
        return "\n".join(m["content"] for m in self.messages)
