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
