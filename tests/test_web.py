"""v0.8.0 new screens: the data the web page receives (no web engine needed)."""
import json

from app.ui import web_api
from app.ui.widgets import AppContext


def _ctx(env):
    db, paths, settings = env
    return AppContext(paths, settings, db)


def test_shell_reports_mode_and_theme(env):
    ctx = _ctx(env)
    sh = web_api.shell(ctx)
    assert sh["demo"] is True and sh["theme"] == "dark" and sh["role"] in ("standalone", "studio", "student")
    ctx.settings.set("ui_theme", "light")
    assert web_api.shell(ctx, "9.9.9")["theme"] == "light"
    assert web_api.shell(ctx, "9.9.9")["update"] == "9.9.9"
    json.dumps(sh, default=str)                       # everything must cross the bridge as JSON


def test_today_has_a_plan_and_three_rings(env):
    d = web_api.today(_ctx(env))
    assert [r["key"] for r in d["subjects"]] == ["math", "eng", "sci"]
    assert all(0 <= r["pct"] <= 100 for r in d["subjects"])
    assert d["plan"], "a demo student always gets something to do"
    first = d["plan"][0]
    assert first["lo_id"] and first["title"] and first["icon"] and first["subject"] in ("math", "eng", "sci")
    json.dumps(d, default=str)


def test_learn_drills_down_and_objective_detail(env):
    ctx = _ctx(env)
    for subj in ("MATH", "ENG", "SCI"):
        d = web_api.learn(ctx, subj)
        assert d["strands"], subj
        objs = [o for s in d["strands"] for c in s["chapters"] for o in c["objectives"]]
        assert objs and all(o["state"] in ("done", "once", "review", "due", "learning", "new") for o in objs)
        assert all(o["short_code"] and o["icon"] for o in objs)
        o = web_api.objective(ctx, objs[0]["lo_id"])
        assert o["types"] and o["title"]
        json.dumps(d, default=str), json.dumps(o, default=str)


def test_short_titles_are_short_and_prefer_ai_names():
    long = {"plain_language": None, "lo_text": "Use knowledge of the laws of indices to multiply and divide "
            "numbers written in index form, including negative and zero indices, explaining the method"}
    t = web_api.short_title(long)
    assert 0 < len(t.split()) <= 8
    assert web_api.short_title({"plain_language": "Index laws", "lo_text": long["lo_text"]}) == "Index laws"


def test_dashboard_cards_come_from_the_records(env):
    d = web_api.today(_ctx(env))
    y = d["syllabus"]
    assert y["total"] == sum(s["total"] for s in d["subjects"]) and 0 <= y["mastered"] <= y["started"] <= y["total"]
    assert len(d["week_days"]) == 7 and d["week_days"][-1]["today"]
    assert d["forecast"]["remaining"] == y["total"] - y["started"]
    assert len(d["attention"]) <= 3 and all(a["lo_id"] and a["session_type"] for a in d["attention"])
    json.dumps(d, default=str)


def test_tutor_level_defaults_to_standard_and_is_shared(env):
    ctx = _ctx(env)
    assert web_api.shell(ctx)["tutor_level"] == "standard"
    ctx.settings.set("tutor_level", "premium")
    assert web_api.shell(ctx)["tutor_level"] == "premium"
    ctx.settings.set("tutor_level", "nonsense")
    assert web_api.tutor_level(ctx.settings) == "standard"


def test_start_carries_on_a_paused_session_instead_of_making_another(env):
    from app.core import curriculum, sessions
    from app.core.prompts import default_plan
    db = env[0]
    lo = curriculum.objectives(db, "MATH")[0]["lo_id"]
    assert sessions.open_session_for(db, lo, "tutoring") is None
    sid = sessions.create_session(db, "MATH", "tutoring", [lo], "claude", default_plan("MATH", "tutoring"))
    assert sessions.open_session_for(db, lo, "tutoring") == sid
    assert sessions.open_session_for(db, lo) == sid
    assert sessions.open_session_for(db, lo, "practice") is None
    sessions.abandon_session(db, sid)
    assert sessions.open_session_for(db, lo, "tutoring") is None
