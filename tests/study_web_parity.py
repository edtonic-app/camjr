"""Study website check: the JavaScript reply reader (notebook.js) must give the same answers as the Python one
(app/premium/notebook.py). Feeds both the same replies and the same chats and compares the results.
    python3 tests/study_web_parity.py"""
from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("nb_py", Path(__file__).resolve().parent.parent / "app" / "premium" / "notebook.py")
nb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(nb)

SVG = '<svg viewBox="0 0 10 10"><line x1="0" y1="0" x2="10" y2="10"/></svg>'
REPLIES = [
    "<say>Let's start.</say>\n<notebook action=\"new\">\n# Fractions\nA pizza is cut into 8.\n? What is 1/8 + 2/8? [1 mark]\n</notebook>\n<state>open</state>",
    "<say>The long side faces the right angle, so it is the longest one.</say>\nThe long side faces the right angle, so it is the longest one.\n<notebook action=\"add\">\n= 10 cm\n</notebook><state>shown</state>",
    "<heard>right</heard><say>Yes, 3/8.</say><notebook action=\"keep\"></notebook><state>solved</state><learned how=\"got\">Add fractions with the same bottom number</learned>",
    "<heard>wrong</heard><say>Not yet. Look at the bottom numbers.</say><notebook action=\"keep\"></notebook><state>open</state>",
    "<heard>other</heard><say>Good question, I will explain.</say><notebook action=\"add\">\nThe bottom number says how many equal parts.\n</notebook><state>open</state>",
    "<say>Now read this.</say><notebook action=\"new\">\n[passage]\n1 The cat sat on the mat.\n2 It was **very** happy.\n[/passage]\n? Why was the cat happy?\n</notebook>",
    "<say>Look.</say><notebook action=\"next\">\n" + SVG + "\n| x | y |\n|---|---|\n| 1 | 2 |\n( ) cat\n( ) dog\n1. First step\nExam tip: show your working\n= 42\n</notebook><state>shown</state>",
    "Great, now let's try one more.\n---\n? What is 2+2?",
    "Well done. Now let's look at the next one.\n? Which is bigger, 3 or 5?",
    "<say>Check this in the notebook on the left. The notebook has it.</say><notebook action=\"next\">\nNow try this one.\n# Activity 2\nWhat is 9 x 9? [2 marks]\n</notebook>",
    "<session_report>{\"a\": 1}</session_report>",
    "<say>Last one</say><notebook action=\"next\">\n? Final question\n</notebook><state>finished</state><powerup stage=\"1\">",
    "Plain words with no marks at all and no layout.",
    "<say>unterminated say <notebook action=\"new\">\n? Open question [3 marks]",
    "Short talk outside the tags.\n? A question line\n# A title line",
    # 30 Dec 2026, from a real lesson: stray control marks, a table inside <say>, every step "1.", speech said twice
    "<say>Not zero.</say>\n<notebook action=\"add\">\n1. 10⁻³ = 0.001\n1. 10² = 100\n2. Check\n? What is 10⁻⁴?\n</｜DSML｜ parameter>\n</notebook><state>open</state>",
    "<say>Place the 3 in the ones column:\n| Ones | Tenths |\n|---|---|\n| 3 | |\nMove it one place right.</say><notebook action=\"add\">\n1. Move it\n= 0.3\n1. Again\n</notebook><state>shown</state>",
    "<say>Yes, you can. Here is a council statement to read, followed by a question. Take your time with it.</say>\n<notebook action=\"new\">\n[passage]\nThe council has a plan.\n[/passage]\n? Which phrase?\n</notebook>\nYes, you can. Here is a council statement to read. Take your time, then answer the first question on the screen.",
    "<say>Look at |x| when x is less than zero.</say><notebook action=\"keep\"></notebook>",
]
CHATS = [
    [{"role": "user", "content": "Hello, I am ready to start."}, {"role": "assistant", "content": REPLIES[0]}, {"role": "user", "content": "3/8"},
     {"role": "assistant", "content": REPLIES[1]}, {"role": "user", "content": "Next, please."}, {"role": "assistant", "content": REPLIES[4]}],
    [{"role": "user", "content": "Hello, I am ready to start."}, {"role": "assistant", "content": REPLIES[0]}, {"role": "user", "content": "6/8"},
     {"role": "assistant", "content": REPLIES[2]}, {"role": "user", "content": "why?"}, {"role": "assistant", "content": REPLIES[3]},
     {"role": "user", "content": "4/8"}, {"role": "assistant", "content": REPLIES[2]}, {"role": "user", "content": "Give me a hint."}],
    [{"role": "user", "content": "Hello, I am ready to start."}, {"role": "assistant", "content": REPLIES[5]}, {"role": "user", "content": "x"},
     {"role": "assistant", "content": REPLIES[8]}, {"role": "user", "content": "81"}, {"role": "assistant", "content": REPLIES[10]}],
]

JS = (Path(__file__).resolve().parent.parent / "tools" / "study_web" / "notebook.js").read_text(encoding="utf-8") + """
const input = JSON.parse(require('fs').readFileSync(0, 'utf8'));
console.log(JSON.stringify({
  parse: input.replies.map((r) => Notebook.parse(r)),
  parse_nocue: input.replies.map((r) => Notebook.parse(r, false)),
  learned: input.replies.map((r) => Notebook.learned(r)),
  screen: input.chats.map((c) => Notebook.screen(c)),
  tries: input.chats.map((c) => Notebook.triesAfter(c, "an answer")),
}));
"""


def norm(x):
    return json.loads(json.dumps(x))


out = subprocess.run(["node", "-e", JS], input=json.dumps({"replies": REPLIES, "chats": CHATS}), capture_output=True, text=True)
if out.returncode:
    print(out.stderr)
    sys.exit(2)
js = json.loads(out.stdout)
py = {
    "parse": [norm(nb.parse(r)) for r in REPLIES],
    "parse_nocue": [norm(nb.parse(r, cue=False)) for r in REPLIES],
    "learned": [norm(nb.learned(r)) for r in REPLIES],
    "screen": [norm(nb.screen(c)) for c in CHATS],
    "tries": [nb.tries_after(c, "an answer") for c in CHATS],
}
bad = 0
for key in py:
    for i, (a, b) in enumerate(zip(py[key], js[key])):
        if a != b:
            bad += 1
            print(f"DIFF {key}[{i}]\n  python: {json.dumps(a, ensure_ascii=False)[:600]}\n  js:     {json.dumps(b, ensure_ascii=False)[:600]}")
total = sum(len(v) for v in py.values())
print(f"{total - bad}/{total} comparisons match")
sys.exit(1 if bad else 0)
