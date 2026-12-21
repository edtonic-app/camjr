"""A small content pack made from the app's demo data, for testing the website's app screens.

    python3 tests/demo_pack.py OUT.zip          writes the zip
The pack has the same files the Studio's student pack has: manifest.json, repository.db, curriculum.json.
"""
from __future__ import annotations

import json
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def build(target: Path) -> Path:
    from app.config import Paths, Settings
    from app.core import content, demo
    from app.db.connection import Database
    with tempfile.TemporaryDirectory() as tmp:
        paths = Paths(Path(tmp))
        paths.ensure()
        settings = Settings(paths.settings)
        db = Database(paths)
        db.open()
        demo.load_demo(db, settings)
        cur = content.curriculum_export(db)
        db.repo.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        repo = paths.db_file("repository", False)
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
            z.write(repo, "repository.db")
            z.writestr("curriculum.json", json.dumps(cur, ensure_ascii=False))
            z.writestr("manifest.json", json.dumps({"format": 1, "version": 1, "repo_schema": Database.REPO_TARGET,
                                                    "files": {}, "sources": [], "missing_originals": 0}))
        db.close()
    return target


if __name__ == "__main__":
    out = build(Path(sys.argv[1] if len(sys.argv) > 1 else "demo-pack.zip"))
    print(out, out.stat().st_size, "bytes")
