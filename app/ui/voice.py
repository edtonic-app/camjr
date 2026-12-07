"""The tutor's voice (0.19.4): the speech built into the computer (Windows voices), through Qt. Free and offline.

Only the tutor's spoken line is ever passed in here - never the notebook. When there is no voice engine the lesson
works silently and the screen paces the words itself."""
from __future__ import annotations

from PySide6.QtCore import QObject, Signal

from app.logging_setup import get_logger

try:
    from PySide6.QtTextToSpeech import QTextToSpeech
except Exception:  # noqa: BLE001 - the lesson must not depend on it
    QTextToSpeech = None  # type: ignore[assignment,misc]


def engines() -> list[str]:
    if QTextToSpeech is None:
        return []
    return [e for e in QTextToSpeech.availableEngines() if e != "mock"]


class Speaker(QObject):
    word = Signal(int, int)       # (utterance id, character position of the word being spoken)
    done = Signal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._tts = None
        self._tried = False
        self._id: int | None = None
        self._started = False

    def available(self) -> bool:
        if not self._tried:
            self._tried = True
            try:
                names = engines()
                if names:
                    best = next((n for n in ("winrt", "sapi") if n in names), names[0])
                    tts = QTextToSpeech(best, self)
                    self._pick_voice(tts)
                    tts.stateChanged.connect(self._state)
                    tts.sayingWord.connect(self._word)
                    self._tts = tts
            except Exception as exc:  # noqa: BLE001
                get_logger().warning("No voice for the tutor: %s", exc)
        return self._tts is not None and self._tts.state() != QTextToSpeech.State.Error

    @staticmethod
    def _pick_voice(tts) -> None:
        """An English voice, British first (Cambridge learners)."""
        from PySide6.QtCore import QLocale
        locales = tts.availableLocales()
        english = [l for l in locales if l.language() == QLocale.English]
        if not english:
            return
        gb = [l for l in english if l.territory() == QLocale.UnitedKingdom]
        tts.setLocale((gb or english)[0])
        tts.setRate(-0.05)

    def say(self, ident: int, text: str) -> bool:
        if not self.available() or not text.strip():
            return False
        self.stop()
        self._id, self._started = ident, False
        self._tts.say(text)
        return True

    def stop(self) -> None:
        self._id = None                 # first: stopping also reports "ready"
        if self._tts is not None:
            self._tts.stop()

    def _word(self, _word, _utterance, start, _length) -> None:
        if self._id is not None:
            self.word.emit(self._id, int(start))

    def _state(self, state) -> None:
        if self._id is None:
            return
        if state == QTextToSpeech.State.Speaking:
            self._started = True
        elif state == QTextToSpeech.State.Error or (state == QTextToSpeech.State.Ready and self._started):
            ident, self._id = self._id, None
            self.done.emit(ident)
