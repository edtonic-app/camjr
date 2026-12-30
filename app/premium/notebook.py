"""Reads a tutor reply into what the lesson screen shows (0.19.4).

The server asks the tutor to answer in three marked parts:
    <say>what the tutor says aloud</say>
    <notebook action="new|next|add|keep">what the learner studies, one item a line</notebook>
    <state>open|solved|shown|finished</state>
    <learned how="got|shown">one thing the learner has just learned</learned>   (only when there is one; 0.23.0)
    <heard>attempt|other</heard>   (0.32.6: was the learner's message an attempt at the question, or something else)
A model does not always follow a format, so everything here is forgiving: text without the marks still reaches the
notebook, and nothing the tutor wrote is thrown away. Pure functions, no screens.
"""
from __future__ import annotations

import re

REPORT = re.compile(r"<session_report>.*?(</session_report>|\Z)", re.S)
SAY = re.compile(r"<say>(.*?)(?:</say>|(?=<notebook)|(?=<state>)|\Z)", re.S | re.I)
BOARD = re.compile(r"<notebook([^>]*)>(.*?)(?:</notebook>|(?=<state>)|(?=<say>)|\Z)", re.S | re.I)
STATE = re.compile(r"<state>\s*(\w+)\s*(?:</state>)?", re.I)
SVG = re.compile(r"<svg\b.*?</svg>", re.S | re.I)
LEARNED = re.compile(r"<learned([^>]*)>(.*?)(?:</learned>|(?=<)|\Z)", re.S | re.I)
HEARD = re.compile(r"<heard>\s*(\w*)\s*(?:</heard>)?", re.I)
POWERUP = re.compile(r"</?powerup\b[^>]*>", re.I)     # 0.42.0: Power Up's own mark, never shown (core/mistakes)
# 0.77.3: a model's own control marks, which it sometimes writes into a reply (seen: </｜DSML｜ parameter>)
CONTROL = re.compile(r"</?\s*[|｜]+\s*DSML\s*[|｜]+[^<>\n]*>?|<｜[^<>\n]{0,60}｜>", re.I)
ACTIONS = ("new", "next", "add", "keep")
STATES = ("open", "solved", "shown", "finished")
HEARD_WORDS = ("attempt", "other", "right", "wrong")      # 0.38.0: right / wrong say how the try went
# sentences a model writes in the notebook that are really the tutor talking
TALK = re.compile(r"^(now\b|let'?s\b|let us\b|next,|great\b|well done\b|good (job|work)\b|okay\b|ok,|alright\b|first, let)", re.I)
MARKS = re.compile(r"\s*\[\s*\d+\s*marks?\s*\]", re.I)


def _plain(s: str) -> str:
    """The screen shows plain text: drop the markdown marks a model adds out of habit."""
    s = re.sub(r"(?<!\w)\*\*(?!\s)([^*]+?)\*\*(?!\w)", r"\1", s)
    s = re.sub(r"(?<![\w*])\*(?=[\"'\u201cA-Za-z])([^*\n]+?)(?<!\s)\*(?![\w*])", r"\1", s)      # *slanted* words
    return s.replace("`", "").strip()


def blocks(text: str) -> list[dict]:
    """The notebook's lines as blocks."""
    drawings: list[str] = []

    def keep(m):
        drawings.append(m.group(0))
        return f"\n\x00{len(drawings) - 1}\n"

    out: list[dict] = []
    passage: list[str] | None = None
    for raw in SVG.sub(keep, text or "").split("\n"):
        line = raw.strip()
        if passage is not None:
            if line.lower().startswith("[/passage"):
                out.append({"type": "passage", "lines": passage})
                passage = None
            elif line:
                passage.append(_plain(re.sub(r"^\d{1,3}\s*[|:.)]?\s+", "", line)))   # the screen numbers the lines
            continue
        if not line or line.startswith("```") or re.fullmatch(r"-{3,}", line):
            continue
        if line.lower().startswith("[passage"):
            passage = []
        elif line.startswith("\x00"):
            out.append({"type": "diagram", "svg": drawings[int(line[1:])]})
        elif re.match(r"(\*\*)?exam tip\s*:", line, re.I):        # 0.39.0
            out.append({"type": "tip", "text": _plain(_plain(line).split(":", 1)[1])})
        elif line.startswith("#"):
            out.append({"type": "title", "text": _plain(line.lstrip("#"))})
        elif line.startswith("?"):
            out.append({"type": "question", "text": _plain(line[1:])})
        elif line.startswith("="):
            out.append({"type": "result", "text": _plain(line[1:])})
        elif line.startswith("|") and line.endswith("|") and line.count("|") >= 3:
            cells = [_plain(c) for c in line.strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c or "") for c in cells):
                continue
            if out and out[-1]["type"] == "table":
                out[-1]["rows"].append(cells)
            else:
                out.append({"type": "table", "rows": [cells]})
        elif line.startswith("( )"):
            if out and out[-1]["type"] == "choices":
                out[-1]["options"].append(_plain(line[3:]))
            else:
                out.append({"type": "choices", "options": [_plain(line[3:])]})
        elif re.match(r"\d{1,2}[.)]\s+", line):
            out.append({"type": "step", "text": _plain(line)})
        else:
            out.append({"type": "text", "text": _plain(line)})
    if passage:
        out.append({"type": "passage", "lines": passage})
    return out


def _tidy(p: dict, cue: bool) -> dict:
    """Puts the talking in the voice: lead-in sentences leave the notebook, mark counts are not read aloud, and a
    new question comes with a spoken invitation to answer it. Activity names are never headings."""
    found = [b for b in p["blocks"]
             if not (b["type"] == "title" and re.match(r"activity\s*\d", b["text"], re.I))]
    lead = []
    while len(found) > 1:
        i = next((n for n, b in enumerate(found) if b["type"] != "title"), None)
        if i is None or i == len(found) - 1 or found[i]["type"] != "text" or not TALK.match(found[i]["text"]) \
                or found[i]["text"].endswith("?"):
            break
        lead.append(found.pop(i)["text"])
    if not any(b["type"] == "question" for b in found):
        for b in reversed(found):
            if b["type"] == "text" and (b["text"].endswith("?") or re.search(MARKS.pattern + r"$", b["text"], re.I)):
                b["type"] = "question"
                break
    say = plain_words(" ".join([MARKS.sub("", p["say"]).strip(), *lead]).strip())
    return {**p, "say": say, "blocks": found}


_PAGE_LINE = re.compile(r"^(#|\?|\d+[.)]\s|=|\||\( ?\)|\[|<)")
LOOSE_SPEECH_WORDS = 90


SAME_WORDS = 0.6                       # this much of a line already said aloud: it is the same speech again


def _repeats(line: str, spoken: str) -> bool:
    """A sentence on the page that only says again, in nearly the same words, what the tutor is saying."""
    words = re.findall(r"[^\W_]+", line.lower())
    said = set(re.findall(r"[^\W_]+", spoken.lower()))
    return len(words) >= 8 and sum(w in said for w in words) >= SAME_WORDS * len(words)


def _is_row(line: str) -> bool:
    line = line.strip()
    return len(line) > 2 and line.startswith("|") and line.endswith("|") and line.count("|") >= 3


def _number_steps(found: list[dict]) -> list[dict]:
    """Steps one after another count 1, 2, 3, also when the model wrote "1." on each."""
    last = None
    for b in found:
        if b["type"] != "step":
            last = None
            continue
        m = re.match(r"(\d{1,2})([.)]\s+)(.*)$", b["text"], re.S)
        if not m:
            continue
        n = int(m.group(1)) if last is None else last + 1
        b["text"] = f"{n}{m.group(2)}{m.group(3)}"
        last = n
    return found


def _untagged_speech(rest: str) -> tuple[str, str]:
    """(what to say, what stays for the screen). Short ordinary sentences outside the tags are what the tutor meant to say."""
    if "<svg" in rest.lower() or "[passage]" in rest.lower():
        return "", rest
    lines = [line.strip() for line in rest.splitlines() if line.strip()]
    talk = [line for line in lines if not _PAGE_LINE.match(line)]
    words = sum(len(line.split()) for line in talk)
    if not talk or words > LOOSE_SPEECH_WORDS:
        return "", rest
    return _plain(" ".join(talk)), "\n".join(line for line in lines if _PAGE_LINE.match(line))


def _read(content: str) -> dict:
    """{say: str, action: str, blocks: [...], state: str|None} for one tutor reply (the report is left out)."""
    text = CONTROL.sub("", POWERUP.sub("", REPORT.sub("", content or ""))).strip()
    h = HEARD.search(text)
    heard = h.group(1).lower() if h and h.group(1).lower() in HEARD_WORDS else None
    text = HEARD.sub("", text).strip()                 # whatever it holds, it is never shown
    say, board, state = SAY.search(text), BOARD.search(text), STATE.search(text)
    state_word = state.group(1).lower() if state and state.group(1).lower() in STATES else None
    if say or board:
        action = "keep"
        if board:
            m = re.search(r"action\s*=\s*[\"']?(\w+)", board.group(1))
            action = m.group(1).lower() if m and m.group(1).lower() in ACTIONS else "next"
        rest = STATE.sub("", BOARD.sub("", SAY.sub("", text))).strip()
        spoken, rows = say.group(1) if say else "", []
        if any(_is_row(x) for x in spoken.split("\n")):      # a table cannot be said: it belongs on the page
            rows = [x for x in spoken.split("\n") if _is_row(x)]
            spoken = "\n".join(x for x in spoken.split("\n") if not _is_row(x))
        spoken = _plain(spoken)
        if not spoken:                               # the words were written without <say>: they are still heard
            spoken, rest = _untagged_speech(rest)
        # some replies repeat the spoken words outside the tags: that copy must not land on the page
        bare = lambda s: re.sub(r"[\W_]+", "", s.lower())
        said = bare(spoken)
        rest = "\n".join(line for line in rest.split("\n")
                         if _PAGE_LINE.match(line.strip()) or (not _repeats(line, spoken) and (len(bare(line)) < 20 or bare(line) not in said)))
        extra = blocks(rest)                         # anything written outside the marks still reaches the learner
        found = blocks(board.group(2)) if board else []
        while found and found[-1]["type"] == "text" and _repeats(found[-1]["text"], spoken):
            found.pop()
        if rows and not any(b["type"] == "table" for b in found + extra):
            found = blocks("\n".join(rows)) + found
        if extra and action == "keep":
            action = "add"
        if found and action == "keep" and rows:
            action = "add"
        return {"say": spoken, "action": action, "blocks": _number_steps(found + extra),
                "state": state_word, "heard": heard}
    # no marks at all (an older reply, or the model ignored the format)
    m = re.match(r"([\s\S]*?)\n\s*-{3,}\s*\n([\s\S]*)$", text)
    if m and 0 < len(m.group(1).strip()) <= 220 and m.group(2).strip():
        return {"say": _plain(m.group(1)), "action": "next", "blocks": blocks(m.group(2)), "state": state_word,
                "heard": heard}
    found = blocks(text)
    return {"say": "", "action": "next" if found else "keep", "blocks": found, "state": state_word, "heard": heard}


def learned(content: str) -> list[dict]:
    """The learning-board lines in one reply: how = got (the learner did it) or shown (the tutor did)."""
    out = []
    for m in LEARNED.finditer(REPORT.sub("", content or "")):
        text = _plain(" ".join(m.group(2).split()))[:160]
        if text:
            out.append({"how": "shown" if "shown" in m.group(1).lower() else "got", "text": text})
    return out


# the learner does not know any part of the screen by the name "notebook" (0.31.0); a science "lab notebook" stays
_CALLED = re.compile(r"\b(in|on|into|at) (?:the|your|our|this) notebook\b", re.I)
_NAMED = re.compile(r"\b(?:the|your|our|this) notebook\b", re.I)


def plain_words(text: str) -> str:
    text = _CALLED.sub(lambda m: ("On" if m.group(1)[0].isupper() else "on") + " the screen", text or "")
    return _NAMED.sub(lambda m: ("The" if m.group(0)[0].isupper() else "the") + " screen", text)


def parse(content: str, cue: bool = True) -> dict:
    """One tutor reply, ready for the screen. `cue` adds the spoken invitation to answer."""
    return _tidy(_read(LEARNED.sub("", content or "")), cue)


# what the app itself sends for its buttons: these are not answers, so nothing can have been learned from them
HINT, DUNNO = "Give me a hint.", "I don't know this."      # the server knows these words (0.38.0)
WRONG = "Something is wrong with this question."           # ... and this one (0.43.0)
COMMANDS = ("END SESSION", "Next, please.", "Give me a different question.", HINT, DUNNO, WRONG)


def is_answer(text: str) -> bool:
    return bool(text and text.strip()) and text not in COMMANDS and not text.startswith(("I'm stuck with ", "<correction_request"))


def screen(messages: list[dict]) -> dict:
    """What the lesson screen shows after these messages. The notebook is rebuilt by replaying every reply, so a
    lesson that was left for later comes back with the same page."""
    board: list[dict] = []
    say, state, finished, fresh, turns, page = "", "open", False, 0, 0, 0
    asked, wins, earlier = "", {}, []
    answered = False                                          # has the learner answered since the tutor last spoke?
    tries = 0                                                 # messages on the question now on the screen (0.32.6)
    for m in messages:
        if m.get("role") != "assistant":
            # the learner's own words stay in the notebook, under what they were answering
            text = m.get("content", "")
            answered = bool(board) and is_answer(text)
            if answered:
                board = board + [{"type": "answer", "text": text}]
                tries += 1
            continue
        p = parse(m.get("content", ""))
        # 0.32.6: the tutor says whether that message was an attempt. A question, "I do not know" or a complaint is
        # kept on the page as "You said", is not an answer, and nothing can have been learned from it.
        if answered and p.get("heard") == "other" and board and board[-1]["type"] == "answer":
            board = board[:-1] + [{"type": "said", "text": board[-1]["text"]}]
            answered = False
        # 0.38.0: mark the answer on the page. Only what is certain: the tutor said right or wrong, or the state does.
        if answered and board and board[-1]["type"] == "answer":
            verdict = True if p.get("heard") == "right" or p["state"] == "solved" else \
                False if p.get("heard") == "wrong" else None
            if verdict is not None:
                board = board[:-1] + [{**board[-1], "right": verdict}]
        noted = learned(m.get("content", ""))
        if not p["say"] and not p["blocks"] and not p["state"]:
            continue                                  # only the report
        turns += 1
        say = p["say"]
        answering = asked                                     # the question the learner has just dealt with
        for b in p["blocks"]:
            if b["type"] == "question":
                asked = b["text"]
        # Something is learned only by answering (or being shown after a try). A reply that opens a new page, or follows
        # "Next, please.", is the tutor setting up: a line written then is about what is still to be learned (0.32.3).
        if not answered:
            noted = []
        # the board still fills when the tutor writes no <learned> line: the question it was about is noted
        elif not noted and p["state"] in ("solved", "shown") and p["state"] != state and answering:
            noted = [{"how": "got" if p["state"] == "solved" else "shown", "text": answering[:160]}]
        answered = False
        for w in noted:
            key = w["text"].lower()
            if key not in wins or w["how"] == "got":          # shown first, done alone later: it becomes "got"
                wins[key] = w
        fresh = len(board)
        if p["blocks"] and p["action"] != "keep":
            if p["action"] in ("new", "next"):
                if board:                                     # the page being left can be opened again
                    label = next((b["text"] for b in reversed(board) if b["type"] == "question"), "") \
                        or next((b["text"] for b in board if b.get("text")), "Page")
                    earlier.append({"page": page, "label": label[:90], "blocks": board})
                page += 1                                     # the learner's marks belong to a page
            if p["action"] == "new":
                board = []
            elif p["action"] == "next":               # a reading passage stays while its questions change
                kept = [b for b in board if b["type"] == "passage"]
                if any(b["type"] == "passage" for b in p["blocks"]):
                    kept = []
                board = kept
            fresh = len(board)
            board = board + p["blocks"]
        state = p["state"] or "open"
        finished = finished or state == "finished"
        # a new question, or the tutor taking over (solved, shown, finished), starts the count again
        if (p["action"] != "keep" and any(b["type"] == "question" for b in p["blocks"])) \
                or state in ("solved", "shown", "finished"):
            tries = 0
    return {"say": say, "board": board, "state": state, "finished": finished, "fresh": fresh, "turns": turns,
            "page": page, "learned": list(wins.values()), "earlier": earlier, "tries": tries}


def tries_after(messages: list[dict], text: str) -> int:
    """How many messages the learner will have sent on the question now on the screen, counting `text`.
    Sent with the message so the server can insist on a smaller step when the learner is going round in circles."""
    if not is_answer(text):
        return 0
    return screen(list(messages) + [{"role": "user", "content": text}])["tries"]


def as_text(content: str) -> str:
    """The same reply as plain words (for the screen without the web engine)."""
    p = parse(content, cue=False)
    lines = [p["say"]] if p["say"] else []
    for b in p["blocks"]:
        if b["type"] == "passage":
            lines += [f"{n}  {t}" for n, t in enumerate(b["lines"], 1)]
        elif b["type"] == "table":
            lines += [" | ".join(r) for r in b["rows"]]
        elif b["type"] == "choices":
            lines += [f"- {o}" for o in b["options"]]
        elif b["type"] == "diagram":
            lines.append("[diagram]")
        elif b["type"] == "tip":
            lines.append("Exam tip: " + b["text"])
        else:
            lines.append(b["text"])
    return "\n".join(lines).strip()
