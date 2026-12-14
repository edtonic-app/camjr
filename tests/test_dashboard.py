"""The Gaps screen's exam series: which exist, and what of each the library holds."""
from datetime import date

from app.studio import dashboard


def paper(year, session, number, subject="MATH", files=("qp", "ms"), origin="official"):
    return {"type": "qp", "origin": origin, "subject": subject, "year": year, "session": session, "paper": number,
            "files": {k: {"name": k} for k in files}}


def test_series_on_the_current_codes():
    names = [f"{n} {y}" for n, y in dashboard.series_until(date(2026, 12, 14))]
    assert names == ["April 2023", "October 2023", "April 2024", "October 2024", "April 2025", "October 2025",
                     "March 2026", "May 2026", "October 2026"]
    assert len(dashboard.series_until(date(2026, 2, 1))) == 6      # March 2026 has not started yet


def test_what_is_held_and_what_cannot_be_placed():
    got = dashboard.coverage([
        paper(2024, "May/June", "1"),                                   # an official "s24" file name: April 2024
        paper("2024", "April", "1", files=("qp",)),                     # the same paper again is not counted twice
        paper(2026, "May", "2", "ENG", ("qp", "insert")),
        paper(2026, "Feb/March", "1", "SCI", ("ms",)),
        paper(2024, "", "1"), paper("", "April", "1"),                  # no session, no year
        paper(2024, "Specimen", "1"), paper(2024, "April", "1", origin="school"),
    ], date(2026, 12, 14))
    assert got["total"] == {"qp": 54, "ms": 54, "insert": 18}
    assert got["held"] == {"qp": 2, "ms": 2, "insert": 1}
    assert got["unplaced"] == 2
    rows = {r["series"]: r for r in got["rows"]}
    cell = next(c for c in rows["April 2024"]["cells"] if c["subject"] == "MATH" and c["paper"] == "1")
    assert cell["parts"] == [["qp", True], ["ms", True]]
    assert rows["October 2026"]["note"] == "results 17 Dec"
    assert dashboard.coverage([], date(2026, 12, 18))["rows"][-1]["note"] == ""
