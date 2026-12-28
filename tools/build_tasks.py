"""Writes server/src/tasks.js from app/core/tasks.py, so the server and Studio start from the same words."""
import json
import runpy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def built() -> str:
    who = runpy.run_path(str(ROOT / "app" / "core" / "tasks.py"))["WHO"]
    body = ",\n".join(f"  {name}: {json.dumps(text, ensure_ascii=False)}" for name, (_, text) in who.items())
    return ("// Made by tools/build_tasks.py from app/core/tasks.py. Do not edit here.\n"
            "// One complete system text per task: nothing is shared between tasks (owner, 28 Dec 2026).\n"
            f"export const TASK_WHO = {{\n{body},\n}};\n")


if __name__ == "__main__":
    (ROOT / "server" / "src" / "tasks.js").write_text(built(), encoding="utf-8")
