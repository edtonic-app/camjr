/* The notebook's writing tools (pen, highlighter, typing, eraser) and the calculator (0.23.0).
   Marks belong to a notebook page and are saved with the lesson. Mouse, finger, pen and graphics tablet all arrive as
   pointer events; once a real pen is seen, a finger only scrolls, so a resting hand does not scribble. */
"use strict";
const Tools = (() => {
  const $ = (id) => document.getElementById(id);
  let app = { post() {}, insert() {} };
  let marks = {}, page = "0", tool = null, stroke = null, penSeen = false, finger = false, history = [], future = [], saveTimer = 0;
  const list = () => (marks[page] = marks[page] || []);
  const sheet = () => $("sheet"), canvas = () => $("ink");

  function size() {
    const c = canvas(), s = sheet(), board = $("board");
    const w = s.clientWidth, h = Math.max($("scroll").clientHeight, board.offsetHeight + 160,
      ...list().map((m) => (m.points ? Math.max(...m.points.map((p) => p[1])) : m.y) + 60));
    s.style.height = h + "px";
    const dpr = window.devicePixelRatio || 1;
    c.style.width = w + "px"; c.style.height = h + "px";
    c.width = Math.round(w * dpr); c.height = Math.round(h * dpr);
    c.getContext("2d").setTransform(dpr, 0, 0, dpr, 0, 0);
  }
  function paint(g, m, scale) {
    if (!m.points) return;
    const css = getComputedStyle(document.body);
    if (m.tool === "geo") {                       // drawn with an instrument: never stretched, so circles stay round
      g.lineCap = g.lineJoin = "round";
      g.strokeStyle = g.fillStyle = css.getPropertyValue("--text").trim();
      g.lineWidth = 1.6; g.beginPath();
      if (m.k === "point") {
        const [x, y] = m.points[0];
        g.arc(x, y, 3.5, 0, 7); g.fill();
        g.font = "600 14px " + css.getPropertyValue("--sans"); g.fillText(m.label || "", x + 7, y - 7);
        return;
      }
      m.points.forEach((p, i) => g[i ? "lineTo" : "moveTo"](p[0], p[1]));
      g.stroke();
      if (m.k === "arc") { g.beginPath(); g.arc(m.c[0], m.c[1], 2, 0, 7); g.fill(); }
      return;
    }
    g.lineCap = g.lineJoin = "round";
    g.strokeStyle = css.getPropertyValue(m.tool === "high" ? "--mark" : "--ink").trim();
    const width = m.tool === "high" ? 16 : 1 + 2.6 * (m.pressure || 0.5);
    g.lineWidth = width; g.beginPath();
    m.points.forEach((p, i) => g[i ? "lineTo" : "moveTo"](p[0] * scale, p[1]));
    if (m.points.length === 1) g.lineTo(m.points[0][0] * scale + 0.1, m.points[0][1]);
    g.stroke();
  }
  const scaleOf = (m) => (m.tool === "geo" ? 1 : m.width ? sheet().clientWidth / m.width : 1);     // the window may be wider or narrower now
  function redraw() {
    size();
    const g = canvas().getContext("2d");
    g.clearRect(0, 0, canvas().width, canvas().height);
    list().forEach((m) => paint(g, m, scaleOf(m)));
    const box = $("notes"); box.textContent = "";
    list().filter((m) => m.tool === "type").forEach((m) => box.appendChild(note(m)));
    $("undo").disabled = !history.length;
    $("redo").disabled = !future.length;
    Geometry.render();
    $("clear").disabled = !list().length;
    $("convert").disabled = !list().some((m) => m.tool === "pen");
  }
  function save() {
    clearTimeout(saveTimer);
    saveTimer = setTimeout(() => app.post({ type: "marks", marks }), 600);
  }
  function remember() { history.push(JSON.stringify(list())); if (history.length > 60) history.shift(); future = []; }
  function changed() { redraw(); save(); }

  function note(m) {
    const d = document.createElement("div");
    d.className = "note"; d.textContent = m.text; d.contentEditable = "plaintext-only";
    d.style.left = m.x * scaleOf(m) + "px"; d.style.top = m.y + "px";
    d.addEventListener("input", () => { m.text = d.innerText.slice(0, 500); save(); });
    d.addEventListener("blur", () => { if (!m.text.trim()) { const i = list().indexOf(m); if (i >= 0) { list().splice(i, 1); changed(); } } });
    d.addEventListener("pointerdown", (e) => {
      if (tool === "erase") { e.preventDefault(); remember(); list().splice(list().indexOf(m), 1); changed(); }
      e.stopPropagation();
    });
    return d;
  }
  const at = (e) => { const r = sheet().getBoundingClientRect(), z = r.width / sheet().clientWidth || 1; return [Math.round((e.clientX - r.left) / z), Math.round((e.clientY - r.top) / z)]; };
  // near any part of a line, not only near its stored points
  function touches(m, p) {
    const k = scaleOf(m), q = m.points.map((v) => [v[0] * k, v[1]]);
    if (q.length === 1) return Math.hypot(q[0][0] - p[0], q[0][1] - p[1]) < 12;
    return q.some((b, i) => {
      if (!i) return false;
      const a = q[i - 1], dx = b[0] - a[0], dy = b[1] - a[1], l = dx * dx + dy * dy;
      const t = l ? Math.max(0, Math.min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l)) : 0;
      return Math.hypot(a[0] + t * dx - p[0], a[1] + t * dy - p[1]) < 10;
    });
  }
  function erase(p) {
    const keep = list().filter((m) => !(m.points && touches(m, p)));
    if (keep.length !== list().length) { marks[page] = keep; redraw(); save(); }
  }
  function choose(next) {
    tool = tool === next ? null : next;
    if (tool) Geometry.release();
    pressed();
  }
  function pressed() {
    document.querySelectorAll("[data-tool]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.tool === tool)));
    sheet().classList.toggle("drawing", tool === "pen" || tool === "high" || tool === "erase");
    ["pen", "high", "erase"].forEach((t) => sheet().classList.toggle("use-" + t, tool === t));
    sheet().classList.toggle("typing", tool === "type");
    sheet().classList.toggle("pan", penSeen && !finger);
  }

  function down(e) {
    if (e.pointerType === "pen" && !penSeen) { penSeen = true; sheet().classList.add("pan"); }
    if (e.pointerType === "touch") {
      $("finger").hidden = false;
      if (penSeen && !finger) return;
    }
    if (e.pointerType === "mouse" && e.button !== 0) return;
    e.preventDefault();
    canvas().setPointerCapture(e.pointerId);
    remember();
    const p = at(e);
    if (tool === "erase" || (e.buttons & 32)) { stroke = { erase: true, id: e.pointerId }; erase(p); return; }   // 32: the pen's eraser end
    const pressure = e.pointerType === "pen" && e.pressure ? Math.round(e.pressure * 100) / 100 : 0.5;
    stroke = { id: e.pointerId, m: { tool, points: [p], width: sheet().clientWidth, pressure } };
    list().push(stroke.m);
  }
  function move(e) {
    if (!stroke || e.pointerId !== stroke.id) return;
    const p = at(e);
    if (stroke.erase) { erase(p); return; }
    const s = scaleOf(stroke.m), q = [Math.round(p[0] / s), p[1]], last = stroke.m.points[stroke.m.points.length - 1];
    if (Math.hypot(q[0] - last[0], q[1] - last[1]) < 2) return;
    stroke.m.points.push(q);
    paint(canvas().getContext("2d"), { ...stroke.m, points: [last, q] }, s);
  }
  function up(e) {
    if (!stroke || e.pointerId !== stroke.id) return;
    stroke = null; changed();
  }

  function words(text, problem) {
    $("convert").textContent = "Convert to text";
    if (text) app.insert(text);
    const n = $("voiceNote");
    n.textContent = problem || "Check what was read before you send it.";
    setTimeout(() => { n.textContent = ""; }, 7000);
  }

  /* ---------------------------------------------------------------- calculator */
  let degrees = true, ans = 0;
  function evaluate(source) {
    const src = source.replace(/×/g, "*").replace(/÷/g, "/").replace(/−/g, "-").replace(/\s+/g, "");
    const tokens = src.match(/\d*\.?\d+|a?sin|a?cos|a?tan|ans|√|π|[-+*/^()²]|./g) || [];
    let i = 0;
    const peek = () => tokens[i], take = () => tokens[i++];
    const turn = degrees ? Math.PI / 180 : 1;
    const fn = { sin: (v) => Math.sin(v * turn), cos: (v) => Math.cos(v * turn), tan: (v) => Math.tan(v * turn),
      asin: (v) => Math.asin(v) / turn, acos: (v) => Math.acos(v) / turn, atan: (v) => Math.atan(v) / turn, "√": Math.sqrt };
    function atom() {
      const t = take();
      if (t === undefined) throw new Error("unfinished");
      if (/^\d*\.?\d+$/.test(t)) return Number(t);
      if (t === "π") return Math.PI;
      if (t === "ans") return ans;
      if (t === "(") { const v = sum(); if (peek() === ")") take(); return v; }
      if (fn[t]) return fn[t](power());
      throw new Error("not understood");
    }
    function power() {
      let v = atom();
      while (peek() === "²") { take(); v = v * v; }
      if (peek() === "^") { take(); v = Math.pow(v, signed()); }
      return v;
    }
    function signed() { if (peek() === "-") { take(); return -signed(); } if (peek() === "+") { take(); return signed(); } return power(); }
    function product() {
      let v = signed();
      for (;;) {
        const t = peek();
        if (t === "*") { take(); v *= signed(); }
        else if (t === "/") { take(); v /= signed(); }
        else if (t !== undefined && (t === "(" || t === "π" || t === "ans" || fn[t])) v *= signed();   // 2π, 3√2
        else return v;
      }
    }
    function sum() {
      let v = product();
      while (peek() === "+" || peek() === "-") v = take() === "+" ? v + product() : v - product();
      return v;
    }
    const v = sum();
    if (i < tokens.length || !Number.isFinite(v)) throw new Error("not a number");
    return Math.abs(v) < 1e-12 ? 0 : Number(v.toPrecision(10));
  }
  function equals() {
    const out = $("value");
    if (!$("expr").value.trim()) return;
    try { ans = evaluate($("expr").value); out.textContent = String(ans); }
    catch (e) { out.textContent = "Check the sum"; }
  }
  const KEYS = [["sin", "sin("], ["cos", "cos("], ["tan", "tan("], ["√", "√("], ["x²", "²"],
    ["sin⁻¹", "asin("], ["cos⁻¹", "acos("], ["tan⁻¹", "atan("], ["xʸ", "^"], ["π", "π"],
    ["(", "("], [")", ")"], ["ans", "ans"], ["⌫", null], ["AC", null],
    ["7"], ["8"], ["9"], ["÷"], ["×"], ["4"], ["5"], ["6"], ["+"], ["−"], ["1"], ["2"], ["3"], ["0"], ["."]];
  function key(label, text) {
    const x = $("expr");
    if (label === "AC") { x.value = ""; $("value").textContent = ""; }
    else if (label === "⌫") x.value = x.value.replace(/(asin\(|acos\(|atan\(|sin\(|cos\(|tan\(|√\(|ans|.)$/, "");
    else x.value += text || label;
    x.focus();
  }

  function init(hooks) {
    app = hooks;
    document.querySelectorAll("[data-tool]").forEach((b) => b.addEventListener("click", () => choose(b.dataset.tool)));
    $("finger").addEventListener("click", () => {
      finger = !finger; $("finger").setAttribute("aria-pressed", String(finger)); sheet().classList.toggle("pan", penSeen && !finger);
    });
    $("undo").addEventListener("click", () => { if (history.length) { future.push(JSON.stringify(list())); marks[page] = JSON.parse(history.pop()); changed(); } });
    $("redo").addEventListener("click", () => { if (future.length) { history.push(JSON.stringify(list())); marks[page] = JSON.parse(future.pop()); changed(); } });
    $("clear").addEventListener("click", () => { remember(); marks[page] = []; changed(); });
    $("convert").addEventListener("click", () => {
      const strokes = list().filter((m) => m.tool === "pen").map((m) => m.points.map((p) => [p[0] * scaleOf(m), p[1]]));
      if (!strokes.length) return;
      $("convert").textContent = "Reading…";
      app.post({ type: "ink", strokes });
    });
    canvas().addEventListener("pointerdown", down);
    canvas().addEventListener("pointermove", move);
    canvas().addEventListener("pointerup", up);
    canvas().addEventListener("pointercancel", up);
    sheet().addEventListener("pointerdown", (e) => {
      if (tool !== "type" || e.button !== 0) return;
      e.preventDefault(); remember();
      const p = at(e), m = { tool: "type", x: p[0], y: p[1] - 10, text: "", width: sheet().clientWidth };
      list().push(m);
      const d = note(m); $("notes").appendChild(d); d.focus();
      $("undo").disabled = $("clear").disabled = false;
    });
    new ResizeObserver(() => { if (!stroke && !document.activeElement.classList.contains("note")) redraw(); }).observe($("scroll"));

    KEYS.forEach(([label, text]) => {
      const b = document.createElement("button"); b.textContent = label;
      b.addEventListener("click", () => key(label, text));
      $("keys").appendChild(b);
    });
    const eq = document.createElement("button"); eq.textContent = "="; eq.className = "eq"; eq.addEventListener("click", equals); $("keys").appendChild(eq);
    $("expr").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); equals(); } });
    $("angle").addEventListener("click", () => { degrees = !degrees; $("angle").textContent = degrees ? "DEG" : "RAD"; });
    $("useAns").addEventListener("click", () => { equals(); const v = $("value").textContent; if (/\d/.test(v)) app.insert(v); });
    const toggle = (open) => { $("calc").hidden = !open; $("calcBtn").setAttribute("aria-pressed", String(open)); if (open) $("expr").focus(); };
    $("calcBtn").addEventListener("click", () => toggle($("calc").hidden));
    $("calcClose").addEventListener("click", () => toggle(false));
  }

  return {
    init, redraw, evaluate, list,
    add(m) { remember(); list().push(m); changed(); },
    release() { if (tool) { tool = null; pressed(); } },
    read: words,
    load(saved) { marks = JSON.parse(JSON.stringify(saved || {})); page = "0"; history = []; future = []; Geometry.reset(); redraw(); },
    page(n) { if (String(n) !== page) { page = String(n); history = []; future = []; Geometry.reset(); } redraw(); },
  };
})();
