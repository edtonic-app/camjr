"""Which tools the lesson screen shows, subject by subject (0.30.0). The learner or parent can add or remove any of
them in Settings; the list here is the default.

0.32.4: the tools show by default again, as a compact rail of icons (0.32.3 had hidden them all). "Quiet screen" in
Settings > Lesson tools still turns them all off."""
from __future__ import annotations

GROUPS = (
    ("Writing", (("pen", "Pen"), ("high", "Highlighter"), ("type", "Type"), ("erase", "Eraser"), ("table", "Table"))),
    ("Drawing", (("move", "Move, turn and flip"), ("ruler", "Ruler"), ("compass", "Compass"), ("protractor", "Protractor"),
                 ("line", "Line"), ("arrow", "Arrow"), ("point", "Point"), ("angle", "Angle"), ("tri", "Triangle"),
                 ("rtri", "Right triangle"), ("rect", "Rectangle"), ("polygon", "Polygon"), ("circle", "Circle"),
                 ("paper", "Paper: squares, dots, graph, axes"), ("exam", "Exam mode"))),
    ("Helps", (("graph", "Graph plotter"), ("explore", "Move it and see"), ("terms", "Literary terms"),
               ("science", "Science reference"), ("calc", "Calculator"), ("keys", "Maths keys"),
               ("quick", "Quick reference sheet (one page on this objective)"))),
)
ALL = tuple(key for _, items in GROUPS for key, _ in items)
_WRITING = ("pen", "high", "type", "erase", "table")
_DRAWING = tuple(key for key, _ in GROUPS[1][1])
DEFAULTS = {
    "MATH": _WRITING + _DRAWING + ("graph", "explore", "calc", "keys", "quick"),
    "SCI": _WRITING + _DRAWING + ("graph", "explore", "science", "calc", "keys", "quick"),
    "ENG": _WRITING + ("explore", "terms", "keys", "quick"),
}
EVERYTHING = DEFAULTS                                  # what "Switch everything on" in Settings picks


# tools added after people had already saved their own list: they start switched on
ADDED_LATER = ("quick",)


def chosen(settings, subject: str) -> list[str]:
    saved = (settings.get("lesson_tools") or {}).get(subject) if settings is not None else None
    wanted = DEFAULTS.get(subject, _WRITING) if saved is None else saved
    if saved is not None:       # a list saved before a tool existed cannot have switched it off
        known = set(settings.get("lesson_tools_known") or (key for key in ALL if key not in ADDED_LATER))
        wanted = list(wanted) + [key for key in DEFAULTS.get(subject, ()) if key not in known]
    return [key for key in ALL if key in wanted]


def save(settings, tools: dict) -> None:
    """tools: {"MATH": [...], ...}. A subject that matches the default is not stored, so later new tools reach it."""
    out = {}
    for subject, default in DEFAULTS.items():
        if subject not in tools:
            out_value = (settings.get("lesson_tools") or {}).get(subject)
        else:
            picked = [key for key in ALL if key in set(tools[subject] or [])]
            out_value = None if set(picked) == set(default) else picked
        if out_value is not None:
            out[subject] = out_value
    settings.set("lesson_tools", out)
    settings.set("lesson_tools_known", list(ALL))


def screen(settings) -> dict:
    """What the Settings page draws."""
    return {"groups": [{"name": name, "items": [{"key": k, "label": v} for k, v in items]} for name, items in GROUPS],
            "chosen": {s: chosen(settings, s) for s in DEFAULTS},
            "defaults": {s: list(d) for s, d in DEFAULTS.items()},
            "everything": {s: list(d) for s, d in EVERYTHING.items()}}
