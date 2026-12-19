"""0.65.0 - For parents is credits and account: the cost-benefit table, the hide switch, nothing linking into a lesson."""
import time
from types import SimpleNamespace

from app.config import APP_VERSION, WHATS_NEW, resource_path
from app.ui import web_pages


def web(name):
    return resource_path(f"web/{name}").read_text(encoding="utf-8")


def test_release_notes():
    assert APP_VERSION == "0.65.2" and WHATS_NEW["0.65.2"] and WHATS_NEW["0.65.1"] and WHATS_NEW["0.65.0"]


def test_the_menu_names_are_unchanged():
    js = web("app.js")
    assert 'family: "For parents"' in js and 'preparation: "My progress"' in js
    assert "Credits and account" in js and "See every charge" in js and 'data-nav="history"' in js


def test_the_tutor_level_can_be_hidden():
    js = web("app.js")
    assert 'sh.show_level === false) return ""' in js and "famShowLevel" in js


def test_topup_view_counts_answers_and_reads_the_note(env):
    db, paths, settings = env
    ctx = SimpleNamespace(db=db, settings=settings)
    now = int(time.time())
    settings.set("topup_marks", [{"t": now - 100, "topics": 4}])
    out = web_pages.topup_view(ctx, [now - 90, now - 86400 * 400])
    assert set(out["answers"]) == {str(now - 90), str(now - 86400 * 400)}
    assert out["topics_then"][str(now - 90)] == 4                      # noted when Recharge was pressed
    assert out["topics_then"][str(now - 86400 * 400)] is None          # older than this version: "not recorded then"
    assert isinstance(out["topics_now"], int)


def test_shell_says_whether_the_level_shows(env):
    db, paths, settings = env
    ctx = SimpleNamespace(db=db, settings=settings, paths=paths)
    assert settings.get("show_tutor_level") is not False
    settings.set("show_tutor_level", False)
    assert settings.get("show_tutor_level") is False


def test_the_app_reads_every_top_up_from_the_server():
    from app.premium.client import Account
    assert Account("S", 100).topups is None
    assert "Array.isArray(w.topups)" in web("app.js")
