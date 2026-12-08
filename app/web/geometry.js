/* Construction tools (0.29.0): ruler, compasses and protractor that can be moved and turned, straight lines, labelled
   points and shapes. What is drawn joins the notebook's marks, so undo, eraser and saving work as for the pen. */
"use strict";
const Geometry = (() => {
  const $ = (id) => document.getElementById(id);
  const CM = 38, NS = "http://www.w3.org/2000/svg";
  let tool = null, exam = false, drag = null, preview = null, reading = null;
  let ruler = null, prot = null, comp = null;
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
    return best || p;
  }
  function segment(p, a, b) {
    const dx = b[0] - a[0], dy = b[1] - a[1], l = dx * dx + dy * dy;
    const t = l ? Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l)) : 0;
    return dist(p, [a[0] + t * dx, a[1] + t * dy]);
  }

  /* ---------------------------------------------------------------- what gets drawn */
  const mark = (k, points, extra) => Object.assign({ tool: "geo", k, points: points.map(round), width: $("sheet").clientWidth }, extra || {});
  function arcPoints(c, r, a0, a1) { const n = Math.max(2, Math.ceil(Math.abs(a1 - a0) / rad(3))); return Array.from({ length: n + 1 }, (_, i) => polar(c, r, a0 + (a1 - a0) * i / n)); }
  function shape(kind, a, b) {
    if (kind === "line") return mark("line", [a, b]);
    if (kind === "circle") return mark("arc", arcPoints(a, dist(a, b), 0, Math.PI * 2), { c: round(a), full: true });
    let pts;
    if (kind === "tri") pts = [[(a[0] + b[0]) / 2, a[1]], [b[0], b[1]], [a[0], b[1]]];
    else if (kind === "rtri") pts = [a, [a[0], b[1]], b];
    else pts = [a, [b[0], a[1]], b, [a[0], b[1]]];
    return mark("poly", [...pts, pts[0]]);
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
      if (preview.k === "line") add(g, "text", { class: "g-read", x: (a[0] + b[0]) / 2 + 8, y: (a[1] + b[1]) / 2 - 8 }, (dist(a, b) / CM).toFixed(1) + " cm");
    }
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
      const t = add(g, "g", { transform: `translate(${prot.x} ${prot.y}) rotate(${prot.a})` }), R = 150;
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
    if (tool === "ruler") {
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
    render();
  }
  function move(e) {
    if (!drag) return;
    const p = at(e);
    if (drag.kind === "shape" || drag.kind === "edge") {
      const to = drag.kind === "edge" ? (() => { const a = rad(ruler.a), t = Math.max(0, Math.min(ruler.len, (p[0] - ruler.x) * Math.cos(a) + (p[1] - ruler.y) * Math.sin(a))); return [ruler.x + Math.cos(a) * t, ruler.y + Math.sin(a) * t]; })() : snap(p);
      preview = shape(drag.shape || "line", drag.from, to);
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
  function up() {
    if (!drag) return;
    const d = drag, made = preview;
    drag = null; preview = null;
    if (made && (d.kind === "arc" ? Math.abs(d.a1 - d.a0) > 0.04 : dist(made.points[0], made.points[made.points.length - 1]) > 6 || made.k !== "line")) {
      const size = Math.max(...made.points.map((q) => dist(q, made.points[0])));
      if (size > 4) Tools.add(made);
    }
    render();
  }

  function choose(next) {
    tool = tool === next ? null : next;
    const m = middle();
    if (tool === "ruler" && !ruler) ruler = { x: m[0] - 6 * CM, y: m[1] + 20, a: 0, len: 12 * CM };
    if (tool === "protractor" && !prot) prot = { x: m[0], y: m[1] + 40, a: 0 };
    if (tool === "compass" && !comp) comp = { x: m[0] - 60, y: m[1], r: 3 * CM, ang: 0 };
    if (tool) Tools.release();
    reading = null;
    pressed(); render();
  }
  function pressed() {
    document.querySelectorAll("[data-geo]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.geo === tool)));
    svg().classList.toggle("on", !!tool);
  }
  const HIDDEN_IN_EXAM = ["protractor", "tri", "rtri", "rect", "circle"];

  function init() {
    document.querySelectorAll("[data-geo]").forEach((b) => b.addEventListener("click", () => choose(b.dataset.geo)));
    svg().addEventListener("pointerdown", down);
    svg().addEventListener("pointermove", move);
    svg().addEventListener("pointerup", up);
    svg().addEventListener("pointercancel", up);
    svg().addEventListener("click", (e) => e.stopPropagation());
    $("exam").addEventListener("click", () => {
      exam = !exam;
      $("exam").setAttribute("aria-pressed", String(exam));
      if (exam && HIDDEN_IN_EXAM.includes(tool)) choose(tool);
      document.querySelectorAll("[data-geo]").forEach((b) => { b.hidden = exam && HIDDEN_IN_EXAM.includes(b.dataset.geo); });
    });
    $("paper").addEventListener("change", () => { $("sheet").dataset.paper = $("paper").value; });
  }
  return {
    init, render,
    release() { if (tool) { tool = null; pressed(); render(); } },
    reset() { tool = null; ruler = prot = comp = null; drag = preview = reading = null; pressed(); render(); },
  };
})();
