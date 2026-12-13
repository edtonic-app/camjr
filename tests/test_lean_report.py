"""A lean lesson has no activity plan, so its report lists no activities. The app's checker must accept that."""
from app.core import reports


def test_a_report_with_no_activities_is_not_faulted_for_it():
    rep = reports.schema_example("MATH", "claude", "s1", "tutoring", ["9Ni.01"], [])
    assert rep["activities"] == []
    ctx = reports.SessionContext(session_ref="s1", provider="claude", subject="MATH", session_type="tutoring",
                                 session_lo_codes={"9Ni.01"}, known_lo_codes={"9Ni.01"}, offered_item_keys=set(),
                                 repo_item_lookup=lambda key: None, activity_ids={"A1", "A2"})
    got = reports.validate(rep, ctx)
    assert not [i for i in got.issues if i.path.startswith("activities")], [i.as_dict() for i in got.issues]
