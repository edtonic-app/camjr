"""0.54.0: the cut-out and depth behind the 3D villain games."""
import io
import urllib.request
from types import SimpleNamespace

import pytest

from app.core import villain3d as V3

ID = "ab" * 12
VILLAIN = {"art": {"taunting": ID}}


@pytest.fixture
def paths(tmp_path):
    (tmp_path / "villains").mkdir()
    return SimpleNamespace(root=tmp_path)


def test_no_pictures_made_means_the_game_gets_none(paths):
    assert V3.art(paths, VILLAIN) == {}


def test_both_files_are_needed_before_the_game_gets_them(paths):
    (paths.root / "villains" / f"{ID}.mask.jpg").write_bytes(b"m")
    assert V3.art(paths, VILLAIN) == {}
    (paths.root / "villains" / f"{ID}.depth.jpg").write_bytes(b"d")
    got = V3.art(paths, VILLAIN)["taunting"]
    assert got["mask"].startswith("data:image/jpeg;base64,") and got["depth"].startswith("data:image/jpeg;base64,")


def test_a_model_that_does_not_match_its_checksum_is_thrown_away(paths, monkeypatch):
    monkeypatch.setattr(urllib.request, "urlopen", lambda url, timeout: io.BytesIO(b"not the model"))
    with pytest.raises(ValueError):
        V3._model(paths, "cut")
    assert not list((paths.root / "villains" / "models").iterdir())


def test_a_failure_is_logged_once_and_not_tried_again(paths, monkeypatch):
    monkeypatch.delenv("CAMJR_NO_VILLAIN_3D", raising=False)
    (paths.root / "villains" / f"{ID}.jpg").write_bytes(b"jpeg")
    calls, logs = [], []

    def broken(p, jpeg):
        calls.append(jpeg)
        raise OSError("offline")
    monkeypatch.setattr(V3, "make_one", broken)
    monkeypatch.setattr(V3, "_failed", set())

    class Now:
        def __init__(self, target, **kw):
            self.target = target

        def start(self):
            self.target()
    monkeypatch.setattr(V3.threading, "Thread", Now)
    V3.prepare(paths, VILLAIN, lambda m, e: logs.append(m))
    V3.prepare(paths, VILLAIN, lambda m, e: logs.append(m))
    assert len(calls) == 1 and len(logs) == 1
