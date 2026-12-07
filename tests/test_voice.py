"""0.20.0 - the tutor's natural voice: what is asked for, and when the voice gives up (nothing is really played)."""
import time

import pytest
from PySide6.QtWidgets import QApplication

from app.premium.client import PremiumError
from app.ui import voice


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def spoken(qapp, monkeypatch):
    monkeypatch.setattr(voice, "WAIT_MS", 200)
    monkeypatch.setattr(voice.Voice, "_play", lambda self: self.played.append(self._want[1]))
    v = voice.Voice()
    v.played, v.quiet, v.gave = [], [], []
    v.silent.connect(v.quiet.append)
    v.gave_up.connect(v.gave.append)
    return v


def until(qapp, cond, secs=5):
    end = time.monotonic() + secs
    while time.monotonic() < end and not cond():
        qapp.processEvents()
        time.sleep(0.01)
    return cond()


def test_only_this_sentence_and_the_next_are_asked_for_and_replay_is_free(qapp, spoken):
    asked = []
    spoken.fetch = lambda text: asked.append(text) or b"mp3"
    assert spoken.say(1, "One.", "Two.")
    assert until(qapp, lambda: spoken.played == ["One."] and len(asked) == 2 and not spoken._asked)
    spoken.say(2, "Two.")
    spoken.say(3, "One.")
    assert spoken.played == ["One.", "Two.", "One."] and sorted(asked) == ["One.", "Two."]


def test_no_fetcher_means_no_voice(qapp, spoken):
    assert not spoken.say(1, "Hello.")


def test_twice_too_slow_gives_up(qapp, spoken):
    spoken.fetch = lambda text: time.sleep(0.6) or b"mp3"
    spoken.say(1, "One.")
    assert until(qapp, lambda: spoken.quiet == [1]) and not spoken.gave
    spoken.say(2, "Two.")
    assert until(qapp, lambda: spoken.gave == ["slow"]) and spoken.quiet == [1, 2] and not spoken.played


@pytest.mark.parametrize("code,why", [("no_credits", "credit"), ("voice_off", "off")])
def test_no_credit_or_switched_off_stops_at_once(qapp, spoken, code, why):
    def fetch(text):
        raise PremiumError(code, "x")
    spoken.fetch = fetch
    spoken.say(7, "One.")
    assert until(qapp, lambda: spoken.gave == [why]) and spoken.quiet == [7]


def test_the_studio_voice_settings_keep_everything_else(qapp):
    from app.ui.premium_ui import VoiceDialog
    d = VoiceDialog(None, {"margin": 2.5, "inr_per_usd": 90, "voice_on": False, "voice_model": "speechify/simba-3.5",
                           "voice_name": "geffen_32", "voice_usd_per_million": 15, "levels": [1]})
    assert "₹0.68" in d.note.text()
    d.on.setChecked(True)
    d.voice.setCurrentText("beatrice_32")
    out = d.result_settings()
    assert out["voice_on"] and out["voice_name"] == "beatrice_32" and out["levels"] == [1] and out["margin"] == 2.5
