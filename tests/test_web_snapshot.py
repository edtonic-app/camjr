"""The website keeps a copy of a child's records on the server so progress follows the child to another browser."""
import json
from pathlib import Path

from web_alone import alone

headless = None          # set in the process that runs a case (tests/web_alone.py)


def _records_restore(tmp_path):
    a = tmp_path / "a"; a.mkdir()
    shell = headless.start(str(a), demo=True, name="Mira")
    db = shell.ctx.db
    db.student.execute("INSERT INTO app_events(kind, detail, created_at) VALUES ('x', 'a private note', '2026-12-22')")
    db.student.commit()
    (a / "papers").mkdir(exist_ok=True); (a / "papers" / "maths_p1.json").write_text('{"kept": true}')
    (a / "villains").mkdir(exist_ok=True); (a / "villains" / "index.json").write_text('{"villains": []}')
    n_students = db.student.execute("SELECT COUNT(*) FROM students").fetchone()[0]
    text = json.loads(shell.call("snapshot_export", "{}"))["data"]
    snap = json.loads(text)
    assert snap["v"] == 1 and snap["db"] and set(snap["files"]) == {"papers/maths_p1.json", "villains/index.json"}
    assert "pack" not in text and "repository" not in text
    b = tmp_path / "b"; b.mkdir()
    assert headless.restore_snapshot(str(b), text) is True
    assert (b / "papers" / "maths_p1.json").read_text() == '{"kept": true}'
    import sqlite3
    c = sqlite3.connect(str(b / "student.db"))
    assert c.execute("SELECT COUNT(*) FROM students").fetchone()[0] == n_students
    # the lesson prompts, drafts and event log are never part of the copy
    assert sqlite3.connect(str(a / "student.db")).execute("SELECT COUNT(*) FROM app_events").fetchone()[0] == 1   # the original keeps its row
    for t in headless.SNAP_DROP:
        assert c.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] == 0
    c.close()


def _path_is_ignored(tmp_path):
    snap = json.dumps({"v": 1, "db": "", "files": {"papers/../evil.json": "{}", "other/x.json": "{}", "papers/ok.json": "{}"}, "settings": {"theme": "dark", "evil": 1}})
    assert headless.restore_snapshot(str(tmp_path), snap)
    assert (tmp_path / "papers" / "ok.json").exists()
    assert not (tmp_path / "evil.json").exists() and not (tmp_path / "other").exists()
    assert json.loads((tmp_path / "settings.json").read_text()) == {"theme": "dark"}


def test_a_copy_of_the_records_restores_into_an_empty_browser(tmp_path):
    alone(_records_restore, tmp_path)


def test_a_copy_with_a_path_in_a_file_name_is_ignored(tmp_path):
    alone(_path_is_ignored, tmp_path)
