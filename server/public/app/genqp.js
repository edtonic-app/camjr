/* Practice papers, first called Generate QP (0.57.0): a full practice paper, written live. The paper itself lives in app/core/papers.py; this draws it,
   runs the clock and saves what she types. Answers and mark schemes only arrive here once the paper is marked. */
const GenQP = (() => {
  const e = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  // maths as it is written: stacked fractions and raised powers (the same rule as the lesson screen)
  const MATHS = /\^(\([^()]*\)|-?[0-9a-z]+)|(?<![\w\/.])(\([^()\n]+\)|\d+(?:\.\d+)?[a-z]?)\/(\([^()\n]+\)|\d+(?:\.\d+)?[a-z]?|[a-z](?![\w]))(?![\w\/])/g;
  const bare = (s) => (s[0] === "(" && s.endsWith(")") ? s.slice(1, -1) : s);
  const maths = (s) => (P.subject === "ENG" ? e(s) : e(s).replace(MATHS, (all, pow, top, low) => (pow !== undefined ? `<sup>${bare(pow)}</sup>`
    : `<span class="frac" aria-label="${all}"><span>${bare(top)}</span><span>${bare(low)}</span></span>`)));
  const SUBJECTS = ["Maths", "Science", "English"];
  const KEYS = ["²", "³", "√", "π", "×", "÷", "−", "°", "≤", "≥", "≠", "/", "(", ")", "%"];
  const TYPING_FOR = 2000;          // the clock runs again this long after the last key that changed something
  let home = null, pick = { subject: "Maths", paper: "2" }, only = "";      // only: the subject filter on "Your papers"
  let P = null;                     // the paper on screen, as papers.public() gives it
  let page = "home", cur = 0, err = "", lastKey = 0, lastTick = 0, typing = 0, left = 0, timer = null, saveIn = null, sinceSave = 0;
  let hide = false, calc = null, field = null, ask = "", rv = 0, marking = {}, why = {}, handing = false;
  let tool = "line", pen = null, adding = {};          // drawing tool, the stroke in progress, mistakes on their way to Power Up

  const here = () => S.active === "genqp";
  const data = () => ({ work: P.work, ans: P.ans, draw: P.draw, flags: P.flags, at: cur, left: Math.floor(left), typing: Math.round(typing), started: P.started });
  function save() {
    clearTimeout(saveIn); saveIn = null; sinceSave = 0;
    if (P && P.status === "sitting" && !handing) api("qp_keep", { key: P.key, id: P.id, data: data() });
  }
  const soon = () => { if (!saveIn) saveIn = setTimeout(save, 800); };
  const readyCount = () => { let n = 0; for (const q of P.questions) { if (!q) break; n++; } return n; };
  const done = (i) => !!((P.ans[i] || "").trim() || (P.work[i] || "").trim() || (P.draw[i] || []).length);
  const clock = (s) => { s = Math.max(0, Math.ceil(s)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
  const mins = (s) => Math.round(s / 60);

  async function open(force) {
    // The app redraws the open screen when something changes elsewhere. A paper on screen stays where it is.
    if (force !== true && P && page !== "home" && document.querySelector("#page .qp")) return;
    stopClock();
    page = "home"; P = null; err = ""; ask = ""; calc = null;
    home = await api("qp_home");
    draw();
  }
  async function enter(key) {
    const p = await api("qp_get", { key });
    if (!p) return;
    show(p);
  }
  function show(p) {
    P = p; err = p.error || ""; ask = ""; calc = null; handing = false;
    cur = p.at || 0; left = p.left; typing = p.typing || 0; why = {}; marking = {}; adding = {}; pen = null;
    if (p.status === "done") { page = "score"; if (!p.past) autoFile(); }
    else if (p.status === "marking") page = "marking";
    else page = p.started ? "exam" : "build";
    draw();
    if (page === "exam") startClock();
  }
  async function refetch() {
    const key = P && P.key;
    if (!key) return;
    const p = await api("qp_peek", { key });
    if (!p || !P || p.id !== P.id) return;
    if (p.status !== P.status) { stopClock(); show(p); return; }
    const had = P.questions[cur];
    if (p.status === "sitting") { P.questions = p.questions; P.passage = p.passage; }   // what she has typed is newer here than on disk
    else P = p;
    if (page === "exam") { if (!had && P.questions[cur]) draw(); else paintNav(); }
    else if (here()) draw();
  }
  function event(ev) {
    if (ev.job === "blueprints") { if (here() && page === "home") api("qp_home").then((h) => { if (h && page === "home") { home = h; draw(); } }); return; }
    if (!P || ev.key !== P.key) return;
    if (ev.error) err = ev.error;
    if (ev.job === "remark" && ev.finished) marking = {};
    if (ev.job === "power") { if (adding[ev.n] === "asked" && ev.error) toast(ev.error); delete adding[ev.n]; refetch(); return; }
    refetch().then(() => { if (ev.error && here()) draw(); });
  }

  // ------------------------------------------------------------------ the clock
  function startClock() {
    stopClock(); lastTick = Date.now(); lastKey = 0;
    timer = setInterval(tick, 250);
  }
  function stopClock() { clearInterval(timer); timer = null; }
  function tick() {
    const now = Date.now(), dt = Math.min(1, (now - lastTick) / 1000);
    lastTick = now;
    if (!P || P.status !== "sitting" || page !== "exam" || handing) return;
    if (!here() || !document.getElementById("qp-clock")) { save(); stopClock(); return; }   // she left: the clock waits for her
    if (document.hidden || !P.questions[cur] || ask) return paintClock(false);
    if (now - lastKey < TYPING_FOR) { typing += dt; return paintClock(true); }
    left -= dt; sinceSave += dt;
    if (left <= 0) { left = 0; handIn(true); return; }
    if (sinceSave > 10) save();
    paintClock(false);
  }
  function paintClock(paused) {
    const c = document.getElementById("qp-clock");
    if (!c) return;
    const warn = left <= 300;
    c.textContent = hide && !warn ? "Timer hidden" : clock(left);
    c.classList.toggle("warn", warn);
    const s = document.getElementById("qp-clock-note");
    if (s) s.textContent = !P.questions[cur] ? "Clock waiting for this question" : paused ? "Paused while you type" : warn ? "Less than 5 minutes left. It hands in by itself." : "";
  }

  // ------------------------------------------------------------------ actions
  async function generate() {
    const it = chosen();
    if (!it || !it.ready) return;
    const p = await api("qp_start", { key: it.key });
    if (p) show(p);
  }
  function addToPowerUp(i, auto) {
    if (adding[i] || P.questions[i].power) return;
    adding[i] = auto ? "auto" : "asked";
    api("qp_power", { key: P.key, id: P.id, n: i }).then((ok) => { if (!ok) { delete adding[i]; draw(); } });
  }
  // A drawing is marked by code, so a mark lost on one goes to Power Up by itself. Anything the AI marked waits for her to agree.
  function autoFile() {
    P.questions.forEach((q, i) => { if (q.draw && q.awarded < q.marks && !q.power && (P.draw[i] || []).length) addToPowerUp(i, true); });
  }
  async function handIn(timedOut) {
    if (handing) return;
    handing = true; clearTimeout(saveIn); saveIn = null;
    if (page === "exam") { draw(); $("#view").scrollTop = 0; }
    const p = await api("qp_hand_in", { key: P.key, id: P.id, data: data(), timed_out: !!timedOut });
    if (!p) { handing = false; draw(); return; }
    stopClock(); show(p);
  }
  async function retry() {
    err = "";
    const p = await api("qp_get", { key: P.key });
    if (p && P && p.id === P.id && p.status !== P.status) { stopClock(); show(p); } else draw();
  }
  async function discard(key) {
    stopClock();
    await api("qp_discard", { key });
    open(true);
  }
  function go(i) {
    cur = Math.max(0, Math.min(P.questions.length - 1, i));
    field = null; draw(); soon();
  }
  function insert(ch) {
    const el = field && document.contains(field) ? field : document.getElementById("qp-work");
    if (!el) return;
    el.focus();
    el.setRangeText(ch, el.selectionStart, el.selectionEnd, "end");
    el.dispatchEvent(new Event("input", { bubbles: true }));
  }

  // ------------------------------------------------------------------ drawing questions
  const scaleOf = (b) => (b.kind === "grid" ? 34 : b.kind === "graph" ? 42 : 38);
  const padOf = (b) => (b.kind === "graph" ? [64, 16, 16, 58] : [14, 14, 14, 14]);      // left, top, right, bottom
  const toPx = (b, pt) => [(pt[0] - b.x[0]) * scaleOf(b) + padOf(b)[0], (b.y[1] - pt[1]) * scaleOf(b) + padOf(b)[1]];
  function shapes(b, items, cls) {
    const u = scaleOf(b);
    return items.map((it) => {
      const [x, y] = toPx(b, it.a);
      if (it.t === "point") return `<g class="${cls}"><path class="qp-x" d="M${x - 6} ${y - 6}l12 12M${x - 6} ${y + 6}l12 -12"/>${it.label ? `<text x="${x + 8}" y="${y + 20}">${e(it.label)}</text>` : ""}</g>`;
      if (it.t === "circle") return `<g class="${cls}"><circle cx="${x}" cy="${y}" r="${it.r * u}"/></g>`;
      const [x2, y2] = toPx(b, it.b);
      return `<g class="${cls}"><line x1="${x}" y1="${y}" x2="${x2}" y2="${y2}"/></g>`;
    }).join("");
  }
  function paper(b) {
    let out = "";
    if (b.kind === "graph") {
      for (let v = 0; v <= 10; v++) {
        const [x, y0] = toPx(b, [v, 0]), [, y1] = toPx(b, [v, 10]), [x0, y] = toPx(b, [0, v]), [x1] = toPx(b, [10, v]);
        out += `<line class="${v ? "qp-gridline" : "qp-axis"}" x1="${x}" y1="${y0}" x2="${x}" y2="${y1}"/><line class="${v ? "qp-gridline" : "qp-axis"}" x1="${x0}" y1="${y}" x2="${x1}" y2="${y}"/>`;
        if (v % 2 === 0) out += `<text class="qp-tick" x="${x}" y="${y0 + 18}" text-anchor="middle">${v * b.xstep}</text><text class="qp-tick" x="${x0 - 8}" y="${y + 4}" text-anchor="end">${v * b.ystep}</text>`;
      }
      const [mx, by] = toPx(b, [5, 0]), [lx, my] = toPx(b, [0, 5]);
      return out + `<text class="qp-axisname" x="${mx}" y="${by + 46}" text-anchor="middle">${e(b.xlabel)}</text><text class="qp-axisname" transform="translate(${lx - 46} ${my}) rotate(-90)" text-anchor="middle">${e(b.ylabel)}</text>`;
    }
    if (b.kind !== "grid") return "";
    for (let v = b.x[0]; v <= b.x[1]; v++) {
      const [x, y0] = toPx(b, [v, b.y[0]]), [, y1] = toPx(b, [v, b.y[1]]);
      out += `<line class="${v ? "qp-gridline" : "qp-axis"}" x1="${x}" y1="${y0}" x2="${x}" y2="${y1}"/>`;
      if (v) { const [tx, ty] = toPx(b, [v, 0]); out += `<text class="qp-tick" x="${tx}" y="${ty + 13}" text-anchor="middle">${String(v).replace("-", "−")}</text>`; }
    }
    for (let v = b.y[0]; v <= b.y[1]; v++) {
      const [x0, y] = toPx(b, [b.x[0], v]), [x1] = toPx(b, [b.x[1], v]);
      out += `<line class="${v ? "qp-gridline" : "qp-axis"}" x1="${x0}" y1="${y}" x2="${x1}" y2="${y}"/>`;
      if (v) { const [tx, ty] = toPx(b, [0, v]); out += `<text class="qp-tick" x="${tx - 6}" y="${ty + 4}" text-anchor="end">${String(v).replace("-", "−")}</text>`; }
    }
    const [ox, oy] = toPx(b, [b.x[1], 0]), [ax, ay] = toPx(b, [0, b.y[1]]);
    return out + `<text class="qp-tick" x="${ox + 4}" y="${oy - 6}">x</text><text class="qp-tick" x="${ax + 7}" y="${ay + 2}">y</text>`;
  }
  function svgBody(q, mine, model) {
    const b = q.draw.board;
    let live = "";
    if (pen) {
      if (pen.t === "line") {
        const len = Math.hypot(pen.b[0] - pen.a[0], pen.b[1] - pen.a[1]), deg = Math.abs(Math.atan2(pen.b[1] - pen.a[1], pen.b[0] - pen.a[0]) * 180 / Math.PI);
        const [tx, ty] = toPx(b, pen.b);
        live = shapes(b, [pen], "qp-live") + (b.kind === "plain" ? `<text class="qp-read" x="${tx + 10}" y="${ty - 10}">${len.toFixed(1)} cm · ${Math.round(deg)}°</text>` : "");
      } else {
        const [tx, ty] = toPx(b, pen.a);
        live = shapes(b, [pen], "qp-live") + `<text class="qp-read" x="${tx + 10}" y="${ty - 10}">${b.kind === "plain" ? `radius ${pen.r.toFixed(1)} cm` : `radius ${pen.r.toFixed(1)}`}</text>`;
      }
    }
    return paper(b) + shapes(b, q.draw.given, "qp-given") + (model ? shapes(b, model, "qp-model") : "") + shapes(b, mine, "qp-mine") + live;
  }
  function labelHtml(q, i, review) {
    const b = q.draw.board, mine = {};
    for (const it of P.draw[i] || []) if (it.t === "label") mine[it.n] = it.v;
    const img = `<img class="qp-svg qp-art" alt="Diagram for this question" src="data:image/svg+xml;charset=utf-8,${encodeURIComponent(b.art)}">`;
    if (review) {
      const want = {};
      for (const it of q.draw.model || []) want[it.n] = it.v;
      return `${img}<div class="qp-labels">${b.letters.map((l, n) => `<div class="qp-label"><b>${e(l)}</b><span>${e(mine[n] || "(left empty)")}</span>${mine[n] === want[n] ? `<span class="qp-ok">✓</span>` : `<span class="qp-badge">✗ It's ${e(want[n])}</span>`}</div>`).join("")}</div>`;
    }
    return `${img}<div class="qp-labels">${b.letters.map((l, n) => `<label class="qp-label"><b>${e(l)}</b><select class="qp-input" data-qp-label="${n}"><option value="">Choose…</option>${b.options.map((o) => `<option${o === mine[n] ? " selected" : ""}>${e(o)}</option>`).join("")}</select></label>`).join("")}</div>`;
  }
  function boardHtml(q, i, review) {
    const b = q.draw.board;
    if (b.kind === "label") return labelHtml(q, i, review);
    if (!review && b.kind === "graph") tool = "point";
    const u = scaleOf(b), pad = padOf(b), w = (b.x[1] - b.x[0]) * u + pad[0] + pad[2], h = (b.y[1] - b.y[0]) * u + pad[1] + pad[3];
    const svg = `<svg class="qp-board${review ? " still" : ""}" ${review ? "" : 'id="qp-board"'} viewBox="0 0 ${w} ${h}" style="max-width:${w}px" role="img" aria-label="Drawing area">${svgBody(q, P.draw[i] || [], review ? q.draw.model : null)}</svg>`;
    if (review) return `${svg}<p class="subtle qp-legend">Your drawing is in colour. The correct drawing is the green dashed one.</p>`;
    const tools = b.kind === "graph" ? [["point", "✕ Point"]] : [["point", "✕ Point"], ["line", "╱ Line"], ["compass", "◯ Compasses"]];
    return `<div class="qp-tools" role="group" aria-label="Drawing tools">${tools.map(([k, n]) => `<button type="button" data-qp="tool" data-v="${k}" aria-pressed="${k === tool}">${n}</button>`).join("")}
      <span class="grow"></span><button type="button" data-qp="undo">Undo</button><button type="button" data-qp="wipe">Clear</button></div>${svg}
      <p class="subtle">${tool === "point" ? "Click where you want the point." : tool === "compass" ? "Press on the centre and drag out to the size you want." : "Press where the line starts and drag to where it ends."}</p>`;
  }
  function repaintBoard() {
    const svg = document.getElementById("qp-board"), q = P && P.questions[cur];
    if (svg && q && q.draw) svg.innerHTML = svgBody(q, P.draw[cur] || [], null);
  }
  function crossings(items) {
    const out = [], cs = items.filter((x) => x.t === "circle"), ls = items.filter((x) => x.t === "line");
    for (let i = 0; i < cs.length; i++) {
      for (let j = i + 1; j < cs.length; j++) {
        const p = cs[i], q = cs[j], dx = q.a[0] - p.a[0], dy = q.a[1] - p.a[1], d = Math.hypot(dx, dy);
        if (!d || d > p.r + q.r || d < Math.abs(p.r - q.r)) continue;
        const k = (p.r * p.r - q.r * q.r + d * d) / (2 * d), h = Math.sqrt(Math.max(0, p.r * p.r - k * k)), mx = p.a[0] + k * dx / d, my = p.a[1] + k * dy / d;
        out.push([mx + h * dy / d, my - h * dx / d], [mx - h * dy / d, my + h * dx / d]);
      }
      for (const l of ls) {
        const dx = l.b[0] - l.a[0], dy = l.b[1] - l.a[1], fx = l.a[0] - cs[i].a[0], fy = l.a[1] - cs[i].a[1];
        const A = dx * dx + dy * dy, B = 2 * (fx * dx + fy * dy), C = fx * fx + fy * fy - cs[i].r * cs[i].r, D = B * B - 4 * A * C;
        if (!A || D < 0) continue;
        for (const t of [(-B - Math.sqrt(D)) / (2 * A), (-B + Math.sqrt(D)) / (2 * A)]) if (t >= 0 && t <= 1) out.push([l.a[0] + t * dx, l.a[1] + t * dy]);
      }
    }
    return out;
  }
  function at(ev, svg, q) {
    const b = q.draw.board, u = scaleOf(b), m = svg.getScreenCTM(), p = new DOMPoint(ev.clientX, ev.clientY).matrixTransform(m.inverse());
    let x = (p.x - padOf(b)[0]) / u + b.x[0], y = b.y[1] - (p.y - padOf(b)[1]) / u;
    x = Math.min(b.x[1], Math.max(b.x[0], x)); y = Math.min(b.y[1], Math.max(b.y[0], y));
    if (b.kind === "grid") return [Math.round(x), Math.round(y)];
    if (b.kind === "graph") return [Math.round(x * 2) / 2, Math.round(y * 2) / 2];
    const all = q.draw.given.concat(P.draw[cur] || []);
    let best = null, how = 0.28;
    for (const c of all.flatMap((it) => (it.t === "line" ? [it.a, it.b] : [it.a])).concat(crossings(all))) {
      const d = Math.hypot(c[0] - x, c[1] - y);
      if (d < how) { how = d; best = c; }
    }
    return best ? [best[0], best[1]] : [Math.round(x * 100) / 100, Math.round(y * 100) / 100];
  }
  function commit(item) {
    (P.draw[cur] ||= []).push(item);
    pen = null; repaintBoard(); paintNav(); soon();
  }
  document.addEventListener("pointerdown", (ev) => {
    const svg = ev.target.closest && ev.target.closest("#qp-board");
    if (!svg || !P || page !== "exam" || !here() || handing) return;
    const q = P.questions[cur]; if (!q || !q.draw) return;
    ev.preventDefault();
    const a = at(ev, svg, q);
    if (tool === "point") { commit({ t: "point", a }); return; }
    pen = tool === "compass" ? { t: "circle", a, r: 0 } : { t: "line", a, b: a };
    repaintBoard();
  });
  document.addEventListener("pointermove", (ev) => {
    const svg = pen && document.getElementById("qp-board");
    if (!svg || page !== "exam") return;
    const q = P.questions[cur]; if (!q || !q.draw) { pen = null; return; }
    const p = at(ev, svg, q);
    if (pen.t === "circle") pen.r = Math.round(Math.hypot(p[0] - pen.a[0], p[1] - pen.a[1]) * 10) / 10;
    else {
      pen.b = p;
      const b = q.draw.board, len = Math.hypot(p[0] - pen.a[0], p[1] - pen.a[1]);
      const snapped = q.draw.given.concat(P.draw[cur] || []).some((it) => (it.t === "line" ? [it.a, it.b] : [it.a]).some((c) => c[0] === p[0] && c[1] === p[1]))
        || crossings(q.draw.given.concat(P.draw[cur] || [])).some((c) => c[0] === p[0] && c[1] === p[1]);
      if (b.kind === "plain" && !snapped && len > 0.3) {        // whole degrees, like reading a protractor
        const d = Math.round(Math.atan2(p[1] - pen.a[1], p[0] - pen.a[0]) * 180 / Math.PI) * Math.PI / 180;
        pen.b = [pen.a[0] + len * Math.cos(d), pen.a[1] + len * Math.sin(d)];
      }
    }
    repaintBoard();
  });
  document.addEventListener("pointerup", () => {
    if (!pen) return;
    const big = pen.t === "circle" ? pen.r >= 0.3 : Math.hypot(pen.b[0] - pen.a[0], pen.b[1] - pen.a[1]) >= 0.3;
    if (big) commit(pen); else { pen = null; repaintBoard(); }
  });

  // ------------------------------------------------------------------ a small calculator, for papers that allow one
  function work_out(text) {
    const t = text.replace(/\s/g, "").replace(/π/g, "p"); let i = 0;
    const sum = () => { let v = prod(); while (t[i] === "+" || t[i] === "−") { const o = t[i++], w = prod(); v = o === "+" ? v + w : v - w; } return v; };
    const prod = () => { let v = sign(); while (t[i] === "×" || t[i] === "÷") { const o = t[i++], w = sign(); v = o === "×" ? v * w : v / w; } return v; };
    const sign = () => { if (t[i] === "−") { i++; return -sign(); } if (t[i] === "√") { i++; return Math.sqrt(sign()); } return pow(); };
    const pow = () => { let v = atom(); while (t[i] === "²") { i++; v *= v; } if (t[i] === "^") { i++; v = v ** sign(); } return v; };
    const atom = () => {
      if (t[i] === "(") { i++; const v = sum(); if (t[i] !== ")") throw 0; i++; return v; }
      if (t[i] === "p") { i++; return Math.PI; }
      const m = /^\d*\.?\d+/.exec(t.slice(i)); if (!m) throw 0; i += m[0].length; return parseFloat(m[0]);
    };
    try { const v = sum(); if (i !== t.length || !isFinite(v)) throw 0; return String(parseFloat(v.toPrecision(12))); } catch (x) { return "Check the sum"; }
  }
  const CALC = ["(", ")", "√", "²", "7", "8", "9", "÷", "4", "5", "6", "×", "1", "2", "3", "−", "0", ".", "π", "+", "C", "⌫", "^", "="];
  function calcKey(k) {
    if (k === "C") calc = "";
    else if (k === "⌫") calc = calc === "Check the sum" ? "" : calc.slice(0, -1);
    else if (k === "=") calc = calc ? work_out(calc) : "";
    else calc = (calc === "Check the sum" ? "" : calc) + k;
    const d = document.getElementById("qp-calc-out");
    if (d) d.textContent = calc || "0";
  }

  // ------------------------------------------------------------------ pages
  const chosen = () => home && home.papers.find((x) => x.subject === pick.subject && x.paper === pick.paper);
  const errBox = () => err ? `<div class="qp-err"><span>${e(err)}</span><button class="btn" data-qp="retry">Try again</button></div>` : "";
  const picture = (q) => q.svg ? `<img class="qp-svg" alt="Diagram for this question" src="data:image/svg+xml;charset=utf-8,${encodeURIComponent(q.svg)}">` : "";
  const marksWord = (n) => `${n} mark${n === 1 ? "" : "s"}`;

  function homeHtml() {
    if (!home) return `<div class="card qp-card"><p>Practice papers couldn't open just now.</p></div>`;
    const it = chosen(), s = it && it.saved;
    let action;
    if (!it || !it.ready) action = `<p class="subtle">This paper isn't ready yet. It appears here by itself when it is.</p>`;
    else if (ask === "new") action = `<p><strong>Start a new one?</strong> The paper you were doing, and everything you typed in it, will be gone.</p>
      <div class="qp-row"><button class="btn" data-qp="discard-start">Yes, start a new one</button><button class="btn" data-qp="cancel">Keep my paper</button></div>`;
    // Making a paper only ever makes a new one. A paper in progress is continued from "Your papers" on the right.
    else if (s && s.status === "marking") action = `<p class="subtle">${e(it.subject)} · Paper ${e(it.paper)} is handed in. See the marking under Your papers.</p>`;
    else action = `${s && s.status === "sitting" ? `<p class="subtle">${e(it.subject)} · Paper ${e(it.paper)} is in progress. Continue it under Your papers. Making a new one replaces it.</p>` : ""}
      <button class="btn lg qp-main" data-qp="${s && s.status === "sitting" ? "ask-new" : "generate"}">Make my paper · needs ${it.credits} credits</button>
      <p class="subtle">You're only charged for what the paper actually uses, marking included.</p>`;
    const setup = `<div class="card qp-card qp-setup"><h2>Make a new paper</h2><div class="widget-label">Subject</div>
        <div class="qp-picks">${SUBJECTS.map((n) => `<button type="button" class="qp-pick" data-qp="subject" data-v="${n}" aria-pressed="${n === pick.subject}">${n}</button>`).join("")}</div>
        <div class="widget-label">Paper</div>
        <div class="qp-picks">${["1", "2"].map((n) => `<button type="button" class="qp-pick" data-qp="paper" data-v="${n}" aria-pressed="${n === pick.paper}">Paper ${n}</button>`).join("")}</div>
        ${it && it.ready ? `<div class="qp-facts"><span>50 marks</span><span>${it.minutes} minutes</span><span>${it.calculator ? "Calculator allowed" : "No calculator"}</span><span>Typed answers</span></div>` : ""}
        <div class="qp-action">${action}</div></div>`;
    return `${header("Exam practice", "Practice papers", "Exam-style papers written for you, timed, and marked at the end.")}
      <div class="qp-cols">${setup}<div>${yoursHtml()}</div></div>`;
  }
  // "Your papers": the ones being sat or marked, then the ones finished (with their marks). Nothing here is a choice to make.
  function yoursHtml() {
    const name = (k) => { const x = home.papers.find((p) => p.key === k); return x ? `${x.subject} · Paper ${x.paper}` : k; };
    const subjectOf = (k) => { const x = home.papers.find((p) => p.key === k); return x ? x.subject : ""; };
    const show = (sub) => !only || sub === only;
    const going = home.papers.filter((x) => x.saved && x.saved.status !== "done" && show(x.subject));
    const done = (home.results || []).filter((r) => show(subjectOf(r.key)));
    const filter = `<div class="qp-filter" role="group" aria-label="Subject">${["", ...SUBJECTS].map((n) => `<button type="button" class="qp-pick" data-qp="only" data-v="${n}" aria-pressed="${n === only}">${n || "All"}</button>`).join("")}</div>`;
    const rowGoing = (x) => `<button type="button" class="qp-row-item" data-qp="open" data-v="${x.key}"><span><b>${x.subject} · Paper ${x.paper}</b><span class="subtle block">${x.saved.status === "marking" ? "Handed in. See the marking." : `Question ${x.saved.question} · ${mins(x.saved.left)} min left`}</span></span><span class="btn sm">Continue</span></button>`;
    const rowDone = (r) => `<button type="button" class="qp-row-item" data-qp="past" data-v="${e(r.id)}" data-k="${e(r.key)}"><span><b>${name(r.key)}</b><span class="subtle block">${day(r.at)} · ${r.minutes} min</span></span><span class="big">${r.score} out of ${r.total}</span></button>`;
    return `<div class="qp-head"><h2>Your papers</h2>${filter}</div>
      ${going.length ? `<div class="qp-group"><div class="widget-label">In progress · ${going.length}</div>${going.map(rowGoing).join("")}</div>` : ""}
      ${done.length ? `<div class="qp-group"><div class="widget-label">Done · ${done.length} · marks can be wrong</div>${done.map(rowDone).join("")}</div>` : ""}
      ${going.length || done.length ? "" : `<div class="card qp-card"><p class="subtle">No papers yet. Make one on the left.</p></div>`}`;
  }
  const day = (at) => new Date(at * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
  async function openPast(id, key) {
    let p = await api("qp_peek", { key });
    if (!p || p.id !== id) p = await api("qp_past", { key, id });
    if (p) show(p);
  }
  function buildHtml() {
    const n = readyCount(), total = P.questions.length, need = Math.min(5, total);
    return `${header("CamJr practice paper", P.name)}
      <div class="card qp-card">${errBox()}
        <h2>${n >= need ? "Your paper is ready to start" : "Writing your paper…"}</h2>
        <div class="qp-track"><i style="width:${Math.round(100 * Math.min(n, need) / need)}%"></i></div>
        <p class="subtle">${n >= need ? "The rest is being written while you work." : `${n} of the first ${need} questions ready. Each one is checked before you see it.`}</p>
        <ul class="qp-rules"><li>${P.minutes} minutes, ${P.total} marks. ${P.calculator ? "You can use a calculator." : "No calculator."}</li>
          <li>${P.subject === "ENG" ? "Read the text, type your answers, and finish with the writing task." : `Type your working and your answer.${P.subject !== "ENG" ? " A few questions ask you to draw, plot or label." : ""}`} The clock pauses while you type.</li>
          <li>When the time is up, the paper hands itself in.</li>
          <li>If you leave, it waits for you.</li></ul>
        <div class="qp-row"><button class="btn lg qp-main" data-qp="begin" ${n >= need ? "" : "disabled"}>Start the clock</button><button class="btn" data-qp="home">Back</button></div></div>`;
  }
  function navHtml() {
    return P.questions.map((q, i) => `<button type="button" class="qp-num${i === cur ? " on" : ""}${done(i) ? " done" : ""}${P.flags[i] ? " flag" : ""}${q ? "" : " wait"}" data-qp="q" data-v="${i}" aria-label="Question ${i + 1}${done(i) ? ", answered" : ""}${P.flags[i] ? ", marked to check" : ""}">${i + 1}</button>`).join("");
  }
  function paintNav() {
    const n = document.getElementById("qp-nav");
    if (n) n.innerHTML = navHtml();
  }
  function examHtml() {
    const q = P.questions[cur], total = P.questions.length;
    const empty = P.questions.filter((_, i) => !done(i)).length;
    const confirm = handing ? `<div class="qp-ask" role="status"><p><strong>Handing in your paper…</strong> This can take a minute. Please keep this page open.</p></div>` : ask === "hand" ? `<div class="qp-ask"><p><strong>Hand in your paper?</strong> ${empty ? `${empty} question${empty === 1 ? " has" : "s have"} nothing typed.` : "You've answered every question."} You can't change it afterwards.</p>
      <div class="qp-row"><button class="btn" data-qp="hand-yes">Hand it in</button><button class="btn" data-qp="cancel">Keep working</button></div></div>` : "";
    const words = (t) => (String(t || "").trim().match(/\S+/g) || []).length;
    const passage = P.subject === "ENG" && P.passage && q && !q.writing ? `<div class="qp-passage" tabindex="0">${e(P.passage)}</div>` : "";
    const body = q ? q.draw ? `<div class="qp-text">${maths(q.text)}</div>${boardHtml(q, cur, false)}`
      : P.subject === "ENG" ? `${passage ? `<div class="qp-two">${passage}<div>` : ""}<div class="qp-text">${maths(q.text)}</div>
      <label class="widget-label" for="qp-work">${q.writing ? "Your writing" : "Answer"}</label>
      <textarea id="qp-work" class="qp-input" rows="${q.writing ? 18 : 5}" spellcheck="false" maxlength="15000">${e(P.work[cur] || "")}</textarea>
      ${q.writing ? `<div class="subtle"><span id="qp-words">${words(P.work[cur])}</span> words</div>` : ""}${passage ? "</div></div>" : ""}`
      : `<div class="qp-text">${maths(q.text)}</div>${picture(q)}
      <label class="widget-label" for="qp-work">Working</label>
      <textarea id="qp-work" class="qp-input" rows="7" spellcheck="false" maxlength="6000" placeholder="One step on each line">${e(P.work[cur] || "")}</textarea>
      <label class="widget-label" for="qp-ans">Answer</label>
      <div class="qp-ansrow"><input id="qp-ans" class="qp-input" spellcheck="false" autocomplete="off" maxlength="400" value="${e(P.ans[cur] || "")}">${q.unit ? `<span>${e(q.unit)}</span>` : ""}</div>
      <div class="qp-keys" role="group" aria-label="Maths keys">${KEYS.map((k) => `<button type="button" data-qp="key" data-v="${k}">${k}</button>`).join("")}</div>`
      : `<div class="qp-waiting"><strong>Writing this one…</strong><p class="subtle">The clock waits. Try another question, or give it a moment.</p></div>`;
    return `<div class="qp-exam">
      <div class="qp-top"><strong>${e(P.name)}</strong><span class="subtle">CamJr practice paper</span><span class="grow"></span>
        <span id="qp-clock" class="qp-clock">${clock(left)}</span><button type="button" class="btn" data-qp="hide">${hide ? "Show timer" : "Hide timer"}</button>
        ${P.calculator ? `<button type="button" class="btn" data-qp="calc">Calculator</button>` : ""}
        <button type="button" class="btn" data-qp="home">Leave</button></div>
      <div id="qp-clock-note" class="qp-note" aria-live="polite"></div>
      ${errBox()}${confirm}
      <div class="qp-grid"><div class="card qp-q"><div class="qp-qhead"><span class="eyebrow">Question ${cur + 1} of ${total}</span>${q ? `<span class="status-chip">${marksWord(q.marks)}</span>` : ""}</div>${body}
        <div class="qp-row qp-foot"><button class="btn" data-qp="q" data-v="${cur - 1}" ${cur ? "" : "disabled"}>Back</button>
          <button class="btn" data-qp="flag">${P.flags[cur] ? "Unmark" : "Mark to check later"}</button><span class="grow"></span>
          ${cur < total - 1 ? `<button class="btn" data-qp="q" data-v="${cur + 1}">Next</button>` : `<button class="btn qp-main" data-qp="hand">Hand in</button>`}</div></div>
      <aside class="card qp-side"><div class="widget-label">Questions</div><div id="qp-nav" class="qp-nav">${navHtml()}</div>
        <p class="subtle">Filled = you typed something. Dot = check later.</p>
        ${calc !== null ? `<div class="qp-calc"><div id="qp-calc-out" class="qp-calc-out">${e(calc || "0")}</div><div class="qp-calc-keys">${CALC.map((k) => `<button type="button" data-qp="ck" data-v="${k}">${k}</button>`).join("")}</div></div>` : ""}
        <button class="btn qp-handin" data-qp="hand">Hand in</button></aside></div></div>`;
  }
  function markingHtml() {
    return `${header("CamJr practice paper", P.name)}
      <div class="card qp-card">${errBox()}<h2>${P.timed_out ? "Time's up. Your paper is handed in." : "Handed in."}</h2>
        ${err ? "" : `<p>Marking it now, question by question. This takes a few minutes.</p><p class="subtle">You can leave this page. Come back to Practice papers to see your score.</p>`}
        <div class="qp-row"><button class="btn" data-qp="home">Back</button></div></div>`;
  }
  const dropped = () => P.questions.map((q, i) => [q, i]).filter(([q]) => q && q.awarded < q.marks || (q && q.remark)).map(([, i]) => i);
  function scoreHtml() {
    const lost = dropped(), used = P.minutes * 60 - P.left;
    const care = [...new Set(P.questions.map((q) => q && q.care).filter(Boolean))];
    return `${header("CamJr practice paper", P.name)}
      <div class="card qp-card qp-score">${care.map((c) => `<p role="alert"><strong>${e(c)}</strong></p>`).join("")}<div class="qp-big">${P.score}<small> out of ${P.total}</small></div>
        <p class="subtle">Practice marks, not Cambridge marks. They are estimates and can be wrong. Your levels don't change.</p>
        <p>Thinking ${mins(used)} min · Typing ${mins(P.typing)} min</p>
        <div class="qp-action">${lost.length ? `<button class="btn lg qp-main" data-qp="review">Go through the ${lost.length === 1 ? "question" : `${lost.length} questions`} you dropped marks on</button>` : `<p><strong>You didn't drop a single mark.</strong></p>`}
        <button class="btn" data-qp="full">See the full paper</button>${P.past ? `<button class="btn" data-qp="home">Back</button>` : `<button class="btn" data-qp="fresh">Do another paper</button>`}</div></div>`;
  }
  function answered(i, q) {
    if (q.draw) return `<div class="widget-label">${q.draw.board.kind === "label" ? "Your labels" : "Your drawing"}</div>${boardHtml(q, i, true)}`;
    const lines = (P.work[i] || "").split("\n").filter((l) => l.trim());
    return `<div class="widget-label">What you wrote</div>
      <div class="qp-wrote">${lines.map((l, k) => `<div class="${k === q.bad ? "bad" : ""}">${e(l)}${k === q.bad ? `<span class="qp-badge">It goes wrong here</span>` : ""}</div>`).join("") || `<div class="subtle">No working</div>`}
      ${P.subject === "ENG" ? "" : `<div><b>Answer:</b> ${e(P.ans[i] || "(left empty)")} ${P.ans[i] ? e(q.unit) : ""}</div>`}</div>`;
  }
  function powerHtml(i, q) {
    if (q.awarded >= q.marks || (P.past && !q.power)) return "";
    if (q.power) return `<p class="subtle">✓ This is in your Power Up.</p>`;
    if (adding[i]) return `<p class="subtle">Adding it to your Power Up…</p>`;
    if (q.draw && !(P.draw[i] || []).length) return "";
    return `<button class="btn" data-qp="power" data-v="${i}">${q.draw ? "Add this to my Power Up" : "I agree with this. Add it to my Power Up"}</button>`;
  }
  function remarkHtml(i, q) {
    if (q.draw || (P.past && !q.remark)) return "";
    if (q.remark) return `<div class="qp-remark">${q.remark.gained ? `<strong>Marked again: you get ${marksWord(q.remark.gained)} back.</strong>` : `<strong>Marked again by a fresh marker: the mark stays.</strong><p>${e(q.remark.why)}</p>`}</div>`;
    if (marking[i]) return `<div class="qp-remark"><strong>A fresh marker is reading it…</strong></div>`;
    if (ask === "remark") return `<div class="qp-remark"><label class="widget-label" for="qp-why">Why do you think so? (you can leave this empty)</label>
      <textarea id="qp-why" class="qp-input" rows="3" maxlength="400">${e(why[i] || "")}</textarea>
      <div class="qp-row"><button class="btn" data-qp="remark-go">Mark it again</button><button class="btn" data-qp="cancel">Never mind</button></div></div>`;
    return `<button class="link-btn" data-qp="remark">I think this is marked wrong</button>`;
  }
  function reviewHtml() {
    const lost = dropped(); rv = Math.min(rv, lost.length - 1);
    const i = lost[rv], q = P.questions[i];
    return `${header("CamJr practice paper", `Question ${i + 1}`, `${rv + 1} of ${lost.length}`)}
      <div class="card qp-card qp-review">${errBox()}<div class="qp-qhead"><span class="status-chip">${q.awarded} of ${marksWord(q.marks)}</span></div>
        ${P.subject === "ENG" && P.passage && !q.writing ? `<details><summary>The text</summary><div class="qp-passage">${e(P.passage)}</div></details>` : ""}
        <div class="qp-text">${maths(q.text)}</div>${picture(q)}${answered(i, q)}
        ${q.why ? `<div class="widget-label">What happened</div><p>${e(q.why)}</p>` : ""}
        <div class="widget-label">How the marks are earned</div><ol class="qp-scheme">${q.scheme.map((m) => `<li>${maths(m)}</li>`).join("")}</ol>
        ${q.answer && !q.draw ? `<p><b>Correct answer:</b> ${maths(q.answer)} ${e(q.unit)}</p>` : ""}
        ${powerHtml(i, q)}
        ${remarkHtml(i, q)}
        <div class="qp-row qp-foot"><button class="btn" data-qp="rv" data-v="${rv - 1}" ${rv ? "" : "disabled"}>Back</button><span class="grow"></span>
          ${rv < lost.length - 1 ? `<button class="btn qp-main" data-qp="rv" data-v="${rv + 1}">Next</button>` : `<button class="btn qp-main" data-qp="score">Done</button>`}</div></div>`;
  }
  function fullHtml() {
    return `${header("CamJr practice paper", P.name, `${P.score} out of ${P.total}`)}
      <p class="subtle">These marks are estimates and can be wrong.</p>
      ${P.questions.map((q, i) => `<div class="card qp-card qp-review"><div class="qp-qhead"><span class="eyebrow">Question ${i + 1}</span><span class="status-chip">${q.skipped ? "Not counted" : `${q.awarded} of ${marksWord(q.marks)}`}</span></div>
        <div class="qp-text">${maths(q.text)}</div>${picture(q)}${q.scheme.length ? `${answered(i, q)}<div class="widget-label">How the marks are earned</div><ol class="qp-scheme">${q.scheme.map((m) => `<li>${maths(m)}</li>`).join("")}</ol>${q.answer && !q.draw ? `<p><b>Correct answer:</b> ${maths(q.answer)} ${e(q.unit)}</p>` : ""}` : ""}</div>`).join("")}
      <div class="qp-row"><button class="btn" data-qp="score">Back to my score</button></div>`;
  }
  function draw() {
    if (!here()) return;
    const pages = { home: homeHtml, build: buildHtml, exam: examHtml, marking: markingHtml, score: scoreHtml, review: reviewHtml, full: fullHtml };
    const at = $(".qp-two > .qp-passage")?.scrollTop;          // the reader's place in the text is kept
    put(`<div class="qp">${pages[page]()}</div>`);
    if (at && $(".qp-two > .qp-passage")) $(".qp-two > .qp-passage").scrollTop = at;
    if (page === "exam") paintClock(false);
  }
  function move(to) { page = to; ask = ""; err = to === "review" || to === "score" || to === "full" ? "" : err; draw(); $("#view").scrollTop = 0; }

  // ------------------------------------------------------------------ events
  document.addEventListener("click", (ev) => {
    const t = ev.target.closest("[data-qp]");
    if (!t || t.disabled || !here()) return;
    const v = t.dataset.v;
    switch (t.dataset.qp) {
      case "subject": pick.subject = v; ask = ""; draw(); break;
      case "paper": pick.paper = v; ask = ""; draw(); break;
      case "generate": t.disabled = true; generate().finally(() => { t.disabled = false; }); break;
      case "continue": enter(chosen().key); break;
      case "past": openPast(v, t.dataset.k); break;
      case "open": enter(v); break;
      case "only": only = v; draw(); break;
      case "ask-new": ask = "new"; draw(); break;
      case "discard-start": discard(chosen().key); break;
      case "cancel": ask = ""; lastTick = Date.now(); draw(); break;
      case "home": if (page === "exam") save(); open(true); break;
      case "retry": retry(); break;
      case "begin": P.started = true; page = "exam"; save(); draw(); startClock(); break;
      case "q": go(+v); break;
      case "flag": if (P.flags[cur]) delete P.flags[cur]; else P.flags[cur] = true; draw(); soon(); break;
      case "hide": hide = !hide; t.textContent = hide ? "Show timer" : "Hide timer"; paintClock(false); break;
      case "key": insert(v); break;
      case "calc": calc = calc === null ? "" : null; draw(); break;
      case "ck": calcKey(v); break;
      case "hand": save(); ask = "hand"; draw(); $("#view").scrollTop = 0; break;
      case "hand-yes": ask = ""; handIn(false); break;
      case "review": rv = 0; move("review"); break;
      case "rv": rv = +v; move("review"); break;
      case "score": move("score"); break;
      case "full": move("full"); break;
      case "fresh": discard(P.key); break;
      case "remark": ask = "remark"; draw(); break;
      case "power": addToPowerUp(+v, false); draw(); break;
      case "tool": tool = v; draw(); break;
      case "undo": (P.draw[cur] || []).pop(); draw(); soon(); break;
      case "wipe": delete P.draw[cur]; P.draw[cur] = []; draw(); soon(); break;
      case "remark-go": {
        const i = dropped()[rv];
        marking = { [i]: true }; ask = ""; err = ""; draw();
        api("qp_remark", { key: P.key, id: P.id, n: i, reason: why[i] || "" }).then((ok) => { if (!ok) { marking = {}; draw(); } });
        break;
      }
    }
  });
  document.addEventListener("input", (ev) => {
    if (!P || !here()) return;
    const id = ev.target.id;
    if (id === "qp-why") { why[dropped()[rv]] = ev.target.value; return; }
    if (page !== "exam" || (id !== "qp-work" && id !== "qp-ans")) return;
    (id === "qp-work" ? P.work : P.ans)[cur] = ev.target.value;
    const wc = document.getElementById("qp-words");
    if (wc) wc.textContent = (ev.target.value.trim().match(/\S+/g) || []).length;
    lastKey = Date.now();
    paintClock(true); paintNav(); soon();
  });
  document.addEventListener("change", (ev) => {
    const t = ev.target;
    if (!P || !here() || page !== "exam" || !t.matches || !t.matches("[data-qp-label]")) return;
    const n = +t.dataset.qpLabel, rest = (P.draw[cur] || []).filter((x) => x.n !== n);
    P.draw[cur] = t.value ? rest.concat([{ t: "label", n, v: t.value }]) : rest;
    paintNav(); soon();
  });
  document.addEventListener("focusin", (ev) => { if (ev.target.id === "qp-work" || ev.target.id === "qp-ans") field = ev.target; });
  document.addEventListener("mousedown", (ev) => { if (ev.target.closest && ev.target.closest('[data-qp="key"]')) ev.preventDefault(); });
  document.addEventListener("visibilitychange", () => { lastTick = Date.now(); if (document.hidden && page === "exam") save(); });

  return { open, event };
})();
