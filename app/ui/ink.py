"""Handwriting to text with the recogniser built into Windows (0.23.0). Free, and nothing leaves the computer.

It reads words and numbers; layout such as fractions or powers is often wrong, so the result always goes into the
answer box for the learner to check. Elsewhere than Windows, or without a handwriting language, it says so.
"""
from __future__ import annotations

NOT_HERE = "Handwriting cannot be read on this computer. Add English handwriting in Windows language settings."
NOTHING = "No words could be read. Write a little larger, or type the answer."


class InkError(Exception):
    pass


def lines(strokes: list) -> list[list]:
    """Strokes ([[x, y], ...] each) grouped into written lines, top to bottom: the recogniser works best line by line."""
    boxes = sorted(((min(p[1] for p in s), max(p[1] for p in s), s) for s in strokes if s), key=lambda b: b[0] + b[1])
    out: list[list] = []
    for top, bottom, s in boxes:
        mid = (top + bottom) / 2
        if out and out[-1][0] - 6 <= mid <= out[-1][1] + 6:
            out[-1][0], out[-1][1] = min(out[-1][0], top), max(out[-1][1], bottom)
            out[-1][2].append(s)
        else:
            out.append([top, bottom, [s]])
    return [sorted(g, key=lambda s: min(p[0] for p in s)) for _, _, g in out]


def recognise(strokes: list) -> str:
    """The words in these strokes. Blocking; run it away from the screen's thread."""
    try:
        from winrt.windows.foundation import Point
        from winrt.windows.ui.input.inking import (InkRecognitionTarget, InkRecognizerContainer, InkStrokeBuilder,
                                                   InkStrokeContainer)
        recogniser = InkRecognizerContainer()
        if not list(recogniser.get_recognizers()):
            raise InkError(NOT_HERE)
        builder = InkStrokeBuilder()
        found = []
        for group in lines(strokes):
            box = InkStrokeContainer()
            for s in group:
                box.add_stroke(builder.create_stroke([Point(float(x), float(y)) for x, y in s]))
            words = []
            for r in recogniser.recognize_async(box, InkRecognitionTarget.ALL).get():
                candidates = list(r.get_text_candidates())
                if candidates:
                    words.append(candidates[0])
            if words:
                found.append(" ".join(words))
    except InkError:
        raise
    except Exception as exc:  # noqa: BLE001 - no Windows, no package, no recogniser
        raise InkError(NOT_HERE) from exc
    if not found:
        raise InkError(NOTHING)
    return "\n".join(found)
