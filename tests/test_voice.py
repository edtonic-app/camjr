"""0.21.0 - the tutor's voice made on this computer: the player, the pack download, the words and the lesson switch.
Nothing is really played and the speech model is not needed."""
import hashlib
import io
import threading
import time
import zipfile

import pytest
from PySide6.QtWidgets import QApplication

from app.config import Settings
from app.speech import engine, pack, words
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
        raise OSError("x")

    asked = []
    spoken.fetch = lambda text: asked.append(text) or (24000, 1, pieces())
    spoken.say(1, "One.")
    assert until(qapp, lambda: spoken.ended == [1]) and not spoken._cache
    spoken.say(2, "One.")
    assert until(qapp, lambda: spoken.ended == [1, 2]) and len(asked) == 2


def test_a_voice_that_fails_gives_up(qapp, spoken):
    def fetch(text):
        raise OSError("no model")
    spoken.fetch = fetch
    spoken.say(1, "One.")
    assert until(qapp, lambda: spoken.quiet == [1])
    spoken.say(2, "Two.")
    assert until(qapp, lambda: spoken.gave == ["failed"])


# ---------------------------------------------------------------- the pack
CONTENT = {"model.onnx": b"m" * 5000, "vocab.json": b"{}"}


@pytest.fixture
def small(monkeypatch):
    monkeypatch.setattr(pack, "FILES", {n: (len(d), hashlib.sha256(d).hexdigest()) for n, d in CONTENT.items()})
    monkeypatch.setattr(pack, "SPACE_MB", 1)


def served(files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for name, data in files.items():
            z.writestr(name, data)

    class Reply(io.BytesIO):
        headers = {"Content-Length": str(len(out.getvalue()))}

    return lambda req, timeout=None: Reply(out.getvalue())


def test_the_pack_is_installed_once_verified(tmp_path, small):
    where = pack.folder(tmp_path)
    seen = []
    assert not pack.installed(where)
    assert pack.download(where, progress=seen.append, opener=served({**CONTENT, "../evil.txt": b"x"}))
    assert pack.installed(where) and seen and seen[-1] <= 99
    assert sorted(p.name for p in where.iterdir()) == sorted(CONTENT)
    assert list((tmp_path / "voice").iterdir()) == [where] and not (tmp_path / "evil.txt").exists()


@pytest.mark.parametrize("files", [{**CONTENT, "model.onnx": b"x" * 5000}, {**CONTENT, "model.onnx": b"m" * 9000},
                                   {"vocab.json": b"{}"}])
def test_a_damaged_pack_is_refused(tmp_path, small, files):
    where = pack.folder(tmp_path)
    with pytest.raises(pack.PackError):
        pack.download(where, opener=served(files))
    assert not pack.installed(where) and not list((tmp_path / "voice").iterdir())


def test_cancel_and_no_internet_leave_nothing(tmp_path, small):
    where = pack.folder(tmp_path)
    assert pack.download(where, cancelled=lambda: True, opener=served(CONTENT)) is False

    def offline(req, timeout=None):
        raise OSError("offline")

    with pytest.raises(pack.PackError, match="internet"):
        pack.download(where, opener=offline)
    assert not pack.installed(where) and not list((tmp_path / "voice").iterdir())


# ---------------------------------------------------------------- the words
@pytest.mark.parametrize("text,said", [
    ("6² + 8² = 100", "six squared plus eight squared equals one hundred"),
    ("It is 1.25 m long.", "It is one point two five metres long."),
    ("Area: 12 cm², cost ₹45.", "Area: twelve square centimetres, cost forty five rupees."),
    ("3/4 of 1,205 is 5 - 2.", "three over four of one thousand two hundred and five is five minus two."),
    ("The 3rd angle is -4°", "The third angle is minus four degrees"),
])
def test_maths_is_said_in_words(text, said):
    assert words.spoken(text) == said


def test_words_are_looked_up_with_their_endings():
    p = words.Pronouncer({"cat": "kˈat", "walk": "wˈɔːk", "X": "ˈɛks", "the": "ðə", "apple": "ˈapᵊl"}, {})
    assert p.sounds("The cats walked; the apple.") == "ðə kˈats wˈɔːkt; ði ˈapᵊl."
    assert p.word("x") == "ˈɛks" and p.word("zub") == "zʌb"


def test_a_long_sentence_is_made_in_parts():
    parts = engine.pieces_of("First add the two numbers you have, then take the square root of the total, and check it. " * 2)
    assert len(parts) > 2 and all(len(x) < 100 for x in parts)


# ---------------------------------------------------------------- the switch in the lesson
@pytest.fixture
def lesson(qapp, tmp_path, small, monkeypatch):
    from app.ui import lesson_view
    monkeypatch.setattr(lesson_view.webshell, "usable", lambda: False)
    monkeypatch.setattr(voice, "_download", None)
    v = lesson_view.ChatView(Settings(tmp_path / "settings.json"))
    v.speaker = voice.Voice()
    v.speaker.use = lambda e: None
    v.downloads.finished.connect(v._download_finished)
    v.asked, v.answer = [], True
    v.confirm_download = lambda: v.asked.append(1) or v.answer
    return v


def test_without_the_download_the_lesson_stays_in_text(lesson):
    lesson.answer = False
    lesson.handle({"type": "voice", "on": True})
    assert lesson.asked == [1] and not lesson.downloads.running()
    assert lesson._voice_state()["voiceOn"] is False and not lesson.settings.get("tutor_voice")


def test_the_first_turn_on_downloads_once(qapp, lesson, monkeypatch):
    monkeypatch.setattr(pack.download, "__defaults__", (None, None, pack.URL, served(CONTENT)))
    lesson.handle({"type": "voice", "on": True})
    assert until(qapp, lambda: not lesson.downloads.running() and lesson._voice_note == "The voice is ready.")
    assert lesson._voice_state()["voiceOn"] is True
    lesson.handle({"type": "voice", "on": False})
    lesson.handle({"type": "voice", "on": True})
    assert lesson.asked == [1] and lesson._voice_state()["voiceOn"] is True
