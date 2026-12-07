"""The tutor's voice, made on this computer by the Kokoro model in the voice pack. Nothing is sent anywhere."""
from __future__ import annotations

import json
import os
import re
import threading
from pathlib import Path

from app.speech.words import Pronouncer

RATE = 24000
MOST_SOUNDS = 500        # the model takes 510 at a time
VOICE = "bf_emma"


def pieces_of(text: str, longest: int = 60) -> list[str]:
    """A long sentence is made in parts, cut at its commas, so the first part is heard sooner."""
    out: list[str] = []
    for part in re.split(r"(?<=[;:,.!?…—]) +", " ".join(str(text).split())):
        if out and len(out[-1]) + len(part) < longest:
            out[-1] += " " + part
        elif part:
            out.append(part)
    return out


class Engine:
    def __init__(self, folder: Path, voice: str = VOICE):
        self.folder, self.voice = Path(folder), voice
        self._lock = threading.Lock()
        self._session = None

    def load(self) -> None:
        """Once, on a background thread: about a second."""
        with self._lock:
            self._load()

    def _load(self) -> None:
        if self._session is not None:
            return
        import numpy as np
        import onnxruntime as ort
        options = ort.SessionOptions()
        # half the processor at most 4: the window and the lesson must stay smooth while it speaks
        options.intra_op_num_threads = max(1, min(4, (os.cpu_count() or 2) // 2 if (os.cpu_count() or 2) > 3 else 2))
        options.log_severity_level = 3
        self._words = Pronouncer.load(self.folder)
        self._vocab = json.loads((self.folder / "vocab.json").read_text(encoding="ascii"))
        self._style = np.fromfile(self.folder / f"{self.voice}.bin", dtype="<f4").reshape(-1, 1, 256)
        self._session = ort.InferenceSession(str(self.folder / "model.onnx"), options,
                                             providers=["CPUExecutionProvider"])

    def sound(self, text: str) -> bytes:
        """16-bit mono sound at RATE for a few words; empty when there is nothing to say."""
        import numpy as np
        with self._lock:
            self._load()
            ids = [self._vocab[c] for c in self._words.sounds(text) if c in self._vocab][:MOST_SOUNDS]
            if not ids:
                return b""
            audio = self._session.run(None, {
                "tokens": np.array([[0, *ids, 0]], dtype=np.int64),
                "style": self._style[min(len(ids), len(self._style)) - 1].astype(np.float32),
                "speed": np.ones(1, dtype=np.float32),
            })[0]
        return (np.clip(audio.reshape(-1), -1.0, 1.0) * 32767).astype("<i2").tobytes()

    def fetch(self, text: str):
        """What app/ui/voice.py plays: (samples a second, channels, the sound part by part)."""
        parts = pieces_of(text)
        return RATE, 1, (s for s in (self.sound(p) for p in parts) if s)
