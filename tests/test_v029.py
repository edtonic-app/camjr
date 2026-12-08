"""0.29.0: ways to move through the screens, and what the lesson screen is told. Only recorded or verified facts."""
import json
from pathlib import Path

from app.core import curriculum
from app.ui import web_api, web_pages
from app.ui.widgets import AppContext

WEB = Path(__file__).resolve().parents[1] / "app" / "web"


def _ctx(env):
    db, paths, settings = env
    return AppContext(paths, settings, db)


def test_thinking_steps_say_nothing_without_a_record(env):
    ctx = _ctx(env)
    o = curriculum.objectives(ctx.db, "MATH")[0]
    assert web_api.thinking_steps(ctx.db, "MATH", o["lo_id"]) == {}
    detail = web_api.objective(ctx, o["lo_id"])
    assert detail["steps"] == {} and isinstance(detail["plain"], str)


def test_map_draws_only_verified_links(env):
    ctx = _ctx(env)
    a, b, c = [o["lo_code"] for o in curriculum.objectives(ctx.db, "MATH")[:3]]
    ctx.db.repo.execute("DELETE FROM lo_prerequisites")
    for later, earlier, status in ((b, a, "verified"), (c, b, "proposed")):
        ctx.db.repo.execute("INSERT INTO lo_prerequisites (lo_code, prerequisite_lo_code, status, created_at) VALUES (?,?,?,?)",
                            (later, earlier, status, "2026-12-08T00:00:00"))
    d = web_pages.curriculum_map(ctx)
    ids = {r["code"]: r["lo_id"] for r in d["rows"]}
    assert d["links"] == [[ids[b], ids[a]]]
    json.dumps(d)


def test_route_has_the_next_step_and_is_json(env):
    stops = web_pages.overview(_ctx(env))["route"]
    assert stops and len(stops) <= 40 and all(s["lo_id"] and s["title"] and isinstance(s["tags"], list) for s in stops)
    json.dumps(stops)


def test_pages_load_the_new_scripts():
    lesson = (WEB / "lesson.html").read_text(encoding="utf-8")
    order = [lesson.index(f'src="{n}.js"') for n in ("mathbox", "geometry", "subjects", "tools", "lesson")]
    assert order == sorted(order)
    index = (WEB / "index.html").read_text(encoding="utf-8")
    assert index.index('src="explore.js"') < index.index('src="app.js"')
