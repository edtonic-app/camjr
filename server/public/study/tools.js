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
  const CM = 38;
  const paper = () => list().find((m) => m.tool === "paper") || { kind: "" };

  /* English: the text and the questions each scroll by themselves; marks made on one move with it */
  const panes = () => ($("board").classList.contains("two") && !matchMedia("(max-width: 900px)").matches ? [...$("board").children] : []);
  const paneBox = (el) => {
    const s = sheet().getBoundingClientRect(), r = el.getBoundingClientRect(), z = s.width / sheet().clientWidth || 1;
    return { x: (r.left - s.left) / z, y: (r.top - s.top) / z, w: r.width / z, h: r.height / z };
  };
  const paneAt = (x) => { const i = panes().findIndex((el) => { const b = paneBox(el); return x >= b.x && x <= b.x + b.w; }); return i < 0 ? undefined : i; };
  const scrolled = (i) => (i === undefined || !panes()[i] ? 0 : Math.round(panes()[i].scrollTop));
  function inPane(g, m, k) {
    const el = m.pane === undefined ? null : panes()[m.pane];
    if (!el) { paint(g, m, k); return; }
    const b = paneBox(el);
    g.save(); g.beginPath(); g.rect(b.x, b.y, b.w, b.h); g.clip(); g.translate(0, -el.scrollTop); paint(g, m, k); g.restore();
  }
  function ink() {
    const g = canvas().getContext("2d");
    g.clearRect(0, 0, canvas().width, canvas().height);
    list().forEach((m) => inPane(g, m, scaleOf(m)));
  }
  function size() {
    const c = canvas(), s = sheet(), board = $("board");
    const w = s.clientWidth, two = panes().length > 0;
    const h = two ? Math.max($("scroll").clientHeight - pads(), board.offsetHeight) : Math.max($("scroll").clientHeight, board.offsetHeight + 160, ...list().map(bottom));
    s.style.height = h + "px";
    const dpr = window.devicePixelRatio || 1;
    [c, $("grid")].forEach((x) => {
      x.style.width = w + "px"; x.style.height = h + "px";
      x.width = Math.round(w * dpr); x.height = Math.round(h * dpr);
      x.getContext("2d").setTransform(dpr, 0, 0, dpr, 0, 0);
    });
  }
  function bottom(m) {
    if (m.tool === "paper") return m.kind === "axes" ? m.oy + 7 * CM : 0;
    if (m.tool === "table") return m.y + m.cells.length * 34 + 90;
    if (m.tool === "fill") return 0;
    return (m.points ? Math.max(...m.points.map((p) => p[1])) : m.y) + 60;
  }
  /* the paper under the writing: squares, dots, graph paper or a pair of axes */
  function ruled(g, w, h) {
    const m = paper();
    if (!m.kind) return;
    const css = getComputedStyle(document.body), faint = css.getPropertyValue("--line").trim(), firm = css.getPropertyValue("--line2").trim(), ink = css.getPropertyValue("--text").trim();
    const across = (y, colour, width) => { g.strokeStyle = colour; g.lineWidth = width; g.beginPath(); g.moveTo(0, y); g.lineTo(w, y); g.stroke(); };
    const down = (x, colour, width, from) => { g.strokeStyle = colour; g.lineWidth = width; g.beginPath(); g.moveTo(x, from || 0); g.lineTo(x, h); g.stroke(); };
    if (m.kind === "dots") {
      g.fillStyle = firm;
      for (let x = 0; x <= w; x += CM / 2) for (let y = 0; y <= h; y += CM / 2) { g.beginPath(); g.arc(x, y, 1.2, 0, 7); g.fill(); }
      return;
    }
    if (m.kind === "squares" || m.kind === "graph") {
      g.globalAlpha = m.kind === "graph" ? 0.55 : 0.9;      // faint enough to read the question through it
      const step = m.kind === "graph" ? CM / 5 : CM;
      for (let i = 0; i * step <= w; i++) { const big = m.kind === "graph" && i % 5 === 0; down(i * step, big ? firm : faint, big ? 1.2 : 0.6); }
      for (let i = 0; i * step <= h; i++) { const big = m.kind === "graph" && i % 5 === 0; across(i * step, big ? firm : faint, big ? 1.2 : 0.6); }
      g.globalAlpha = 1;
      return;
    }
    // axes: begin below the question, so the writing above stays clear
    const top = Math.max(0, m.oy - 6 * CM);
    for (let x = m.ox % CM; x <= w; x += CM) down(x, faint, 0.8, top);
    for (let y = m.oy - 6 * CM; y <= h; y += CM) if (y >= top) across(y, faint, 0.8);
    across(m.oy, ink, 1.4); down(m.ox, ink, 1.4, top);
    g.fillStyle = ink; g.font = "12px " + css.getPropertyValue("--sans"); g.textAlign = "center";
    for (let x = m.ox % CM; x <= w; x += CM) { const n = Math.round((x - m.ox) / CM); if (n) g.fillText(String(n), x, m.oy + 14); }
    g.textAlign = "right";
    for (let y = top; y <= h; y += CM) { const n = Math.round((m.oy - y) / CM); if (n) g.fillText(String(n), m.ox - 6, y + 4); }
    g.fillText("0", m.ox - 6, m.oy + 14); g.textAlign = "left"; g.fillText("x", w - 12, m.oy - 6); g.fillText("y", m.ox + 8, top + 12);
  }
  function pads() { const c = getComputedStyle($("scroll")); return parseFloat(c.paddingTop) + parseFloat(c.paddingBottom) + 4; }
  function setPaper(kind) {
    remember();
    marks[page] = list().filter((m) => m.tool !== "paper");
    if (kind) {
      const w = sheet().clientWidth, s = $("scroll"), under = $("board").offsetHeight + 6 * CM + 10;
      list().unshift({ tool: "paper", kind, ox: Math.round(w / 2 / CM) * CM, oy: Math.round(Math.max(under, s.scrollTop + s.clientHeight / 2) / CM) * CM });
    }
    changed();
    if (kind === "axes") $("scroll").scrollTop = Math.max(0, paper().oy - $("scroll").clientHeight / 2);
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
      if (m.k === "arrow") {
        const a = m.points[0], b = m.points[1], d = Math.atan2(b[1] - a[1], b[0] - a[0]);
        g.beginPath(); g.moveTo(b[0], b[1]);
        [-0.45, 0.45].forEach((x) => g.lineTo(b[0] - 12 * Math.cos(d + x), b[1] - 12 * Math.sin(d + x)));
        g.closePath(); g.fill();
      }
      if (m.k === "angle") {
        const [a, v, b] = m.points, p = Math.atan2(a[1] - v[1], a[0] - v[0]), q = Math.atan2(b[1] - v[1], b[0] - v[0]);
        let turn = q - p;
        while (turn > Math.PI) turn -= 2 * Math.PI;
        while (turn < -Math.PI) turn += 2 * Math.PI;
        g.beginPath(); g.arc(v[0], v[1], 24, p, p + turn, turn < 0); g.stroke();
        if (!Geometry.exam) {
          g.font = "600 13px " + css.getPropertyValue("--sans"); g.textAlign = "center";
          g.fillText(Math.round(Geometry.between(a, v, b)) + "°", v[0] + 40 * Math.cos(p + turn / 2), v[1] + 40 * Math.sin(p + turn / 2) + 4);
          g.textAlign = "left";
        }
      }
      // the small square at a right angle, for as long as it still is one
      (m.right || []).forEach((i) => {
        const c = m.points.slice(0, -1), v = c[i], a = c[(i + c.length - 1) % c.length], b = c[(i + 1) % c.length];
        if (!v || Math.abs(Geometry.between(a, v, b) - 90) > 0.6) return;
        const to = (t) => { const l = Math.hypot(t[0] - v[0], t[1] - v[1]) || 1; return [(t[0] - v[0]) / l * 10, (t[1] - v[1]) / l * 10]; };
        const s = to(a), t = to(b);
        g.beginPath(); g.moveTo(v[0] + s[0], v[1] + s[1]); g.lineTo(v[0] + s[0] + t[0], v[1] + s[1] + t[1]); g.lineTo(v[0] + t[0], v[1] + t[1]); g.stroke();
      });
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
    ruled($("grid").getContext("2d"), sheet().clientWidth, sheet().clientHeight);
    $("paper").value = paper().kind;
    document.querySelectorAll("[data-paper]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.paper === paper().kind)));
    list().forEach((m) => inPane(g, m, scaleOf(m)));
    panes().forEach((el) => { el.onscroll = ink; });
    const box = $("notes"); box.textContent = "";
    list().filter((m) => m.tool === "type").forEach((m) => box.appendChild(note(m)));
    list().filter((m) => m.tool === "table").forEach((m) => box.appendChild(grid(m)));
    fills();
    $("undo").disabled = !history.length;
    $("redo").disabled = !future.length;
    Geometry.render();
    $("clear").disabled = !list().some((m) => m.tool !== "paper");
    if (app.work) app.work();
    $("convert").disabled = !list().some((m) => m.tool === "pen");
  }
  function save() {
    if (app.work) app.work();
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
  /* a table of the learner's own, for results, tallies and values */
  function grid(m) {
    const d = document.createElement("div"); d.className = "mytable";
    d.style.left = Math.max(4, Math.min(m.x, sheet().clientWidth - 120)) + "px"; d.style.top = m.y + "px";
    const bar = document.createElement("div"); bar.className = "mt-bar";
    const button = (label, title, run) => { const b = document.createElement("button"); b.type = "button"; b.textContent = label; b.title = title; b.setAttribute("aria-label", title); b.addEventListener("click", () => { remember(); run(); changed(); }); bar.appendChild(b); };
    const handle = document.createElement("span"); handle.className = "mt-move"; handle.textContent = "✥ Move"; bar.appendChild(handle);
    button("+ row", "Add a row", () => { if (m.cells.length < 20) m.cells.push(m.cells[0].map(() => "")); });
    button("− row", "Remove the last row", () => { if (m.cells.length > 1) m.cells.pop(); });
    button("+ column", "Add a column", () => { if (m.cells[0].length < 8) m.cells.forEach((r) => r.push("")); });
    button("− column", "Remove the last column", () => { if (m.cells[0].length > 1) m.cells.forEach((r) => r.pop()); });
    button("Delete", "Delete this table", () => { list().splice(list().indexOf(m), 1); });
    const table = document.createElement("table");
    m.cells.forEach((cells, r) => {
      const tr = document.createElement("tr");
      cells.forEach((text, c) => {
        const td = document.createElement(r ? "td" : "th");
        td.textContent = text; td.contentEditable = "plaintext-only"; td.setAttribute("aria-label", `Row ${r + 1}, column ${c + 1}`);
        td.addEventListener("input", () => { m.cells[r][c] = td.innerText.replace(/\n/g, " ").slice(0, 60); save(); });
        td.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); const next = table.rows[r + 1]; if (next) next.cells[c].focus(); } });
        tr.appendChild(td);
      });
      table.appendChild(tr);
    });
    d.append(bar, table);
    d.addEventListener("pointerdown", (e) => {
      e.stopPropagation();
      if (e.target !== handle) return;
      e.preventDefault(); remember();
      const from = at(e), was = [m.x, m.y];
      handle.setPointerCapture(e.pointerId);
      const slide = (v) => { const p = at(v); m.x = Math.max(0, was[0] + p[0] - from[0]); m.y = Math.max(0, was[1] + p[1] - from[1]); d.style.left = m.x + "px"; d.style.top = m.y + "px"; };
      const drop = () => { handle.removeEventListener("pointermove", slide); handle.removeEventListener("pointerup", drop); changed(); };
      handle.addEventListener("pointermove", slide); handle.addEventListener("pointerup", drop);
    });
    return d;
  }
  function addTable() {
    // below the question and anything already drawn, so it covers nothing
    const s = $("scroll"), used = list().map((m) => (m.points ? Math.max(...m.points.map((p) => p[1])) + 20 : m.tool === "table" ? bottom(m) - 50 : m.tool === "type" ? m.y + 34 : m.kind === "axes" ? m.oy + 6 * CM + 12 : 0));
    const y = Math.round(Math.max($("board").offsetHeight + 12, s.scrollTop + 12, ...used));
    remember(); list().push({ tool: "table", x: 20, y, cells: [["", "", ""], ["", "", ""], ["", "", ""]] }); changed();
    const d = $("notes").querySelector(".mytable:last-of-type");
    if (d) { d.scrollIntoView({ block: "nearest" }); d.querySelector("th").focus(); }
  }
  // empty cells in the tutor's tables can be filled in
  function fills() {
    $("board").querySelectorAll("td[data-fill]").forEach((td) => {
      const m = list().find((x) => x.tool === "fill" && x.key === td.dataset.fill);
      if (document.activeElement !== td) td.textContent = m ? m.text : "";
      td.oninput = () => {
        let found = list().find((x) => x.tool === "fill" && x.key === td.dataset.fill);
        if (!found) { found = { tool: "fill", key: td.dataset.fill, text: "" }; list().push(found); }
        found.text = td.innerText.replace(/\n/g, " ").slice(0, 60); save();
      };
    });
  }
  // is there anything of the learner's on this page?
  const worked = () => list().some((m) => m.tool !== "paper" && (m.tool !== "type" || m.text.trim()) && (m.tool !== "fill" || m.text.trim()) && (m.tool !== "table" || m.cells.some((r) => r.some((c) => c.trim()))));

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
    const keep = list().filter((m) => !(m.points && touches(m, [p[0], p[1] + scrolled(m.pane)])));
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
    const pane = paneAt(p[0]);
    stroke = { id: e.pointerId, m: { tool, pane, points: [[p[0], p[1] + scrolled(pane)]], width: sheet().clientWidth, pressure } };
    list().push(stroke.m);
  }
  function move(e) {
    if (!stroke || e.pointerId !== stroke.id) return;
    const p = at(e);
    if (stroke.erase) { erase(p); return; }
    const s = scaleOf(stroke.m), q = [Math.round(p[0] / s), p[1] + scrolled(stroke.m.pane)], last = stroke.m.points[stroke.m.points.length - 1];
    if (Math.hypot(q[0] - last[0], q[1] - last[1]) < 2) return;
    stroke.m.points.push(q);
    inPane(canvas().getContext("2d"), { ...stroke.m, points: [last, q] }, s);
  }
  function up(e) {
    if (!stroke || e.pointerId !== stroke.id) return;
    stroke = null; changed();
  }

  function words(text, problem) {
    $("convert").textContent = "Convert";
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
    $("clear").addEventListener("click", () => { remember(); marks[page] = list().filter((m) => m.tool === "paper"); changed(); });
    $("addTable").addEventListener("click", addTable);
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
    canvas().addEventListener("wheel", (e) => {                       // with a pen or highlighter picked, the wheel still scrolls
      const el = panes()[paneAt(at(e)[0])];
      if (el) { el.scrollTop += e.deltaY; e.preventDefault(); }
    }, { passive: false });
    new ResizeObserver(() => requestAnimationFrame(() => { if (!stroke && !document.activeElement.classList.contains("note")) redraw(); })).observe($("scroll"));   // next frame, so opening a panel is not reported as an error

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
    init, redraw, evaluate, list, paper, setPaper, worked,
    begin: remember, commit: changed,
    remove(m) { const i = list().indexOf(m); if (i >= 0) list().splice(i, 1); },
    signature: () => JSON.stringify(list().filter((m) => m.tool !== "paper")),
    add(m) { remember(); list().push(m); changed(); },
    release() { if (tool) { tool = null; pressed(); } },
    // a pen or highlighter stroke is kept in the page's own units; Move works in screen units, so bring it across first
    flat(m) { const k = scaleOf(m); if (m.tool !== "geo" && m.points && k !== 1) { m.points = m.points.map((v) => [Math.round(v[0] * k * 10) / 10, v[1]]); m.width = sheet().clientWidth; } },
    read: words,
    load(saved) { marks = JSON.parse(JSON.stringify(saved || {})); page = "0"; history = []; future = []; Geometry.reset(); redraw(); },
    page(n) { if (String(n) !== page) { page = String(n); history = []; future = []; Geometry.reset(); } redraw(); },
  };
})();
