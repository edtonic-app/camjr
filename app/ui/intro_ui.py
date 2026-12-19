"""The two short videos: a tour for the student, and an optional one for parents. 0.66.0: they are recordings of the real
screens with a voice (app/web/media/*.webm, WebM because the web engine has no H.264), played by a small page
(app/web/intro.html) in a window of their own, so the welcome window and the Help screen show the same thing."""
from __future__ import annotations

from urllib.parse import urlencode

from PySide6.QtCore import Qt, QUrl, QUrlQuery
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWebEngineCore import QWebEngineSettings
from PySide6.QtWidgets import QDialog, QVBoxLayout

from app.config import resource_path
from app.logging_setup import log_error
from app.ui import webshell

SEEN_OFF = "intro_off"          # the student ticked "Don't show this again"


def url_for(kind: str, **params) -> QUrl:
    url = QUrl.fromLocalFile(str(resource_path("web/intro.html")))
    q = QUrlQuery()
    q.setQuery(urlencode({"kind": kind, **{k: v for k, v in params.items() if v not in (None, "")}}))
    url.setQuery(q)
    return url


class IntroDialog(QDialog):
    def __init__(self, parent, settings, kind: str = "student", **params):
        super().__init__(parent)
        self.settings = settings
        self.kind = "parent" if kind == "parent" else "student"
        self.setWindowTitle("CamJr for parents" if self.kind == "parent" else "Meet your tutor")
        area = QGuiApplication.primaryScreen().availableGeometry()
        self.resize(min(1100, area.width() - 60), min(680, area.height() - 80))
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        self.web = webshell.QWebEngineView(self)
        self.web.page().setBackgroundColor(QColor("#14305c"))
        self.web.setContextMenuPolicy(Qt.NoContextMenu)
        self.web.settings().setAttribute(QWebEngineSettings.PlaybackRequiresUserGesture, False)   # the video starts by itself
        self.web.titleChanged.connect(self._title)
        self.web.load(url_for(self.kind, **params))
        v.addWidget(self.web)

    def _title(self, title: str) -> None:
        if not title.startswith("done:"):
            return
        if title.endswith("1") and self.kind == "student":
            self.settings.set(SEEN_OFF, True)
        self.accept()


def play(parent, settings, kind: str = "student", **params) -> bool:
    """Show one of the videos. False when this computer has no web engine (the classic screens)."""
    if not webshell.usable():
        return False
    try:
        IntroDialog(parent, settings, kind, **params).exec()
    except Exception as exc:  # noqa: BLE001 - a video must never stop the app
        log_error("The video could not be shown", exc)
        return False
    return True


def welcome_student(parent, settings) -> None:
    """After start-up: the student's tour, until "Don't show this again" is ticked."""
    if not settings.get(SEEN_OFF):
        play(parent, settings, "student", name=str(settings.get("display_name") or "").split(" ")[0])
