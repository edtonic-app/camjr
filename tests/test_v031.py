"""0.31.0: level dots, sepia, loading and saving steps, no "notebook", what is new in Settings."""
from app.config import APP_VERSION, WHATS_NEW, resource_path
from app.premium import ending, notebook
from app.premium.lesson import noted
from app.ui import web_api


def web(name: str) -> str:
    return resource_path(f"web/{name}").read_text(encoding="utf-8")


def test_the_six_steps_are_gone_and_five_dots_show_the_level():
    assert "Your steps" not in web("explore.js") and "Where you are" not in web("subjects.js")
    assert 'id="steps"' not in web("lesson.html") and 'id="level"' in web("lesson.html")
    assert "[1, 2, 3, 4, 5]" in web("explore.js") and "i <= 5" in web("subjects.js")


def test_the_learner_never_meets_the_word_notebook():
    assert "notebook" not in noted("My answer").lower() and "notebook" not in notebook.CUE.lower()
    said = notebook.parse("<say>Have a go in the notebook. Your notebook is ready.</say>"
                          "<notebook action=\"new\">? What is 2 + 2?</notebook><state>open</state>")["say"]
    assert said == "Have a go on the screen. The screen is ready."
    assert notebook.plain_words("Write it in a lab notebook.") == "Write it in a lab notebook."
    assert "notebook work" not in web("lesson.js") and "Here is my work in the notebook" not in web("lesson.js")


def test_loading_and_saving_name_their_steps():
    first = ending.opening(2, "Mathematics", True)
    assert len(first["steps"]) == 3 and first["step"] == 2 and "first question" in first["steps"][2]
    assert "where you were" in ending.opening(0, "Mathematics", False)["steps"][2]
    assert ending.saving(3)["step"] == len(ending.saving(3)["steps"])           # every step ticked
    assert 'id="loading"' in web("lesson.html") and "grow.js" in web("lesson.html") and "grow.js" in web("index.html")


def test_a_short_title_is_not_cut_to_one_empty_word():
    title = web_api.short_title({"lo_text": "Understand that a situation can be represented either in words or as an equation."})
    assert len(title.split()) > 1


def test_this_version_says_what_is_new():
    assert WHATS_NEW[APP_VERSION] and "newsPart(d)" in web("app.js")
