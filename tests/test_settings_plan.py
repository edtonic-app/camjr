"""Session plan: the software's closing step is fixed; learner choices stay as set (0.35.0)."""
from app.core import lesson_tools, session_plan
from app.core.prompts import default_plan


class Mem:
    def __init__(self, data=None):
        self.data = dict(data or {})

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value):
        self.data[key] = value


def test_close_and_report_is_always_last_and_not_the_learners_to_change():
    s = Mem()
    rows = default_plan("MATH", "tutoring")
    assert rows[-1]["title"] == "Close and report" and rows[-1]["fixed"]
    wanted = [dict(r) for r in rows]
    wanted[-1].update(minutes=40, skip=True)
    wanted[0]["minutes"] = 20
    wanted.insert(0, wanted.pop())                           # an attempt to move it first
    saved = session_plan.save_plan(s, "MATH", "tutoring", wanted)
    assert saved[-1]["title"] == "Close and report" and not saved[-1]["skip"] and saved[-1]["minutes"] == rows[-1]["minutes"]
    assert [r["minutes"] for r in saved[:-1]][0] == 20 and not any(r.get("fixed") for r in saved[:-1])
    assert all(r["id"] != rows[-1]["id"] for r in s.data[session_plan.KEY]["MATH/tutoring"])    # never stored


def test_one_part_changes_only_itself():
    s = Mem()
    rows = default_plan("ENG", "practice")
    before = {r["id"]: r["minutes"] for r in rows}
    rows[0]["minutes"] = before[rows[0]["id"]] + 15
    saved = {r["id"]: r["minutes"] for r in session_plan.save_plan(s, "ENG", "practice", rows)}
    assert saved[rows[0]["id"]] == before[rows[0]["id"]] + 15
    assert all(saved[i] == m for i, m in before.items() if i != rows[0]["id"])


def test_quick_reference_is_a_lesson_tool_switched_on_by_default():
    assert "quick" in lesson_tools.ALL and all("quick" in lesson_tools.chosen(Mem(), s) for s in ("MATH", "SCI", "ENG"))
    off = Mem()
    lesson_tools.save(off, {"MATH": [k for k in lesson_tools.DEFAULTS["MATH"] if k != "quick"]})
    assert "quick" not in lesson_tools.chosen(off, "MATH") and "quick" in lesson_tools.chosen(off, "SCI")


def test_old_contrast_and_classic_choices_no_longer_stay_on(tmp_path):
    import json
    from app.config import Settings
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"high_contrast": True, "classic_ui": True}), encoding="utf-8")
    s = Settings(path)
    assert s.get("high_contrast") is False and s.get("classic_ui") is False


def test_a_list_saved_before_the_quick_reference_existed_gets_it_switched_on():
    old = Mem()
    old.set("lesson_tools", {"MATH": ["pen", "ruler"]})
    assert "quick" in lesson_tools.chosen(old, "MATH")
    lesson_tools.save(old, {"MATH": ["pen", "ruler"]})            # switched off by hand afterwards: stays off
    assert "quick" not in lesson_tools.chosen(old, "MATH")
