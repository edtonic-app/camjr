/* Construction tools (0.29.0, 0.30.0): ruler, compasses and protractor that can be moved and turned, straight lines,
   arrows, angles of any size, labelled points and shapes drawn in any direction, and a Move tool to drag, turn, flip,
   copy or delete what was drawn. What is drawn joins the notebook's marks, so undo, eraser and saving work as for the pen. */
"use strict";
const Geometry = (() => {
  const $ = (id) => document.getElementById(id);
  const CM = 38, NS = "http://www.w3.org/2000/svg";
  let tool = null, exam = false, drag = null, preview = null, reading = null;
  let ruler = null, prot = null, comp = null;
  let sides = 5;                                    // Polygon tool: 0 = click each corner; otherwise a regular shape dragged from its middle
  let pending = null, sel = null;                   // a shape waiting for its last point; the shape picked with Move
  const R = 150;                                    // the protractor's radius
  const TWO_STEP = ["tri", "rtri", "rect", "angle"];
  const svg = () => $("geo");
  const add = (parent, tag, attrs, text) => { const e = document.createElementNS(NS, tag); Object.entries(attrs || {}).forEach(([k, v]) => e.setAttribute(k, v)); if (text !== undefined) e.textContent = text; parent.appendChild(e); return e; };
  const dist = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
  const polar = (c, r, a) => [c[0] + r * Math.cos(a), c[1] + r * Math.sin(a)];
  const rad = (d) => d * Math.PI / 180;
  const round = (p) => [Math.round(p[0] * 10) / 10, Math.round(p[1] * 10) / 10];
  const at = (e) => { const s = $("sheet"), r = s.getBoundingClientRect(), z = r.width / s.clientWidth || 1; return [(e.clientX - r.left) / z, (e.clientY - r.top) / z]; };

  /* ---------------------------------------------------------------- snapping: ends, centres, points and crossings */
  function cross(a, b, c, d) {
    const x = (b[0] - a[0]) * (d[1] - c[1]) - (b[1] - a[1]) * (d[0] - c[0]);
    if (Math.abs(x) < 1e-9) return null;
    const t = ((c[0] - a[0]) * (d[1] - c[1]) - (c[1] - a[1]) * (d[0] - c[0])) / x, u = ((c[0] - a[0]) * (b[1] - a[1]) - (c[1] - a[1]) * (b[0] - a[0])) / x;
    return t >= -0.001 && t <= 1.001 && u >= -0.001 && u <= 1.001 ? [a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])] : null;
  }
  function snap(p, reach = 11) {
    const marks = Tools.list().filter((m) => m.tool === "geo");
    let best = null, near = reach;
    const offer = (q) => { if (q && dist(p, q) < near) { near = dist(p, q); best = q; } };
    marks.forEach((m) => {
      if (m.k === "arc") offer(m.c);
      if (m.k === "point") offer(m.points[0]);
      else if (m.k !== "arc" || !m.full) { offer(m.points[0]); offer(m.points[m.points.length - 1]); }
      if (m.k === "poly") m.points.forEach(offer);
    });
    if (best) return best;
    // crossings near the pointer only, so a busy page stays quick
    const near_ = [];
    marks.forEach((m, n) => { for (let i = 1; i < m.points.length; i++) { const a = m.points[i - 1], b = m.points[i]; if (segment(p, a, b) < 18) near_.push([n, a, b]); } });
    near_.forEach((s, i) => near_.slice(i + 1).forEach((t) => { if (s[0] !== t[0]) offer(cross(s[1], s[2], t[1], t[2])); }));
    return best || grid(p);
  }
  // squared, dotted and graph paper catch the pointer too
  function grid(p) {
    const paper = Tools.paper();
    if (!paper.kind) return p;
    const step = paper.kind === "graph" ? CM / 5 : CM / 2, reach = paper.kind === "graph" ? 3.9 : 7;
    const o = paper.kind === "axes" ? [paper.ox, paper.oy] : [0, 0];
    const q = [o[0] + Math.round((p[0] - o[0]) / step) * step, o[1] + Math.round((p[1] - o[1]) / step) * step];
    return dist(p, q) <= reach ? q : p;
  }
  function segment(p, a, b) {
    const dx = b[0] - a[0], dy = b[1] - a[1], l = dx * dx + dy * dy;
    const t = l ? Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l)) : 0;
    return dist(p, [a[0] + t * dx, a[1] + t * dy]);
  }

  /* ---------------------------------------------------------------- what gets drawn */
  const mark = (k, points, extra) => Object.assign({ tool: "geo", k, points: points.map(round), width: $("sheet").clientWidth }, extra || {});
  function arcPoints(c, r, a0, a1) { const n = Math.max(2, Math.ceil(Math.abs(a1 - a0) / rad(3))); return Array.from({ length: n + 1 }, (_, i) => polar(c, r, a0 + (a1 - a0) * i / n)); }
  // a regular polygon: dragged from its middle to one corner, so it can be turned as it is drawn
  function regular(c, v, n) {
    const r = dist(c, v), a0 = Math.atan2(v[1] - c[1], v[0] - c[0]);
    const pts = Array.from({ length: n }, (_, i) => polar(c, r, a0 + 2 * Math.PI * i / n));
    return mark("poly", [...pts, pts[0]]);
  }
  function shape(kind, a, b) {
    if (kind === "regular") return regular(a, b, sides);
    if (kind === "circle") return mark("arc", arcPoints(a, dist(a, b), 0, Math.PI * 2), { c: round(a), full: true });
    return mark(kind === "arrow" ? "arrow" : "line", [a, b]);
  }
  // triangles, rectangles and angles: the first drag gives one side in any direction, the next click finishes
  function finish(step, p) {
    const [a, b] = [step.a, step.b], len = dist(a, b), u = [(b[0] - a[0]) / len, (b[1] - a[1]) / len], n = [-u[1], u[0]];
    if (step.kind === "tri") { const c = snap(p); return mark("poly", [a, b, c, a]); }
    if (step.kind === "angle") {
      const base = Math.atan2(b[1] - a[1], b[0] - a[0]);
      let turn = Math.atan2(p[1] - a[1], p[0] - a[0]) - base;
      while (turn > Math.PI) turn -= 2 * Math.PI;
      while (turn < -Math.PI) turn += 2 * Math.PI;
      const deg = Math.round(turn * 180 / Math.PI);
      return mark("angle", [b, a, polar(a, len, base + rad(deg))]);
    }
    const q = snap(p), h = (q[0] - a[0]) * n[0] + (q[1] - a[1]) * n[1], up = (v) => [v[0] + n[0] * h, v[1] + n[1] * h];
    if (step.kind === "rtri") return mark("poly", [a, b, up(a), a], { right: [0] });
    return mark("poly", [a, b, up(b), up(a), a], { right: [0, 1, 2, 3] });
  }
  // the angle at v between the ways to a and to b, in degrees
  function between(a, v, b) {
    const x = Math.abs(Math.atan2(a[1] - v[1], a[0] - v[0]) - Math.atan2(b[1] - v[1], b[0] - v[0])) * 180 / Math.PI;
    return x > 180 ? 360 - x : x;
  }
  function nextLabel() {
    const used = new Set(Tools.list().filter((m) => m.k === "point").map((m) => m.label));
    for (let n = 0; n < 200; n++) { const s = String.fromCharCode(65 + (n % 26)) + (n >= 26 ? Math.floor(n / 26) : ""); if (!used.has(s)) return s; }
    return "P";
  }

  /* ---------------------------------------------------------------- the instruments on screen */
  const middle = () => { const s = $("scroll"); return [$("sheet").clientWidth / 2, s.scrollTop + s.clientHeight / 2]; };
  function render() {
    const g = svg(); if (!g) return;
    g.textContent = "";
    g.setAttribute("width", $("sheet").clientWidth); g.setAttribute("height", $("sheet").clientHeight);
    if (preview) {
      add(g, "polyline", { class: "g-preview", points: preview.points.map((p) => p.join(",")).join(" ") });
      const a = preview.points[0], b = preview.points[preview.points.length - 1];
      if (preview.k === "line" || preview.k === "arrow") add(g, "text", { class: "g-read", x: (a[0] + b[0]) / 2 + 8, y: (a[1] + b[1]) / 2 - 8 }, (dist(a, b) / CM).toFixed(1) + " cm");
      if (preview.k === "angle") add(g, "text", { class: "g-read big", x: b[0] + 10, y: b[1] - 8 }, Math.round(between(a, preview.points[1], b)) + "°");
    }
    if (pending) {
      const last = pending.pts ? pending.pts[pending.pts.length - 1] : pending.b;
      const words = pending.pts ? "Click the next corner. Click the first corner to finish." : pending.kind === "angle" ? "Now click to set the size of the angle" : "Now click where the last corner should be";
      if (!preview) add(g, "polyline", { class: "g-preview", points: (pending.pts || [pending.a, pending.b]).map((p) => p.join(",")).join(" ") });
      add(g, "text", { class: "g-read", x: Math.max(8, Math.min(last[0] + 10, $("sheet").clientWidth - 330)), y: last[1] + 22 }, words);
    }
    if (tool === "move" && sel && Tools.list().includes(sel)) selection(g);
    if (tool === "ruler" && ruler) {
      const t = add(g, "g", { transform: `translate(${ruler.x} ${ruler.y}) rotate(${ruler.a})` });
      add(t, "rect", { class: "g-body", "data-grab": "ruler", x: 0, y: 0, width: ruler.len, height: 46, rx: 4 });
      for (let i = 0; i <= ruler.len / CM * 10; i++) {
        const x = i * CM / 10; if (x > ruler.len - 2) break;
        add(t, "line", { class: "g-tick", x1: x, y1: 0, x2: x, y2: i % 10 === 0 ? 14 : i % 5 === 0 ? 10 : 6 });
        if (i % 10 === 0) add(t, "text", { class: "g-num", x: x + 2, y: 26 }, i / 10);
      }
      add(t, "circle", { class: "g-knob", "data-grab": "ruler-turn", cx: ruler.len - 14, cy: 33, r: 9, "aria-label": "Turn the ruler" });
    }
    if (tool === "protractor" && prot) {
      const t = add(g, "g", { transform: `translate(${prot.x} ${prot.y}) rotate(${prot.a})` });
      add(t, "path", { class: "g-body", "data-grab": "prot", d: `M ${-R} 0 A ${R} ${R} 0 0 1 ${R} 0 Z` });
      for (let d = 0; d <= 180; d += 1) {
        const o = polar([0, 0], R, -rad(d)), i = polar([0, 0], R - (d % 10 === 0 ? 14 : d % 5 === 0 ? 10 : 5), -rad(d));
        add(t, "line", { class: "g-tick", x1: o[0], y1: o[1], x2: i[0], y2: i[1] });
        if (d % 10 === 0) {
          const n = polar([0, 0], R - 25, -rad(d)), m = polar([0, 0], R - 41, -rad(d));
          add(t, "text", { class: "g-num mid", x: n[0], y: n[1] + 3 }, d);
          add(t, "text", { class: "g-num mid inner", x: m[0], y: m[1] + 3 }, 180 - d);
        }
      }
      add(t, "line", { class: "g-tick", x1: -R, y1: 0, x2: R, y2: 0 });
      add(t, "circle", { class: "g-centre", cx: 0, cy: 0, r: 4 });
      add(t, "text", { class: "g-num mid", x: 0, y: -52 }, "Click a number to draw that angle");
      add(t, "circle", { class: "g-knob", "data-grab": "prot-turn", cx: R + 16, cy: 0, r: 9, "aria-label": "Turn the protractor" });
      if (reading) add(g, "text", { class: "g-read big", x: reading.x, y: reading.y }, reading.text);
    }
    if (tool === "compass" && comp) {
      const c = [comp.x, comp.y], tip = polar(c, comp.r, comp.ang), knob = polar(c, comp.r / 2, comp.ang);
      const lift = Math.max(70, comp.r * 0.55), top = [(c[0] + tip[0]) / 2, Math.min(c[1], tip[1]) - lift];
      add(g, "line", { class: "g-leg", x1: top[0], y1: top[1], x2: c[0], y2: c[1] });
      add(g, "line", { class: "g-leg", x1: top[0], y1: top[1], x2: tip[0], y2: tip[1] });
      add(g, "line", { class: "g-spread", x1: c[0], y1: c[1], x2: tip[0], y2: tip[1] });
      add(g, "circle", { class: "g-hinge", cx: top[0], cy: top[1], r: 9 });
      add(g, "circle", { class: "g-needle", "data-grab": "needle", cx: c[0], cy: c[1], r: 9, "aria-label": "Needle: drag to move" });
      add(g, "circle", { class: "g-knob", "data-grab": "radius", cx: knob[0], cy: knob[1], r: 8, "aria-label": "Drag to set the width" });
      add(g, "circle", { class: "g-pencil", "data-grab": "pencil", cx: tip[0], cy: tip[1], r: 11, "aria-label": "Pencil: drag round to draw" });
      add(g, "text", { class: "g-read", x: top[0] + 14, y: top[1] }, (comp.r / CM).toFixed(1) + " cm");
    }
  }

  /* ---------------------------------------------------------------- Move: pick, drag, turn, flip, copy, delete */
  const ink = (m) => m.tool === "pen" || m.tool === "high";           // pen and highlighter strokes move like drawn shapes (0.32.4)
  const corners = (m) => (m.k === "poly" ? m.points.slice(0, -1) : m.k === "arc" || ink(m) ? [] : m.points);
  const bounds = (m) => { const x = m.points.map((q) => q[0]), y = m.points.map((q) => q[1]); return [Math.min(...x), Math.min(...y), Math.max(...x), Math.max(...y)]; };
  function pick(p) {
    Tools.list().filter(ink).forEach(Tools.flat);
    return [...Tools.list()].reverse().find((m) => (m.tool === "geo" || ink(m)) && m.points &&
      (m.points.length === 1 ? dist(p, m.points[0]) < 14 : m.points.some((q, i) => i && segment(p, m.points[i - 1], q) < (m.tool === "high" ? 14 : 10)))) || null;
  }
  // a small square on the picked shape that is dragged to zoom or skew it
  function grip(g, grab, x, y, words) {
    const h = add(g, "rect", { class: "g-grip", "data-grab": grab, x: x - 6, y: y - 6, width: 12, height: 12, rx: 2, "aria-label": words });
    add(h, "title", {}, words);
  }
  function selection(g) {
    const [x0, y0, x1, y1] = bounds(sel);
    add(g, "rect", { class: "g-box", x: x0 - 8, y: y0 - 8, width: x1 - x0 + 16, height: y1 - y0 + 16 });
    if (sel.k !== "point") {
      add(g, "line", { class: "g-spread", x1: (x0 + x1) / 2, y1: y0 - 8, x2: (x0 + x1) / 2, y2: y0 - 28 });
      add(g, "circle", { class: "g-knob", "data-grab": "sel-turn", cx: (x0 + x1) / 2, cy: y0 - 30, r: 8, "aria-label": "Drag to turn" });
      corners(sel).forEach((q, i) => add(g, "circle", { class: "g-needle", "data-grab": "corner", "data-i": i, cx: q[0], cy: q[1], r: 6, "aria-label": "Drag this corner" }));
      grip(g, "sel-zoom", x1 + 8, y1 + 8, "Drag to zoom in or out");
      grip(g, "sel-skewv", x1 + 8, (y0 + y1) / 2, "Drag up or down to skew");
      grip(g, "sel-skewh", (x0 + x1) / 2, y1 + 8, "Drag left or right to skew");
    }
    // sizes of the picked shape, except in exam mode
    if (!exam && (sel.k === "poly" || sel.k === "line" || sel.k === "arrow" || sel.k === "angle")) {
      for (let i = 1; i < sel.points.length; i++) {
        const a = sel.points[i - 1], b = sel.points[i];
        add(g, "text", { class: "g-read", x: (a[0] + b[0]) / 2 + 6, y: (a[1] + b[1]) / 2 - 6 }, (dist(a, b) / CM).toFixed(1) + " cm");
      }
      if (sel.k === "poly") { const c = corners(sel); c.forEach((q, i) => add(g, "text", { class: "g-read inner", x: q[0] + 8, y: q[1] + 18 }, Math.round(between(c[(i + c.length - 1) % c.length], q, c[(i + 1) % c.length])) + "°")); }
    }
    const names = sel.k === "point" ? ["Copy", "Delete"] : exam ? ["Delete"] : ["Copy", "Flip across", "Flip up", "Delete"];
    const wide = names.reduce((w, t) => w + t.length * 7 + 22, 0);
    let x = Math.max(4, Math.min((x0 + x1) / 2 - wide / 2, $("sheet").clientWidth - wide - 4));
    names.forEach((t) => {
      const w = t.length * 7 + 18;
      add(g, "rect", { class: "g-act", "data-grab": "act", "data-act": t, x, y: y1 + 24, width: w, height: 26, rx: 6 });
      add(g, "text", { class: "g-act-text", x: x + w / 2, y: y1 + 41 }, t);
      x += w + 4;
    });
  }
  const each = (m, f) => { m.points = m.points.map((q) => round(f(q))); if (m.c) m.c = round(f(m.c)); };
  function act(name) {
    if (!sel) return;
    Tools.begin();
    const [x0, y0, x1, y1] = bounds(sel), cx = (x0 + x1) / 2, cy = (y0 + y1) / 2;
    if (name === "Delete") { Tools.remove(sel); sel = null; }
    else if (name === "Copy") {
      const copy = JSON.parse(JSON.stringify(sel));
      each(copy, (q) => [q[0] + CM, q[1] + CM]);
      if (copy.k === "point") copy.label = nextLabel();
      Tools.list().push(copy); sel = copy;
    } else each(sel, (q) => (name === "Flip across" ? [2 * cx - q[0], q[1]] : [q[0], 2 * cy - q[1]]));
    Tools.commit();
  }
  function keyboard(e) {
    if (e.key === "Escape" && pending) { pending = preview = null; render(); return; }
    if (e.key === "Enter" && pending && pending.pts) { e.preventDefault(); closeShape(); return; }
    const a = document.activeElement;
    if (tool !== "move" || !sel || (a && (a.isContentEditable || /INPUT|SELECT|TEXTAREA/.test(a.tagName)))) return;
    if (e.key === "Delete" || e.key === "Backspace") { e.preventDefault(); act("Delete"); }
  }
  function closeShape() {
    const pts = pending.pts;
    pending = preview = null;
    if (pts.length > 2) Tools.add(mark("poly", [...pts, pts[0]])); else render();
  }

  /* ---------------------------------------------------------------- the pointer */
  // a line begun close to the ruler's edge runs along it
  function onRuler(p) {
    if (!ruler) return null;
    const a = rad(ruler.a), u = [Math.cos(a), Math.sin(a)], d = [p[0] - ruler.x, p[1] - ruler.y];
    const along = d[0] * u[0] + d[1] * u[1], off = -d[0] * u[1] + d[1] * u[0];
    if (along < -10 || along > ruler.len + 10 || off > 6 || off < -16) return null;
    const t = Math.max(0, Math.min(ruler.len, along));
    return [ruler.x + u[0] * t, ruler.y + u[1] * t];
  }
  function down(e) {
    if (!tool || (e.pointerType === "mouse" && e.button !== 0)) return;
    e.preventDefault(); e.stopPropagation();
    svg().setPointerCapture(e.pointerId);
    const p = at(e), grab = e.target.dataset && e.target.dataset.grab;
    reading = null;
    if (tool === "move") {
      if (document.activeElement && document.activeElement.blur) document.activeElement.blur();
      if (grab === "act") { act(e.target.dataset.act); return; }
      if (grab === "sel-turn") { const [x0, y0, x1, y1] = bounds(sel), c = [(x0 + x1) / 2, (y0 + y1) / 2]; drag = { kind: "sel-turn", c, from: Math.atan2(p[1] - c[1], p[0] - c[0]), was: JSON.stringify(sel) }; }
      else if (grab === "corner") drag = { kind: "corner", i: Number(e.target.dataset.i) };
      else if (grab === "sel-zoom" || grab === "sel-skewv" || grab === "sel-skewh") drag = { kind: grab, from: p, box: bounds(sel), was: JSON.stringify(sel) };
      else { sel = pick(p); if (sel) drag = { kind: "sel", from: p, was: JSON.stringify(sel) }; }
    } else if (tool === "polygon" && sides > 2) {
      drag = { kind: "shape", from: snap(p), shape: "regular" };
    } else if (tool === "polygon") {
      const q = snap(p);
      if (!pending) pending = { kind: "polygon", pts: [q] };
      else if (pending.pts.length > 2 && dist(q, pending.pts[0]) < 12) { closeShape(); return; }
      else if (dist(q, pending.pts[pending.pts.length - 1]) > 4) pending.pts.push(q);
      else if (e.detail > 1) { closeShape(); return; }
    } else if (pending && TWO_STEP.includes(tool)) {
      drag = { kind: "third" }; preview = finish(pending, p);
    } else if (tool === "ruler") {
      const edge = onRuler(p);
      if (grab === "ruler-turn") drag = { kind: "ruler-turn" };
      else if (edge) drag = { kind: "edge", from: snap(edge) };
      else if (grab === "ruler") drag = { kind: "ruler", dx: p[0] - ruler.x, dy: p[1] - ruler.y };
      else drag = { kind: "shape", from: snap(p), shape: "line" };
    } else if (tool === "protractor") {
      if (grab === "prot-turn") drag = { kind: "prot-turn" };
      else if (grab === "prot" && dist(p, [prot.x, prot.y]) > 30) drag = { kind: "prot", dx: p[0] - prot.x, dy: p[1] - prot.y };
      else if (dist(p, [prot.x, prot.y]) <= 30) drag = { kind: "arm", from: [prot.x, prot.y] };
      else drag = { kind: "shape", from: snap(p), shape: "line" };
    } else if (tool === "compass") {
      if (grab === "pencil") { drag = { kind: "arc", a0: comp.ang, a1: comp.ang }; }
      else if (grab === "radius") drag = { kind: "radius" };
      else if (grab === "needle") drag = { kind: "needle" };
      else { const q = snap(p); comp.x = q[0]; comp.y = q[1]; drag = { kind: "needle" }; }
    } else if (tool === "point") {
      Tools.add(mark("point", [snap(p)], { label: nextLabel() }));
      return;
    } else drag = { kind: "shape", from: snap(p), shape: tool };
    if (drag && (drag.kind === "prot")) drag.at = p;
    render();
  }
  function move(e) {
    const p = at(e);
    if (pending && (!drag || drag.kind === "third")) {
      preview = pending.pts ? mark("line", [...pending.pts, snap(p)]) : finish(pending, p);
      render(); return;
    }
    if (!drag) return;
    if (drag.kind === "sel" || drag.kind === "sel-turn" || drag.kind === "corner" || /^sel-(zoom|skew)/.test(drag.kind)) {
      if (!drag.begun) { Tools.begin(); drag.begun = true; }
      if (drag.kind === "corner") {
        const q = round(snap(p, 8));
        sel.points[drag.i] = q;
        if (sel.k === "poly" && drag.i === 0) sel.points[sel.points.length - 1] = q;
      } else {
        const was = JSON.parse(drag.was);
        sel.points = was.points; if (was.c) sel.c = was.c;
        if (drag.kind === "sel-zoom") {
          const [x0, y0] = drag.box, a = [drag.from[0] - x0, drag.from[1] - y0], l = a[0] * a[0] + a[1] * a[1] || 1;
          const f = Math.max(0.2, Math.min(6, ((p[0] - x0) * a[0] + (p[1] - y0) * a[1]) / l));
          each(sel, (q) => [x0 + (q[0] - x0) * f, y0 + (q[1] - y0) * f]);
        } else if (drag.kind === "sel-skewv") {
          const [x0, y0, x1, y1] = drag.box, cx = (x0 + x1) / 2, k = Math.max(-3, Math.min(3, (p[1] - drag.from[1]) / Math.max(24, (x1 - x0) / 2)));
          each(sel, (q) => [q[0], q[1] + k * (q[0] - cx)]);
        } else if (drag.kind === "sel-skewh") {
          const [x0, y0, x1, y1] = drag.box, cy = (y0 + y1) / 2, k = Math.max(-3, Math.min(3, (p[0] - drag.from[0]) / Math.max(24, (y1 - y0) / 2)));
          each(sel, (q) => [q[0] + k * (q[1] - cy), q[1]]);
        } else if (drag.kind === "sel") {
          const d = [p[0] - drag.from[0], p[1] - drag.from[1]], first = [was.points[0][0] + d[0], was.points[0][1] + d[1]], on = grid(first);
          each(sel, (q) => [q[0] + d[0] + on[0] - first[0], q[1] + d[1] + on[1] - first[1]]);
        } else {
          const turn = rad(Math.round((Math.atan2(p[1] - drag.c[1], p[0] - drag.c[0]) - drag.from) * 180 / Math.PI / 5) * 5), c = Math.cos(turn), n = Math.sin(turn);
          each(sel, (q) => [drag.c[0] + (q[0] - drag.c[0]) * c - (q[1] - drag.c[1]) * n, drag.c[1] + (q[0] - drag.c[0]) * n + (q[1] - drag.c[1]) * c]);
        }
      }
      Tools.redraw(); return;
    }
    if (drag.kind === "shape" || drag.kind === "edge") {
      const to = drag.kind === "edge" ? (() => { const a = rad(ruler.a), t = Math.max(0, Math.min(ruler.len, (p[0] - ruler.x) * Math.cos(a) + (p[1] - ruler.y) * Math.sin(a))); return [ruler.x + Math.cos(a) * t, ruler.y + Math.sin(a) * t]; })() : snap(p);
      drag.to = to;
      preview = shape(TWO_STEP.includes(drag.shape) ? "line" : drag.shape || "line", drag.from, to);
    } else if (drag.kind === "ruler") { const q = snap([p[0] - drag.dx, p[1] - drag.dy], 8); ruler.x = q[0]; ruler.y = q[1]; }
    else if (drag.kind === "ruler-turn") {
      let a = Math.atan2(p[1] - ruler.y, p[0] - ruler.x) * 180 / Math.PI;
      // turning settles on a nearby marked point, so the edge can be laid through two points
      Tools.list().filter((m) => m.tool === "geo").forEach((m) => [m.points[0], m.points[m.points.length - 1]].forEach((q) => {
        if (dist(q, [ruler.x, ruler.y]) > 20) { const b = Math.atan2(q[1] - ruler.y, q[0] - ruler.x) * 180 / Math.PI; if (Math.abs(b - a) < 1.5) a = b; } }));
      ruler.a = a;
    } else if (drag.kind === "prot") { const q = snap([p[0] - drag.dx, p[1] - drag.dy], 9); prot.x = q[0]; prot.y = q[1]; }
    else if (drag.kind === "prot-turn") { let a = Math.atan2(p[1] - prot.y, p[0] - prot.x) * 180 / Math.PI; Tools.list().filter((m) => m.k === "line").forEach((m) => { const b = Math.atan2(m.points[1][1] - m.points[0][1], m.points[1][0] - m.points[0][0]) * 180 / Math.PI; [b, b + 180, b - 180].forEach((c) => { if (Math.abs(c - a) < 2) a = c; }); }); prot.a = a; }
    else if (drag.kind === "arm") {
      preview = shape("line", drag.from, p);
      let d = (prot.a - Math.atan2(p[1] - prot.y, p[0] - prot.x) * 180 / Math.PI) % 360;
      if (d < 0) d += 360;
      if (d > 180) d = 360 - d;
      reading = { x: p[0] + 10, y: p[1] - 12, text: Math.round(d) + "°" };
    } else if (drag.kind === "needle") { const q = snap(p); comp.x = q[0]; comp.y = q[1]; }
    else if (drag.kind === "radius") { const q = snap(p, 9); comp.ang = Math.atan2(q[1] - comp.y, q[0] - comp.x); comp.r = Math.max(12, dist(q, [comp.x, comp.y]) * (q === p ? 2 : 1)); }
    else if (drag.kind === "arc") {
      let a = Math.atan2(p[1] - comp.y, p[0] - comp.x);
      while (a - drag.a1 > Math.PI) a -= 2 * Math.PI;
      while (drag.a1 - a > Math.PI) a += 2 * Math.PI;
      a = Math.max(drag.a0 - 2 * Math.PI, Math.min(drag.a0 + 2 * Math.PI, a));
      drag.a1 = a; comp.ang = a;
      preview = mark("arc", arcPoints([comp.x, comp.y], comp.r, drag.a0, a), { c: round([comp.x, comp.y]), full: Math.abs(a - drag.a0) > 6.2 });
    }
    render();
  }
  function up(e) {
    if (!drag) return;
    const d = drag, made = preview;
    drag = null; preview = null;
    if (d.begun) { Tools.commit(); return; }
    if (d.kind === "third") { pending = null; if (made && made.points.some((q) => dist(q, made.points[0]) > 6)) Tools.add(made); else render(); return; }
    // a click (not a drag) on the protractor's scale draws that angle from its centre
    if (d.kind === "prot" && e && e.type === "pointerup" && dist(at(e), d.at) < 4) { ray(at(e)); return; }
    if (d.kind === "shape" && TWO_STEP.includes(d.shape)) {
      if (d.to && dist(d.from, d.to) > 8) pending = { kind: d.shape, a: d.from, b: d.to };
      render(); return;
    }
    if (made && (d.kind === "arc" ? Math.abs(d.a1 - d.a0) > 0.04 : dist(made.points[0], made.points[made.points.length - 1]) > 6 || made.k === "arc" || made.k === "poly")) {
      const size = Math.max(...made.points.map((q) => dist(q, made.points[0])));
      if (size > 4) { Tools.add(made); return; }
    }
    render();
  }
  function ray(p) {
    const from = [prot.x, prot.y], d = dist(p, from);
    if (d < R - 48 || d > R + 10) { render(); return; }
    let a = (prot.a - Math.atan2(p[1] - prot.y, p[0] - prot.x) * 180 / Math.PI) % 360;
    if (a < 0) a += 360;
    if (a > 180) { render(); return; }
    const deg = Math.round(a), tip = polar(from, R + 45, rad(prot.a - deg));
    reading = { x: tip[0] + 6, y: tip[1] - 4, text: deg + "°" };
    Tools.add(mark("line", [from, tip]));
  }

  function choose(next) {
    tool = tool === next ? null : next;
    const m = middle();
    if (tool === "ruler" && !ruler) ruler = { x: m[0] - 6 * CM, y: m[1] + 20, a: 0, len: 12 * CM };
    if (tool === "protractor" && !prot) prot = { x: m[0], y: m[1] + 40, a: 0 };
    if (tool === "compass" && !comp) comp = { x: m[0] - 60, y: m[1], r: 3 * CM, ang: 0 };
    if (tool) Tools.release();
    reading = null; pending = preview = null; sel = null;
    pressed(); render();
  }
  function pressed() {
    document.querySelectorAll("[data-geo]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.geo === tool)));
    svg().classList.toggle("on", !!tool);
    placeSides();
  }
  /* the polygon choices hang off the Polygon button itself, so choosing a shape never means looking elsewhere (0.32.4) */
  const SIDES = [[0, "Click your own corners", "wide"], [3, "Triangle"], [5, "Pentagon"], [6, "Hexagon"], [7, "Heptagon"], [8, "Octagon"], [9, "Nonagon"], [10, "Decagon"], [12, "Dodecagon"]];
  function buildSides() {
    const menu = $("sidesMenu");
    SIDES.forEach(([n, name, wide]) => {
      const b = document.createElement("button");
      b.type = "button"; b.setAttribute("role", "menuitemradio"); b.dataset.sides = n; b.textContent = name; if (wide) b.className = wide;
      b.addEventListener("click", () => { sides = n; pending = preview = null; checkSides(); render(); });
      menu.appendChild(b);
    });
    checkSides();
  }
  function checkSides() { $("sidesMenu").querySelectorAll("[data-sides]").forEach((b) => b.setAttribute("aria-checked", String(Number(b.dataset.sides) === sides))); }
  function placeSides() {
    const menu = $("sidesMenu"), on = tool === "polygon";
    menu.hidden = !on;
    if (!on) return;
    const b = document.querySelector('[data-geo="polygon"]'), room = $("geoTools").parentElement.clientHeight;
    const top = Math.max(0, Math.min(b.offsetTop - 6, room - menu.offsetHeight - 6));
    menu.style.top = top + "px";
    menu.style.setProperty("--arrow", Math.max(8, b.offsetTop + b.offsetHeight / 2 - top - 8) + "px");
    menu.style.left = $("geoTools").offsetWidth + 6 + "px";
  }
  const HIDDEN_IN_EXAM = ["protractor", "angle", "tri", "rtri", "rect", "polygon", "circle"];

  function init() {
    document.querySelectorAll("[data-geo]").forEach((b) => b.addEventListener("click", () => choose(b.dataset.geo)));
    svg().addEventListener("pointerdown", down);
    svg().addEventListener("pointermove", move);
    svg().addEventListener("pointerup", up);
    svg().addEventListener("pointercancel", up);
    svg().addEventListener("click", (e) => e.stopPropagation());
    document.addEventListener("keydown", keyboard);
    $("exam").addEventListener("click", () => {
      exam = !exam;
      $("exam").setAttribute("aria-pressed", String(exam));
      if (exam && HIDDEN_IN_EXAM.includes(tool)) choose(tool);
      document.querySelectorAll("[data-geo]").forEach((b) => b.classList.toggle("exam-off", exam && HIDDEN_IN_EXAM.includes(b.dataset.geo)));
      Tools.redraw();
    });
    $("paper").addEventListener("change", () => Tools.setPaper($("paper").value));
    buildSides();
  }
  return {
    init, render, between,
    release() { if (tool) { tool = null; pending = preview = sel = null; pressed(); render(); } },
    reset() { tool = null; ruler = prot = comp = null; drag = preview = reading = pending = sel = null; pressed(); render(); },
    turnPage() { if (pending || sel) { pending = preview = sel = null; } },
    get exam() { return exam; },
  };
})();
