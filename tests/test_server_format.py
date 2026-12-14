"""The server holds the fixed facts and the report's data format (server/src/format.js). The learner's app reads the
report, so they must stay what the app expects."""
import json
import re
from pathlib import Path

from app.config import SUBJECT_NAMES
from app.core import prompts
from app.core.reports import WORKFLOWS, schema_example

FORMAT = Path(__file__).resolve().parents[1] / "server" / "src" / "format.js"


def _constant(name):
    found = re.search(rf"export const {name} = (.*?);\n\n", FORMAT.read_text(encoding="utf-8") + "\n", re.S)
    return json.loads(found[1])


def test_the_server_and_the_app_agree_on_the_report_and_the_fixed_names():
    assert _constant("SUBJECT_NAMES") == dict(SUBJECT_NAMES)
    assert _constant("SESSION_TYPES") == dict(prompts.SESSION_TYPES)
    assert _constant("ENGLISH_SPEC_DEFAULT") == dict(prompts.ENGLISH_SPEC_DEFAULT)
    assert _constant("PURPOSE_GUIDE") == dict(prompts.PURPOSE_GUIDE)
    assert _constant("WORKFLOW_ID") == WORKFLOWS["claude"]["id"]
    example = _constant("REPORT_EXAMPLE")
    for subject in ("MATH", "ENG", "SCI"):
        assert example[subject] == json.loads(json.dumps(schema_example(subject, "claude", "{{REF}}", "{{TYPE}}", ["{{LO}}"], [])))
