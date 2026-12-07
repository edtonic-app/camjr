"""Register item 1b: which textbook / workbook pages teach each objective (copy-paste AI step)."""
import json

import pytest

from app.config import Paths, Settings
from app.core import content, coverage, curriculum, lesson_export, pagemap, repository, sessions
from app.core.demo import DEMO_CURRICULUM
from app.core.repository import RepositoryError
from app.db.connection import Database

CODE = "DEMO-M1.1"


@pytest.fixture
def env(tmp_path):
    paths = Paths(tmp_path)
    paths.ensure()
    settings = Settings(paths.settings)
    db = Database(paths)
    db.open()
    curriculum.load_curriculum(db, DEMO_CURRICULUM)
    yield db, paths, settings, tmp_path
    db.close()


def _pdf(path, pages):
    from pypdf import PdfWriter
    w = PdfWriter()
    for _ in range(pages):
        w.add_blank_page(width=200, height=200)
    with open(path, "wb") as f:
        w.write(f)
    return path


def _book(env, name="Maths Book.pdf", pages=45, stype="textbook", subject="MATH"):
    """A PDF with no text layer, like a scanned book."""
    db, paths, settings, tmp = env
    f = _pdf(tmp / name, pages)
    f.write_bytes(f.read_bytes() + b"%" + name.encode())            # a different file, not a duplicate
    return repository.import_file(db, paths, settings, f, {"title": name, "subject_code": subject,
                                                           "source_type": stype})["source_id"]


def _answer(db, sid, part, linked, **extra):
    """linked: {page: [(code, role, confidence)]}"""
    key = db.repo.execute("SELECT source_key FROM sources WHERE source_id=?", (sid,)).fetchone()[0]
    codes = sorted({c for p, xs in linked.items() if part[0] <= p <= part[1] for c, _, _ in xs})
    return json.dumps({"task": "pagemap_v1", "document": key, "pages": [
        {"page": p, "objectives": [{"code": c, "role": r, "confidence": k} for c, r, k in linked.get(p, [])]}
        for p in range(part[0], part[1] + 1)],
        "topics": [{"code": c, "rule": f"a2 = b2 + c2 (from page {part[0]})", "method": "Write the rule first.",
                    "words": ["hypotenuse"], "limits": ""} for c in codes]} | extra)


def _map(db, sid, part, linked):
    return pagemap.apply(db, pagemap.plan(db, sid, part, _answer(db, sid, part, linked)))


def test_only_books_and_scans_are_split_into_small_parts(env):
    db = env[0]
    sid = _book(env)
    _book(env, "Paper.pdf", 4, "past_paper")
    assert [b["source_id"] for b in pagemap.books(db)] == [sid]
    # a scan has hardly any text: it must still be split by pages, not sent as one part
    assert pagemap.plan_parts(db, sid) == [(1, 20), (21, 40), (41, 45)]


def test_worksheets_are_left_out_and_a_missing_subject_can_be_set(env):
    db = env[0]
    _book(env, "Sheet.pdf", 3, "worksheet")
    sid = _book(env, "Unit 2.pdf", 3, "textbook", subject=None)
    assert [(b["source_id"], b["why"]) for b in pagemap.books(db)] == [(sid, "no subject set")]
    pagemap.set_subject(db, sid, "MATH")
    assert pagemap.books(db)[0]["why"] == "" and pagemap.progress(db)["books"] == 1
    with pytest.raises(RepositoryError):
        pagemap.set_subject(db, sid, "ART")


def test_long_pages_never_overflow_a_part(env):
    db, paths, settings, tmp = env
    f = tmp / "words.txt"
    f.write_text("\n".join(["fractions and decimals " * 40] * 120))
    sid = repository.import_file(db, paths, settings, f, {"title": "w", "subject_code": "MATH",
                                                          "source_type": "workbook"})["source_id"]
    texts = pagemap.page_texts(db, sid)
    parts = pagemap.plan_parts(db, sid)
    assert parts[0][0] == 1 and parts[-1][1] == len(texts) and len(parts) > 1
    for a, b in parts:
        assert sum(len(texts[i][0]) for i in range(a - 1, b)) <= pagemap.PART_CHARS


def test_prompt_numbers_pages_by_file_and_lists_subject_codes(env):
    db = env[0]
    sid = _book(env)
    text = pagemap.prompt(db, sid, 21, 40, "x.pdf")
    assert "=== FILE PAGE 21 ===" in text and "=== FILE PAGE 40 ===" in text and "FILE PAGE 41 ===" not in text
    assert "FIRST page is FILE PAGE 21" in text and CODE in text and "DEMO-E" not in text
    with pytest.raises(RepositoryError, match="prompt, not"):
        pagemap.plan(db, sid, (21, 40), text)


def test_answer_checks(env):
    db = env[0]
    sid = _book(env)
    other = _book(env, "Second.pdf")
    with pytest.raises(RepositoryError, match="about document"):
        pagemap.plan(db, other, (1, 20), _answer(db, sid, (1, 20), {}))
    with pytest.raises(RepositoryError, match="none of pages"):
        pagemap.plan(db, sid, (21, 40), _answer(db, sid, (1, 20), {}))
    raw = json.loads(_answer(db, sid, (1, 20), {1: [(CODE, "practice", "sure")], 2: [("NOPE", "teaches", "high")]}))
    raw["pages"] = raw["pages"][:10] + [{"page": 11, "unreadable": True}, {"page": 99, "objectives": []}]
    pl = pagemap.plan(db, sid, (1, 20), "```json\n" + json.dumps(raw) + "\n```")
    assert pl.pages == list(range(1, 11)) and pl.missing == list(range(11, 21))
    assert [(x.page, x.role, x.confidence) for x in pl.links] == [(1, "practises", "low")]
    assert any("NOPE" in p for p in pl.problems) and any("99" in p for p in pl.problems)


def test_only_answered_pages_are_done(env):
    db = env[0]
    sid = _book(env)
    raw = json.loads(_answer(db, sid, (1, 20), {}))
    raw["pages"] = [e for e in raw["pages"] if e["page"] not in (5, 6)]
    pagemap.apply(db, pagemap.plan(db, sid, (1, 20), json.dumps(raw)))
    assert pagemap.done_pages(db, sid)[sid] == set(range(1, 21)) - {5, 6}
    assert pagemap.books(db)[0]["pages_done"] == 18 and not pagemap.books(db)[0]["done"]


def test_accept_rerun_and_human_decisions(env):
    db = env[0]
    sid = _book(env)
    res = _map(db, sid, (1, 20), {3: [(CODE, "teaches", "high")], 4: [(CODE, "practises", "low")]})
    assert (res["accepted"], res["needs_you"]) == (1, 1)
    low = next(x for x in pagemap.links(db) if x["page"] == 4)
    pagemap.decide(db, low["edge_id"], "reject")
    # run again: page 3 no longer found -> retired, not deleted; the rejected link stays rejected
    _map(db, sid, (1, 20), {4: [(CODE, "teaches", "high")], 5: [(CODE, "teaches", "medium")]})
    assert [x["page"] for x in pagemap.links(db)] == [5]
    states = {r[0]: r[1] for r in db.repo.execute("SELECT evidence_page, status FROM kg_edges WHERE from_type='page'")}
    assert states == {"3": "retired", "4": "rejected", "5": "accepted"}
    # found again: it comes back
    _map(db, sid, (1, 20), {3: [(CODE, "teaches", "high")]})
    assert [x["page"] for x in pagemap.links(db)] == [3]


def test_scope_in_lesson_export_coverage_and_prompt(env):
    db, paths, settings, _ = env
    sid = _book(env)
    before = content.fingerprint(db)
    o = curriculum.objective(db, lo_code=CODE)
    assert lesson_export.export_objective(db, settings, o)["scope"] == []
    _map(db, sid, (1, 20), {3: [(CODE, "teaches", "high")], 4: [(CODE, "practises", "high")],
                            9: [(CODE, "teaches", "low")]})
    scope = lesson_export.export_objective(db, settings, o)["scope"]
    assert len(scope) == 1 and scope[0]["page_ref"] == "3-4" and scope[0]["source_type"] == "textbook"
    assert "Rule and symbols: a2 = b2 + c2" in scope[0]["body_text"] and "9" not in scope[0]["body_text"]
    assert "Teaches it on page(s) 3; Practises it on page(s) 4." in scope[0]["body_text"]
    assert "Key words: hypotenuse" in scope[0]["body_text"] and "How far it goes" not in scope[0]["body_text"]
    card = next(p for t in coverage.overview(db) for p in t.points if p.lo_code == CODE)
    assert card.count("textbook") == 3 and card.to_check == 1 and "No textbook" not in card.gaps
    assert content.fingerprint(db) != before
    sid_ = sessions.create_session(db, "MATH", "tutoring", [o["lo_id"]], "claude", [{"id": "A1", "title": "Teach", "minutes": 40, "purpose": "teach"}])
    text = sessions.generate_prompt(db, settings, sid_, paths=paths, with_pages=True).text
    assert "Method: Write the rule first." in text


def test_scope_keeps_room_for_extracted_book_text():
    pages = [{"item_key": f"P{i}"} for i in range(6)]
    items = [{"item_key": f"I{i}"} for i in range(6)]
    assert [e["item_key"] for e in pagemap.merge_scope(pages, items, 6)] == ["P0", "P1", "P2", "P3", "I0", "I1"]
    assert len(pagemap.merge_scope(pages, [], 6)) == 6
    assert [e["item_key"] for e in pagemap.merge_scope(pages[:1], items, 6)][:2] == ["P0", "I0"]


def test_lesson_notes_stay_small_with_many_books(env):
    db = env[0]
    for n in range(5):
        sid = _book(env, f"Book {n}.pdf", 20)
        _map(db, sid, (1, 20), {p: [(CODE, "teaches", "high")] for p in range(1, 21)})
    entries = pagemap.scope_entries(db, CODE)
    assert len(entries) == pagemap.SCOPE_BOOKS and all(len(e["body_text"]) < 400 for e in entries)


def test_notes_of_two_parts_join_and_a_rerun_replaces_them(env):
    db = env[0]
    sid = _book(env)
    _map(db, sid, (1, 20), {3: [(CODE, "teaches", "high")]})
    _map(db, sid, (21, 40), {22: [(CODE, "practises", "high")]})
    rev = pagemap.links(db)[0]["revision_id"]
    note = dict(pagemap.teaching_note(db, rev, CODE))
    assert "from page 1" in note["Rule and symbols"] and "from page 21" in note["Rule and symbols"]
    assert note["Method"] == "Write the rule first."
    _map(db, sid, (21, 40), {})
    assert "from page 21" not in dict(pagemap.teaching_note(db, rev, CODE))["Rule and symbols"]


def test_missing_teaching_note_is_reported(env):
    db = env[0]
    sid = _book(env)
    pl = pagemap.plan(db, sid, (1, 20), _answer(db, sid, (1, 20), {3: [(CODE, "teaches", "high")]}, topics=[]))
    assert pl.links and not pl.notes and any("no teaching note" in p for p in pl.problems)


def test_new_file_and_delete(env):
    db, paths, settings, tmp = env
    sid = _book(env)
    _map(db, sid, (1, 20), {3: [(CODE, "teaches", "high")]})
    key = db.repo.execute("SELECT source_key FROM sources WHERE source_id=?", (sid,)).fetchone()[0]
    repository.delete_source(db, paths, sid, "test", "me")
    assert not db.repo.execute("SELECT COUNT(*) FROM kg_edges").fetchone()[0], key
