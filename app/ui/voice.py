"""The tutor's voice (0.20.0): natural speech made by the credits server, played through Qt Multimedia.

Only the tutor's spoken line is ever sent - never the notebook. Each sentence costs credit, so nothing is asked for
unless the learner has switched the voice on, only the sentence being said and the next one are fetched, and a
sentence already heard is replayed from memory for nothing. The lesson never waits long for sound: after WAIT_MS the
words are shown without it. A voice that is too slow (or failing) twice in a few sentences switches itself off."""
from __future__ import annotations

from collections import deque
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QObject, QTemporaryDir, QTimer, QUrl, Signal

from app.logging_setup import get_logger

try:
    from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer
except Exception:  # noqa: BLE001 - the lesson must not depend on it
    QAudioOutput = QMediaPlayer = None  # type: ignore[assignment,misc]

WAIT_MS = 1500        # longer than this and the words go on without sound
LAST = 4              # of this many recent sentences...
BAD = 2               # ...this many late or failed switch the voice off


class Voice(QObject):
    started = Signal(int, int)    # (utterance id, length in ms): the sound has begun
    done = Signal(int)            # (utterance id): the sound has finished
    silent = Signal(int)          # (utterance id): there will be no sound for this one
    gave_up = Signal(str)         # "slow", "failed", "credit" or "off": stop asking
    _arrived = Signal(str, object, str)    # text, sound or None, error code - from the fetching thread

    def __init__(self, parent=None):
        super().__init__(parent)
        self.fetch = None                       # callable(text) -> mp3 bytes; may raise (runs on a thread)
        self._cache: dict[str, bytes] = {}
        self._asked: dict[str, object] = {}     # text -> the running request
        self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="voice")
        self._want: tuple[int, str] | None = None
        self._recent: deque[bool] = deque(maxlen=LAST)    # True = a fetched sentence came without sound
        self._fresh = False                     # the sentence wanted now had to be fetched
        self._player = None
        self._folder = None
        self._file = 0
        self._announced = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.timeout.connect(self._too_slow)
        self._arrived.connect(self._got)

    def available(self) -> bool:
        return QMediaPlayer is not None and self.fetch is not None

    def reset(self) -> None:
        """The learner switched the voice on again: forget earlier trouble."""
        self._recent.clear()

    def say(self, ident: int, text: str, upcoming: str = "") -> bool:
        """Say this sentence; fetch the one after it meanwhile."""
        self.stop()
        if not self.available() or not text.strip():
            return False
        self._want = (ident, text)
        self._fresh = text not in self._cache
        if text in self._cache:
            self._play()
        else:
            self._timer.start(WAIT_MS)
            self._ask(text)
        if upcoming.strip():
            self._ask(upcoming)
        return True

    def stop(self) -> None:
        self._want = None
        self._timer.stop()
        if self._player is not None:
            self._player.stop()
        for text, job in list(self._asked.items()):
            if job.cancel():                    # not sent yet, so nothing is charged
                del self._asked[text]

    # ------------------------------------------------------------ fetching
    def _ask(self, text: str) -> None:
        if text in self._cache or text in self._asked or self.fetch is None:
            return
        fetch = self.fetch

        def work():
            data, code = None, ""
            try:
                data = fetch(text)
            except Exception as exc:  # noqa: BLE001 - a lesson goes on without sound
                code = getattr(exc, "code", "") or "failed"
                get_logger().warning("No sound for the tutor: %s", exc)
            try:
                self._arrived.emit(text, data, code)
            except RuntimeError:                # the lesson was closed meanwhile
                pass

        self._asked[text] = self._pool.submit(work)

    def _got(self, text: str, data, code: str) -> None:
        self._asked.pop(text, None)
        if data:
            if len(self._cache) >= 200:
                self._cache.clear()
            self._cache[text] = bytes(data)
            if self._want and self._want[1] == text and self._timer.isActive():
                self._timer.stop()
                self._play()
            return
        if code == "no_credits":
            self._give_up("credit")
        elif code == "voice_off":
            self._give_up("off")
        elif self._want and self._want[1] == text:
            self._timer.stop()
            self._no_sound()

    def _too_slow(self) -> None:
        self._no_sound("slow")

    def _no_sound(self, why: str = "failed") -> None:
        if self._want is None:
            return
        ident, self._want = self._want[0], None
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
        if self._player is None:
            self._player = QMediaPlayer(self)
            self._output = QAudioOutput(self)
            self._player.setAudioOutput(self._output)
            self._player.durationChanged.connect(self._length)
            self._player.mediaStatusChanged.connect(self._status)
            self._player.errorOccurred.connect(lambda *_: self._no_sound())
            self._folder = QTemporaryDir()
        self._file += 1                          # a new name each time: the old one may still be open
        path = self._folder.filePath(f"{self._file}.mp3")
        try:
            with open(path, "wb") as f:
                f.write(self._cache[self._want[1]])
        except OSError as exc:
            get_logger().warning("Could not keep the tutor's sound: %s", exc)
            self._no_sound()
            return
        self._announced = False
        self._player.setSource(QUrl.fromLocalFile(path))
        self._player.play()

    def _length(self, ms: int) -> None:
        if self._want and ms > 0 and not self._announced:
            self._announced = True
            if self._fresh:
                self._recent.append(False)
            self.started.emit(self._want[0], int(ms))

    def _status(self, status) -> None:
        if self._want is None:
            return
        if status == QMediaPlayer.MediaStatus.EndOfMedia and self._announced:
            ident, self._want = self._want[0], None
            self.done.emit(ident)
        elif status == QMediaPlayer.MediaStatus.InvalidMedia:
            self._no_sound()
