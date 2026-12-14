"""One lesson prompt per objective: report linking, the material Studio gathers, approval, and the server brief."""
import json

import pytest

from app.core import lessonprompt, reportmap, repository
from app.core.repository import RepositoryError

CODE = "DEMO-M1.1"
GOOD = "".join(f"<{h}>\nMARK-{h}\n</{h}>\n" for h in lessonprompt.HEADINGS)


def _report(db, paths, settings, tmp_path):
    f = tmp_path / "report.txt"
    pages = ["Contents\n1 Cambridge Lower Secondary Checkpoint English as a Second Language 0876 ........ 2",
             "1 Cambridge Lower Secondary Checkpoint English as a Second Language 0876\nESL-TEXT here",
             "3 Cambridge Lower Secondary Checkpoint Mathematics 0862\nQuestion 5 Many added the indices wrongly."]
    f.write_text(pages[0], encoding="utf-8")
    sid = repository.import_file(db, paths, settings, f, {"title": "End of Series Report 2025",
                                                          "source_type": "past_paper"})["source_id"]
    rev = db.repo.execute("SELECT revision_id FROM source_revisions WHERE source_id=?", (sid,)).fetchone()[0]
    db.repo.execute("DELETE FROM content_items WHERE source_id=?", (sid,))
    for i, text in enumerate(pages, start=1):
        key = repository.add_manual_item(db, {"item_type": "passage", "source_id": sid, "body_text": text}, [])
        db.repo.execute("UPDATE content_items SET revision_id=?, provenance='source_extracted' WHERE item_key=?",
                        (rev, key))
    db.repo.execute("UPDATE source_revisions SET page_count=3 WHERE revision_id=?", (rev,))
    return sid


def test_a_report_is_split_by_subject_and_its_mistakes_reach_the_objective(env, tmp_path):
    db, paths, settings = env
    _report(db, paths, settings, tmp_path)
    parts = reportmap.parts(db)
    assert [(p["subject"], p["first"], p["last"]) for p in parts] == [("MATH", 3, 3)]     # contents and ESL left out
    text = reportmap.prompt(db, parts[0])
    assert "added the indices wrongly" in text and "ESL-TEXT" not in text
    with pytest.raises(RepositoryError, match="prompt"):
        reportmap.parse(db, parts[0], text)
    answer = json.dumps({"task": "reportmap_v1", "document": parts[0]["source_key"], "comments": [
        {"code": CODE, "question": "Q5", "page": 3, "mistakes": ["Multiplied the indices"]},
        {"code": "NOPE", "mistakes": ["x"]}]})
    parsed = reportmap.parse(db, parts[0], answer)
    assert parsed["problems"] and reportmap.apply(db, parts[0], parsed) == 1
    reportmap.apply(db, parts[0], parsed)                                                  # again: nothing doubled
    assert [c["mistakes"] for c in reportmap.comments_for(db, CODE)] == [["Multiplied the indices"]]
    assert reportmap.progress(db) == {"reports": 1, "parts": 1, "done": 1}
    g = lessonprompt.generation_prompt(db, settings, CODE)
    assert "Multiplied the indices (End of Series Report 2025, Q5)" in g and "MATERIAL STARTS HERE" in g
    assert "none given" in g                                                               # what the library lacks


def test_an_answer_is_checked_and_replacing_an_approved_prompt_needs_a_reason(env, tmp_path):
    db, _, settings = env
    body, notes = lessonprompt.parse_answer(f"Here it is:\n```\n{GOOD}NOTES FOR THE APPROVER\nNo workbook.\n```")
    assert body.startswith("<goal>") and body.endswith("</mistakes>") and notes == "No workbook."
    with pytest.raises(RepositoryError, match="exam"):
        lessonprompt.parse_answer(GOOD.replace("<exam>", ""))
    with pytest.raises(RepositoryError, match="Too long"):
        lessonprompt.parse_answer(GOOD.replace("MARK-goal", "x" * 6000))
    with pytest.raises(RepositoryError, match="prompt"):
        lessonprompt.parse_answer(lessonprompt.generation_prompt(db, settings, CODE))
    folder = tmp_path / "master"
    folder.mkdir()
    p = lessonprompt.approve(db, folder, CODE, body)
    with pytest.raises(RepositoryError, match="reason"):
        lessonprompt.approve(db, folder, CODE, body.replace("MARK-goal", "NEW"))
    lessonprompt.approve(db, folder, CODE, body.replace("MARK-goal", "NEW"), "better goal")
    assert "NEW" in lessonprompt.approved(folder, CODE)
    assert [f.read_text(encoding="utf-8").strip() for f in (p.parent / "earlier").iterdir()] == [body]
    assert lessonprompt.approved_codes(folder) == {CODE}
    with pytest.raises(RepositoryError):
        lessonprompt.approved(folder, "../x")
