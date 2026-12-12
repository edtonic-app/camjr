"""How prepared a learner is (0.39.0): never "finished", never "mastered" - only what the records show today.

For each objective, three kinds of question (Know it, Use it, Explain it) each stand at one of:
  new (not tried) - starting - help (with help) - own (on my own) - strong (still strong).
"Still strong" needs success alone on two different days, the latest not long ago; after that it fades to "own".
"""
from __future__ import annotations

from datetime import date, datetime

from app.core import scoring
from app.db.connection import Database

COLUMNS = ("know", "use", "explain")
KIND = {"remember": "know", "understand": "know", "apply": "use", "analyse": "explain", "evaluate": "explain",
        "create": "explain"}
ORDER = ("new", "starting", "help", "own", "strong")
WORD = {"new": "Not tried", "starting": "Starting", "help": "With help", "own": "On my own", "strong": "Still strong"}
GOOD = 0.6            # this share of the marks counts as getting it
FADES_AFTER = 30      # days without a success alone before "Still strong" fades


def kind_of(row: dict) -> str:
    return KIND.get(row.get("bloom_level") or row.get("proposed_bloom") or "", "use")


def _day(row: dict) -> date | None:
    try:
        d = datetime.fromisoformat(str(row.get("session_date") or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return (d.astimezone() if d.tzinfo else d).date()


def state_of(rows: list[dict], today: date | None = None) -> str:
    """`rows`: the accepted records of one objective and one kind, oldest first."""
    rows = [r for r in rows if (r.get("available") or 0) > 0]
    if not rows:
        return "new"
    good = lambda r: (r.get("awarded") or 0) / r["available"] >= GOOD
    alone = lambda r: good(r) and r.get("support_level") == "independent"
    latest = rows[-1]
    if alone(latest):
        days = {d for d in (_day(r) for r in rows if alone(r)) if d}
        fresh = _day(latest) and ((today or date.today()) - _day(latest)).days <= FADES_AFTER
        return "strong" if len(days) >= 2 and fresh else "own"
    return "help" if good(latest) else "starting"


def cells(db: Database, today: date | None = None) -> dict[int, dict]:
    """{lo_id: {"know": state, "use": state, "explain": state, "tried": n}} for every objective with a record."""
    by_lo: dict[int, list] = {}
    for subject in scoring.TABLES:
        for r in scoring.evidence_rows(db, subject):
            if r["review_status"] == "accepted" and r.get("lo_id") is not None:
                by_lo.setdefault(r["lo_id"], []).append(r)
    out = {}
    for lo_id, rows in by_lo.items():
        rows.sort(key=lambda r: (str(r.get("session_date") or ""), r.get("evidence_id") or 0))
        out[lo_id] = {k: state_of([r for r in rows if kind_of(r) == k], today) for k in COLUMNS}
        out[lo_id]["tried"] = len(rows)
    return out


def best(cell: dict) -> str:
    """One word for an objective in lists: the furthest any kind of question has got."""
    return max((cell.get(k, "new") for k in COLUMNS), key=ORDER.index)
