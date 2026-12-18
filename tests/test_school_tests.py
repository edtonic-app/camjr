"""0.64.0: school tests entered on the Home calendar."""
from __future__ import annotations

from datetime import date

from app.core import school_tests

TODAY = date(2026, 12, 18)


def _t(day, subject="MATH", **kw):
    return {"date": day, "subject": subject, "units": ["Geometry"], "remind": "before", **kw}


def test_past_bad_and_repeated_days_are_dropped():
    got = school_tests.clean([_t("2026-12-17"), _t("nonsense"), _t("2026-12-20", "ART"), _t("2026-12-23"),
                              _t("2026-12-23", "SCI"), "x", None], TODAY)
    assert [(t["date"], t["subject"]) for t in got] == [("2026-12-23", "SCI")]


def test_today_stays_until_the_day_after():
    assert len(school_tests.clean([_t("2026-12-18")], TODAY)) == 1
    assert school_tests.clean([_t("2026-12-18")], date(2026, 12, 19)) == []


def test_at_most_three_soonest_first_and_odd_values_are_tidied():
    items = [_t("2026-12-30"), _t("2026-12-21", units=["", "  ", "Algebra"], remind="loud"), _t("2026-12-25"), _t("2027-01-04")]
    got = school_tests.clean(items, TODAY)
    assert [t["date"] for t in got] == ["2026-12-21", "2026-12-25", "2026-12-30"]
    assert got[0]["units"] == ["Algebra"] and got[0]["remind"] == "before"


def test_saved_on_this_computer_and_read_back(env):
    db, paths, settings = env
    tomorrow = date.today().replace(year=date.today().year + 1).isoformat()
    kept = school_tests.save(settings, [_t(tomorrow)])
    assert kept == school_tests.load(settings) and len(kept) == 1
