"""0.30.0: the learner's notebook can go to the tutor, and each subject's lesson tools can be chosen."""
import json
from pathlib import Path

from app.core import curriculum, lesson_tools
from app.premium.lesson import noted
from app.ui import web_pages
from app.ui.lesson_view import _PICTURE
from app.ui.widgets import AppContext

WEB = Path(__file__).resolve().parents[1] / "app" / "web"


def _ctx(env):
    db, paths, settings = env
    return AppContext(paths, settings, db)


def test_tools_default_by_subject_and_can_be_changed(env):
    settings = _ctx(env).settings
    # 0.32.3: the lesson screen starts quiet, with no tool buttons in any subject
    assert all(lesson_tools.chosen(settings, s) == [] for s in ("ENG", "MATH", "SCI"))
    assert "terms" in lesson_tools.EVERYTHING["ENG"] and "compass" not in lesson_tools.EVERYTHING["ENG"]
    assert {"compass", "table", "paper", "calc", "polygon"} <= set(lesson_tools.EVERYTHING["MATH"])
    lesson_tools.save(settings, {"ENG": ["pen", "compass", "nonsense"], "MATH": list(lesson_tools.EVERYTHING["MATH"])})
    assert lesson_tools.chosen(settings, "ENG") == ["pen", "compass"]
    assert "MATH" in settings.get("lesson_tools")              # everything switched on differs from the quiet default
    lesson_tools.save(settings, {"MATH": []})
    assert "MATH" not in settings.get("lesson_tools")          # the quiet default is not stored, so later changes reach it
    assert "MATH" not in settings.get("lesson_tools")          # the usual set is not stored, so new tools reach it
    lesson_tools.save(settings, {"ENG": []})
    assert lesson_tools.chosen(settings, "ENG") == []
    json.dumps(lesson_tools.screen(settings))


def test_every_tool_has_a_button_on_the_lesson_page():
    page = (WEB / "lesson.html").read_text(encoding="utf-8")
    other = {"table": 'id="addTable"', "paper": 'id="paper"', "exam": 'id="exam"', "calc": 'id="calcBtn"', "keys": 'id="symbolsBtn"'}
    for key in lesson_tools.ALL:
        assert other.get(key, f'="{key}"') in page, key


def test_only_a_real_picture_is_accepted():
    assert _PICTURE.fullmatch("data:image/png;base64,iVBORw0KGgo=")
    for bad in ("data:image/svg+xml;base64,AAAA", "https://example.com/a.png", "data:image/png;base64,<x>", ""):
        assert not _PICTURE.fullmatch(bad)
    assert noted("x = 3").startswith("x = 3\n")


def test_practice_covers_every_subject(env):
    ctx = _ctx(env)
    d = web_pages.practice(ctx)
    assert [s["code"] for s in d["subjects"]] == ["MATH", "ENG", "SCI"]
    for s in d["subjects"]:
        assert s["total"] == len(curriculum.objectives(ctx.db, s["code"]))
        if s["total"]:
            assert any(r["subject_code"] == s["code"] for r in d["recommended"])
            assert any(t["subject_code"] == s["code"] for t in d["topics"])
    json.dumps(d)


def test_pages_load_the_new_scripts():
    page = (WEB / "lesson.html").read_text(encoding="utf-8")
    assert page.index('src="science.js"') < page.index('src="subjects.js"') < page.index('src="lesson.js"')
    assert page.index('src="picture.js"') < page.index('src="lesson.js"')
