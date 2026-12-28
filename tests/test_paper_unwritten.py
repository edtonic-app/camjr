from app.core import papers


def _paper():
    q = {"text": "Explain why.", "answer": "a", "scheme": ["m"], "unit": "", "svg": ""}
    gone = {**q, "text": papers.UNWRITTEN, "scheme": []}
    return {"subject": "MATH", "questions": [q, gone], "slots": [{"marks": 1}, {"marks": 4}], "work": {"0": "33 - 14 = 19"},
            "ans": {}, "marks": {"0": {"awarded": 1}, "1": {"awarded": 4}}}          # 4: how papers were saved before


def test_a_question_never_written_is_in_neither_the_score_nor_the_total():
    p = _paper()
    assert (papers._score(p), papers._total(p)) == (1, 1)


def test_working_alone_is_sent_as_the_answer():
    p = _paper()
    sent = papers._script(p, 0, 1)
    assert "answer is in the working above" in sent and "1. 33 - 14 = 19" in sent
    p["work"] = {}
    assert "Student's answer: (left empty)" in papers._script(p, 0, 1)


def test_the_website_saves_each_paper_step_and_runs_one_queue():
    from pathlib import Path
    worker = (Path(__file__).parents[1] / "tools" / "app_web" / "brain-worker.js").read_text(encoding="utf-8")
    assert worker.count("shell.run_one()") == 1 and "if (pumping || !shell) return;" in worker
    assert "await saveNow();" in worker and 'startsWith("qp_")' in worker


def test_a_grid_without_numbers_is_written_again():
    bare = '<svg><line/><text x="1">P</text><text x="2">R</text></svg>'
    numbered = '<svg>' + "".join(f'<text x="{n}">{n}</text>' for n in ("−2", "-1", "1", "2")) + "</svg>"
    q = "The diagram shows triangles P and R on a coordinate grid."
    assert papers.bare_grid(q, bare) and not papers.bare_grid(q, numbered)
    assert not papers.bare_grid("The diagram shows a tree diagram.", bare) and not papers.bare_grid(q, "")


def test_a_question_that_points_at_a_missing_picture_is_written_again():
    for text in ("The diagram shows two rectangles.", "A compound bar chart shows how students travel.",
                 "The horizontal axis shows mass in kg.", "Find x for the angle shown in the diagram."):
        assert papers.no_picture(text, ""), text
        assert not papers.no_picture(text, "<svg></svg>"), text
    assert not papers.no_picture("Work out 3 + 4. Show your working.", "")


def test_a_picture_may_point_at_its_own_arrow_heads():
    ok = '<svg><line marker-end="url(#a)"/></svg>'
    assert papers.clean_svg(ok)
    assert not papers.clean_svg('<svg><rect fill="url(http://x.test/a)"/></svg>')
    assert not papers.clean_svg("<svg><rect style=\"fill:url('//x.test/a')\"/></svg>")


def test_a_picture_that_would_show_broken_is_repaired_or_dropped():
    twice = papers.clean_svg('<svg><text x="1" y="2" x="3">A</text></svg>')
    assert 'x="1"' in twice and 'x="3"' not in twice
    assert papers.clean_svg("<svg><text>salt & water</text></svg>") == ""
    assert papers.clean_svg("<svg><g></svg>") == ""
