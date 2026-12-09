"""The menu (0.32.0): how a learner's computer with no content pack gets its subjects and topics.

After a parent has linked the computer, CamJr asks the server for the menu the Studio published: subjects, topics,
objective wording and prerequisites. No connection file, no library. A computer that gets content packs (a connection
file or the shared folder) is left exactly as it was.
"""
from __future__ import annotations

from app.config import Settings
from app.core import content, curriculum
from app.db.connection import Database, now_iso

MARK = "menu"          # lo_prerequisites.reviewed_by of the rows the menu brought, so a newer menu can replace them


def wanted(settings: Settings, db: Database) -> bool:
    if db.demo or content.role(settings) != "student":
        return False
    c = content.config(settings)
    return not c.get("remote") and not c.get("folder") and not int(c.get("installed_version") or 0)


def version(settings: Settings, db: Database) -> int:
    """The menu this computer has; 0 when it has none (also when the learning records were deleted since)."""
    if not curriculum.curriculum_loaded(db):
        return 0
    return int((settings.get("menu") or {}).get("version") or 0)


def apply(db: Database, settings: Settings, new_version: int, menu: dict) -> None:
    curriculum.load_curriculum(db, menu, edition=menu.get("edition") or None)
    with db.tx(db.repo):
        db.repo.execute("DELETE FROM lo_prerequisites WHERE reviewed_by=?", (MARK,))
        for p in menu.get("prerequisites") or []:
            db.repo.execute(
                "INSERT OR IGNORE INTO lo_prerequisites(lo_code, prerequisite_lo_code, origin, status, reviewed_by, "
                "created_at) VALUES (?,?,'curriculum','verified',?,?)",
                (p["lo_code"], p["prerequisite_lo_code"], MARK, now_iso()))
    settings.set("menu", {"version": int(new_version), "at": now_iso()})
