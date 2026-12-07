"""0.20.0 - the tutor's natural voice: what is asked for, and when the voice gives up (nothing is really played)."""
import io
import threading
import time

import pytest
from PySide6.QtWidgets import QApplication

from app.premium.client import PremiumClient, PremiumError
from app.ui import voice


@pytest.fixture(scope="module")
def qapp():
    return QApplication.instance() or QApplication([])


class Speaker:
    """Stands in for the computer's speaker."""
    made: list = []

    def __init__(self, rate, channels, parent=None):
        self.rate, self.got, self.stopped = rate, bytearray(), False
        Speaker.made.append(self)

    def room(self):
        return 4096

    def write(self, data):
        self.got += data
        return len(data)

    def idle(self):
        return True

    def stop(self):
        self.stopped = True


SECOND = bytes(48000)          # one second at 24 kHz, 16-bit, one channel


def whole(sound=SECOND):
    return 24000, 1, iter([sound])


@pytest.fixture
def spoken(qapp, monkeypatch):
    monkeypatch.setattr(voice, "WAIT_MS", 300)
    Speaker.made = []
    v = voice.Voice()
    v.make_output = Speaker
    v.begun, v.ended, v.quiet, v.gave = [], [], [], []
    v.started.connect(lambda i, ms: v.begun.append((i, ms)))
    v.done.connect(v.ended.append)
    v.silent.connect(v.quiet.append)
    v.gave_up.connect(v.gave.append)
    return v


def until(qapp, cond, secs=5):
    end = time.monotonic() + secs
    while time.monotonic() < end and not cond():
        qapp.processEvents()
        time.sleep(0.01)
    return cond()


def test_it_plays_while_the_rest_is_still_arriving(qapp, spoken):
    rest = threading.Event()

    def pieces():
        yield SECOND[:24000]
        rest.wait(5)
        yield SECOND[:24000]

    spoken.fetch = lambda text: (24000, 1, pieces())
    spoken.say(1, "A long sentence.")
    assert until(qapp, lambda: len(Speaker.made) == 1 and len(Speaker.made[0].got) == 24000)
    assert spoken.begun and not spoken.ended                 # heard before it had all come
    rest.set()
    assert until(qapp, lambda: spoken.ended == [1]) and len(Speaker.made[0].got) == 48000


def test_only_this_sentence_and_the_next_are_asked_for_and_replay_is_free(qapp, spoken):
    asked = []
    spoken.fetch = lambda text: asked.append(text) or whole()
    assert spoken.say(1, "One.", "Two.")
    assert until(qapp, lambda: spoken.ended == [1] and len(asked) == 2 and not spoken._asked)
    spoken.say(2, "Two.")
    assert until(qapp, lambda: spoken.ended == [1, 2])
    spoken.say(3, "One.")
    assert until(qapp, lambda: spoken.ended == [1, 2, 3]) and sorted(asked) == ["One.", "Two."]
    assert spoken.begun == [(1, 1000), (2, 1000), (3, 1000)]


def test_no_fetcher_means_no_voice(qapp, spoken):
    assert not spoken.say(1, "Hello.")


def test_twice_too_slow_gives_up(qapp, spoken):
    spoken.fetch = lambda text: time.sleep(0.8) or whole()
    spoken.say(1, "One.")
    assert until(qapp, lambda: spoken.quiet == [1]) and not spoken.gave
    spoken.say(2, "Two.")
    assert until(qapp, lambda: spoken.gave == ["slow"]) and spoken.quiet == [1, 2] and not Speaker.made


def test_sound_that_breaks_off_is_played_as_far_as_it_came_and_asked_for_again(qapp, spoken):
    def pieces():
        yield SECOND[:24000]
        raise PremiumError("offline", "x")

    asked = []
    spoken.fetch = lambda text: asked.append(text) or (24000, 1, pieces())
    spoken.say(1, "One.")
    assert until(qapp, lambda: spoken.ended == [1]) and not spoken._cache
    spoken.say(2, "One.")
    assert until(qapp, lambda: spoken.ended == [1, 2]) and len(asked) == 2


@pytest.mark.parametrize("code,why", [("no_credits", "credit"), ("voice_off", "off")])
def test_no_credit_or_switched_off_stops_at_once(qapp, spoken, code, why):
    def fetch(text):
        raise PremiumError(code, "x")
    spoken.fetch = fetch
    spoken.say(7, "One.")
    assert until(qapp, lambda: spoken.gave == [why]) and spoken.quiet == [7]


def test_the_server_sound_is_read_as_it_comes(tmp_path):
    class Reply(io.BytesIO):
        headers = {"content-type": "audio/pcm;rate=22050;channels=1"}

    seen = {}

    def opener(req, timeout=None):
        seen["body"] = req.data
        return Reply(b"abcd")

    rate, channels, pieces = PremiumClient("https://x.test", tmp_path / "p.json", opener=opener).speak("Hi.")
    assert (rate, channels, b"".join(pieces)) == (22050, 1, b"abcd") and b'"stream": true' in seen["body"]


def test_the_studio_voice_settings_keep_everything_else(qapp):
    from app.ui.premium_ui import VoiceDialog
    d = VoiceDialog(None, {"margin": 2.5, "inr_per_usd": 90, "voice_on": False, "voice_model": "speechify/simba-3.5",
                           "voice_name": "geffen_32", "voice_usd_per_million": 15, "levels": [1]})
    assert "₹0.68" in d.note.text()
    d.on.setChecked(True)
    d.voice.setCurrentText("beatrice_32")
    out = d.result_settings()
    assert out["voice_on"] and out["voice_name"] == "beatrice_32" and out["levels"] == [1] and out["margin"] == 2.5
