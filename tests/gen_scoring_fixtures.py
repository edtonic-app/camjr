"""Writes server/test/fixtures/scoring_cases.json: random evidence sets and the answer the Python scoring rules give.

The server's JavaScript copy of the rules (server/src/rules/scoring.js) must give the same answers; server/test/scoring.test.mjs
checks that. Run again only if the Python rules change on purpose:  python3 tests/gen_scoring_fixtures.py
Times are written twice: as the naive local text Python used, and as whole seconds (the child's local time taken as UTC+5:30).
"""
import json
import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.core import scoring  # noqa: E402

OFFSET = 19800
SEED, CASES = 21122026, 800
rng = random.Random(SEED)
BASE = datetime(2026, 1, 1, 8, 0, 0)
TEXTS = ["What is 3 + 4?", "what is 3+4 ?", "Find x if 2x = 10.", "Définir la « vitesse »", "Explain why ice floats", "Simplify (a+b)^2"]


def epoch(dt):
    return int(dt.replace(tzinfo=timezone.utc).timestamp()) - OFFSET


def pick(options, weights):
    return rng.choices(options, weights)[0]


def make_case():
    rows, eid, sid = [], 0, 0
    day = rng.randint(0, 5)
    n_sessions = rng.choice([0, 1, 2, 2, 3, 3, 4, 5, 6])
    good = rng.random()          # how well this child tends to do
    pool = [f"Q{i}" for i in range(rng.choice([4, 8, 40]))]
    for _ in range(n_sessions):
        sid += 1
        day += rng.choice([0, 0, 1, 1, 2, 5, 9, 20, 35])
        when = BASE + timedelta(days=day, minutes=rng.randint(0, 600), seconds=rng.choice([0, 0, 17]))
        purpose = pick(["assessment", "retrieval", "practice", "diagnosis"], [6, 2, 2, 1])
        unfamiliar = rng.random() < 0.5
        for _ in range(rng.randint(1, 4)):
            eid += 1
            avail = rng.choice([1, 2, 2, 3, 4, 5, 8])
            top = rng.random() < good
            awarded = avail if top and rng.random() < 0.8 else rng.choice([0, 0.5, 1, avail / 2, avail - 1 if avail > 1 else 0])
            awarded = max(0, min(avail, awarded))
            key = rng.choice(pool) if rng.random() < 0.7 else None
            text = rng.choice(TEXTS) if rng.random() < 0.8 else None
            rows.append({
                "evidence_id": eid, "session_id": sid, "purpose": purpose,
                "session_date": when.strftime("%Y-%m-%d %H:%M:%S"),
                "review_status": pick(["accepted", "pending_review", "rejected"], [90, 7, 3]),
                "support_level": pick(["independent", "hinted", "worked_solution"], [80, 14, 6]),
                "item_authoritative": int(rng.random() < 0.93), "uncertain": int(rng.random() < 0.05),
                "unfamiliar_context": int(unfamiliar and rng.random() < 0.7),
                "accepted_marks_awarded": awarded if rng.random() > 0.03 else None,
                "accepted_marks_available": avail if rng.random() > 0.03 else rng.choice([None, 0]),
                "bloom_level": rng.choice([None, *scoring.BLOOM_ORDER]),
                "question_key": key, "question_text": text, "generated_text": None, "task_instructions": None,
            })
    rng.shuffle(rows)             # the rules must not depend on the order rows arrive in
    rows.sort(key=lambda r: (r["session_date"], r["evidence_id"]))      # ...the database hands them over in this order
    return rows, rng.choice([0, 0, 3]), BASE + timedelta(days=rng.randint(0, 200), hours=rng.randint(0, 23))


def make_journey():
    """A child who gets through the confirmation rule, then is checked again later: so that the later rules are exercised."""
    rows, eid, sid = [], 0, 0
    day = rng.randint(0, 3)
    plan = ["assessment", "assessment"] + [rng.choice(["retrieval", "retrieval", "practice", "assessment"]) for _ in range(rng.randint(0, 5))]
    for i, purpose in enumerate(plan):
        sid += 1
        day += rng.choice([0, 1, 1, 3, 7, 8, 14, 15, 31, 61, 91]) if i else 0
        if i == 1:
            day = max(day, 1)
        when = BASE + timedelta(days=day, minutes=rng.randint(0, 900))
        strong = rng.random() < (0.9 if i < 2 else 0.6)
        for j in range(rng.randint(1, 2)):
            eid += 1
            avail = rng.choice([2, 4, 5])
            rows.append({
                "evidence_id": eid, "session_id": sid, "purpose": purpose, "session_date": when.strftime("%Y-%m-%d %H:%M:%S"),
                "review_status": "accepted", "support_level": "independent", "item_authoritative": 1, "uncertain": 0,
                "unfamiliar_context": int(j == 0 and rng.random() < 0.8),
                "accepted_marks_awarded": avail if strong else rng.choice([0, 1]), "accepted_marks_available": avail,
                "bloom_level": rng.choice([None, *scoring.BLOOM_ORDER]),
                "question_key": f"J{sid}-{j}" if rng.random() < 0.9 else f"J1-0", "question_text": None, "generated_text": None, "task_instructions": None,
            })
    rows.sort(key=lambda r: (r["session_date"], r["evidence_id"]))
    return rows, 2, BASE + timedelta(days=rng.randint(day - 5, day + 120), hours=rng.randint(0, 23))


def row(eid, sid, purpose, when, got, avail=100, key=None, unfamiliar=0):
    return {"evidence_id": eid, "session_id": sid, "purpose": purpose, "session_date": when.strftime("%Y-%m-%d %H:%M:%S"),
            "review_status": "accepted", "support_level": "independent", "item_authoritative": 1, "uncertain": 0,
            "unfamiliar_context": unfamiliar, "accepted_marks_awarded": got, "accepted_marks_available": avail, "bloom_level": None,
            "question_key": key or f"E{eid}", "question_text": None, "generated_text": None, "task_instructions": None}


def edge_cases():
    """Hand-picked values on the exact edges of the rules (the random cases rarely land on them)."""
    out = []
    t = BASE
    for got in (0, 59.99, 60, 62.5, 79, 79.99, 80, 100):                 # one assessment on each side of 60 and 80
        out.append(([row(1, 1, "assessment", t, got)], 1, t + timedelta(days=1)))
    for gap_hours in (13 * 24 + 23, 14 * 24, 14 * 24 + 1, 15 * 24):       # conflict: a 40-point gap, 14 days apart or not
        for second in (40, 39.99, 41):
            out.append(([row(1, 1, "assessment", t, 0), row(2, 2, "assessment", t + timedelta(hours=gap_hours), second)], 1, t + timedelta(days=30)))
    pair = [row(1, 1, "assessment", t, 90), row(2, 2, "assessment", t + timedelta(days=1), 80, unfamiliar=1)]
    confirmed_at = t + timedelta(days=1)
    for rt in (confirmed_at, confirmed_at + timedelta(seconds=1), confirmed_at + timedelta(days=8)):    # a retrieval at the same moment, just after, a week on
        for got in (79.99, 80):
            out.append((pair + [row(3, 3, "retrieval", rt, got)], 2, confirmed_at + timedelta(days=40)))
    for now_days in (7, 7.00001, 8):                                       # the check falls due exactly on the date
        out.append((pair, 2, confirmed_at + timedelta(days=now_days)))
    for bt in (t + timedelta(hours=1), t + timedelta(hours=15), t + timedelta(hours=16), t + timedelta(days=1)):    # same / next calendar day (UTC+5:30)
        out.append(([row(1, 1, "assessment", t, 85), row(2, 2, "assessment", bt, 85, unfamiliar=1)], 2, bt + timedelta(days=1)))
    return out


def normalise(r):         # the same mapping as scoring.evidence_rows
    d = dict(r)
    d["session_ref"] = f"S{d['session_id']}"
    result = scoring.result_of(d)
    d["awarded"], d["available"] = 1.0 if result == "complete" else 0.0, 1.0 if result else 0.0
    d["qid"] = scoring._qid(d)
    d["eligible"] = (d["review_status"] == "accepted" and d["support_level"] == "independent"
                     and bool(d["item_authoritative"]) and not d["uncertain"] and (d["available"] or 0) > 0)
    return d


def as_epoch(text):
    return None if text is None else epoch(datetime.fromisoformat(text))


out, seen = [], {}
edges = edge_cases()
for n in range(CASES + len(edges)):
    rows, activity, now = edges[n - CASES] if n >= CASES else (make_journey() if rng.random() < 0.4 else make_case())
    rows = [dict(r) for r in rows]          # edge cases share row objects
    res = scoring.evaluate([normalise(r) for r in rows], activity, now)
    for k in ("provisional_at", "confirmed_at", "next_review_at", "last_evidence_at"):
        res[k] = as_epoch(res[k])
    bloom = scoring.bloom_breakdown([normalise(r) for r in rows])
    for k in (res["status"], res["mastery_stage"], res["retention_status"], "conflict" if res["conflict_flag"] else "-"):
        seen[k] = seen.get(k, 0) + 1
    for r in rows:
        r["session_date"] = as_epoch(r["session_date"])
    out.append({"rows": rows, "activity": activity, "now": epoch(now), "expected": res, "bloom": bloom})

target = Path(__file__).resolve().parent.parent / "server" / "test" / "fixtures" / "scoring_cases.json"
target.write_text(json.dumps({"seed": SEED, "day_offset": OFFSET, "cases": out}, separators=(",", ":")), encoding="utf-8")
print(f"wrote {len(out)} cases to {target}  ({target.stat().st_size // 1024} KB)")
print("outcomes seen:", dict(sorted(seen.items())))
