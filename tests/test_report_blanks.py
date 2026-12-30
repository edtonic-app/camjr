"""0.78: what the AI leaves blank in a report and the app can settle itself is not asked (and paid) for again."""
from app.core import reports


def _ctx(subject):
    return reports.SessionContext("S9-1", "claude", subject, "tutoring", {"L1"}, {"L1"}, set(), lambda k: None, set())


def _report(subject):
    rep = reports.schema_example(subject, "claude", "S9-1", "tutoring", ["L1"], [])
    item = rep["items"][0]
    for k, v in list(item.items()):
        if isinstance(v, str) and "|" in v:
            item[k] = v.split("|")[0]
    for c in item.get("criteria", []):
        c.update({k: v.split("|")[0] for k, v in c.items() if isinstance(v, str) and "|" in v})
    rep["errors_observed"], rep["vocabulary"] = [], []
    if subject != "ENG":
        rep.pop("vocabulary")
    item.pop("question_key", None)
    item["origin"] = "ai_generated"
    if subject == "ENG":
        item.pop("origin")
    return rep


def test_the_app_fills_in_what_it_knows_and_leaves_out_unanswered_questions():
    for subject, answer in (("MATH", "student_answer"), ("ENG", "student_response"), ("SCI", "student_response")):
        rep = _report(subject)
        good = reports.validate(rep, _ctx(subject))
        assert not good.errors, (subject, [i.message + i.path for i in good.errors])
        rep["session_ref"] = rep["subject"] = rep["session_type"] = None
        blank = {**rep["items"][0], "item_id": "Q9", answer: None}
        rep["items"].append(blank)
        rep["errors_observed"] = [{"item_id": "Q9", "lo_code": "L1", "error_type": "x", "description": "x", "diagnosis_status": "observed"}]
        got = reports.validate(rep, _ctx(subject))
        assert not got.errors, (subject, [i.message + i.path for i in got.errors])
        assert got.canonical["session_ref"] == "S9-1" and len(got.canonical["items"]) == 1 and got.canonical["errors_observed"] == []


def test_a_wrong_session_is_still_refused():
    rep = _report("MATH")
    rep["session_ref"] = "S9-2"
    assert any(i.path == "session_ref" for i in reports.validate(rep, _ctx("MATH")).errors)
