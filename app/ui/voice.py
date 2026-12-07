"""The tutor's voice (0.21.0): speech made on this computer (app/speech), played while it is still being made.

Nothing is sent anywhere and nothing is charged. The voice pack is fetched once, only when the learner asks for it.
Only the tutor's spoken line is voiced - never the notebook. The sentence being said and the next one are made, and a
sentence already heard is replayed from memory. The lesson never waits long for sound: after WAIT_MS the words are
shown without it, and a computer that is too slow (or a voice that fails) twice in a few sentences switches it off."""
from __future__ import annotations

import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QObject, QTimer, Signal

from app.logging_setup import get_logger
from app.speech import pack

try:
    from PySide6.QtMultimedia import QAudio, QAudioFormat, QAudioSink, QMediaDevices
except Exception:  # noqa: BLE001 - the lesson must not depend on it
    QAudio = QAudioFormat = QAudioSink = QMediaDevices = None  # type: ignore[assignment,misc]

WAIT_MS = 6000        # no sound by now: the words go on without it
START_MS = 200        # this much sound in hand before playing, so it does not stutter
LAST = 4              # of this many recent sentences...
BAD = 2               # ...this many late or failed switch the voice off
MS_A_LETTER = 70      # a guess at the length of a sentence that is still arriving


class Output:
    """The computer's speaker, fed with raw 16-bit sound."""

    def __init__(self, rate: int, channels: int, parent=None):
        device = QMediaDevices.defaultAudioOutput()
        if device.isNull():
            raise RuntimeError("This computer has no sound output.")
        fmt = QAudioFormat()
        fmt.setSampleRate(rate)
        fmt.setChannelCount(channels)
        fmt.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        self._sink = QAudioSink(device, fmt, parent)
        self._pipe = self._sink.start()
        if self._pipe is None:
            raise RuntimeError("The sound output could not be opened.")

    def room(self) -> int:
        return self._sink.bytesFree()

    def write(self, data: bytes) -> int:
        return max(0, int(self._pipe.write(data)))

    def idle(self) -> bool:
        return self._sink.state() == QAudio.State.IdleState

    def stop(self) -> None:
        self._sink.stop()
        self._sink.deleteLater()


class Sound:
    """One sentence's sound, as much of it as has arrived."""

    def __init__(self, rate: int, channels: int):
        self.rate, self.channels = rate, channels
        self.data = bytearray()
        self.complete = False
        self.broken = False       # it stopped part way: not kept for a replay

    @property
    def frame(self) -> int:
        return 2 * self.channels

    def ms(self) -> int:
        return int(len(self.data) / (self.rate * self.frame) * 1000)


class Voice(QObject):
    started = Signal(int, int)    # (utterance id, length in ms, guessed while it is still arriving)
    done = Signal(int)            # (utterance id): the sound has finished
    silent = Signal(int)          # (utterance id): there will be no sound for this one
    gave_up = Signal(str)         # "slow" or "failed": stop trying
    _piece = Signal(str, int, int, object)    # text, rate, channels, bytes - from the fetching thread
    _ended = Signal(str, str)                 # text, error code ("" = all of it came)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.fetch = None                       # callable(text) -> (rate, channels, pieces); runs on a thread
        self.make_output = Output
        self._cache: dict[str, Sound] = {}
        self._asked: dict[str, object] = {}     # text -> the running request
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="voice")
        self._want: tuple[int, str] | None = None
        self._recent: deque[bool] = deque(maxlen=LAST)    # True = a new sentence came without sound
        self._fresh = False                     # the sentence wanted now had to be waited for
        self._out = None                        # the speaker, while playing
        self._sound: Sound | None = None        # what it is playing
        self._at = 0
        self._began = 0.0
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._too_slow)
        self._pump = QTimer(self)
        self._pump.setInterval(20)
        self._pump.timeout.connect(self._feed)
        self._piece.connect(self._got_piece)
        self._ended.connect(self._got_end)

    def available(self) -> bool:
        return QAudioSink is not None and self.fetch is not None

    def use(self, engine) -> None:
        """Speak with this engine, loading it now so the first sentence does not wait for that."""
        if self.fetch == engine.fetch:
            return
        self.fetch = engine.fetch

        def warm():
            try:
                engine.load()
            except Exception as exc:  # noqa: BLE001 - the first sentence will report it
                get_logger().warning("The voice did not load: %s", exc)

        self._pool.submit(warm)

    def reset(self) -> None:
        """The learner switched the voice on again: forget earlier trouble."""
        self._recent.clear()

    def say(self, ident: int, text: str, upcoming: str = "") -> bool:
        """Say this sentence; make the one after it meanwhile."""
        self.stop()
        if not self.available() or not text.strip():
            return False
        self._want = (ident, text)
        self._fresh = not self._ready(text)
        if self._fresh:
            self._timer.start(WAIT_MS)
            self._ask(text)
        else:
            self._play()
        if upcoming.strip():
            self._ask(upcoming)
        return True

    def stop(self) -> None:
        self._want = None
        self._timer.stop()
        self._silence()
        for text, job in list(self._asked.items()):
            if job.cancel():                    # not begun, so not worth making
                del self._asked[text]

    # ------------------------------------------------------------ making the sound
    def _ask(self, text: str) -> None:
        if text in self._cache or text in self._asked or self.fetch is None:
            return
        fetch = self.fetch

        def tell(signal, *args):
            try:
                signal.emit(*args)
            except RuntimeError:                # the lesson was closed meanwhile
                pass

        def work():
            code = ""
            try:
                rate, channels, pieces = fetch(text)
                for piece in pieces:
                    tell(self._piece, text, rate, channels, piece)
            except Exception as exc:  # noqa: BLE001 - a lesson goes on without sound
                code = "failed"
                get_logger().warning("No sound for the tutor: %s", exc)
            tell(self._ended, text, code)

        self._asked[text] = self._pool.submit(work)

    def _ready(self, text: str) -> bool:
        s = self._cache.get(text)
        return s is not None and (s.complete or s.ms() >= START_MS)

    def _got_piece(self, text: str, rate: int, channels: int, piece) -> None:
        s = self._cache.get(text)
        if s is None:
            if len(self._cache) >= 200:
                self._cache.clear()
            s = self._cache[text] = Sound(max(8000, rate), max(1, channels))
        s.data += piece
        self._start_if_waiting(text)

    def _got_end(self, text: str, code: str) -> None:
        self._asked.pop(text, None)
        s = self._cache.get(text)
        if s is not None:
            s.complete, s.broken = True, bool(code)
            if s.broken and s is not self._sound:
                del self._cache[text]
        if text in self._cache and self._cache[text].data:
            self._start_if_waiting(text)
        elif self._want and self._want[1] == text and self._out is None:
            self._timer.stop()
            self._no_sound()

    def _start_if_waiting(self, text: str) -> None:
        if self._want and self._want[1] == text and self._timer.isActive() and self._ready(text):
            self._timer.stop()
            self._play()

    def _too_slow(self) -> None:
        self._no_sound("slow")

    def _no_sound(self, why: str = "failed") -> None:
        if self._want is None:
            return
        ident, self._want = self._want[0], None
        self._silence()
        self.silent.emit(ident)
        self._recent.append(True)
        if sum(self._recent) >= BAD:
            self._give_up(why)

    def _give_up(self, why: str) -> None:
        ident = self._want[0] if self._want else None
        self.stop()
        if ident is not None:
            self.silent.emit(ident)
        self.gave_up.emit(why)

    # ------------------------------------------------------------ playing
    def _play(self) -> None:
        ident, text = self._want
        s = self._cache[text]
        try:
            self._out = self.make_output(s.rate, s.channels, self)
        except Exception as exc:  # noqa: BLE001
            get_logger().warning("No sound for the tutor: %s", exc)
            self._no_sound()
            return
        self._sound, self._at, self._began = s, 0, time.monotonic()
        if self._fresh:
            self._recent.append(False)
        self.started.emit(ident, s.ms() if s.complete else max(s.ms(), len(text) * MS_A_LETTER))
        self._feed()
        if self._out is not None:
            self._pump.start()

    def _feed(self) -> None:
        s, out = self._sound, self._out
        if s is None or out is None:
            return
        n = min(len(s.data) - self._at, out.room())
        n -= n % s.frame
        if n > 0:
            self._at += out.write(bytes(s.data[self._at:self._at + n]))
        if s.complete and len(s.data) - self._at < s.frame:
            # all handed over: wait until the speaker has played it (or clearly never will)
            if out.idle() or (time.monotonic() - self._began) * 1000 > s.ms() + 3000:
                ident = self._want[0] if self._want else None
                self._want = None
                self._silence()
                if ident is not None:
                    self.done.emit(ident)

    def _silence(self) -> None:
        self._pump.stop()
        out, self._out = self._out, None
        s, self._sound = self._sound, None
        if out is not None:
            out.stop()
        if s is not None and s.broken:
            for text, kept in list(self._cache.items()):
                if kept is s:
                    del self._cache[text]


class Download(QObject):
    """Fetches the voice pack in the background. One for the whole app, so leaving a lesson does not stop it."""
    progress = Signal(int)        # per cent
    finished = Signal(str)        # "" = installed, "cancelled", or what to tell the learner

    def __init__(self):
        super().__init__()
        self.percent: int | None = None      # None = not downloading
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def running(self) -> bool:
        return self.percent is not None

    def start(self, where) -> None:
        if self.running() or (self._thread is not None and self._thread.is_alive()):
            return
        self.percent = 0
        self._stop = stop = threading.Event()

        def work():
            try:
                ok = pack.download(where, progress=self._tell, cancelled=stop.is_set)
                result = "" if ok else "cancelled"
            except pack.PackError as exc:
                get_logger().warning("The voice was not downloaded: %s (%s)", exc, exc.__cause__)
                result = str(exc)
            except Exception as exc:  # noqa: BLE001
                get_logger().warning("The voice was not downloaded: %s", exc)
                result = "The voice could not be downloaded. Please try again."
            self.percent = None
            self.finished.emit(result)

        self._thread = threading.Thread(target=work, name="voice-download", daemon=True)
        self._thread.start()

    def cancel(self) -> None:
        self._stop.set()

    def _tell(self, percent: int) -> None:
        self.percent = percent
        self.progress.emit(percent)


_download: Download | None = None
_engines: dict = {}


def downloads() -> Download:
    global _download
    if _download is None:
        _download = Download()
    return _download


def engine_for(where):
    """One loaded model for the whole app."""
    if where not in _engines:
        from app.speech.engine import Engine
        _engines[where] = Engine(where)
    return _engines[where]
