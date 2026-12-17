"""Which model and how much thinking each AI job uses, what Studio suggests, and what it roughly costs.

The default for every job is "as now": Studio sends no model and no thinking level, so the server's own settings apply,
exactly as before. A choice is shared with everyone who works in this Studio library.
"""
from __future__ import annotations

from app.studio.library import Library

HAIKU, SONNET, OPUS = "anthropic/claude-haiku-5.5", "anthropic/claude-sonnet-5.5", "anthropic/claude-opus-5.5"
MODELS = [(HAIKU, "Haiku 5.5"), (SONNET, "Sonnet 5.5"), (OPUS, "Opus 5.5")]
THINKING = ("low", "medium", "high")
DEFAULT_MODEL = HAIKU                       # the server's default (server/src/studio.js)
# US dollars per million tokens (in, out), December 2026
PRICES = {HAIKU: (0.10, 0.50), SONNET: (2.0, 10.0), OPUS: (4.0, 20.0)}
RUPEES_PER_DOLLAR = 90
_THINK_COST = {"": 1.0, "low": 1.2, "medium": 1.8, "high": 2.8}      # how much longer the reply tends to be

# (key, what it is called, task on the server, subject)
JOBS = [("extract/ENG", "Reading pages, English", "extract", "ENG"), ("extract/MATH", "Reading pages, Maths", "extract", "MATH"),
        ("extract/SCI", "Reading pages, Science", "extract", "SCI"), ("mapping", "Matching to objectives", "mapping", ""),
        ("exam_report", "Reading examiner reports", "exam_report", ""),
        ("villain", "Villain cards", "villain", ""),
        ("blueprint", "Blueprints for Generate QP", "blueprint", ""),
        ("exam_style", "Exam style", "exam_style", ""), ("notes", "Writing notes", "notes", ""),
        ("notes_check", "Checking notes", "notes_check", "")]
SUGGESTED = {"extract/ENG": HAIKU, "extract/MATH": SONNET, "extract/SCI": SONNET, "mapping": HAIKU, "exam_report": SONNET, "villain": SONNET, "blueprint": SONNET, "exam_style": SONNET,
             "notes": SONNET, "notes_check": SONNET}


class ChoiceError(Exception):
    pass


def get(lib: Library) -> dict:
    """{job key: {model, thinking}}. A missing job or empty field means "as now"."""
    return dict((lib.store.get("config", "ai_choice") or {}).get("jobs") or {})


def save(lib: Library, jobs: dict) -> dict:
    known = {k for k, *_ in JOBS}
    clean = {}
    for key, c in (jobs or {}).items():
        if key not in known:
            raise ChoiceError("That is not an AI job.")
        model, thinking = str((c or {}).get("model") or ""), str((c or {}).get("thinking") or "")
        if model and model not in PRICES or thinking and thinking not in THINKING:
            raise ChoiceError("Choose a model and thinking level from the lists.")
        if model or thinking:
            clean[key] = {"model": model, "thinking": thinking}
    lib.store.write("config", "ai_choice", {"jobs": clean}, action="AI choice changed")
    return clean


def of(choice: dict, task: str, subject: str = "") -> dict:
    return choice.get(f"{task}/{subject}") or choice.get(task) or {}


def chosen_ai(ai, choice: dict):
    """The same `ai` call, with the chosen model and thinking filled in for each job."""
    def call(task, messages, *, subject="", model=None, **more):
        c = of(choice, task, subject)
        if c.get("thinking"):
            more["thinking"] = c["thinking"]
        return ai(task, messages, subject=subject, model=model or c.get("model") or None, **more)
    return call


def rupees(choice: dict, task: str, subject: str, tokens_in: int, tokens_out: int) -> float:
    c = of(choice, task, subject)
    price_in, price_out = PRICES.get(c.get("model") or DEFAULT_MODEL, PRICES[DEFAULT_MODEL])
    out = tokens_out * _THINK_COST.get(c.get("thinking") or "", 1.0)
    return (tokens_in * price_in + out * price_out) / 1_000_000 * RUPEES_PER_DOLLAR


def screen(lib: Library) -> dict:
    have = get(lib)
    return {"jobs": [{"key": k, "name": name, "suggested": SUGGESTED[k], **{"model": "", "thinking": "", **have.get(k, {})}}
                     for k, name, *_ in JOBS], "models": MODELS, "thinking": THINKING, "default": DEFAULT_MODEL}
