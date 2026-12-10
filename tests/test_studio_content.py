"""CamJr Studio's shared records, uploads, reading, review and matching (10 Dec 2026). The AI is faked."""
import json
import shutil

import pytest

from app.studio import extract, library, mapping
from app.studio.store import Store


def pdf(path, text="page", pages=1):
    """A tiny real PDF file (content differs with `text`)."""
    from pypdf import PdfWriter
    w = PdfWriter()
    for _ in range(pages):
        w.add_blank_page(200, 200)
    w.add_metadata({"/Title": text})
    with open(path, "wb") as f:
        w.write(f)
    return str(path)


class FakeAI:
    def __init__(self, *replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, task, messages, **kw):
        self.calls.append((task, messages, kw))
        r = self.replies.pop(0)
        if isinstance(r, Exception):
            raise r
        return {"text": r if isinstance(r, str) else json.dumps(r), "model": "fake/haiku", "cost_inr": 0.5, "finish_reason": "stop"}


render = lambda path: ["data:image/jpeg;base64,AAAA"]          # noqa: E731
no_text = lambda path: [""]                                    # noqa: E731

QP = {"total_marks": 6, "items": [
    {"number": "1", "sub": "", "text": "Work out 3^2 + 14", "marks": 2, "page": 1},
    {"number": "2", "sub": "a", "text": "Simplify 6/8", "marks": 1, "page": 1},
    {"number": "2", "sub": "b", "text": "Solve 2x = 10", "marks": 3, "page": 1}]}
MS = {"items": [{"number": "1", "answer": "23", "marking_points": ["M1 9 seen", "A1 23"], "marks": 2, "page": 1},
                {"number": "2", "sub": "(a)", "answer": "3/4", "marking_points": ["B1"], "marks": 1, "page": 1},
                {"number": "2", "sub": "b", "answer": "5", "marking_points": ["M1", "M1", "A1"], "marks": 3, "page": 1}]}


@pytest.fixture
def lib(tmp_path):
    lib = library.Library(Store(tmp_path / "shared", user="a@example.com"))
    lib.write_curriculum({"chapters": [{"key": "MATH:Number", "subject": "MATH", "name": "Number"}], "objectives": [
        {"lo_code": "9Ni.01", "subject": "MATH", "chapter": "MATH:Number", "lo_text": "Use powers", "plain": "", "before": [], "after": [], "prerequisites": []},
        {"lo_code": "9Nf.02", "subject": "MATH", "chapter": "MATH:Number", "lo_text": "Simplify fractions", "plain": "", "before": [], "after": [], "prerequisites": []}]})
    return lib


def paper(lib, tmp_path, ms=True, name="0862_s24"):
    qp = pdf(tmp_path / f"{name}_qp_11.pdf", name + "q")
    msf = pdf(tmp_path / f"{name}_ms_11.pdf", name + "m") if ms else ""
    return lib.add_paper(qp, msf, origin="official", subject="MATH", year=2024, session="May/June", paper="1", variant="1")


# ------------------------------------------------------------------ the shared folder
def test_a_clock_that_stands_still_still_gives_changes_their_order(tmp_path, monkeypatch):
    from datetime import datetime, timezone

    from app.studio import store

    class Stopped(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2030, 1, 1, tzinfo=timezone.utc)

    monkeypatch.setattr(store, "datetime", Stopped)
    monkeypatch.setattr(store, "_last", datetime.min.replace(tzinfo=timezone.utc))
    s = Store(tmp_path, user="a")
    for n in range(30):
        s.write("item", "x", {"n": n})
    assert [h["data"]["n"] for h in Store(tmp_path).history("item", "x")] == list(range(30))
    assert Store(tmp_path).get("item", "x")["n"] == 29


def test_two_computers_see_each_other_and_a_clash_is_flagged_until_settled(tmp_path):
    a = Store(tmp_path, user="a")
    a.write("item", "x", {"text": "one", "marks": 1})
    b = Store(tmp_path, user="b")
    assert b.get("item", "x")["text"] == "one"
    a.write("item", "x", {"text": "from a"})
    b.write("item", "x", {"marks": 5})                  # a different field: both are kept, no clash
    b.write("item", "x", {"text": "from b"})            # the same field, without having seen a's change
    a.refresh(), b.refresh()
    for s in (a, b, Store(tmp_path)):
        got = s.get("item", "x")
        assert got["text"] == "from b" and got["marks"] == 5
        assert {c["value"] for c in got["clashes"]["text"]} == {"from a", "from b"}
    a.resolve("item", "x", "text", "from a")
    b.refresh()
    assert b.get("item", "x")["text"] == "from a" and "clashes" not in b.get("item", "x")
    assert [h["by"] for h in b.history("item", "x")] == ["a", "a", "b", "b", "a"]


def test_changes_in_sequence_are_not_clashes_and_half_synced_files_wait(tmp_path):
    a = Store(tmp_path, user="a")
    a.write("r", "1", {"v": 1})
    b = Store(tmp_path, user="b")
    b.write("r", "1", {"v": 2})
    a.refresh()
    a.write("r", "1", {"v": 3})
    assert "clashes" not in Store(tmp_path).get("r", "1") and Store(tmp_path).get("r", "1")["v"] == 3
    month = next((tmp_path / "records").iterdir())
    (month / "half.json").write_text('{"events": [{"id"')
    c = Store(tmp_path)
    assert c.get("r", "1")["v"] == 3
    (month / "half.json").write_text(json.dumps({"events": [{"id": "z", "kind": "r", "rid": "2", "data": {"v": 9}, "at": "2030"}]}))
    assert c.refresh() == 1 and c.get("r", "2")["v"] == 9


def test_one_batch_writes_one_file(tmp_path):
    s = Store(tmp_path)
    with s.batch():
        for i in range(50):
            s.write("item", str(i), {"n": i})
    assert len(list((tmp_path / "records").rglob("*.json"))) == 1 and len(Store(tmp_path).all("item")) == 50


# ------------------------------------------------------------------ uploads
def test_papers_pair_by_name_and_school_papers_need_no_year(lib, tmp_path):
    pairs = library.pair_files(["/x/0862_s24_qp_11.pdf", "/x/0862_s24_ms_11.pdf", "/x/0862_w23_qp_12.pdf",
                                "/x/Term test QP.pdf", "/x/Term test mark scheme.pdf"])
    assert [(bool(p["qp"]), bool(p["ms"])) for p in pairs] == [(True, True), (True, False), (True, True)]
    assert pairs[0]["guess"] == {"year": 2024, "session": "May/June", "paper": "1", "variant": "1", "subject": "MATH"}
    school = lib.add_paper(pdf(tmp_path / "t.pdf"), origin="school", subject="MATH", title="Term 1 test", year=2020)
    assert school["year"] is None and school["title"] == "Term 1 test"
    with pytest.raises(library.LibraryError, match="year"):
        lib.add_paper(pdf(tmp_path / "u.pdf", "u"), origin="official", subject="MATH")
    with pytest.raises(library.LibraryError, match="already uploaded"):
        lib.add_paper(str(tmp_path / "t.pdf"), origin="school", subject="MATH", title="again")
    stored = lib.path(school["files"]["qp"]["path"])
    assert stored.exists() and school["source_link"] == str(tmp_path)


def test_a_chapter_upload_needs_its_names_and_pictures_belong_to_a_chapter(lib, tmp_path):
    with pytest.raises(library.LibraryError):
        lib.add_chapter(pdf(tmp_path / "c.pdf"), kind="textbook", subject="MATH", book="", chapter_no="1", chapter_name="x")
    r = lib.add_chapter(pdf(tmp_path / "c.pdf"), kind="workbook", subject="MATH", book="Book 9", chapter_no="2", chapter_name="Powers")
    assert r["title"] == "Book 9 - 2 Powers"
    one = lib.add_picture("MATH:Number", b"jpeg-one", "A shop")
    lib.add_picture("MATH:Number", b"jpeg-two")
    assert len(lib.pictures("MATH:Number")) == 2
    lib.remove_picture(one["id"])
    assert len(lib.pictures("MATH:Number")) == 1


# ------------------------------------------------------------------ reading
def test_a_clean_paper_is_auto_accepted_and_the_originals_are_kept(lib, tmp_path):
    r = paper(lib, tmp_path)
    ai = FakeAI(QP, MS)
    done = extract.process(lib, r["id"], ai, render, no_text)
    items = extract.items_of(lib, r["id"])
    assert [i["status"] for i in items] == ["auto"] * 3 and done["checks"] == []
    assert items[0]["mark_scheme"] == "M1 9 seen\nA1 23" and items[1]["answer"] == "3/4"
    assert extract.document_status(done, items) == "auto_accepted" and done["cost_inr"] == 1.0
    assert list((lib.root / "originals" / r["id"]).glob("ai-reading-*.json"))
    assert "1, 2(a), 2(b)" in ai.calls[1][1][1]["content"][0]["text"]
    done = extract.approve_document(lib, r["id"])
    assert done["verdict"] == "approved" and {i["status"] for i in extract.items_of(lib, r["id"])} == {"approved"}


def test_the_checks_do_not_trust_the_ai(lib, tmp_path):
    r = paper(lib, tmp_path)
    qp = {"total_marks": 10, "items": [{"number": "1", "text": "Add 47 and 35", "marks": 2, "page": 1},
                                       {"number": "3", "text": "x [unclear]", "marks": None, "page": 1}]}
    ms = {"items": [{"number": "1", "answer": "82", "marks": 1, "page": 1}, {"number": "9", "answer": "z", "page": 1}]}
    page = "Question 1 Add 47 and 53 together. Show your working. [2]  Question 3 ... " * 3
    done = extract.process(lib, r["id"], FakeAI(qp, ms), render, lambda p: [page])
    items = extract.items_of(lib, r["id"])
    assert {c["code"] for c in done["checks"]} == {"total", "gaps", "unmatched"}
    one, three = items
    assert {f["code"] for f in one["flags"]} == {"number", "marks_differ"} and "35" in one["flags"][0]["text"]
    assert {f["code"] for f in three["flags"]} == {"unclear", "no_marks", "no_ms"}
    assert one["status"] == three["status"] == "review"
    assert extract.document_status(done, items) == "review_required"
    with pytest.raises(extract.ProcessError, match="still need a look"):
        extract.approve_document(lib, r["id"])


def test_a_missing_mark_scheme_is_flagged_and_such_a_paper_is_never_fully_approved(lib, tmp_path):
    r = paper(lib, tmp_path, ms=False)
    done = extract.process(lib, r["id"], FakeAI(QP), render, no_text)
    assert [c["code"] for c in done["checks"]] == ["no_ms_file"]
    for i in extract.items_of(lib, r["id"]):
        extract.set_item_status(lib, i["id"], "approved")
    assert extract.approve_document(lib, r["id"])["verdict"] == "approved_doubts"
    added = lib.add_mark_scheme(r["id"], pdf(tmp_path / "late_ms.pdf", "late"))
    assert added["state"] == "changed" and added["verdict"] == ""


def test_reading_again_never_overwrites_a_persons_correction(lib, tmp_path):
    r = paper(lib, tmp_path)
    extract.process(lib, r["id"], FakeAI(QP, MS), render, no_text)
    first = extract.items_of(lib, r["id"])[0]
    extract.edit_item(lib, first["id"], {"text": "Work out 3^2 + 15", "marks": 2}, approve=True)
    again = json.loads(json.dumps(QP))
    again["items"][0]["text"] = "Work out 32 + 14"
    again["items"] = again["items"][:2]
    again["total_marks"] = 3
    extract.process(lib, r["id"], FakeAI(again, {"items": MS["items"][:2]}), render, no_text)
    items = extract.items_of(lib, r["id"])
    assert items[0]["text"] == "Work out 3^2 + 15" and items[0]["status"] == "approved"
    assert items[0]["ai"]["text"] == "Work out 32 + 14" and items[0]["flags"][0]["code"] == "reread"
    assert [i["number"] for i in items] == ["1", "2"]                       # 2(b), untouched by a person, went
    assert any(h["action"] == "approved" for h in lib.store.history("item", first["id"]))


def test_a_failed_reading_says_why_and_costs_are_kept(lib, tmp_path):
    r = paper(lib, tmp_path)
    with pytest.raises(extract.ProcessError, match="twice"):
        extract.process(lib, r["id"], FakeAI("sorry", "no"), render, no_text)
    bad = lib.require(r["id"])
    assert bad["state"] == "failed" and "Page 1" in bad["error"] and bad["cost_inr"] == 0
    assert extract.document_status(bad, []) == "failed"


def test_stray_backslashes_in_maths_do_not_break_the_reply():
    got = extract.parse_reply('```json\n{"items": [{"text": "\\frac{1}{2} \\times \\sqrt{3}"}]}\n```')
    assert got["items"][0]["text"] == "\\frac{1}{2} \\times \\sqrt{3}"


def test_generated_questions_are_drafts_kept_apart_from_the_books_own(lib, tmp_path):
    r = lib.add_chapter(pdf(tmp_path / "c.pdf"), kind="textbook", subject="MATH", book="B", chapter_no="1", chapter_name="N")
    book = {"items": [{"type": "explanation", "text": "A power says how many times.", "page": 1},
                      {"type": "question", "number": "1", "text": "What is 2^3?", "page": 1}]}
    extract.process(lib, r["id"], FakeAI(book), render, no_text)
    assert extract.generate(lib, r["id"], FakeAI({"items": [{"text": "What is 5^2?", "answer": "25", "marks": 1}]}), 1) == 1
    items = extract.items_of(lib, r["id"])
    assert [(i["origin"], i["status"]) for i in items] == [("book", "auto"), ("book", "auto"), ("generated", "review")]
    assert extract.approve_document(lib, r["id"])["verdict"] == "approved"
    assert extract.items_of(lib, r["id"])[-1]["status"] == "review"          # approving the file does not approve drafts


# ------------------------------------------------------------------ matching
def test_sure_matches_are_auto_accepted_doubtful_ones_wait_and_people_win(lib, tmp_path):
    r = paper(lib, tmp_path)
    extract.process(lib, r["id"], FakeAI(QP, MS), render, no_text)
    ids = [i["id"] for i in extract.items_of(lib, r["id"])]
    answer = {"items": [{"id": "i1", "outcomes": ["9Ni.01"], "confidence": "high"},
                        {"id": "i2", "outcomes": ["9Nf.02", "MADE-UP"], "confidence": "high"},
                        {"id": "i3", "outcomes": ["9Ni.01"], "confidence": "low"}]}
    assert mapping.suggest(lib, r["id"], FakeAI(answer)) == {"mapped": 3, "check": 2}
    assert [mapping.of(lib, i)["status"] for i in ids] == ["auto", "verify", "verify"]
    assert [i["id"] for _, i in mapping.usable_by_outcome(lib)["9Ni.01"]] == [ids[0]]
    with pytest.raises(mapping.MappingError, match="why"):
        mapping.decide(lib, ids[2], "set", ["9Nf.02"])
    mapping.decide(lib, ids[2], "set", ["9Nf.02", "9Ni.01"], "uses both")
    mapping.decide(lib, ids[1], "reject")
    again = {"items": [{"id": "i1", "outcomes": [], "confidence": "low"}]}
    ai = FakeAI(again)
    mapping.suggest(lib, r["id"], ai)
    assert [mapping.of(lib, i)["status"] for i in ids] == ["verify", "rejected", "manual"]
    assert sorted(mapping.of(lib, ids[2])["outcomes"]) == ["9Nf.02", "9Ni.01"]


def test_wrong_details_can_be_corrected_and_a_new_subject_drops_the_old_matches(lib, tmp_path):
    r = paper(lib, tmp_path)
    extract.process(lib, r["id"], FakeAI(QP, MS), render, no_text)
    mapping.suggest(lib, r["id"], FakeAI({"items": [{"id": f"i{n}", "outcomes": ["9Ni.01"], "confidence": "high"} for n in (1, 2, 3)]}))
    first = extract.items_of(lib, r["id"])[0]["id"]
    got = lib.edit_details(r["id"], {"paper": "2", "year": "2016"})
    assert got["title"] == "Mathematics 2016 May/June paper 21" and mapping.of(lib, first)["outcomes"] == ["9Ni.01"]
    with pytest.raises(library.LibraryError, match="year"):
        lib.edit_details(r["id"], {"year": "soon"})
    got = lib.edit_details(r["id"], {"subject": "SCI"})
    assert got["title"].startswith("Science 2016") and len(extract.items_of(lib, r["id"])) == 3
    assert mapping.of(lib, first)["status"] == "pending" and mapping.of(lib, first)["outcomes"] == []
    school = lib.edit_details(r["id"], {"origin": "school", "title": "Term test"})
    assert school["title"] == "Term test" and school["year"] is None
