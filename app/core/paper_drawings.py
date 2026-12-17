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


# ------------------------------------------------------------------ science (0.59.0): plot results, label a diagram
def _plot(rng, strand, topic, story, x, y, xstep, ystep, rows):
    ys = rng.choice(rows)
    pts = [(2 * n, v) for n, v in enumerate(ys)]
    num = lambda v: f"{v:g}"  # noqa: E731
    text = (f"{story}\n\n{x}:  " + "   ".join(num(px * xstep) for px, _ in pts) + f"\n{y}:  " + "   ".join(num(py * ystep) for _, py in pts)
            + "\n\nPlot the results on the grid.")
    return {"strand": strand, "marks": 2, "topic": topic, "text": text,
            "board": {"kind": "graph", "x": [0, 10], "y": [0, 10], "xstep": xstep, "ystep": ystep, "xlabel": x, "ylabel": y},
            "given": [], "model": [_point(px, py) for px, py in pts],
            "scheme": ["All points but one plotted correctly", "Every point plotted correctly"],
            "check": {"kind": "plot", "want": [list(p) for p in pts]}}


def plot_cooling(rng):
    return _plot(rng, "Physics", "Plotting results", "Sara measures the temperature of a cup of water as it cools.", "Time (min)", "Temperature (°C)", 2, 10,
                 [[9, 7, 6, 5, 4.5, 4], [8, 6.5, 5.5, 4.5, 4, 3.5], [10, 8, 6.5, 5.5, 5, 4.5]])


def plot_gas(rng):
    return _plot(rng, "Chemistry", "Plotting results", "Omar measures the volume of gas made when a metal reacts with an acid.", "Time (s)", "Volume of gas (cm³)", 10, 5,
                 [[0, 4, 6.5, 8, 9, 9], [0, 3, 5, 6.5, 7.5, 8], [0, 5, 7.5, 9, 10, 10]])


def plot_growth(rng):
    return _plot(rng, "Biology", "Plotting results", "Lily measures the height of a bean plant as it grows.", "Time (days)", "Height (cm)", 2, 3,
                 [[1, 2, 4, 6, 8, 9], [0.5, 1.5, 3, 5, 6.5, 7.5], [2, 3, 4.5, 6.5, 8.5, 10]])


def _label(rng, strand, topic, text, art, names, others):
    options = names + others
    rng.shuffle(options)
    letters = [chr(65 + n) for n in range(len(names))]
    return {"strand": strand, "marks": 2, "topic": topic, "text": text,
            "board": {"kind": "label", "art": art, "letters": letters, "options": options}, "given": [],
            "model": [{"t": "label", "n": n, "v": v} for n, v in enumerate(names)],
            "scheme": ["At least half of the labels correct", "Every label correct"],
            "check": {"kind": "labels", "want": list(names)}}


def _svg(w, h, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" font-family="sans-serif" '
            f'font-size="18" font-weight="bold" fill="#111">{body}</svg>')


def _tag(letter, x, y, tx, ty):
    return (f'<line x1="{x}" y1="{y}" x2="{tx}" y2="{ty}" stroke="#111" stroke-width="1.5"/><circle cx="{x}" cy="{y}" r="3.5"/>'
            f'<circle cx="{tx}" cy="{ty}" r="15" fill="#fff" stroke="#111"/><text x="{tx}" y="{ty + 6}" text-anchor="middle">{letter}</text>')


def label_cell(rng):
    parts = [("cell wall", 101, 150), ("nucleus", 155, 95), ("vacuole", 270, 165), ("chloroplast", 330, 85)]
    rng.shuffle(parts)
    body = ('<rect x="100" y="40" width="290" height="220" rx="18" fill="#e7f3e2" stroke="#2f6b2f" stroke-width="6"/>'
            '<rect x="112" y="52" width="266" height="196" rx="12" fill="#f4faf1" stroke="#2f6b2f" stroke-width="1.5"/>'
            '<ellipse cx="270" cy="165" rx="90" ry="60" fill="#cfe8f7" stroke="#333"/><circle cx="155" cy="95" r="28" fill="#d9c2e9" stroke="#333"/>'
            '<ellipse cx="330" cy="85" rx="26" ry="13" fill="#4f9d4f"/><ellipse cx="150" cy="215" rx="26" ry="13" fill="#4f9d4f"/>')
    edge = [(35, 60), (35, 240), (465, 60), (465, 240)]
    edge.sort(key=lambda e: e[0])
    order = sorted(parts, key=lambda p: (p[1] > 240, p[2]))
    spots = dict(zip((p[0] for p in order), edge))
    body += "".join(_tag(chr(65 + n), x, y, *spots[name]) for n, (name, x, y) in enumerate(parts))
    return _label(rng, "Biology", "Parts of a plant cell", "The diagram shows a plant cell.\nName the parts labelled A, B, C and D.",
                  _svg(500, 300, body), [p[0] for p in parts], ["mitochondrion", "cell membrane"])


def label_circuit(rng):
    parts = ["cell", "lamp", "open switch", "ammeter"]
    rng.shuffle(parts)
    at = [(250, 60), (410, 160), (250, 260), (90, 160)]
    body = '<rect x="90" y="60" width="320" height="200" fill="none" stroke="#111" stroke-width="2.5"/>'
    for n, (name, (x, y)) in enumerate(zip(parts, at)):
        up = x in (90, 410)
        body += f'<rect x="{x - (14 if up else 42)}" y="{y - (42 if up else 14)}" width="{28 if up else 84}" height="{84 if up else 28}" fill="#fff"/>'
        t = f'<g transform="translate({x} {y}) rotate({90 if up else 0})" stroke="#111" stroke-width="2.5" fill="none">'
        if name == "cell":
            t += '<path d="M-42 0H-7M7 0H42M-7 -26V26"/><path d="M7 -13V13" stroke-width="6"/>'
        elif name == "lamp":
            t += '<path d="M-42 0H-24M24 0H42M-17 -17L17 17M-17 17L17 -17"/><circle r="24"/>'
        elif name == "open switch":
            t += '<path d="M-42 0H-22M22 0H42M-22 0L18 -28"/><circle cx="-22" r="4" fill="#111"/><circle cx="22" r="4" fill="#111"/>'
        else:
            t += '<path d="M-42 0H-24M24 0H42"/><circle r="24"/>'
        body += t + "</g>"
        if name == "ammeter":
            body += f'<text x="{x}" y="{y + 7}" text-anchor="middle">A</text>'
        lx, ly = [(330, 24), (470, 90), (170, 302), (30, 90)][n]
        body += f'<text x="{lx}" y="{ly}" text-anchor="middle" font-size="24" fill="#2b6cb0">{n + 1}</text>'
    q = _label(rng, "Physics", "Circuit symbols", "The diagram shows a circuit.\nName the components numbered 1, 2, 3 and 4.",
               _svg(500, 320, body), parts, ["voltmeter", "buzzer"])
    q["board"]["letters"] = ["1", "2", "3", "4"]
    return q


def label_earth(rng):
    layers = [("crust", 146), ("mantle", 115), ("outer core", 67), ("inner core", 20)]
    rng.shuffle(layers)
    body = ('<circle cx="170" cy="160" r="150" fill="#8a6a45"/><circle cx="170" cy="160" r="142" fill="#e07b39"/>'
            '<circle cx="170" cy="160" r="88" fill="#f2b134"/><circle cx="170" cy="160" r="46" fill="#fbe58a"/>')
    ys = sorted([45, 120, 200, 275])
    body += "".join(_tag(chr(65 + n), round(170 + r * math.cos(a)), round(160 + r * math.sin(a)), 400, ys[n])
                    for n, ((_, r), a) in enumerate(zip(layers, (-0.95, -0.32, 0.32, 0.95))))
    return _label(rng, "Earth and space", "Structure of the Earth", "The diagram shows a slice through the Earth. It is not drawn to scale.\nName the layers labelled A, B, C and D.",
                  _svg(440, 320, body), [x[0] for x in layers], ["atmosphere", "magma chamber"])


def label_states(rng):
    states = ["solid", "liquid", "gas"]
    rng.shuffle(states)
    spots = {"solid": [(28 + 24 * i, 118 + 24 * j) for i in range(5) for j in range(5)],
             "liquid": [(30, 214), (56, 210), (82, 216), (108, 208), (128, 216), (38, 188), (66, 184), (94, 190), (120, 182), (50, 160), (82, 164), (110, 154)],
             "gas": [(35, 60), (110, 90), (60, 150), (125, 195), (30, 205), (95, 35)]}
    body = ""
    for n, s in enumerate(states):
        body += f'<g transform="translate({10 + 175 * n} 10)"><rect width="155" height="232" fill="#fff" stroke="#111" stroke-width="2"/>'
        body += "".join(f'<circle cx="{x}" cy="{y}" r="11" fill="#2b6cb0"/>' for x, y in spots[s])
        body += f'<text x="77" y="275" text-anchor="middle">{chr(65 + n)}</text></g>'
    return _label(rng, "Chemistry", "Particles in solids, liquids and gases", "The diagrams show the particles in a substance in three different states.\nName the state shown in A, B and C.",
                  _svg(535, 300, body), states, ["solution", "mixture"])


SCIENCE_MAKERS = [plot_cooling, plot_gas, plot_growth, label_cell, label_circuit, label_earth, label_states]
MOST = 3            # drawing questions in one paper


def place(slots: list[dict], rng: random.Random, subject: str = "MATH") -> list[dict | None]:
    """Gives some slots to drawing questions of the same strand and marks, so the paper's shape does not change.
    Returns one entry per slot: the finished question, or None where the AI writes it."""
    out: list[dict | None] = [None] * len(slots)
    makers = list({"MATH": MAKERS, "SCI": SCIENCE_MAKERS}.get(subject, []))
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
            t = it["t"]
            a = None if t == "label" else _pt(float(it["a"][0]), float(it["a"][1]))
            if t == "point":
                row = {"t": t, "a": a}
            elif t == "line":
                row = {"t": t, "a": a, "b": _pt(float(it["b"][0]), float(it["b"][1]))}
            elif t == "label":
                if type(it["n"]) is int and 0 <= it["n"] < 12 and isinstance(it["v"], str):
                    out.append({"t": t, "n": it["n"], "v": it["v"][:60]})
                continue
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
    if kind == "labels":
        want = check["want"]
        chosen = {i["n"]: i["v"] for i in items if i["t"] == "label"}
        right = sum(chosen.get(n) == v for n, v in enumerate(want))
        earned = 2 if right == len(want) else 1 if right * 2 >= len(want) else 0
        return earned, "" if earned == 2 else f"{right} of the {len(want)} labels are right. Compare yours with the correct ones below."
    if kind == "plot":
        marked = {tuple(i["a"]) for i in items if i["t"] == "point"}
        want = check["want"]
        right = sum(any(_near(w, m, 0.26) for m in marked) for w in want)
        extra = sum(not any(_near(w, m, 0.26) for w in want) for m in marked)
        earned = 2 if right == len(want) and not extra else 1 if right >= len(want) - 1 and extra <= 1 else 0
        return earned, "" if earned == 2 else f"{right} of the {len(want)} points are in the right place{f', and {extra} should not be there' if extra else ''}. Read along to the value on the bottom axis first, then up to the value on the side."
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
