"""The maths test, done by Studio itself (owner, 13 Dec 2026: no comparing by hand).

A sheet with known powers, fractions, roots and signs is drawn as a page picture, the reading model copies it out, and
every line is compared with what was drawn.
"""
from __future__ import annotations

import re

from app.studio import extract

# (as drawn on the sheet, as the copy must contain it)
LINES = [
    ("x<sup>2</sup> + 5x − 14 = 0", "x^2+5x-14=0"),
    ("<table cellspacing=0><tr><td align=center style='border-bottom:2px solid black'>3</td></tr><tr><td align=center>4</td></tr></table>",
     "3/4"),
    ("√50 = 5√2", "√50=5√2"),
    ("2<sup>−3</sup> = 0.125", "2^-3=0.125"),
    ("7.05 × 10<sup>−4</sup>", "7.05×10^-4"),
    ("A = πr<sup>2</sup>", "a=πr^2"),
    ("−8 ≤ n &lt; 12", "-8≤n<12"),
    ("(x + 1) ÷ (x − 2)", "(x+1)÷(x-2)"),
    ("Angle ABC = 135°", "angleabc=135°"),
    ("y = 3<sup>2n+1</sup>", "y=3^2n+1"),
]

PROMPT = ("Copy each numbered line of this sheet exactly. Reply with one JSON object: "
          '{"items": [{"n": 1, "text": "<the line>"}]}')


def sheet_html() -> str:
    rows = "".join(f"<tr><td style='padding:14px 24px 14px 0'>{n}.</td><td style='padding:14px 0'>{drawn}</td></tr>"
                   for n, (drawn, _) in enumerate(LINES, start=1))
    return f"<div style='font-family:serif;font-size:30px;color:black'><p>Maths reading test</p><table>{rows}</table></div>"


def _plain(text: str) -> str:
    t = (text or "").lower().replace("²", "^2").replace("³", "^3").replace("−", "-").replace("–", "-").replace("*", "×")
    t = t.replace("sqrt", "√")
    t = re.sub(r"\s+", "", t)
    t = re.sub(r"√\((\w+)\)", r"√\1", t)
    t = re.sub(r"\^[({]([^)}]*)[)}]", r"^\1", t)
    return t


def run(ai, picture: str, model: str | None = None) -> dict:
    """{passed, wrong: [line numbers], model, cost_inr}"""
    reply = ai("maths_test", [{"role": "system", "content": extract._RULES},
                              {"role": "user", "content": [{"type": "text", "text": PROMPT},
                                                           {"type": "image_url", "image_url": {"url": picture}}]}],
               subject="MATH", file="Maths reading test", pages=1, max_tokens=4000, model=model)
    try:
        got = {int(i.get("n") or 0): _plain(str(i.get("text") or "")) for i in extract.parse_reply(reply["text"])["items"]
               if isinstance(i, dict)}
    except (ValueError, TypeError):
        got = {}
    wrong = [n for n, (_, want) in enumerate(LINES, start=1) if _plain(want) not in got.get(n, "").replace("(3)/(4)", "3/4")]
    return {"passed": not wrong, "wrong": wrong, "model": reply.get("model") or model or "", "cost_inr": reply.get("cost_inr") or 0}
