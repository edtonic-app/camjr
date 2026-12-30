"""0.42.0 - Power Up: each mistake's kind, stage and history, and no lesson links. 0.44.0: check-backs, the plan."""
from __future__ import annotations

import json
from types import SimpleNamespace

from app.core import curriculum, mistakes, powerplan, sessions
from app.core.prompts import default_plan
from app.premium import notebook
from app.premium.client import Reply
from app.premium.lesson import LessonChat, lesson_body, power_up_open, power_up_session
from app.ui import web_pages


def _lo(db, code="DEMO-M1.1"):
    return curriculum.objective(db, lo_code=code)["lo_id"]


def _spot(db, etype="index laws", kind="misconception", ts="2026-11-20T10:00:00+00:00", item="Q9",
          what="Multiplies the powers (T1)"):
    lo = _lo(db)
    sid = sessions.create_session(db, "MATH", "tutoring", [lo], "claude", default_plan("MATH", "tutoring"))
    mistakes.seen(db, curriculum.get_student(db)["student_id"], lo, sid,
                  {"error_type": etype, "kind": kind, "description": what, "item_id": item}, ts)
    return next(m for m in mistakes.every(db) if m["error_type"] == etype), sid


def _say(phase, *, found="", heard="", state="open", new=True):
    board = '<notebook action="next">\n? y^2 x y^5 = ?\n</notebook>' if new else '<notebook action="keep"></notebook>'
    mark = f'<powerup phase="{phase}"' + (f' found="{found}"' if found else "") + "/>"
    return {"role": "assistant", "content": f"<say>Have a go.</say>\n{board}\n<state>{state}</state>\n"
            + (f"<heard>{heard}</heard>\n" if heard else "") + mark}


def _you(text):
    return {"role": "user", "content": text}


def test_a_report_spots_a_mistake_with_its_kind_and_no_stage_beyond_that(env):
    db, *_ = env
    m, _ = _spot(db)
    assert (m["kind"], m["stage"], m["status"]) == ("misconception", "spotted", "open")
    assert mistakes.title_of(db, m) == "Multiplies the powers"
    again, _ = _spot(db, ts="2026-11-21T10:00:00+00:00")
    assert again["error_id"] == m["error_id"] and again["recurrence_count"] == 2
    assert [h["event"] for h in again["history"]] == ["spotted", "again"]
    slip, _ = _spot(db, "sign slip", "calculation_slip")
    assert slip["kind"] == "calculation", "a calculation slip is never shown as a mix-up"


def test_cracked_only_after_a_proof_and_two_check_backs_weeks_apart(env):
    db, *_ = env
    m, _ = _spot(db, kind="unsure")
    eid = m["error_id"]
    chat = [_you("hello"), _say("check"), _you("y^10"), _say("check", found="misconception", heard="wrong", new=False)]
    assert mistakes.follow(db, eid, chat, "2026-12-01") == "checked"
    assert mistakes.get(db, eid)["kind"] == "misconception"
    chat += [_you("ok"), _say("train", heard="other")]
    assert mistakes.follow(db, eid, chat, "2026-12-01") == "training"
    chat += [_you("they count the letters"), _say("proof", heard="right")]
    assert mistakes.follow(db, eid, chat, "2026-12-01") == "training", "the training answer is not the proof"
    chat += [_you("Ravi multiplied; you add"), _say("proof", heard="right", state="solved", new=False)]
    assert mistakes.follow(db, eid, chat, "2026-12-01") == "nearly"
    chat += [_you("again?"), _say("proof", heard="other")]
    chat += [_you("he should add"), _say("proof", heard="right", state="solved", new=False)]
    assert mistakes.follow(db, eid, chat, "2026-12-01") == "nearly", "the same day does not count twice"
    chat += [_you("Next, please."), _say("proof")]
    chat += [_you("add the powers"), _say("proof", heard="right", state="finished", new=False)]
    assert mistakes.follow(db, eid, chat, "2026-12-02") == "nearly", "too soon for a check-back"
    assert mistakes.get(db, eid)["proofs"] == ["2026-12-01"]
    assert mistakes.check_due(mistakes.get(db, eid)) == "2026-12-15"
    assert mistakes.follow(db, eid, chat, "2026-12-15") == "nearly"
    m = mistakes.get(db, eid)
    assert mistakes.check_due(m) == "2027-01-26" and mistakes.journey(m) == 4
    assert not mistakes.is_due(m, "2027-01-25") and mistakes.is_due(m, "2027-01-26")
    assert mistakes.follow(db, eid, chat, "2027-01-26") == "cracked"
    m = mistakes.get(db, eid)
    assert m["status"] == "resolved" and m["cracked_at"] and m["history"][-1]["event"] == "cracked"


def test_help_or_a_wrong_try_means_the_answer_is_not_proof(env):
    db, *_ = env
    for n, help_ in enumerate((notebook.HINT, notebook.DUNNO, "wrong first")):
        m, _ = _spot(db, f"mistake {n}", what=("Adds indices wrongly", "Drops the base", "Forgets brackets")[n])
        nudge = _say("proof", heard="wrong" if help_ == "wrong first" else "other", new=False)
        chat = [_you("hello"), _say("proof"), _you(help_), nudge, _you("y^7"),
                _say("proof", heard="right", state="solved", new=False)]
        mistakes.follow(db, m["error_id"], chat, "2026-12-01")
        assert mistakes.get(db, m["error_id"])["proofs"] == []


def test_a_cracked_mistake_that_pops_up_again_is_reopened_with_its_history(env):
    db, *_ = env
    m, _ = _spot(db)
    for day in ("2026-10-01", "2026-10-15", "2026-11-26"):
        mistakes.follow(db, m["error_id"], [_you("hi"), _say("proof"), _you("add"),
                                            _say("proof", heard="right", state="solved", new=False)], day)
    assert mistakes.get(db, m["error_id"])["stage"] == "cracked"
    back, _ = _spot(db, ts="2026-12-12T10:00:00+00:00")
    assert back["error_id"] == m["error_id"] and back["came_back"] == 1 and back["proofs"] == []
    assert back["stage"] == "spotted" and back["history"][-1]["event"] == "popped"
    fresh, _ = _spot(db, "units", what="Leaves out the units")
    assert mistakes.queue(mistakes.every(db))[0]["error_id"] == back["error_id"], "popped up again comes first"


def test_a_power_up_session_is_the_same_lesson_led_by_the_mistake(env):
    db, _, settings = env
    m, _ = _spot(db)
    sid = power_up_session(db, settings, m["error_id"])
    assert power_up_open(db, m["error_id"]) == sid
    assert sessions.open_session_for(db, _lo(db), "practice") is None, "Start on the topic never opens Power Up"
    body = lesson_body(db, sid, "lite", [_you("hello")])
    assert body["power_up"]["kind"] == "misconception" and body["power_up"]["stage"] == "spotted"
    assert body["power_up"]["description"] == "Multiplies the powers"
    reply = _say("check")["content"]
    chat = LessonChat(db, settings, SimpleNamespace(), sid)
    chat.accept("Hello", Reply(text=reply, finish="stop", balance_paise=1, charge_paise=0))
    chat.accept("y^10", Reply(text=_say("check", found="misconception", heard="wrong")["content"], finish="stop",
                              balance_paise=1, charge_paise=0))
    assert mistakes.get(db, m["error_id"])["stage"] == "checked"
    assert "powerup" not in notebook.as_text(reply) and "powerup" not in json.dumps(notebook.screen(chat.messages))


def test_power_up_screen_data_has_counts_and_no_marks(env):
    db, _, settings = env
    m, _ = _spot(db)
    ctx = SimpleNamespace(db=db, settings=settings)
    d = web_pages.practice(ctx)
    assert d["plan"][0]["id"] == m["error_id"] and d["reason"] is None and d["minutes"] <= powerplan.BUDGET
    assert d["meter"][0]["name"] == "Mix-ups" and d["meter"][0]["open"] >= 1
    assert d["stages"] == list(mistakes.JOURNEY)
    text = json.dumps(d).lower()
    assert "marks" not in text and "score" not in text and "misconception\": \"" not in text


def test_the_share_of_a_kind_is_out_of_recent_answers(env):
    db, *_ = env
    costs = mistakes.costs(db, mistakes.every(db))
    assert costs["total"] <= mistakes.RECENT and sum(costs["kinds"].values()) <= costs["total"]


def test_only_a_whole_unaided_answer_is_a_proof(env):
    db, *_ = env
    m, _ = _spot(db)
    eid = m["error_id"]
    chat = [_you("hello"), _say("check"), _you("y^10"), _say("check", found="misconception", heard="wrong", new=False)]
    mistakes.follow(db, eid, chat, "2026-12-01")
    half = chat + [_you("ok"), _say("proof", heard="other"), _you("they added"), _say("proof", heard="right", new=False)]
    assert mistakes.follow(db, eid, half, "2026-12-01") != "nearly", "a correct step is not the proof"
    helped = chat + [_you("ok"), _say("proof", heard="other"), _you("give me a clue"),
                     _say("proof", heard="other", new=False), _you("y^7"), _say("proof", heard="right", state="solved", new=False)]
    assert mistakes.follow(db, eid, helped, "2026-12-01") != "nearly", "a clue on the way is help"
    later = chat + [_you("ok"), _say("proof", heard="other"),
                    {"role": "assistant", "content": '<notebook action="next">\n? 2 + 2\n</notebook><state>open</state>'}]
    assert mistakes.phase_now(later) == "", "the mark does not carry to a new question"


def test_the_same_mistake_under_another_name_comes_back(env):
    db, *_ = env
    m, _ = _spot(db, "sign slip", "calculation")
    db.student.execute("DELETE FROM student_error_log WHERE error_id != ?", (m["error_id"],))
    db.student.execute("UPDATE student_error_log SET stage='cracked', status='resolved' WHERE error_id=?", (m["error_id"],))
    mistakes.seen(db, m["student_id"], m["lo_id"], m["session_id"], {"error_type": "sign error", "kind": "calculation",
                  "description": "Multiplies the powers", "item_id": "Q10"}, "2026-12-02T10:00:00+00:00")
    [again] = mistakes.every(db)
    assert again["error_id"] == m["error_id"] and again["stage"] == "spotted" and again["came_back"] == 1


def test_deleting_the_spotting_lesson_lets_go_of_its_power_up_session(env):
    db, _, settings = env
    m, spotted_in = _spot(db)
    sid = power_up_session(db, settings, m["error_id"])
    sessions.delete_session(db, spotted_in)
    s = sessions.get_session(db, sid)
    assert s["power_error_id"] is None and s["status"] == "abandoned"


def _m(n, kind, stage="spotted", proofs=(), times=1):
    return {"error_id": n, "kind": kind, "stage": stage, "proofs": list(proofs), "came_back": 0,
            "recurrence_count": times, "last_seen_at": f"2026-11-{n:02d}"}


def test_the_next_session_is_mix_ups_first_then_a_little_of_the_rest():
    items = [_m(1, "calculation"), _m(2, "misconception"), _m(3, "reading", "checked"), _m(4, "misconception", "checked"),
             _m(5, "misconception"), _m(6, "writing", "nearly", ["2026-11-01"])]
    plan = powerplan.build(items, "2026-12-13")
    kinds = [m["kind"] for m in plan]
    assert kinds[:2] == ["misconception", "misconception"] and kinds.count("misconception") < len(kinds)
    assert sum(powerplan.MINUTES[m["stage"]] for m in plan) <= powerplan.BUDGET
    ranks = [list(mistakes.KINDS).index(k) for k in kinds]
    assert ranks == sorted(ranks)


def test_with_no_mix_ups_the_others_fill_the_session():
    items = [_m(n, k) for n, k in enumerate(("method", "reading", "calculation", "writing"), 1)]
    plan = powerplan.build(items, "2026-12-13")
    assert [m["kind"] for m in plan] == ["method", "reading", "calculation"]


def test_why_there_is_no_session_and_a_meter_that_never_flatters():
    waiting = [_m(1, "misconception", "nearly", ["2026-12-13"])]
    assert powerplan.build(waiting, "2026-12-13") == []
    assert powerplan.why_empty(waiting, 5, "2026-12-13") == {"key": "waiting", "date": "2026-12-27"}
    assert powerplan.why_empty([], 0, "2026-12-13")["key"] == "unchecked"
    assert powerplan.why_empty([_m(1, "method", "cracked")], 5, "2026-12-13")["key"] == "clear"
    bars = {k["key"]: k for k in powerplan.meter([], {}, {"MATH": 0, "ENG": 9, "SCI": 0})}
    assert bars["writing"] == {**bars["writing"], "bar": None, "word": "Not checked yet"}
    assert bars["calculation"]["word"] == "Not checked yet" and bars["reading"]["word"] == "None found yet"
    assert all(k["bar"] is None for k in bars.values()) and "unsure" not in bars


def test_grammar_is_a_writing_slip(env):
    db, *_ = env
    m, _ = _spot(db, "capitals", "punctuation", what="Starts a sentence without a capital")
    assert m["kind"] == "writing"


def test_session_plans_are_numbered_through_the_day(env):
    *_, settings = env
    assert powerplan.number(settings, "2026-12-13") == 1
    powerplan.completed(settings, "2026-12-13")
    assert powerplan.number(settings, "2026-12-13") == 2
    assert powerplan.number(settings, "2026-12-14") == 1


def test_earlier_questions_go_with_the_request_so_they_are_not_asked_again(env):
    db, _, settings = env
    _, eid = _spot(db)
    first = power_up_session(db, settings, eid)
    sessions.save_draft(db, first, {"chat": [{"role": "assistant",
                                              "content": "<say>Go.</say><notebook action=\"next\">\n? What is 3 squared?\n</notebook>"}]}, None)
    sessions.abandon_session(db, first)
    second = power_up_session(db, settings, eid)
    used = lesson_body(db, second, "standard", [])["power_up"]["used"]
    assert used == ["What is 3 squared?"]


def test_an_unfinished_power_up_session_is_listed_under_carry_on(env):
    db, paths, settings = env
    m, _ = _spot(db)
    sid = power_up_session(db, settings, m["error_id"])
    got = web_pages.overview(SimpleNamespace(db=db, settings=settings))
    assert sid in [x["session_id"] for x in got["lessons"]]


def test_go_to_the_lesson_opens_the_whole_lesson_and_keeps_the_mistake(env):
    """Power Up: the learner answers, or goes to the whole lesson (owner, 30 Dec 2026)."""
    from app.ui.lesson_ui import LessonPanel
    db, _, settings = env
    m, _ = _spot(db)
    sid = power_up_session(db, settings, m["error_id"])
    asked, saved = [], []
    window = SimpleNamespace(power_plan=[{"id": m["error_id"]}], start_session=lambda *a: asked.append(a))
    panel = SimpleNamespace(chat=SimpleNamespace(save=lambda: saved.append(1)), session=sessions.get_session(db, sid),
                            page=SimpleNamespace(window=lambda: window, session_id=sid))
    LessonPanel._to_lesson(panel)
    assert asked == [("MATH", _lo(db), "tutoring")] and saved and window.power_plan == [] and panel.page.session_id is None
    assert power_up_open(db, m["error_id"]) == sid, "the Power Up can be carried on later"
    assert sessions.open_session_for(db, _lo(db), "practice") != sid, "the lesson is never the Power Up itself"
    assert mistakes.get(db, m["error_id"])["stage"] == "spotted"
    panel.session = {**panel.session, "power_error_id": None}
    LessonPanel._to_lesson(panel)
    assert len(asked) == 1, "an ordinary lesson has no such way out"


def test_a_finding_before_the_child_has_answered_is_not_counted(env):
    """A real AI wrote found="none" beside its first question (trial, 30 Dec 2026)."""
    db, _, settings = env
    m, _ = _spot(db)
    power_up_session(db, settings, m["error_id"])
    chat = [_you("Hello, I am ready to start."), _say("check", found="none")]
    assert mistakes.follow(db, m["error_id"], chat) == "spotted"
    chat += [_you("m^12"), _say("train", found="method", heard="wrong")]
    mistakes.follow(db, m["error_id"], chat)
    now = mistakes.get(db, m["error_id"])
    assert now["kind"] == "method" and now["stage"] == "training"


def test_only_time_spent_counts_not_days_the_lesson_was_paused(env, monkeypatch):
    """A lesson paused for days was saved as 180 minutes (live test, 30 Dec 2026)."""
    from datetime import datetime, timedelta, timezone
    db, _, settings = env
    m, _ = _spot(db)
    sid = power_up_session(db, settings, m["error_id"])
    clock = [datetime.fromisoformat(db.student.execute("SELECT COALESCE(started_at, created_at) FROM learning_sessions WHERE session_id=?", (sid,)).fetchone()[0])]
    monkeypatch.setattr(sessions, "now_iso", lambda: clock[0].isoformat())
    chat = []

    def turn(after):
        clock[0] += after
        chat.extend([_you("x"), _say("check")])
        sessions.save_draft(db, sid, {"chat": list(chat)})
    turn(timedelta(minutes=1))
    turn(timedelta(minutes=2))
    turn(timedelta(days=11))                                     # back after a long pause: counted as five minutes
    sessions.save_draft(db, sid, {"marks": {}})                  # saving something else adds nothing
    clock[0] += timedelta(hours=1)
    sessions.save_draft(db, sid, {"chat": list(chat)})
    assert sessions._active_seconds(db, sid) == 8 * 60
    assert timezone
