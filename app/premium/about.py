"""Settings > "About the AI tutor" (0.26.0; owner 8 Dec 2026): which models answer, and what CamJr is not."""
from __future__ import annotations

from html import escape

from app.config import SUBJECT_NAMES

DISCLAIMER = (
    "<b>Please know.</b><br>"
    "&bull; The tutor is an AI, not a person. It can be wrong. Check anything important with a teacher.<br>"
    "&bull; It helps with practice. It does not replace school, a teacher or a human tutor.<br>"
    "&bull; Marks and progress shown here are CamJr's own learning guides, not official marks or grades, and no exam "
    "result is promised.<br>"
    "&bull; CamJr is an independent product of Edtonic. It is not affiliated with, endorsed by or approved by "
    "Cambridge University Press &amp; Assessment (Cambridge International Education). Cambridge names belong to "
    "their owner and are used only to say which curriculum CamJr helps with.<br>"
    "&bull; The AI companies named here do not endorse CamJr. Their names belong to them.")


def model_name(model_id: str) -> str:
    """'anthropic/claude-x' as 'claude-x (anthropic)'."""
    company, _, name = model_id.lstrip("~").rpartition("/")
    return f"{name} ({company})" if company else name


def text(levels=()) -> str:
    """levels: what the credits server says (it may be unreachable, or older than 0.26.0)."""
    rows = []
    for lv in levels:
        parts = [f"{SUBJECT_NAMES.get(s, s)}: {escape(model_name(m))}" for s, m in lv.models.items() if m]
        if parts:
            rows.append(f"<b>{escape(lv.name)}</b><br>" + "<br>".join(parts))
    models = "<br><br>".join(rows) if rows else "The list can't be shown just now. Try again when you're online."
    return (DISCLAIMER + "<br><br><b>AI models in use</b><br>Chosen by CamJr for each level and subject, and reached "
            "through OpenRouter. They can change.<br><br>" + models)
