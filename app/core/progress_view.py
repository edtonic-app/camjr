"""My progress, the four cards (0.62.0): plain words from the records. Arithmetic only; nothing here is written by the AI.

Card 1  How far I have got   five steps per topic, counted
Card 2  Topics to revise     topics whose reached step has started to slip, and topics with too few answers
Card 3  Where I lose marks   kinds of mistake, and which questions and topics lose marks, in words (never marks)
Card 4  My activity          study days and answers, and the games and papers, counted

Everything is for one subject or for all subjects together. Nothing here is a grade, a percentage or a comparison.
"""
from __future__ import annotations

from datetime import date, timedelta

from app.core import preparation

STEPS = ("Just started", "Know the facts", "Explain why", "Solve questions", "Handle tricky ones")
_STEP_OF = {"recall": 1, "explain": 2, "use": 3, "work": 4, "make": 4}
FREQUENCY = ("Not seen lately", "Rarely", "Sometimes", "Often", "Most often")
RECENT = 40            # the share of marks lost is worked out over this many recent answers
WEEKS = 4

KIND_WORDS = {"misconception": "Mixing up ideas", "method": "Missing method steps",
              "reading": "Not answering exactly what is asked", "calculation": "Small calculation slips",
              "writing": "Writing slips"}
KIND_HEAD = {"misconception": "Mixing up ideas costs you the most marks.",
             "method": "Missing method steps cost you the most marks.",
             "reading": "Not answering exactly what is asked costs you the most marks.",
             "calculation": "Small calculation slips cost you the most marks.",
             "writing": "Writing slips cost you the most marks."}
REVISE_LINE = "You reached this step before. A few questions will show if you still have it."
EARLY_LINE = "Too few answers so far to say."


def topic_step(cell: dict) -> int:
    """0 = just started; 1 to 4 = the highest step reached (a step that needs checking again still counts)."""
    top = 0
    for key, step in _STEP_OF.items():
        if ((cell.get("levels") or {}).get(key) or {}).get("state") in ("reached", "early", "again"):
            top = max(top, step)
    return top


def topic_flag(cell: dict, step: int, before: int | None) -> str:
    """revise | early | up | steady. `before`: the step at the last update, or None if there is none to compare with."""
    levels = cell.get("levels") or {}
    if any((levels.get(k) or {}).get("state") == "again" for k in levels):
        return "revise"
    if cell.get("state") == "begun":
        return "early"
    if before is not None and step > before:
        return "up"
    return "steady"


def steps_of(cells: dict) -> dict:
    """{lo_id: step} for the topics with a record. Kept at each update so the next one can say what moved."""
    return {str(lo): topic_step(c) for lo, c in cells.items() if c.get("tried")}


def frequency(n: int) -> dict:
    return {"n": n, "word": FREQUENCY[n]}


def rate_level(lost: float, available: float) -> int:
    """How often marks are lost in a group of questions, 0 (never lately) to 4 (most often). A share of the marks."""
    if available <= 0 or lost <= 0:
        return 0
    share = lost / available
    return 1 if share < 0.15 else 2 if share < 0.30 else 3 if share < 0.45 else 4


def _lost(r: dict) -> tuple[float, float]:
    avail = float(r.get("available") or 0)
    got = min(avail, max(0.0, float(r.get("awarded") or 0)))
    return avail - got, avail


def loss_tables(rows: list[dict], group_of) -> dict:
    """Where marks go, from the last answers. `rows`: marked answers, oldest first. `group_of(row)` -> (key, label)
    for the "in which topics or subjects" list. Returns {"lengths": [...], "where": [...]}, each {label, n, word}."""
    recent = [r for r in preparation.first_tries(rows) if (r.get("available") or 0) > 0][-RECENT:]
    sizes = {"Short questions": [0.0, 0.0], "Medium questions": [0.0, 0.0], "Longer questions": [0.0, 0.0]}
    groups: dict = {}
    for r in recent:
        lost, avail = _lost(r)
        name = "Short questions" if avail <= 1 else "Medium questions" if avail <= 2 else "Longer questions"
        sizes[name][0] += lost
        sizes[name][1] += avail
        key, label = group_of(r)
        g = groups.setdefault(key, [label, 0.0, 0.0])
        g[1] += lost
        g[2] += avail
    lengths = [{"label": k, **frequency(rate_level(*v))} for k, v in sizes.items() if v[1]]
    where = sorted(([g[0], g[1], g[2]] for g in groups.values() if g[1] > 0), key=lambda g: -g[1])[:4]
    return {"lengths": lengths, "where": [{"label": w[0], **frequency(rate_level(w[1], w[2]))} for w in where]}


def kinds(items: list[dict]) -> dict:
    """The kinds of mistake on record, most often first, in words. `items`: mistakes with `kind` and `times`."""
    total = sum(max(1, int(m.get("times") or 1)) for m in items if m.get("kind") in KIND_WORDS)
    count: dict = {}
    for m in items:
        if m.get("kind") in KIND_WORDS:
            count[m["kind"]] = count.get(m["kind"], 0) + max(1, int(m.get("times") or 1))
    rows = []
    for k, n in sorted(count.items(), key=lambda kv: -kv[1]):
        share = n / total
        rows.append({"kind": k, "label": KIND_WORDS[k], **frequency(4 if share >= 0.40 else 3 if share >= 0.25 else 2 if share >= 0.12 else 1)})
    return {"kinds": rows, "head": KIND_HEAD[rows[0]["kind"]] if rows else ""}


def activity(days: list[date], today: date | None = None) -> dict:
    """Study in the last four weeks, from the dates of the counted answers (one date for each answer)."""
    today = today or date.today()
    start = today - timedelta(days=WEEKS * 7 - 1)
    mine = [d for d in days if start <= d <= today]
    weeks = []
    for i in range(WEEKS):
        a = start + timedelta(days=7 * i)
        b = a + timedelta(days=6)
        inside = [d for d in mine if a <= d <= b]
        weeks.append({"answers": len(inside), "days": len(set(inside))})
    last = max((d for d in days if d <= today), default=None)
    gap = (today - last).days if last else None
    return {"answers": len(mine), "days": len(set(mine)), "weeks": weeks,
            "last": "" if gap is None else "today" if gap == 0 else "yesterday" if gap == 1 else f"{gap} days ago"}


def stage_counts(topics: list[dict]) -> list[int]:
    out = [0] * len(STEPS)
    for t in topics:
        out[t["step"]] += 1
    return out


def revise_rows(topics: list[dict], why: dict) -> list[dict]:
    """The topics to look at again, first those that slipped, then those with too few answers. `why`: {lo_id: sentence}."""
    out = []
    for flag in ("revise", "early"):
        for t in topics:
            if t["flag"] == flag:
                out.append({"lo_id": t["lo_id"], "title": t["title"], "tag": t.get("tag", ""), "flag": flag,
                            "text": why.get(t["lo_id"]) or (REVISE_LINE if flag == "revise" else EARLY_LINE)})
    return out
