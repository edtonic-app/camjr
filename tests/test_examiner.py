"""End of series reports: splitting, reading, placing on topics, and reaching the lesson-notes prompt. Made-up text only."""
import json

import pytest

from app.studio import api, examiner, extract, instructions, library, mapping, notes
from tests.test_studio_content import FakeAI, lib, no_text, paper, render  # noqa: F401
from tests.test_studio_flow import Host, Settings, ready
from tests.test_studio_notes import NoteAI

HEAD = "© Cambridge University Press & Assessment 2026 Cambridge Lower Secondary Checkpoint End of Series Report\n"
PAGES = [
    HEAD + "Cambridge Lower Secondary Checkpoint\nEnd of Series Report\nJune 2026",
    HEAD + "Contents\n3.1 Cambridge Lower Secondary Checkpoint Mathematics 0862 – Component 01 ........... 4",
    HEAD + "1 Cambridge Lower Secondary Checkpoint English as a Second Language 0876\n"
           "1.1 Cambridge Lower Secondary Checkpoint English as a Second Language 0876 – \nComponent 01\nQuestion 1\nESL-ONLY",
    HEAD + "3 Cambridge Lower Secondary Checkpoint Mathematics 0862\n"
           "3.1 Cambridge Lower Secondary Checkpoint Mathematics 0862 – Component 01\nKey messages\nSHOW-WORKING\n"
           "Comments on specific questions\nQuestion 1\n• MATHS-ONE",
    HEAD + "Question 2\n• MATHS-TWO\nQuestion 3 many learners did not read on\n",
    HEAD + "4 Cambridge Lower Secondary Checkpoint Science 0893\n"
           "4.1 Cambridge Lower Secondary Checkpoint Science 0893 – Component 01\nQuestion 1\n• SCIENCE-ONE",
]


def texts(path):
    return PAGES


def answer(q="1", codes=("9Ni.01",), mistakes=("MULTIPLIED-INSTEAD",), wide=("SHOW-EVERY-STEP",)):
    return {"questions": [{"q": q, "codes": list(codes), "page": 4, "mistakes": list(mistakes), "full_marks": []}],
            "paper_wide": list(wide)}


def science(lib):
    """The shared test syllabus has Mathematics only."""
    have = lib.curriculum()
    lib.write_curriculum({"chapters": have["chapters"], "objectives": have["objectives"] + [
        {"lo_code": "9Bp.01", "subject": "SCI", "chapter": "SCI:Plants", "lo_text": "Describe transport in plants", "plain": "",
         "before": [], "after": [], "prerequisites": []}]})


def upload(lib, tmp_path, series="May"):
    pdf = tmp_path / f"report-{series}.pdf"
    pdf.write_bytes(f"%PDF-1.4 {series}".encode())
    return examiner.add(lib, str(pdf), series, 2026, PAGES)


def test_only_maths_english_and_science_are_taken_and_pages_are_kept():
    got = examiner.split(PAGES)
    assert [(p["subject"], p["paper"], p["first"], p["last"], p["questions"]) for p in got["parts"]] == \
        [("MATH", "1", 4, 5, [1, 2]), ("SCI", "1", 6, 6, [1])]
    assert got["skipped"] == ["0876"]
    maths = got["parts"][0]["text"]
    assert "MATHS-TWO" in maths and "=== PAGE 5 ===" in maths
    assert "SCIENCE-ONE" not in maths and "ESL-ONLY" not in maths and "© Cambridge" not in maths


def test_the_file_name_beats_the_printing_month_on_the_cover():
    assert examiner.guess_series("English-May-2026-Report.pdf", PAGES[0]) == {"series": "May", "year": "2026"}
    assert examiner.guess_series("report.pdf", PAGES[0]) == {"series": "May", "year": "2026"}


def test_one_report_for_each_series_and_a_scan_is_refused(lib, tmp_path):
    r = upload(lib, tmp_path)
    with pytest.raises(library.LibraryError, match="already"):
        upload(lib, tmp_path)
    with pytest.raises(library.LibraryError, match="section"):
        examiner.add(lib, str(_pdf(tmp_path, "scan")), "April", 2025, ["", ""])
    examiner.remove(lib, r["id"])
    assert examiner.all_reports(lib) == []
    assert upload(lib, tmp_path)


def _pdf(tmp_path, name):
    p = tmp_path / f"{name}.pdf"
    p.write_bytes(f"%PDF-1.4 {name}".encode())
    return p


def test_points_reach_the_writer_of_their_topic_and_no_other(lib, tmp_path):
    ready(lib, tmp_path)
    science(lib)
    notes.write(lib, "9Ni.01", NoteAI())
    o = instructions.objective_of(lib, "9Ni.01")
    assert notes.changes(lib, o)["state"] == "current"
    r = upload(lib, tmp_path)
    got = examiner.read(lib, r["id"], FakeAI(answer(), answer(codes=("made-up",), wide=())), texts)
    assert got == {"read": 2, "points": 2, "failed": []}
    state = notes.changes(lib, o)
    assert state["state"] == "changed" and "Added: Examiner report May 2026" in state["why"]
    ai = NoteAI()
    notes.write(lib, "9Ni.01", ai)
    ask = ai.asked("notes")[0][0]["text"]
    assert "MULTIPLIED-INSTEAD" in ask and "May 2026, paper 1" in ask and "Never mention examiners" in ask
    assert "SHOW-EVERY-STEP" in ai.asked("exam_style")[0], "whole-paper advice goes into the exam style"
    assert notes.changes(lib, o) == {"state": "current", "why": []}
    other = NoteAI()
    notes.write(lib, "9Nf.02", other)
    assert "MULTIPLIED-INSTEAD" not in other.asked("notes")[0][0]["text"]


def test_without_reports_the_prompt_is_as_before(lib, tmp_path):
    ready(lib, tmp_path)
    ai = NoteAI()
    notes.write(lib, "9Ni.01", ai)
    assert "EXAMINERS" not in ai.asked("notes")[0][0]["text"].upper()


def test_the_question_paper_decides_the_topic_even_when_it_arrives_later(lib, tmp_path):
    ready(lib, tmp_path)
    science(lib)
    r = upload(lib, tmp_path)
    examiner.read(lib, r["id"], FakeAI(answer(codes=("9Nf.02",)), answer(codes=())), texts)
    maths = lambda: next(p for p in examiner.placed(lib, lambda i: notes._linked(mapping.of(lib, i)))  # noqa: E731
                         if p["subject"] == "MATH")
    assert (maths()["how"], maths()["codes"]) == ("ai", ["9Nf.02"])
    qp = library.Library.add_paper(lib, str(_pdf(tmp_path, "qp")), "", subject="MATH", year=2026, session="May", paper="1")
    lib.store.write("item", "Q1", {"resource": qp["id"], "type": "question", "number": "1", "sub": "a", "text": "t"}, action="x")
    lib.store.write("mapping", "Q1", {"resource": qp["id"], "outcomes": ["9Ni.01"], "status": "manual"}, action="x")
    assert (maths()["how"], maths()["codes"]) == ("paper", ["9Ni.01"])


def test_question_numbers_are_matched_by_part():
    items = [{"id": str(n), "number": num, "sub": sub} for n, (num, sub) in enumerate([("8", "a"), ("8", "b(i)"), ("18", "")])]
    linked = {"0": {"A"}, "1": {"B"}, "2": {"C"}}
    assert examiner.codes_from_paper(items, "8", linked) == ["A", "B"]
    assert examiner.codes_from_paper(items, "8(b)", linked) == ["B"]
    assert examiner.codes_from_paper(items, "Question 18", linked) == ["C"]


def test_a_paper_that_cannot_be_read_does_not_lose_the_others(lib, tmp_path):
    ready(lib, tmp_path)
    science(lib)
    r = upload(lib, tmp_path)

    def ai(task, messages, **kw):
        return {"text": "rubbish" if kw["subject"] == "SCI" else json.dumps(answer()), "model": "m", "cost_inr": 1}
    got = examiner.read(lib, r["id"], ai, texts)
    assert got["read"] == 1 and "Science paper 1" in got["failed"][0]
    again = examiner.read(lib, r["id"], FakeAI(answer(codes=())), texts)
    assert again["read"] == 1, "only the one not read yet"


def test_the_screens_can_upload_read_and_list(lib, tmp_path):
    ready(lib, tmp_path)
    pdf = _pdf(tmp_path, "English-May-2026")

    class H(Host):
        page_texts = staticmethod(texts)

        def choose_files(self, *a):
            return [str(pdf)]
    studio = api.StudioApi.__new__(api.StudioApi)
    studio.lib, studio.host = lib, H()
    picked = studio.do_pick_exam_report()
    assert (picked["series"], picked["year"]) == ("May", "2026")
    got = studio.do_add_exam_report(picked["path"], picked["series"], picked["year"])
    assert got["parts"] == 2
    row = studio.do_exam_reports()[0]
    assert row["unread"] == 2 and row["cost"] > 0 and row["skipped"] == ["0876"]


def test_headings_broken_over_lines_and_inside_words_are_still_found():
    pages = [
        HEAD + "3.1 Cambridge Lower Secondary Checkpoint Mathematics 0862 – \nComponent 01 \nQuestion 1\n• MATHS",
        HEAD + "4. Cambridge Lower Secondary Checkpoint Science \n0893 \n \n4.1 Cambridge Lower Secondar y Checkpoint Science 0893 – \n"
               "Component 01 \nQuestion 2\n• SCIENCE",
        HEAD + "2.1 Cambridge Lower Secondary Ch eckpoint English \n0861 – \nCompon ent 02\nQuestion 3\n• ENGLISH\n"
               "We are committed to making our documents accessible. NOTICE",
    ]
    got = examiner.split(pages)
    assert [(p["subject"], p["paper"], p["questions"]) for p in got["parts"]] == \
        [("MATH", "1", [1]), ("SCI", "1", [2]), ("ENG", "2", [3])]
    assert "SCIENCE" not in got["parts"][0]["text"] and "NOTICE" not in got["parts"][2]["text"] and got["missing"] == []


def test_a_listed_paper_that_cannot_be_found_stops_the_upload(lib, tmp_path):
    contents = HEAD + "4.1 Cambridge Lower Secondary Checkpoint Science 0893 – Component 01 ........... 9"
    pages = [contents, PAGES[3]]
    assert examiner.split(pages)["missing"] == ["Science paper 1"]
    with pytest.raises(library.LibraryError, match="Science paper 1"):
        examiner.add(lib, str(_pdf(tmp_path, "part")), "May", 2026, pages)
    assert examiner.all_reports(lib) == []
