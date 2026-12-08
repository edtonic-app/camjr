"""0.28.0: the session plan is set in Settings, and lessons start without a Plan step."""
import pytest

from app.config import Settings
from app.core import session_plan
from app.core.prompts import default_plan


@pytest.fixture
def settings(tmp_path):
    return Settings(tmp_path / "settings.json")


def test_without_choices_it_is_the_built_in_plan(settings):
    assert session_plan.get_plan(settings, "MATH", "practice") == default_plan("MATH", "practice")
    assert sum(a["minutes"] for a in session_plan.get_plan(settings, "MATH", "practice")) == 43


def test_order_minutes_and_ticks_are_kept_per_subject_and_type(settings):
    rows = session_plan.get_plan(settings, "MATH", "practice")
    rows[0], rows[1] = rows[1], rows[0]
    rows[0]["minutes"] = 500
    rows[2]["skip"] = True
    session_plan.save_plan(settings, "MATH", "practice", rows)
    got = session_plan.get_plan(settings, "MATH", "practice")
    assert [a["id"] for a in got] == ["P2", "P1", "P3", "P4"]
    assert got[0]["minutes"] == 90 and got[2]["skip"]
    assert session_plan.get_plan(settings, "ENG", "practice") == default_plan("ENG", "practice")


def test_one_activity_must_stay(settings):
    rows = session_plan.get_plan(settings, "SCI", "tutoring")
    for a in rows:
        a["skip"] = True
    with pytest.raises(ValueError):
        session_plan.save_plan(settings, "SCI", "tutoring", rows)
