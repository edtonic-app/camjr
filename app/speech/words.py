"""Turns the tutor's sentence into the sounds the voice model reads.

1. `spoken` writes numbers, maths signs and units out in words, as a British teacher would say them.
2. `Pronouncer` looks each word up in British dictionaries (misaki, Apache-2.0; the s / ed / ing rules follow it).
   A word in neither dictionary is split into known words, or read by simple spelling rules.
No other pronunciation program is used."""
from __future__ import annotations

import json
import re
from pathlib import Path

ONES = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
        "seventeen eighteen nineteen").split()
TENS = "0 0 twenty thirty forty fifty sixty seventy eighty ninety".split()
UNITS = {"mm": "millimetre", "cm": "centimetre", "km": "kilometre", "m": "metre", "kg": "kilogram", "g": "gram",
         "ml": "millilitre", "mg": "milligram"}
SIGNS = {"×": "times", "÷": "divided by", "=": "equals", "+": "plus", "−": "minus", "±": "plus or minus",
         "≤": "is at most", "≥": "is at least", "≠": "is not equal to", "≈": "is about", "<": "is less than",
         ">": "is greater than", "π": "pi", "√": "the square root of", "°": "degrees", "%": "per cent",
         "²": "squared", "³": "cubed", "½": "a half", "¼": "a quarter", "¾": "three quarters", "∠": "angle",
         "△": "triangle", "→": "gives", "&": "and", "θ": "theta"}


def number(n: int) -> str:
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + (" " + ONES[n % 10] if n % 10 else "")
    if n < 1000:
        return ONES[n // 100] + " hundred" + (" and " + number(n % 100) if n % 100 else "")
    for size, name in ((1_000_000_000, "billion"), (1_000_000, "million"), (1000, "thousand")):
        if n >= size:
            rest = n % size
            join = "" if not rest else (" and " if rest < 100 else " ") + number(rest)
            return number(n // size) + " " + name + join
    return str(n)


def ordinal(n: int) -> str:
    words = number(n).split()
    last = words[-1]
    odd = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth", "nine": "ninth",
           "twelve": "twelfth"}
    words[-1] = odd.get(last) or (last[:-1] + "ieth" if last.endswith("y") else last + "th")
    return " ".join(words)


def _figure(text: str) -> str:
    whole, _, part = text.replace(",", "").partition(".")
    if len(whole) > 12 or (len(whole) > 1 and whole[0] == "0"):
        said = " ".join(ONES[int(d)] for d in whole)
    else:
        said = number(int(whole))
    return said + (" point " + " ".join(ONES[int(d)] for d in part) if part else "")


def spoken(text: str) -> str:
    t = " " + re.sub(r"[*_`#]+", "", str(text)).replace("’", "'").replace("‘", "'") + " "
    t = re.sub(r"(?<=\s)e\.g\.", "for example", t)
    t = re.sub(r"(?<=\s)i\.e\.", "that is", t)
    t = re.sub(r"\^\s*2\b", "²", t)
    t = re.sub(r"\^\s*3\b", "³", t)
    t = t.replace("^", " to the power of ")
    t = re.sub(r"₹\s*(\d[\d,]*(?:\.\d+)?)", lambda m: m[1] + (" rupee" if m[1] == "1" else " rupees"), t)

    def unit(m):
        n, u, power = m[1], m[2], m[3]
        name = UNITS[u] + ("" if n == "1" else "s")
        return f"{n} {'square ' if power == '²' else 'cubic ' if power == '³' else ''}{name}"

    t = re.sub(r"(\d[\d,]*(?:\.\d+)?)\s?(mm|cm|km|kg|mg|ml|m|g)([²³]?)(?![A-Za-z])", unit, t)
    t = re.sub(r"(?<![\w/])(\d+)\s?/\s?(\d+)(?![\w/])", r"\1 over \2", t)
    t = re.sub(r"(?<=[\d²³)a-z])\s+[-–]\s+(?=[\d(a-z]\b)", " minus ", t)
    t = re.sub(r"(?<![\w.])[-−](?=\d)", " minus ", t)
    t = re.sub(r"\b(\d+)(st|nd|rd|th)\b", lambda m: ordinal(int(m[1])), t)
    for sign, word in SIGNS.items():
        t = t.replace(sign, f" {word} ")
    t = re.sub(r"(?<![\d.])\d+(?:,\d{3})*(?:\.\d+)?", lambda m: " " + _figure(m[0]) + " ", t)
    t = re.sub(r"\s+([;:,.!?…])", r"\1", t)
    return " ".join(t.split())


PUNCT = ';:,.!?—…"()“”'
VOWEL_SOUNDS = "AIOQWYaiuæɑɒɔəɛɜɪʊʌ"
# read when a word is in neither dictionary (mostly names)
SPELLING = [("tion", "ʃən"), ("igh", "I"), ("ch", "ʧ"), ("sh", "ʃ"), ("th", "θ"), ("ph", "f"), ("ng", "ŋ"),
            ("ck", "k"), ("qu", "kw"), ("ee", "iː"), ("ea", "iː"), ("oo", "uː"), ("ai", "A"), ("ay", "A"),
            ("oa", "Q"), ("ou", "W"), ("ow", "W"), ("oi", "Y"), ("oy", "Y"), ("ar", "ɑː"), ("or", "ɔː"),
            ("er", "ə"), ("a", "a"), ("b", "b"), ("c", "k"), ("d", "d"), ("e", "ɛ"), ("f", "f"), ("g", "ɡ"),
            ("h", "h"), ("i", "ɪ"), ("j", "ʤ"), ("k", "k"), ("l", "l"), ("m", "m"), ("n", "n"), ("o", "ɒ"),
            ("p", "p"), ("q", "k"), ("r", "ɹ"), ("s", "s"), ("t", "t"), ("u", "ʌ"), ("v", "v"), ("w", "w"),
            ("x", "ks"), ("y", "i"), ("z", "z")]


class Pronouncer:
    def __init__(self, gold: dict, silver: dict):
        self.gold, self.silver = gold, silver

    @classmethod
    def load(cls, folder: Path) -> "Pronouncer":
        return cls(*(json.loads((folder / n).read_text(encoding="utf-8")) for n in ("gb_gold.json", "gb_silver.json")))

    def _find(self, word: str) -> str | None:
        for table in (self.gold, self.silver):
            for w in (word, word.lower(), word.capitalize()):
                found = table.get(w)
                if isinstance(found, dict):
                    found = found.get("DEFAULT")
                if found:
                    return found
        return None

    def _letters(self, word: str) -> str:
        """Said letter by letter: x, AB, DNA."""
        names = [self.gold.get(c.upper()) for c in word if c.isalpha()]
        names = [n["DEFAULT"] if isinstance(n, dict) else n for n in names if n]
        return " ".join(names)

    def _ending(self, word: str) -> str | None:
        low = word.lower()
        if low.endswith("s") and len(low) > 2:
            for stem in (low[:-1], low[:-2] if low.endswith(("es", "'s")) else "",
                         low[:-3] + "y" if low.endswith("ies") else ""):
                ps = stem and self._find(stem)
                if ps:
                    return ps + ("s" if ps[-1] in "ptkfθ" else "ɪz" if ps[-1] in "szʃʒʧʤ" else "z")
        if low.endswith("ed") and len(low) > 3:
            for stem in (low[:-1], low[:-2], low[:-3] if low[-3] == low[-4] else ""):
                ps = stem and self._find(stem)
                if ps:
                    return ps + ("t" if ps[-1] in "pkfθʃsʧ" else "ɪd" if ps[-1] in "td" else "d")
        if low.endswith("ing") and len(low) > 4:
            for stem in (low[:-3], low[:-3] + "e", low[:-4] if len(low) > 5 and low[-4] == low[-5] else ""):
                ps = stem and self._find(stem)
                if ps:
                    return ps + "ɪŋ"
        return None

    def word(self, word: str) -> str:
        low = word.lower()
        if len(word) == 1:
            if low == "a":
                return "ɐ"
            return "ˌI" if word == "I" else self._letters(word)
        if word.isupper() and word not in self.gold and (len(word) <= 3 or not self._find(low)):
            return self._letters(word)
        ps = self._find(word) or self._ending(word)
        if ps:
            return ps
        for cut in range(len(low) - 3, 2, -1):          # two known words run together
            a, b = self._find(low[:cut]), self._find(low[cut:])
            if a and b:
                return a + b.replace("ˈ", "ˌ")
        if not re.search(r"[aeiouy]", low):
            return self._letters(low)
        out, i = "", 0
        while i < len(low):
            for letters, sound in SPELLING:
                if low.startswith(letters, i):
                    out, i = out + sound, i + len(letters)
                    break
            else:
                i += 1
        return out

    def sounds(self, text: str) -> str:
        tokens = re.findall(r"[A-Za-zÀ-ÿ]+(?:'[A-Za-z]+)*|[" + re.escape(PUNCT) + r"]|-", spoken(text))
        out: list[str] = []
        following = ""                                   # the sounds of the next word, for "the" and "to"
        for token in reversed(tokens):
            if token == "-":
                continue
            if token in PUNCT:
                out.append(token)
                following = ""
                continue
            vowel = following.lstrip("ˈˌ")[:1]
            low = token.lower()
            if low == "the":
                ps = "ði" if vowel and vowel in VOWEL_SOUNDS else "ðə"
            elif low == "to" and following:
                ps = "tʊ" if vowel in VOWEL_SOUNDS else "tə"
            else:
                ps = self.word(token)
            following = ps
            out.append(" " + ps)
        return "".join(reversed(out)).strip()
