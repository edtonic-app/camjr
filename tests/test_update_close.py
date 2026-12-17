"""0.53.1: after an in-app update the old app must really end, or the installer cannot replace it."""
import types
from pathlib import Path

import pytest

from app import main
from app.ui import main_window


class Ended(Exception):
    pass


def test_windows_ends_the_process_after_saving(monkeypatch):
    order = []
    win = types.SimpleNamespace(shutdown=lambda: order.append("saved"))

    def finish(w, rc):
        order.append("ended")
        raise Ended
    monkeypatch.setattr(main, "finish", finish)
    monkeypatch.setattr(main_window, "sys", types.SimpleNamespace(platform="win32"))
    with pytest.raises(Ended):
        main_window.MainWindow.close_for_update(win)
    assert order == ["saved", "ended"]


def test_silent_installer_ends_a_stuck_app():
    iss = (Path(__file__).resolve().parents[1] / "packaging" / "installer.iss").read_text(encoding="utf-8")
    body = iss.split("function PrepareToInstall", 1)[1].split("function UpdateReadyMemo", 1)[0]
    assert "if not WizardSilent then" in body
    assert "taskkill.exe" in body and "/F /IM {#AppExe}" in body
    assert "/T " not in body      # the installer is a child of the app: killing the tree would kill the update
