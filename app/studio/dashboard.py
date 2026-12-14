"""The Overview and Gaps screens (14 Dec 2026): counted from the library on this computer. No AI, no server.

Gaps lists every Checkpoint series sat on the current codes (Maths 0862, English 0861, Science 0893) and what of each
is in the library. First tests on these codes: 2023. From 2026 there is a March series and May replaces April.
"""
from __future__ import annotations

from datetime import date

from app.studio import library

PAPERS = ("1", "2")
INSERTS = {"ENG"}                       # only English has a reading insert
# what an upload may call each series; an April paper may be filed as May/June, the official file name's "s"
_SESSION_NAMES = {"March": ("March", "Feb/March"), "April": ("April", "May/June"), "May": ("May", "May/June"),
                  "October": ("October", "Oct/Nov")}
_MONTH = {"March": 3, "April": 4, "May": 5, "October": 10}


def series_until(today: date) -> list[tuple[str, int]]:
    """(session, year) of every series that has started by `today`, oldest first."""
    out = []
    for year in range(2023, today.year + 1):
        for name in (("April", "October") if year < 2026 else ("March", "May", "October")):
            if date(year, _MONTH[name], 1) <= today:
                out.append((name, year))
    return out


def coverage(resources: list[dict], today: date | None = None) -> dict:
    """What is held of every series. `resources`: the library's resource records."""
    today = today or date.today()
    held: dict[tuple, set] = {}
    unplaced = 0
    official = [r for r in resources if r.get("type") == "qp" and r.get("origin") != "school"]
    wanted = series_until(today)
    for r in official:
        year, session, paper = str(r.get("year") or ""), r.get("session") or "", str(r.get("paper") or "").strip()
        if session == "Specimen":
            continue
        have = {kind for kind, f in (r.get("files") or {}).items() if f}
        matches = [(n, y) for n, y in wanted if str(y) == year and session in _SESSION_NAMES[n]]
        if len(matches) != 1 or paper[:1] not in PAPERS:
            unplaced += 1
            continue
        held.setdefault((*matches[0], r.get("subject"), paper[:1]), set()).update(have)
    rows, total, got = [], {"qp": 0, "ms": 0, "insert": 0}, {"qp": 0, "ms": 0, "insert": 0}
    for name, year in wanted:
        cells = []
        for subject in library.SUBJECTS:
            for paper in PAPERS:
                have = held.get((name, year, subject, paper), set())
                parts = ["qp", "ms"] + (["insert"] if subject in INSERTS else [])
                for part in parts:
                    total[part] += 1
                    got[part] += part in have
                cells.append({"subject": subject, "paper": paper, "parts": [[part, part in have] for part in parts]})
        rows.append({"series": f"{name} {year}", "cells": cells,
                     "note": "results 17 Dec" if (name, year) == ("October", 2026) and today < date(2026, 12, 17) else ""})
    return {"rows": rows, "total": total, "held": got, "unplaced": unplaced, "papers": len(official)}
