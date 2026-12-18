"""0.64.0: school tests entered on the Home calendar."""
from __future__ import annotations

from datetime import date

from app.core import school_tests

TODAY = date(2026, 12, 18)


def _t(day, subject="MATH", **kw):
    return {"date": day, "subjects": [subject], "units": {subject: ["Geometry"]}, "remind": "before", **kw}


def test_past_bad_and_repeated_days_are_dropped():
    got = school_tests.clean([_t("2026-12-17"), _t("nonsense"), _t("2026-12-20", "ART"), _t("2026-12-23"),
                              _t("2026-12-23", "SCI"), "x", None], TODAY)
    assert [(t["date"], t["subjects"][0]) for t in got] == [("2026-12-23", "SCI")]


def test_today_stays_until_the_day_after():
    assert len(school_tests.clean([_t("2026-12-18")], TODAY)) == 1
    assert school_tests.clean([_t("2026-12-18")], date(2026, 12, 19)) == []


def test_at_most_six_soonest_first_and_odd_values_are_tidied():
    days = [f"2026-12-{d}" for d in (30, 21, 25, 22, 23, 24, 26)]
    items = [_t(d) for d in days]
    items[1] = _t("2026-12-21", units={"MATH": ["", "  ", "Algebra"]}, remind="loud")
    got = school_tests.clean(items, TODAY)
    assert [t["date"] for t in got] == ["2026-12-21", "2026-12-22", "2026-12-23", "2026-12-24", "2026-12-25", "2026-12-26"]
    assert got[0]["units"] == {"MATH": ["Algebra"]} and got[0]["remind"] == "before"


def test_saved_on_this_computer_and_read_back(env):
    db, paths, settings = env
    tomorrow = date.today().replace(year=date.today().year + 1).isoformat()
    kept = school_tests.save(settings, [_t(tomorrow)])
    assert kept == school_tests.load(settings) and len(kept) == 1


def test_one_date_can_hold_several_subjects_each_with_its_own_units():
    got = school_tests.clean([{"date": "2026-12-22", "subjects": ["SCI", "MATH", "ART", "MATH"],
                               "units": {"MATH": ["Algebra", "Geometry"], "SCI": ["Forces"], "ENG": ["x"]}, "remind": "both"}], TODAY)
    assert got[0]["subjects"] == ["MATH", "SCI"]
    assert got[0]["units"] == {"MATH": ["Algebra", "Geometry"], "SCI": ["Forces"]}


def test_a_test_saved_by_0_64_x_is_still_read():
    got = school_tests.clean([{"date": "2026-12-22", "subject": "ENG", "units": ["Poetry"], "remind": "morning"}], TODAY)
    assert got[0]["subjects"] == ["ENG"] and got[0]["units"] == {"ENG": ["Poetry"]}
