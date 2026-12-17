"""Drawing questions for Generate QP (0.58.0): made by code and marked by code, so no AI writes or judges them.

A question has a board (a coordinate grid, or plain paper measured in cm), the things already printed on it, a model
answer to show afterwards, and a `check` that says what earns each mark. Her drawing is a list of
  {"t": "point", "a": [x, y]}   {"t": "line", "a": [x, y], "b": [x, y]}   {"t": "circle", "a": [x, y], "r": radius}
in board units, y upwards.
"""
from __future__ import annotations

import math
import random

GRID = {"kind": "grid", "x": [-7, 7], "y": [-7, 7]}
PLAIN = {"kind": "plain", "x": [0, 16], "y": [0, 12]}
NEAR = 0.3          # how far off a point or length may be, in units
DEGREES = 2.5       # how far off an angle may be


def _pt(x, y):
    return [round(x, 3), round(y, 3)]


def _point(x, y, label=""):
    return {"t": "point", "a": _pt(x, y), "label": label}


def _line(a, b):
    return {"t": "line", "a": _pt(*a), "b": _pt(*b)}


def _circle(a, r):
    return {"t": "circle", "a": _pt(*a), "r": round(r, 3)}


def _poly(pts):
    return [_line(pts[i], pts[(i + 1) % len(pts)]) for i in range(len(pts))]


# ------------------------------------------------------------------ the questions
def rectangle(rng):
    x, y = rng.randint(-6, -1), rng.randint(-6, -1)
    w, h = rng.randint(3, 6), rng.randint(3, 6)
    a, b, c, d = (x, y), (x + w, y), (x + w, y + h), (x, y + h)
    text = (f"ABCD is a rectangle. A is at ({a[0]}, {a[1]}), B is at ({b[0]}, {b[1]}) and C is at ({c[0]}, {c[1]}), "
            "as shown.\nMark the position of D on the grid.").replace("-", "−")
    return {"strand": "Geometry and Measure", "marks": 1, "topic": "Coordinates", "text": text, "board": GRID,
            "given": [_point(*a, "A"), _point(*b, "B"), _point(*c, "C")], "model": [_point(*d, "D")],
            "scheme": [f"D marked at ({d[0]}, {d[1]})".replace("-", "−")], "check": {"kind": "points", "want": [list(d)]}}


def reflect(rng):
    pts = [(rng.randint(1, 2), rng.randint(1, 2)), (rng.randint(5, 6), rng.randint(1, 3)), (rng.randint(2, 4), rng.randint(5, 6))]
    axis = rng.choice(["x", "y"])
    img = [(px, -py) if axis == "x" else (-px, py) for px, py in pts]
    return {"strand": "Geometry and Measure", "marks": 2, "topic": "Reflection",
            "text": f"Reflect the triangle in the {axis}-axis.\nDraw the image on the grid.", "board": GRID,
            "given": _poly(pts), "model": _poly(img),
            "scheme": ["Two vertices of the image in the correct place", "All three vertices of the image in the correct place"],
            "check": {"kind": "points", "want": [list(p) for p in img], "given": [list(p) for p in pts]}}


def translate(rng):
    pts = [(-6, -6), (-6 + rng.randint(2, 3), -6), (-6, -6 + rng.randint(3, 4))]
    dx, dy = rng.randint(5, 8), rng.randint(5, 8)
    img = [(px + dx, py + dy) for px, py in pts]
    return {"strand": "Geometry and Measure", "marks": 2, "topic": "Translation",
            "text": f"Translate the triangle {dx} squares to the right and {dy} squares up.\nDraw the image on the grid.", "board": GRID,
            "given": _poly(pts), "model": _poly(img),
            "scheme": ["Two vertices of the image in the correct place", "All three vertices of the image in the correct place"],
            "check": {"kind": "points", "want": [list(p) for p in img], "given": [list(p) for p in pts]}}


def straight_line(rng):
    m, c = rng.choice([-2, -1, 1, 2, 3]), rng.randint(-3, 3)
    term = {1: "x", -1: "−x"}.get(m, f"{m}x".replace("-", "−"))
    eq = "y = " + term + ("" if not c else f" + {c}" if c > 0 else f" − {-c}")
    xs = [x for x in range(-7, 8) if -7 <= m * x + c <= 7]
    return {"strand": "Algebra", "marks": 2, "topic": "Straight-line graphs",
            "text": f"Draw the graph of {eq} on the grid.\nYour line must be at least 3 squares wide.", "board": GRID, "given": [],
            "model": [_line((xs[0], m * xs[0] + c), (xs[-1], m * xs[-1] + c))],
            "scheme": [f"A straight line with gradient {m}, or through (0, {c})".replace("-", "−"), f"The correct line, {eq}"],
            "check": {"kind": "graph", "m": m, "c": c}}


def angle(rng):
    deg = rng.choice([35, 40, 55, 65, 70, 110, 115, 125, 140])
    a, b = (8, 3), (14.5, 3)
    end = (a[0] + 6 * math.cos(math.radians(deg)), a[1] + 6 * math.sin(math.radians(deg)))
    return {"strand": "Geometry and Measure", "marks": 1, "topic": "Drawing angles",
            "text": f"Draw a line from A that makes an angle of {deg}° with AB, above AB.\nThe line tool shows the angle as you draw.", "board": PLAIN,
            "given": [_line(a, b), _point(*a, "A"), _point(*b, "B")], "model": [_line(a, end)],
            "scheme": [f"A line from A at {deg}° to AB (within 2°)"], "check": {"kind": "ray", "from": list(a), "deg": deg}}


def perpendicular(rng):
    length = rng.choice([6, 7, 8])
    a = (8 - length / 2, 6)
    b = (8 + length / 2, 6)
    r = length * 0.75
    return {"strand": "Geometry and Measure", "marks": 2, "topic": "Perpendicular bisector",
            "text": "Use compasses and a straight edge to construct the perpendicular bisector of AB.\nLeave all your construction circles on the page.", "board": PLAIN,
            "given": [_line(a, b), _point(*a, "A"), _point(*b, "B")],
            "model": [_circle(a, r), _circle(b, r), _line((8, 0.8), (8, 11.2))],
            "scheme": ["Circles of the same radius, more than half of AB, centred on A and on B", "The line through the two points where the circles cross"],
            "check": {"kind": "perpendicular", "a": list(a), "b": list(b)}}


def bisector(rng):
    deg = rng.choice([50, 60, 70, 80, 100])
    v = (3, 2.5)
    e1 = (14, 2.5)
    e2 = (v[0] + 9 * math.cos(math.radians(deg)), v[1] + 9 * math.sin(math.radians(deg)))
    half = math.radians(deg / 2)
    return {"strand": "Geometry and Measure", "marks": 2, "topic": "Angle bisector",
            "text": "Use compasses and a straight edge to construct the line that bisects the angle at P.\nLeave all your construction circles on the page.", "board": PLAIN,
            "given": [_line(v, e1), _line(v, e2), _point(*v, "P")],
            "model": [_circle(v, 3), _circle((v[0] + 3, v[1]), 3), _circle((v[0] + 3 * math.cos(math.radians(deg)), v[1] + 3 * math.sin(math.radians(deg))), 3),
                      _line(v, (v[0] + 9 * math.cos(half), v[1] + 9 * math.sin(half)))],
            "scheme": ["A construction circle centred on P", "A line from P that halves the angle (within 2°)"],
            "check": {"kind": "bisector", "at": list(v), "deg": deg / 2}}


def triangle(rng):
    c, b, a = rng.choice([(7, 6, 5), (8, 6, 5), (7, 5, 4), (8, 7, 5), (6, 5, 4)])
    p, q = (8 - c / 2, 3), (8 + c / 2, 3)
    x = (b * b - a * a + c * c) / (2 * c)
    top = (p[0] + x, 3 + math.sqrt(b * b - x * x))
    return {"strand": "Geometry and Measure", "marks": 2, "topic": "Constructing triangles",
            "text": f"AB is {c} cm long. Use compasses to construct triangle ABC with AC = {b} cm and BC = {a} cm, above AB.\nLeave all your construction circles on the page.", "board": PLAIN,
            "given": [_line(p, q), _point(*p, "A"), _point(*q, "B")],
            "model": [_circle(p, b), _circle(q, a), _line(p, top), _line(q, top)],
            "scheme": [f"A circle of radius {b} cm centred on A and a circle of radius {a} cm centred on B", "Both sides drawn to where the circles cross"],
            "check": {"kind": "triangle", "a": list(p), "b": list(q), "ra": b, "rb": a, "top": [round(top[0], 3), round(top[1], 3)]}}


MAKERS = [rectangle, reflect, translate, straight_line, angle, perpendicular, bisector, triangle]
MOST = 3            # drawing questions in one paper


def place(slots: list[dict], rng: random.Random) -> list[dict | None]:
    """Gives some slots to drawing questions of the same strand and marks, so the paper's shape does not change.
    Returns one entry per slot: the finished question, or None where the AI writes it."""
    out: list[dict | None] = [None] * len(slots)
    makers = list(MAKERS)
    rng.shuffle(makers)
    used = 0
    for make in makers:
        if used >= MOST:
            break
        q = make(rng)
        free = [i for i, s in enumerate(slots) if out[i] is None and s["strand"] == q["strand"] and s["marks"] == q["marks"]
                and s["level"] in ("Recall", "Use")]
        if not free:
            continue
        i = rng.choice(free)
        slots[i].update(topic=q["topic"], trap="", diagram=False)
        out[i] = {"text": q["text"], "answer": "See the drawing.", "unit": "", "svg": "", "scheme": q["scheme"],
                  "draw": {"board": q["board"], "given": q["given"], "model": q["model"], "check": q["check"]}}
        used += 1
    return out


# ------------------------------------------------------------------ her drawing
def clean(items) -> list[dict]:
    """What the screen sent, with anything that is not a point, line or circle left out."""
    out = []
    for it in (items if isinstance(items, list) else [])[:80]:
        try:
            t, a = it["t"], _pt(float(it["a"][0]), float(it["a"][1]))
            if t == "point":
                row = {"t": t, "a": a}
            elif t == "line":
                row = {"t": t, "a": a, "b": _pt(float(it["b"][0]), float(it["b"][1]))}
            elif t == "circle":
                row = {"t": t, "a": a, "r": round(float(it["r"]), 3)}
            else:
                continue
        except (KeyError, TypeError, ValueError, IndexError):
            continue
        nums = row["a"] + row.get("b", []) + [row.get("r", 0)]
        if all(math.isfinite(n) and abs(n) < 1000 for n in nums):
            out.append(row)
    return out


def _near(p, q, by=NEAR):
    return math.dist(p, q) <= by


def _angle_of(origin, p):
    return math.degrees(math.atan2(p[1] - origin[1], p[0] - origin[0]))


def _off(a, b):
    return abs((a - b + 180) % 360 - 180)


def _rays_from(lines, origin, at_least=1.5):
    for ln in lines:
        for start, end in ((ln["a"], ln["b"]), (ln["b"], ln["a"])):
            if _near(start, origin) and math.dist(start, end) >= at_least:
                yield _angle_of(origin, end)


def mark(q: dict, items: list[dict]) -> tuple[int, str]:
    """(marks earned, what to tell her when some were lost)."""
    check = q["draw"]["check"]
    items = clean(items)
    if not items:
        return 0, "You didn't draw anything for this one."
    lines = [i for i in items if i["t"] == "line"]
    circles = [i for i in items if i["t"] == "circle"]
    kind = check["kind"]
    if kind == "points":
        marked = [i["a"] for i in items if i["t"] == "point"] + [e for ln in lines for e in (ln["a"], ln["b"])]
        want = check["want"]
        right = sum(any(_near(w, m) for m in marked) for w in want)
        if len(want) == 1:
            spots = {tuple(m) for m in marked}
            ok = right == 1 and len(spots) == 1
            return (1, "") if ok else (0, "You marked more than one place, so it isn't clear which is your answer." if right else "That isn't where D goes. Opposite sides of a rectangle are the same length and parallel.")
        extras = {tuple(m) for m in marked if not any(_near(w, m) for w in want)}
        earned = 2 if right == 3 and not extras else 1 if right >= 2 else 0
        return earned, "" if earned == 2 else f"{right} of the 3 corners are in the right place{', but there are extra points as well' if right == 3 else ''}. Move each corner separately and count the squares."
    if kind == "graph":
        best = 0
        for ln in lines:
            (x1, y1), (x2, y2) = ln["a"], ln["b"]
            if abs(x2 - x1) < 2.9 and math.dist(ln["a"], ln["b"]) < 2.9:
                continue
            if abs(x2 - x1) < 1e-6:
                continue
            m = (y2 - y1) / (x2 - x1)
            c = y1 - m * x1
            same_m, same_c = abs(m - check["m"]) < 0.12, abs(c - check["c"]) < NEAR
            best = max(best, 2 if same_m and same_c and abs(x2 - x1) >= 2.9 else 1 if same_m or same_c else 0)
        why = {2: "", 1: "Part of it is right: either the steepness or where it crosses the y-axis. Work out two points from the equation and check both are on your line.",
               0: "This isn't the line. Put x = 0 and then x = 2 into the equation, plot the two points and join them."}
        return best, why[best]
    if kind == "ray":
        ok = any(_off(a, check["deg"]) <= DEGREES for a in _rays_from(lines, check["from"]))
        return (1, "") if ok else (0, f"The line needs to start at A and open {check['deg']}° from AB.")
    if kind == "perpendicular":
        a, b = check["a"], check["b"]
        on_a = [c["r"] for c in circles if _near(c["a"], a)]
        on_b = [c["r"] for c in circles if _near(c["a"], b)]
        arcs = any(abs(ra - rb) <= NEAR and ra > math.dist(a, b) / 2 for ra in on_a for rb in on_b)
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        base = _angle_of(a, b)
        good = False
        for ln in lines:
            d = _angle_of(ln["a"], ln["b"])
            (x1, y1), (x2, y2) = ln["a"], ln["b"]
            length = math.dist(ln["a"], ln["b"])
            if length < 1.5:
                continue
            away = abs((x2 - x1) * (y1 - mid[1]) - (x1 - mid[0]) * (y2 - y1)) / length
            if min(_off(d, base + 90), _off(d, base - 90)) <= DEGREES and away <= NEAR:
                good = True
        earned = int(arcs) + int(good and arcs)
        if earned == 2:
            return 2, ""
        return earned, ("Your circles are right. Now draw the straight line through the two points where they cross." if arcs
                        else "A construction needs the circles: same radius, more than half of AB, one centred on A and one on B. A line drawn by eye earns nothing.")
    if kind == "bisector":
        v = check["at"]
        arc = any(_near(c["a"], v) and c["r"] > 0.5 for c in circles)
        ray = any(_off(a, check["deg"]) <= DEGREES for a in _rays_from(lines, v))
        earned = int(arc) + int(arc and ray)
        if earned == 2:
            return 2, ""
        return earned, ("Your first circle is right. Draw equal circles from the two places it cuts the arms, then join P to where they cross." if arc
                        else "Start with a circle centred on P, so it cuts both arms at the same distance. A line drawn by eye earns nothing.")
    if kind == "triangle":
        a, b, top = check["a"], check["b"], check["top"]
        arcs = (any(_near(c["a"], a) and abs(c["r"] - check["ra"]) <= NEAR for c in circles)
                and any(_near(c["a"], b) and abs(c["r"] - check["rb"]) <= NEAR for c in circles))

        def side(s):
            return any((_near(ln["a"], s) and _near(ln["b"], top, 0.4)) or (_near(ln["b"], s) and _near(ln["a"], top, 0.4)) for ln in lines)
        sides = side(a) and side(b)
        earned = int(arcs) + int(arcs and sides)
        if earned == 2:
            return 2, ""
        return earned, ("Both circles are right. Now join A and B to the point above AB where they cross." if arcs
                        else f"Set the compasses to {check['ra']} cm and draw from A, then to {check['rb']} cm and draw from B. C is where the two circles cross.")
    return 0, ""
