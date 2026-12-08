"""0.26.0: the learner's app shows only what a family needs; support opens the rest with a code."""
from __future__ import annotations

import os
from datetime import datetime

import pytest

from app import edition, support
from app.config import Paths, Settings
from app.core import backup, planner, sessions, updater
from app.db.connection import Database


@pytest.fixture
def student(monkeypatch):
    monkeypatch.setattr(edition, "EDITION", "student")
    monkeypatch.setattr(support, "HASH", support._digest("TEST-CODE"))      # the real code is not in the repository
    support.lock()
    yield
    support.lock()


def test_support_code(student):
    assert not support.shown()
    assert not support.unlock("wrong") and not support.shown()
    assert support.unlock("test code") and support.shown()                   # spaces, dashes and case don't matter
    support.lock()
    assert not support.shown()


def test_automatic_things_have_no_off_switch(student, tmp_path):
    s = Settings(tmp_path / "settings.json")
    s.set("backup", {"auto_enabled": False})
    s.set("updates", {"auto_check": False})
    assert backup.auto_backup_due(s) and updater.check_due(s)
    assert planner._rest_day(s) is None
    paths = Paths(tmp_path)
    paths.ensure()
    db = Database(paths)
    db.open()
    try:
        assert sessions.wellbeing_warnings(db, s, datetime(2026, 12, 13, 23, 0)) == []      # a Sunday, late
    finally:
        db.close()


def test_charges_are_listed_by_session():
    from app.ui.webshell import by_session
    chat = lambda at, amount=-100, level="lite/MATH", lesson=None: {"at": at, "kind": "chat", "amount": amount,
                                                                     "level": level, "lesson": lesson}
    rows = [chat(10000), chat(9900), chat(9000), chat(2000), chat(1900, level="lite/ENG"),
            chat(1800, lesson="REF-1", amount=-700), {"at": 100, "kind": "topup", "amount": 5000}]
    out = by_session(rows)
    assert [(r["at"], r["amount"]) for r in out] == [(10000, -300), (2000, -100), (1900, -100), (1800, -700), (100, 5000)]


def test_learner_screens(student, tmp_path, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("CAMJR_CLASSIC_UI", "1")
    from PySide6.QtWidgets import QApplication, QInputDialog, QLabel
    QApplication.instance() or QApplication([])
    from app.core import content
    from app.ui import web_api
    from app.ui.main_window import MainWindow
    from app.ui.widgets import AppContext
    paths = Paths(tmp_path)
    paths.ensure()
    settings = Settings(paths.settings)
    content.set_role(settings, "student")
    db = Database(paths)
    db.open()
    win = MainWindow(AppContext(paths, settings, db))
    try:
        page = win.pages["settings"]
        win.show_page("settings")
        titles = {w.text() for w in page.findChildren(QLabel) if w.objectName() == "CardTitle"} or \
            {w.text() for w in page.findChildren(QLabel)}
        for gone in ("AI tutor for each subject", "Export student data", "Repository and assessment rules", "Wellbeing",
                     "Premium tutor", "About this version"):
            assert gone not in titles, gone
        assert {"Updates", "Consent"} <= titles
        assert page.content_card.frame.isHidden() and page.backup_frame.isHidden()
        assert page.about.text() == "<b>CamJr " + __import__("app.config", fromlist=["x"]).APP_VERSION + "</b>"
        assert win.navs["review"].isHidden()
        win.show_page("evidence")
        assert win.current == "home"
        shell = web_api.shell(win.ctx)
        assert shell["show_review"] is False and shell["review"] == 0
        # five clicks on the version number, then the code
        monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("TEST-CODE", True))
        win.show_page("settings")
        for _ in range(5):
            page._version_tapped()
        assert not page.content_card.frame.isHidden() and not page.backup_frame.isHidden()
        assert not win.navs["review"].isHidden()
        win.show_page("evidence")
        assert win.current == "evidence"
    finally:
        win.shutdown()
        db.close()


def test_footnote_links_open_when_clicked(student, tmp_path, monkeypatch):
    """0.27.0: the links looked right but a click did nothing, so this clicks them."""
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from app.ui.widgets import label
    link = label("<a href='privacy'>Privacy</a>")
    opened = []
    link.linkActivated.connect(opened.append)
    link.resize(200, 30)
    link.show()
    app.processEvents()
    QTest.mouseClick(link, Qt.LeftButton, Qt.NoModifier, QPoint(10, 15))
    link.close()
    assert opened == ["privacy"]
