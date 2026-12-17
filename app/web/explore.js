/* Ways to move through each screen (0.29.0): a curriculum map that turns, a route, a time road, zooming, dragging.
   Each sits beside what the screen already had; nothing here replaces a list or a button. */
"use strict";
const Explore = (() => {
  const state = { yaw: 0.6, pitch: 0.35, zoom: 1, focus: [0, 0, 0], at: {}, leaf: null, open: 1, who: "student", route: "", cam: 0, family: [], month: null, tray: null };
  const TONE = { mastered: "#4fe0c0", provisional: "#9bdcff", learning: "#ffbd5c", missing: "#ff7fae", "": "#8496bd" };
  const WORDS = [["mastered", "Still strong"], ["provisional", "On my own"], ["learning", "In progress"], ["missing", "Needs review"], ["", "Not started"]];

  /* ---------------------------------------------------------------- what an objective means */
  // the first word of the wording says what kind of answer is expected
  const VERBS = [["describe", "Say what happens or what it is like, clearly and in order."], ["explain", "Say how or why, giving reasons - use the word 'because'."],
    ["compare", "Say what is the same and what is different."], ["calculate", "Work out a value and show the steps."], ["identify", "Find it or name it, and point to what shows it."],
    ["recognise", "Spot it when you see it and say how you know."], ["use", "Put it to work on a question you have not seen before."], ["understand", "Explain it in your own words and give your own example."],
    ["know", "Recall it without looking, then use it."], ["analyse", "Break it into parts and show how each part has an effect."], ["evaluate", "Judge how good or reliable it is and give reasons."],
    ["interpret", "Say what the information means and what you can conclude."], ["estimate", "Give a sensible value and say how you reached it."], ["plan", "Set out the steps before you start."],
    ["write", "Produce your own text that does the job described."], ["read", "Read and show what you took from it."], ["discuss", "Give more than one view and say where you stand."], ["draw", "Make an accurate drawing and label it."],
    ["construct", "Make it accurately with instruments."], ["solve", "Find the answer and check it works."], ["present", "Share it clearly so that others can follow."]];
  const LEVEL = { remember: 1, understand: 2, apply: 3, analyse: 4, evaluate: 5, create: 5 };
  function expects(text) {
    const first = String(text || "").trim().toLowerCase().split(/[^a-z]+/)[0];
    const found = VERBS.find(([v]) => first === v || first === v + "s");
    return found ? [found[0], found[1]] : null;
  }
  /* The topic card (0.32.4): a short description, a newspaper-style cartoon where there is one, and where the learner stands.
     Cartoons and descriptions come with the objective (o.cartoon), made in Studio. A topic without one shows words and progress only. */
  const STEP_WORDS = ["Not demonstrated yet", "Can recall it", "Understands it", "Can use it", "Can analyse it", "Can judge it and make something with it"];
  function progress(n) {
    const status = STEP_WORDS[n] || STEP_WORDS[0];
    return `<div class="ex-progress"><div class="ex-scale"><span aria-hidden="true">Not demonstrated</span>` +
      `<p class="ex-level" role="img" aria-label="Understanding level: ${esc(status)}, ${n} of 5">${[1, 2, 3, 4, 5].map((i) => `<i class="${i <= n ? "on" : ""}"></i>`).join("")}</p><span aria-hidden="true">Mastered</span></div>` +
      `<p class="ex-status"><strong>${esc(status)}</strong> · ${n} of 5</p></div>`;
  }
  const level = (o) => Object.entries(o.steps || {}).reduce((m, [k, v]) => (v.shown ? Math.max(m, LEVEL[k] || 0) : m), 0);
  // 2-3 plain sentences; never the official wording again, and never the title again
  function about(o) {
    const made = (o.cartoon || {}).about, text = String(made || o.blurb || o.plain || "").trim();
    return text && text.toLowerCase().replace(/[.\s]+$/, "") !== String(o.title || "").toLowerCase().replace(/[.\s]+$/, "") ? text : "";
  }
  function cartoon(o) {
    const c = o.cartoon;
    return c && c.image ? `<figure class="ex-cartoon"><img src="${c.image}" alt="${esc(c.alt || "A cartoon about " + o.title)}"></figure>` : "";
  }
  function meaning(o, opts = {}) {
    const text = about(o), art = opts.cartoon === false ? "" : cartoon(o);
    return `<div class="ex-card${art ? " has-art" : ""}">${art}<div class="ex-side">${text ? `<p class="ex-about">${esc(text)}</p>` : ""}</div></div>` +
      `<div class="ex-card-foot"><div><h4>Your understanding</h4>${progress(level(o))}</div>${opts.actions || ""}</div>`;
  }
  function bindMeaning() {}

  async function detail(panel, loId, who) {
    panel.innerHTML = `<p class="subtle">Opening…</p>`;
    panel.dataset.lo = loId;
    const o = await api("objective", { lo_id: loId });
    if (!o || !o.lo_id || panel.dataset.lo !== String(loId)) return;
    const box = document.createElement("div");
    box.innerHTML = `<div class="eyebrow">${esc(o.code)} · ${esc(o.strand)}</div><h3>${esc(o.title)}</h3>${meaning(o, { cartoon: false })}` +
      `${(o.prerequisites || []).length ? `<h4>Builds on</h4><p>${o.prerequisites.map((p) => esc(p.title)).join(" · ")}</p>` : ""}` +
      `<div class="row wrap"><button class="btn" data-preview="${o.lo_id}">Practise</button></div>`;
    panel.innerHTML = ""; panel.appendChild(box); bindMeaning(box, o);
  }

  /* ---------------------------------------------------------------- the curriculum map you can turn
     0.60.0: one level at a time. Subjects, then one subject's strands, then one strand's objectives, then one
     objective's mind map. The others step aside; tapping the middle goes back. */
  let nodes = [], edges = [], canvas = null, drawn = [], rows = [], links = [], maps = {};
  const LEAF = "#9bdcff", VILLAIN = "#ff6b6b";
  function sphere(i, n, r) {                      // n points spread evenly over a ball
    if (n === 1) return [0, r * 0.7, 0];
    const y = 1 - 2 * (i + 0.5) / n, ring = Math.sqrt(1 - y * y), a = i * 2.39996;
    return [r * ring * Math.cos(a), r * y, r * ring * Math.sin(a)];
  }
  const FILLER = new Set("a an the of to and or in on for with how what why that is are be as by from their its some different use using".split(" "));
  function brief(name) {
    const words = String(name).replace(/…$/, "").split(/\s+/);
    const kept = words.filter((w) => !FILLER.has(w.toLowerCase()));
    const out = (kept.length ? kept : words).slice(0, 3).join(" ").replace(/[,;:.]$/, "");
    return out.length > 28 ? out.slice(0, 26) + "…" : out;
  }
  const add = (n) => nodes.push(n) - 1;
  function depth() { return state.at.lo ? 3 : state.at.strand ? 2 : state.at.code ? 1 : 0; }
  /* builds the dots of the level on screen. x and y are in the plane of the screen until the map is turned. */
  function layout() {
    nodes = []; edges = [];
    const at = state.at, mine = rows.filter((r) => !at.code || r.subject_code === at.code);
    if (!at.code) {
      const codes = [...new Set(rows.map((r) => r.subject_code))];
      codes.forEach((code, i) => {
        const a = i * 2 * Math.PI / codes.length - Math.PI / 2, far = codes.length === 1 ? 0 : 175;
        add({ kind: "subject", at: [far * Math.cos(a), far * Math.sin(a), 0], name: rows.find((r) => r.subject_code === code).subject_name, code });
      });
    } else if (!at.strand) {
      const strands = [...new Set(mine.map((r) => r.strand))];
      add({ kind: "subject", at: [0, 0, 0], name: mine[0].subject_name, code: at.code, hub: true });
      strands.forEach((name, j) => {
        const a = j * 2 * Math.PI / strands.length - Math.PI / 2;
        edges.push([0, add({ kind: "strand", at: [235 * Math.cos(a), 175 * Math.sin(a), 40 * Math.sin(2 * a)], name, code: at.code }), "tree"]);
      });
    } else if (!at.lo) {
      const here = mine.filter((r) => r.strand === at.strand), byLo = {};
      add({ kind: "strand", at: [0, 0, 0], name: at.strand, code: at.code, hub: true });
      const left = Math.ceil(here.length / 2), gap = Math.min(42, 440 / Math.max(1, left));
      here.forEach((r, k) => {                     // two columns, so no name sits on another
        const side = k < left ? -1 : 1, row = k < left ? k : k - left, count = side < 0 ? left : here.length - left;
        const y = (row - (count - 1) / 2) * gap, bend = 1 - Math.pow(y / 300, 2);
        byLo[r.lo_id] = add({ kind: "lo", at: [side * (95 + 55 * bend), y, 0], name: r.title, code: r.subject_code, row: r, side });
        edges.push([0, byLo[r.lo_id], "tree"]);
      });
      links.forEach(([from, to]) => { if (byLo[from] !== undefined && byLo[to] !== undefined) edges.push([byLo[from], byLo[to], "link"]); });
    } else {
      const row = rows.find((r) => r.lo_id === at.lo), branches = maps[at.lo] || [];
      add({ kind: "lo", at: [0, 0, 0], name: row.title, code: at.code, row, hub: true });
      const cut = Math.ceil(branches.length / 2);
      branches.forEach((br, k) => {
        const side = k < cut ? 1 : -1, pos = k < cut ? k : k - cut, count = k < cut ? cut : branches.length - cut;
        const y = (pos - (count - 1) / 2) * 155, b = add({ kind: "branch", at: [side * 105, y, 25 * side], name: br.name, side, bad: br.key === "villains" });
        edges.push([0, b, "tree"]);
        br.leaves.forEach((text, j) => {
          edges.push([b, add({ kind: "leaf", at: [side * 215, y + (j - (br.leaves.length - 1) / 2) * 40, 45 * side], name: text, side, bad: br.key === "villains", branch: br.name }), "tree"]);
        });
      });
    }
  }
  function paint() {
    if (!canvas || !canvas.isConnected) return;
    const ratio = window.devicePixelRatio || 1, W = canvas.clientWidth, H = canvas.clientHeight;
    if (canvas.width !== Math.round(W * ratio) || canvas.height !== Math.round(H * ratio)) { canvas.width = Math.round(W * ratio); canvas.height = Math.round(H * ratio); }   // else dots turn oval
    const g = canvas.getContext("2d"), css = getComputedStyle(canvas);
    g.setTransform(ratio, 0, 0, ratio, 0, 0); g.clearRect(0, 0, W, H);
    const cy = Math.cos(state.yaw), sy = Math.sin(state.yaw), cp = Math.cos(state.pitch), sp = Math.sin(state.pitch);
    const L = depth(), fit = Math.min(W / (L > 1 ? 720 : 640), H / 500) * state.zoom * (0.6 + 0.4 * state.open);
    drawn = nodes.map((n) => {
      const [x, y, z] = n.at;
      const x1 = x * cy + z * sy, z1 = z * cy - x * sy, y1 = y * cp - z1 * sp, z2 = z1 * cp + y * sp;
      const k = 900 / Math.max(300, 900 + z2);
      return { x: W / 2 + x1 * k * fit, y: H / 2 + y1 * k * fit, z: z2, k: k * fit, a: 1, box: null };
    });
    const q = (S.map.query || "").trim().toLowerCase();
    const hit = (n) => !q || n.kind !== "lo" || n.hub || `${n.row.code} ${n.row.title} ${n.row.text} ${n.row.strand}`.toLowerCase().includes(q);
    drawn.forEach((p, i) => { p.a = hit(nodes[i]) ? 1 : 0.15; });
    edges.forEach(([a, b, kind]) => {
      const p = drawn[a], r = drawn[b], link = kind === "link";
      g.strokeStyle = link ? "#ffbd3a" : nodes[b].bad ? VILLAIN : "#63a4ff";
      g.globalAlpha = (link ? 0.65 : 0.38) * Math.min(p.a, r.a);
      g.lineWidth = link ? 1.4 : 1.2;
      g.beginPath(); g.moveTo(p.x, p.y);
      if (link) g.quadraticCurveTo(W / 2, (p.y + r.y) / 2, r.x, r.y); else g.lineTo(r.x, r.y);
      g.stroke();
    });
    const order = nodes.map((n, i) => i).sort((a, b) => drawn[b].z - drawn[a].z);
    const SIZE = { subject: [34, 26], strand: [28, 19], lo: [24, 8], branch: [0, 10], leaf: [0, 6] };
    order.forEach((i) => {
      const n = nodes[i], p = drawn[i];
      p.r = Math.max(3.5, SIZE[n.kind][n.hub ? 0 : 1] * Math.min(1.25, Math.max(0.7, p.k)));
      const tone = n.kind === "lo" ? TONE[n.row.tone] || TONE[""] : n.bad ? VILLAIN : n.kind === "subject" ? "#63a4ff" : n.kind === "leaf" ? LEAF : "#9d8cff";
      g.globalAlpha = p.a; g.fillStyle = tone; g.strokeStyle = tone;
      g.beginPath(); g.arc(p.x, p.y, p.r, 0, 7);
      if (n.kind === "branch") { g.lineWidth = 3; g.stroke(); } else { g.shadowColor = tone; g.shadowBlur = p.a === 1 ? 14 : 0; g.fill(); g.shadowBlur = 0; }
      if (n.hub || state.leaf === i) { g.strokeStyle = css.color; g.globalAlpha = 0.55; g.lineWidth = 2; g.beginPath(); g.arc(p.x, p.y, p.r + 5, 0, 7); g.stroke(); }
    });
    // names: the middle first, then the rest, never on top of one another
    const taken = [], first = (i) => (nodes[i].hub ? 0 : state.leaf === i ? 1 : nodes[i].kind === "branch" ? 2 : 3);
    order.slice().sort((a, b) => first(a) - first(b)).forEach((i) => {
      const n = nodes[i], p = drawn[i], side = n.hub ? 0 : n.side || 0;
      if (p.a < 0.3) return;
      let text = n.kind === "lo" ? brief(n.name) : n.name;
      g.font = `${n.hub || n.kind === "subject" ? "600 14px" : n.kind === "leaf" ? "12px" : "600 13px"} Inter, "Segoe UI", sans-serif`;
      const under = n.hub || !side, room = under ? Math.min(W - 16, 260) : side < 0 ? p.x - p.r - 12 : W - p.x - p.r - 12;
      while (text.length > 4 && g.measureText(text).width > Math.max(48, room)) text = text.slice(0, -2) + "…";
      const w = g.measureText(text).width, outward = n.kind !== "branch";
      let x, y;
      if (under) { x = Math.min(W - w - 6, Math.max(6, p.x - w / 2)); y = p.y + p.r + 17; }
      else if (outward) { x = side < 0 ? p.x - p.r - 7 - w : p.x + p.r + 7; y = p.y + 4; }
      else { x = p.x - w / 2; y = p.y - p.r - 7; }
      const box = [x - 3, y - 12, x + w + 3, y + 3];
      if (!n.hub && state.leaf !== i && taken.some((t) => box[0] < t[2] && box[2] > t[0] && box[1] < t[3] && box[3] > t[1])) return;
      taken.push(box); p.box = box;                      // the name can be clicked too
      g.globalAlpha = 1; g.fillStyle = css.color; g.textAlign = "left";
      g.fillText(text, x, y);
    });
    g.globalAlpha = 1;
  }
  let run = 0;
  function show(at) {                              // goes to a level; the new dots open out from the middle, then stop
    state.at = at; state.leaf = null; state.zoom = 1; state.yaw = 0; state.pitch = 0;
    layout();
    const me = ++run, t0 = performance.now(), still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    state.open = still ? 1 : 0;
    const step = (now) => {
      if (me !== run) return;
      const t = still ? 1 : Math.min(1, (now - t0) / 350);
      state.open = 1 - Math.pow(1 - t, 3); paint();
      if (t < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
    crumbs(); side();
  }
  function crumbs() {
    const box = document.getElementById("mapPath"); if (!box) return;
    const at = state.at, parts = [["Subjects", 0]];
    if (at.code) parts.push([(rows.find((r) => r.subject_code === at.code) || {}).subject_name, 1]);
    if (at.strand) parts.push([at.strand, 2]);
    if (at.lo) parts.push([brief((rows.find((r) => r.lo_id === at.lo) || {}).title), 3]);
    box.innerHTML = parts.map(([n, d], k) => (k === parts.length - 1 ? `<b>${esc(n)}</b>` : `<button data-up="${d}">${esc(n)}</button><span>›</span>`)).join("");
  }
  const up = (d) => { const at = state.at; show(d < 1 ? {} : d < 2 ? { code: at.code } : { code: at.code, strand: at.strand }); };
  const legend = () => `<div class="ex-legend">${WORDS.map(([t, n]) => `<span><i style="background:${TONE[t]}"></i>${n}</span>`).join("")}</div>`;
  function side() {
    const panel = document.getElementById("mapDetail"), at = state.at, L = depth();
    panel.dataset.lo = "";
    if (L === 3) { objective(panel, at.lo); return; }
    const mine = rows.filter((r) => r.subject_code === at.code);
    if (L === 0) panel.innerHTML = `<h3>Your knowledge map</h3><p class="subtle">Tap a subject. The others step aside.</p>${legend()}`;
    else if (L === 1) panel.innerHTML = `<div class="eyebrow">Subject</div><h3>${esc(mine[0].subject_name)}</h3><p class="subtle">Tap a strand. Tap the middle to go back.</p>${legend()}`;
    else {
      const here = nodes.map((n, i) => [n, i]).filter(([n]) => n.kind === "lo");
      panel.innerHTML = `<div class="eyebrow">${esc(mine[0].subject_name)}</div><h3>${esc(at.strand)}</h3><p class="subtle">${here.length} objective${here.length === 1 ? "" : "s"}. Tap one. Tap the middle to go back.</p><div class="ex-list">` +
        here.map(([n, j]) => `<button data-node="${j}"><i style="background:${TONE[n.row.tone] || TONE[""]}"></i>${esc(n.name)}</button>`).join("") + `</div>`;
    }
  }
  /* the right-hand panel of an objective: its infographic, what it means, what it builds on, and the mind map's leaf */
  async function objective(panel, loId) {
    panel.innerHTML = `<p class="subtle">Opening…</p>`;
    panel.dataset.lo = loId;
    const o = await api("objective", { lo_id: loId });
    if (!o || !o.lo_id || panel.dataset.lo !== String(loId) || state.at.lo !== loId) return;
    maps[loId] = o.mindmap || [];
    layout(); paint();
    const after = links.filter(([, to]) => to === loId).map(([from]) => (rows.find((r) => r.lo_id === from) || {}).title).filter(Boolean);
    panel.innerHTML = `<div class="eyebrow">${esc(o.code)} · ${esc(o.strand)}</div><h3>${esc(o.title)}</h3>` +
      (o.has_infograph ? `<button class="ex-info" data-infograph="${o.lo_id}"><span aria-hidden="true">${INFO_ICON}</span><span><b>View infographic</b><small>The whole topic on one page</small></span></button>` : "") +
      `<div id="mapLeaf" aria-live="polite"></div>${meaning(o, { cartoon: false })}` +
      `${(o.prerequisites || []).length ? `<h4>Needs first</h4><p>${o.prerequisites.map((p) => esc(p.title)).join(" · ")}</p>` : ""}` +
      `${after.length ? `<h4>Opens up</h4><p>${after.map(esc).join(" · ")}</p>` : ""}` +
      `<div class="row wrap"><button class="btn" data-preview="${o.lo_id}">Practise</button></div>` +
      (maps[loId].length ? "" : `<p class="subtle">The mind map for this topic is not ready yet.</p>`);
  }
  const INFO_ICON = `<svg width="42" height="56" viewBox="0 0 42 56"><rect width="42" height="56" rx="6" fill="#fffdf6"/><rect x="5" y="5" width="32" height="8" rx="3" fill="#3b8cff"/><path d="M9 36V19l24 17z" fill="#dbe9ff" stroke="#1b4f9c" stroke-width="2" stroke-linejoin="round"/><rect x="6" y="42" width="30" height="4" rx="2" fill="#ffbd5c"/><rect x="6" y="49" width="22" height="3" rx="1.5" fill="#ff6b6b"/></svg>`;
  async function infographic(loId) {
    let got; try { got = await api("infograph", { lo_id: loId }); } catch (e) { return; }
    if (!got || !got.image) return;
    closeInfographic();
    const row = rows.find((r) => r.lo_id === loId) || { title: "" };
    const m = document.createElement("div");
    m.className = "ex-sheet"; m.setAttribute("role", "dialog"); m.setAttribute("aria-modal", "true"); m.setAttribute("aria-label", "Infographic");
    m.innerHTML = `<div class="ex-sheet-bar"><strong>${esc(row.title)}</strong><button data-sheet="zoom">Zoom in</button><button class="on" data-sheet="close">Back to mind map</button></div>` +
      `<div class="ex-sheet-page"><img src="${got.image}" alt="Infographic: ${esc(row.title)}"></div>`;
    m.addEventListener("click", (e) => {
      const b = e.target.closest("[data-sheet]"); if (!b) return;
      if (b.dataset.sheet === "close") return closeInfographic();
      b.textContent = m.classList.toggle("big") ? "Fit to screen" : "Zoom in";
    });
    m.addEventListener("keydown", (e) => { if (e.key === "Escape") closeInfographic(); });
    document.body.appendChild(m);
    m.querySelector("[data-sheet=close]").focus();
  }
  function closeInfographic() { document.querySelectorAll(".ex-sheet").forEach((m) => m.remove()); }
  function pick(i) {
    const n = nodes[i];
    if (!n) return;
    if (n.hub) return up(depth() - 1);                           // tapping the middle goes back
    if (n.kind === "subject") return show({ code: n.code });
    if (n.kind === "strand") return show({ code: state.at.code, strand: n.name });
    if (n.kind === "lo") return show({ code: state.at.code, strand: state.at.strand, lo: n.row.lo_id });
    if (n.kind !== "leaf") return;
    state.leaf = i; paint();
    const box = document.getElementById("mapLeaf");
    if (box) box.innerHTML = `<div class="ex-leaf${n.bad ? " bad" : ""}"><small>${esc(n.branch)}</small><b>${esc(n.name)}</b><button class="btn sm" data-preview="${state.at.lo}">Practise this topic</button></div>`;
  }
  const mapSlot = () => `<article class="card ex-map"><div class="ex-stage"><div class="ex-path ex-crumbs" id="mapPath"></div><canvas id="map3d" tabindex="0" aria-label="Curriculum map in three dimensions. Arrow keys turn it, plus and minus move closer. The same objectives are in the List view."></canvas>` +
    `<div class="ex-zoom"><button data-z="1.25" aria-label="Closer">+</button><button data-z="0.8" aria-label="Further">−</button><button data-z="0">Whole map</button></div></div><div class="ex-detail" id="mapDetail"></div></article>`;
  const resized = window.ResizeObserver ? new ResizeObserver(() => requestAnimationFrame(paint)) : null;
  function map(data) {
    canvas = document.getElementById("map3d"); if (!canvas || !data.rows.length) return;
    if (resized) { resized.disconnect(); resized.observe(canvas); }
    rows = data.rows.filter((r) => !S.map.subject || r.subject_code === S.map.subject);
    links = data.links || []; maps = {};
    closeInfographic();
    if (!rows.length) { nodes = []; edges = []; drawn = []; return; }
    show(S.map.subject ? { code: S.map.subject } : {});
    let from = null, moved = false;
    canvas.addEventListener("pointerdown", (e) => { from = [e.clientX, e.clientY]; moved = false; canvas.setPointerCapture(e.pointerId); });
    const under = (e) => {                          // what is at a point: a dot, or its name
      const r = canvas.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
      let best = -1, near = 14;
      drawn.forEach((p, i) => { const d = Math.hypot(p.x - x, p.y - y) - p.r; if (p.a >= 0.3 && d < near) { near = d; best = i; } });
      if (best >= 0) return best;
      drawn.forEach((p, i) => { const b = p.box; if (p.a >= 0.3 && b && x >= b[0] - 4 && x <= b[2] + 4 && y >= b[1] - 4 && y <= b[3] + 4) best = i; });
      return best;
    };
    canvas.addEventListener("pointermove", (e) => {
      if (!from) { canvas.style.cursor = under(e) < 0 ? "" : "pointer"; return; }
      const dx = e.clientX - from[0], dy = e.clientY - from[1];
      if (!moved && Math.hypot(dx, dy) < 4) return;
      moved = true; from = [e.clientX, e.clientY];
      state.yaw = Math.max(-1.2, Math.min(1.2, state.yaw - dx * 0.008)); state.pitch = Math.max(-1.2, Math.min(1.2, state.pitch + dy * 0.008)); paint();
    });
    canvas.addEventListener("pointerup", (e) => {
      if (from && !moved) { const i = under(e); if (i >= 0) pick(i); }
      from = null;
    });
    const zoomBy = (k) => { state.zoom = Math.max(0.5, Math.min(5, state.zoom * k)); paint(); };
    canvas.addEventListener("wheel", (e) => { e.preventDefault(); zoomBy(e.deltaY < 0 ? 1.12 : 0.89); }, { passive: false });
    canvas.addEventListener("keydown", (e) => {
      if (e.key === "ArrowLeft" || e.key === "ArrowRight") state.yaw += e.key === "ArrowLeft" ? 0.15 : -0.15;
      else if (e.key === "ArrowUp" || e.key === "ArrowDown") state.pitch = Math.max(-1.2, Math.min(1.2, state.pitch + (e.key === "ArrowUp" ? -0.15 : 0.15)));
      else if (e.key === "+" || e.key === "=") state.zoom = Math.min(5, state.zoom * 1.2);
      else if (e.key === "-") state.zoom = Math.max(0.5, state.zoom / 1.2);
      else if ((e.key === "Escape" || e.key === "Backspace") && depth()) return up(depth() - 1);
      else return;
      e.preventDefault(); paint();
    });
    canvas.closest(".ex-map").addEventListener("click", (e) => {
      const z = e.target.closest("[data-z]"), n = e.target.closest("[data-node]"), c = e.target.closest("[data-up]"), s = e.target.closest("[data-infograph]");
      if (z) { const k = Number(z.dataset.z); if (k) zoomBy(k); else show({}); }
      if (n) pick(Number(n.dataset.node));
      if (c) up(Number(c.dataset.up));
      if (s) infographic(Number(s.dataset.infograph));
    });
  }

  /* ---------------------------------------------------------------- dragging sideways */
  function slide(el) {
    let from = null, moved = false;
    el.addEventListener("pointerdown", (e) => { from = [e.clientX, el.scrollLeft]; moved = false; });
    el.addEventListener("pointermove", (e) => {
      if (!from || !e.buttons) return;
      if (!moved && Math.abs(e.clientX - from[0]) < 5) return;
      if (!moved) { moved = true; el.setPointerCapture(e.pointerId); }
      el.scrollLeft = from[1] - (e.clientX - from[0]);
    });
    el.addEventListener("pointerup", () => { from = null; });
    el.addEventListener("click", (e) => { if (moved) { e.stopPropagation(); e.preventDefault(); moved = false; } }, true);
    el.addEventListener("wheel", (e) => { if (el.scrollWidth > el.clientWidth && Math.abs(e.deltaY) > Math.abs(e.deltaX)) { el.scrollLeft += e.deltaY; e.preventDefault(); } }, { passive: false });
  }
  const road = (stops, empty) => stops.length ? `<div class="ex-road"><div class="ex-line">${stops.map((s, i) =>
    `<button class="ex-stop ${i % 2 ? "low" : ""}" data-stop="${i}"><i style="background:${s.colour}"></i><b>${esc(s.name)}</b><small>${esc(s.sub)}</small></button>`).join("")}</div></div>` : `<p class="subtle">${empty}</p>`;

  /* ---------------------------------------------------------------- My progress: your route */
  const routeSlot = () => `<div id="route"><p class="subtle">Drag sideways · tap a stop</p><div id="routeRoad"></div><div class="ex-picked" id="routePick" aria-live="polite"></div></div>`;
  function route(o) {
    const box = document.getElementById("routeRoad"); if (!box) return;
    const all = o.route || [];
    const names = { started: "started", mastered: "mastered", due: "revision due", gap: "with an open gap" };
    document.querySelectorAll("[data-route]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.route === state.route)));
    const shown = all.filter((s) => !state.route || s.tags.includes(state.route));
    box.innerHTML = road(shown.map((s) => ({ name: s.title, sub: `${s.subject_name} · ${s.status}`, colour: TONE[s.tone] || TONE[""] })),
      state.route ? `Nothing ${names[state.route]} right now.` : "Your route appears as you start objectives.");
    const picked = document.getElementById("routePick"); picked.innerHTML = "";
    const el = box.querySelector(".ex-road"); if (!el) return;
    slide(el);
    el.addEventListener("click", (e) => {
      const b = e.target.closest("[data-stop]"); if (!b) return;
      const s = shown[Number(b.dataset.stop)];
      el.querySelectorAll(".ex-stop").forEach((x) => x.classList.toggle("on", x === b));
      picked.innerHTML = `<span class="grow"><strong>${esc(s.title)}</strong><span class="subtle block">${esc(s.code)} · ${esc(s.subject_name)} · ${esc(s.status)}</span></span>`;
    });
  }
  function routeFilter(key) { state.route = state.route === key ? "" : key; route(S.over); }

  /* ---------------------------------------------------------------- Session history: the time road */
  function timeRoad(rows) {
    const box = document.getElementById("timeRoad"); if (!box) return;
    const order = rows.slice().reverse().slice(-80);              // oldest on the left
    box.innerHTML = road(order.map((s) => ({ name: s.title || s.subject_name, sub: `${s.when} · ${s.outcome}`, colour: TONE[s.tone] || TONE[""] })), "No sessions to show.") +
      `<div class="ex-picked" id="timePick" aria-live="polite">${order.length ? `<span class="subtle">Drag back in time. Tap a session to open it.</span>` : ""}</div>`;
    const el = box.querySelector(".ex-road"); if (!el) return;
    slide(el); el.scrollLeft = el.scrollWidth;
    el.addEventListener("click", (e) => {
      const b = e.target.closest("[data-stop]"); if (!b) return;
      const s = order[Number(b.dataset.stop)];
      el.querySelectorAll(".ex-stop").forEach((x) => x.classList.toggle("on", x === b));
      document.getElementById("timePick").innerHTML = `<span class="grow"><strong>${esc(s.title || s.subject_name)}</strong><span class="subtle block">${esc(s.when)} · ${esc(s.subject_name)} · ${esc(s.type)} · ${esc(s.outcome)} · ${s.minutes} min</span></span>` +
        `<button class="btn secondary sm" data-act="session-open" data-id="${s.session_id}">Open</button>`;
    });
  }

  /* ---------------------------------------------------------------- For parents: zoom in */
  const familySlot = () => `<article class="card gap-top" id="zoomCard">${cardHead("Zoom into progress", "Tap a subject, then a strand, then an objective")}<div id="zoomPath" class="ex-path"></div><div id="zoomTiles"></div><div class="ex-picked tall" id="zoomPick" data-lo=""></div></article>`;
  function family(data) {
    const tiles = document.getElementById("zoomTiles"); if (!tiles) return;
    const rows = data.rows;
    const bar = (list) => `<span class="ex-mix">${WORDS.map(([t, n]) => { const c = list.filter((r) => r.tone === t).length; return c ? `<span style="flex:${c};background:${TONE[t]}" title="${n}: ${c}"></span>` : ""; }).join("")}</span>` +
      `<small>${list.filter((r) => r.tone !== "").length} of ${list.length} started</small>`;
    function draw() {
      const [code, strand] = state.family;
      const inSubject = rows.filter((r) => r.subject_code === code), inStrand = inSubject.filter((r) => r.strand === strand);
      document.getElementById("zoomPath").innerHTML = `<button data-zoom="0">All subjects</button>${code && inSubject.length ? `<span>›</span><button data-zoom="1">${esc(inSubject[0].subject_name)}</button>` : ""}${strand ? `<span>›</span><b>${esc(strand)}</b>` : ""}`;
      if (strand && inStrand.length) tiles.innerHTML = `<div class="ex-tiles small">${inStrand.map((r) => `<button data-lo="${r.lo_id}" style="border-left-color:${TONE[r.tone] || TONE[""]}"><strong>${esc(r.title)}</strong><small>${esc(r.status)}</small></button>`).join("")}</div>`;
      else {
        const key = code && inSubject.length ? "strand" : "subject_code", list = key === "strand" ? inSubject : rows;
        tiles.innerHTML = `<div class="ex-tiles">${[...new Set(list.map((r) => r[key]))].map((v) => { const here = list.filter((r) => r[key] === v); return `<button data-go="${esc(v)}"><strong>${esc(key === "strand" ? v : here[0].subject_name)}</strong>${bar(here)}</button>`; }).join("") || `<p class="subtle">No objectives yet.</p>`}</div>`;
      }
      tiles.firstElementChild && tiles.firstElementChild.classList.add("ex-in");
    }
    document.getElementById("zoomCard").addEventListener("click", (e) => {
      const go = e.target.closest("[data-go]"), up = e.target.closest("[data-zoom]"), lo = e.target.closest("#zoomTiles [data-lo]"), pickBox = document.getElementById("zoomPick");
      if (go) state.family = state.family.length ? [state.family[0], go.dataset.go] : [go.dataset.go];
      else if (up) state.family = state.family.slice(0, Number(up.dataset.zoom));
      else if (lo) { detail(pickBox, Number(lo.dataset.lo), "parent"); return; }
      else return;
      pickBox.innerHTML = ""; pickBox.dataset.lo = ""; draw();
    });
    draw();
  }

  /* ---------------------------------------------------------------- Credit usage: months and weeks */
  const monthSlot = () => `<article class="card gap-bottom" id="months"></article>`;
  function months(recent) {
    const card = document.getElementById("months"); if (!card) return;
    const now = new Date();
    if (!state.month) state.month = [now.getFullYear(), now.getMonth()];
    const [y, m] = state.month, last = new Date(y, m + 1, 0).getDate();
    const weeks = [];
    for (let d = 1; d <= last; d += 7) {
      const from = ymd(new Date(y, m, d)), to = ymd(new Date(y, m, Math.min(d + 6, last)));
      const used = recent.filter((r) => USED(r)).filter((r) => { const day = ymd(new Date(r.at * 1000)); return day >= from && day <= to; }).reduce((a, r) => a - r.amount, 0);
      // the server sends only the latest lines: a week older than they reach is unknown, not zero
      const unknown = recent.length >= 15 && to < ymd(new Date(recent[recent.length - 1].at * 1000));
      weeks.push({ from, to, used, unknown, label: `${d}–${Math.min(d + 6, last)}` });
    }
    const max = Math.max(1, ...weeks.map((w) => w.used));
    const range = S.range || {};
    card.innerHTML = `<div class="card-header"><div><h2>Month by month</h2><div class="subtle">Move between months · tap a week to list it below</div></div>` +
      `<div class="row"><button class="btn secondary sm" data-month="-1" aria-label="Earlier month">‹</button><strong>${new Date(y, m, 1).toLocaleDateString("en-IN", { month: "long", year: "numeric" })}</strong>` +
      `<button class="btn secondary sm" data-month="1" aria-label="Later month" ${y === now.getFullYear() && m === now.getMonth() ? "disabled" : ""}>›</button></div></div>` +
      `<div class="ex-weeks">${weeks.map((w) => `<button data-week="${w.from}|${w.to}" aria-pressed="${range.from === w.from && range.to === w.to}" ${w.unknown ? 'title="Older than the list the server sends"' : ""}><b>${w.unknown ? "–" : credits(w.used)}</b><span class="ex-col"><span style="height:${(100 * w.used / max).toFixed(0)}%"></span></span><small>${w.label}</small></button>`).join("")}</div>`;
    card.onclick = (e) => {
      const mv = e.target.closest("[data-month]"), wk = e.target.closest("[data-week]");
      if (mv) { const d = new Date(y, m + Number(mv.dataset.month), 1); state.month = [d.getFullYear(), d.getMonth()]; months(recent); }
      else if (wk) { const [from, to] = wk.dataset.week.split("|"); S.range = { key: "", from, to }; S.ledgerAll = false; keepScroll(renderCredits); }
    };
  }

  window.addEventListener("resize", paint);
  return { meaning, bindMeaning, mapSlot, map, paint, routeSlot, route, routeFilter, timeRoad, familySlot, family, monthSlot, months,
    seen: () => ({ nodes, drawn, state }), pick };
})();
