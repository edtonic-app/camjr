/* Ways to move through each screen (0.29.0): a curriculum map that turns, a route, a time road, zooming, dragging.
   Each sits beside what the screen already had; nothing here replaces a list or a button. */
"use strict";
const Explore = (() => {
  const state = { yaw: 0.6, pitch: 0.35, zoom: 1, focus: [0, 0, 0], pick: null, hover: null, open: 1, who: "student", route: "", cam: 0, family: [], month: null, tray: null };
  const TONE = { mastered: "#4fe0c0", provisional: "#9bdcff", learning: "#ffbd5c", missing: "#ff7fae", "": "#8496bd" };
  const WORDS = [["mastered", "Mastery confirmed"], ["provisional", "Provisional / demonstrated"], ["learning", "Learning"], ["missing", "Needs review"], ["", "Not started"]];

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
  // what the student reads about their progress, in plain words (0.32.3): the records keep their own wording
  const STEP_WORDS = ["Not demonstrated yet", "Can recall it", "Understands it", "Can use it", "Can analyse it", "Can judge it and make something with it"];
  function plainReason(o) {
    const r = String(o.reason || o.status_reason || "");
    const pct = (r.match(/(\d+)%/) || [])[1];
    if (/Independent practice recorded/i.test(r)) return "You have practised this on your own. Your understanding hasn't been assessed yet.";
    if (/Introduced; no independent/i.test(r)) return "You have been introduced to this, but you haven't tried it on your own yet.";
    if (/No activity recorded/i.test(r)) return "You haven't started this yet.";
    if (/Conflicting recent results/i.test(r)) return "Your recent results don't agree, so a short check is the best next step.";
    if (/below 60%/i.test(r)) return `Your latest check was ${pct}%. Work on the parts you found difficult.`;
    if (/60-79%/i.test(r)) return `Your latest check was ${pct}%. Keep practising to reach 80%.`;
    if (/80% or above/i.test(r)) return `Your latest check was ${pct}%. That shows you understand it.`;
    return r;
  }
  // five steps with a name at each end and the state in words, so colour is never the only signal
  function progress(o, n) {
    const status = STEP_WORDS[n] || STEP_WORDS[0];
    return `<div class="ex-progress"><div class="ex-scale"><span aria-hidden="true">Not demonstrated</span>` +
      `<p class="ex-level" role="img" aria-label="Understanding level: ${esc(status)}, ${n} of 5">${[1, 2, 3, 4, 5].map((i) => `<i class="${i <= n ? "on" : ""}"></i>`).join("")}</p><span aria-hidden="true">Mastered</span></div>` +
      `<p class="ex-status"><strong>${esc(status)}</strong> · ${n} of 5</p>${plainReason(o) ? `<p class="subtle">${esc(plainReason(o))}</p>` : ""}</div>`;
  }
  function meaningBody(o, who) {
    const verb = expects(o.text);
    // the highest step shown without help; the last two kinds of thinking share the fifth dot
    const n = Object.entries(o.steps || {}).reduce((m, [k, v]) => (v.shown ? Math.max(m, LEVEL[k] || 0) : m), 0);
    if (who === "parent") {
      return `<h4>Where it stands</h4><p>${o.sessions ? `${o.sessions} finished lesson${o.sessions === 1 ? "" : "s"} on this.` : "No finished lesson on this yet."}` +
        `${o.last_score === null || o.last_score === undefined ? " No score recorded yet." : ` Latest score: ${Math.round(o.last_score)}%.`}</p>` +
        `<h4>How you can help, without knowing the subject</h4><ul class="bullets"><li>Ask: “Can you teach me this in your own words?”</li>` +
        `<li>Ask for one example of their own, not one from the lesson.</li>${verb ? `<li>The wording starts with “${esc(verb[0])}”: ${esc(verb[1].replace("you ", "they "))}</li>` : ""}</ul>` +
        `<h4>Understanding level</h4>${progress(o, n)}`;
    }
    return `<h4>What you should be able to do</h4>${verb ? `<p>${esc(verb[1])}</p>` : ""}` +
      `<ul class="bullets"><li>Do it without looking at your notes.</li><li>Use it on something new.</li><li>Say where a common mistake could happen.</li></ul>` +
      `<h4>Your progress</h4>${progress(o, n)}`;
  }
  function meaning(o, who = state.who) {
    const plain = (o.plain || "").trim();
    const tab = (k, n) => `<button class="tab-btn ${who === k ? "active" : ""}" data-who="${k}" aria-pressed="${who === k}">${n}</button>`;
    return `<div class="ex-meaning"><h4>What you need to understand</h4><p>${esc(plain || o.text)}</p>${plain && plain !== o.text ? `<p class="subtle">Official wording: ${esc(o.text)}</p>` : ""}` +
      `<div class="tab-group" role="group" aria-label="Who is reading">${tab("student", "Student view")}${tab("parent", "Parent view")}</div><div class="ex-who">${meaningBody(o, who)}</div></div>`;
  }
  function bindMeaning(root, o) {
    root.addEventListener("click", (e) => {
      const b = e.target.closest("[data-who]"); if (!b) return;
      state.who = b.dataset.who;
      root.querySelectorAll("[data-who]").forEach((x) => { x.classList.toggle("active", x === b); x.setAttribute("aria-pressed", String(x === b)); });
      root.querySelector(".ex-who").innerHTML = meaningBody(o, state.who);
    });
  }
  async function detail(panel, loId, who) {
    panel.innerHTML = `<p class="subtle">Opening…</p>`;
    panel.dataset.lo = loId;
    const o = await api("objective", { lo_id: loId });
    if (!o || !o.lo_id || panel.dataset.lo !== String(loId)) return;
    const box = document.createElement("div");
    box.innerHTML = `<div class="eyebrow">${esc(o.code)} · ${esc(o.strand)}</div><h3>${esc(o.title)}</h3>${meaning(o, who || state.who)}` +
      `${(o.prerequisites || []).length ? `<h4>Builds on</h4><p>${o.prerequisites.map((p) => esc(p.title)).join(" · ")}</p>` : ""}` +
      `<div class="row wrap"><button class="btn" data-preview="${o.lo_id}">Practise</button></div>`;
    panel.innerHTML = ""; panel.appendChild(box); bindMeaning(box, o);
  }

  /* ---------------------------------------------------------------- the curriculum map you can turn */
  let nodes = [], edges = [], canvas = null, drawn = [];
  const GHOST = 0.05, CLICKABLE = 0.3;                     // anything fainter than CLICKABLE is background: no name, no click
  function sphere(i, n, r) {                      // n points spread evenly over a ball
    if (n === 1) return [0, r * 0.7, 0];
    const y = 1 - 2 * (i + 0.5) / n, ring = Math.sqrt(1 - y * y), a = i * 2.39996;
    return [r * ring * Math.cos(a), r * y, r * ring * Math.sin(a)];
  }
  const plus = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
  function layout(data, subject) {
    nodes = []; edges = [];
    const rows = data.rows.filter((r) => !subject || r.subject_code === subject);
    const codes = [...new Set(rows.map((r) => r.subject_code))], byLo = {};
    codes.forEach((code, i) => {
      const a = i * 2 * Math.PI / codes.length;
      const centre = codes.length === 1 ? [0, 0, 0] : [260 * Math.cos(a), 0, 260 * Math.sin(a)];
      const mine = rows.filter((r) => r.subject_code === code), strands = [...new Set(mine.map((r) => r.strand))];
      const hub = nodes.push({ kind: "subject", at: centre, name: mine[0].subject_name, code }) - 1;
      strands.forEach((name, j) => {
        const here = mine.filter((r) => r.strand === name), at = plus(centre, sphere(j, strands.length, codes.length === 1 ? 230 : 125));
        const s = nodes.push({ kind: "strand", at, name, code }) - 1;
        edges.push([hub, s, "tree"]);
        here.forEach((r, k) => {
          const n = nodes.push({ kind: "lo", at: plus(at, sphere(k, here.length, 14 + 8 * Math.sqrt(here.length))), name: r.title, code: r.subject_code, row: r }) - 1;
          byLo[r.lo_id] = n; edges.push([s, n, "tree"]);
        });
      });
    });
    (data.links || []).forEach(([from, to]) => { if (byLo[from] !== undefined && byLo[to] !== undefined) edges.push([byLo[from], byLo[to], "link"]); });
  }
  // a dot with what it belongs to and what it builds on
  function focused(i = state.pick) {
    if (i === null || !nodes[i]) return null;
    const set = new Set([i]);
    const down = (j) => edges.forEach(([a, b, kind]) => { if (kind === "tree" && a === j) { set.add(b); down(b); } });
    const up = (j) => edges.forEach(([a, b, kind]) => { if (kind === "tree" && b === j) { set.add(a); up(a); } });
    up(i);
    if (nodes[i].kind === "lo") edges.forEach(([a, b, kind]) => { if (kind === "link" && (a === i || b === i)) { set.add(a); set.add(b); } });
    else down(i);
    return set;
  }
  // the group being looked at: a picked subject or strand, or the strand of a picked objective
  function hubOf(i) {
    if (i === null || !nodes[i]) return null;
    if (nodes[i].kind !== "lo") return i;
    const e = edges.find(([, b, kind]) => kind === "tree" && b === i);
    return e ? e[0] : null;
  }
  // that group is laid out flat in front, in two columns, so no name sits on another; the rest stays far behind
  function fan(hub, W, full) {
    const H = full - 40;                                 // the zoom buttons keep the bottom strip
    const kids = edges.filter(([a, , kind]) => kind === "tree" && a === hub).map((e) => e[1]);
    const rows = Math.ceil(kids.length / 2), gap = Math.min(36, (H - 56) / Math.max(1, rows)), out = new Map();
    out.set(hub, { x: W / 2, y: H / 2, side: 0 });
    kids.forEach((j, k) => {
      const side = k < rows ? -1 : 1, row = k < rows ? k : k - rows, count = side < 0 ? rows : kids.length - rows;
      const y = H / 2 + (row - (count - 1) / 2) * gap, bend = 1 - Math.pow((y - H / 2) / (H / 2), 2);
      out.set(j, { x: W / 2 + side * W * (0.11 + 0.07 * bend), y, side });
    });
    return out;
  }
  const FILLER = new Set("a an the of to and or in on for with how what why that is are be as by from their its some different use using".split(" "));
  function brief(name) {
    const words = String(name).replace(/…$/, "").split(/\s+/);
    const kept = words.filter((w) => !FILLER.has(w.toLowerCase()));
    const out = (kept.length ? kept : words).slice(0, 3).join(" ").replace(/[,;:.]$/, "");
    return out.length > 28 ? out.slice(0, 26) + "…" : out;
  }
  function paint() {
    if (!canvas || !canvas.isConnected) return;
    const ratio = window.devicePixelRatio || 1, W = canvas.clientWidth, H = canvas.clientHeight;
    if (canvas.width !== Math.round(W * ratio) || canvas.height !== Math.round(H * ratio)) { canvas.width = Math.round(W * ratio); canvas.height = Math.round(H * ratio); }   // else dots turn oval
    const g = canvas.getContext("2d"), css = getComputedStyle(canvas);
    g.setTransform(ratio, 0, 0, ratio, 0, 0); g.clearRect(0, 0, W, H);
    const cy = Math.cos(state.yaw), sy = Math.sin(state.yaw), cp = Math.cos(state.pitch), sp = Math.sin(state.pitch);
    const fit = Math.min(W / 800, H / 520) * state.zoom;
    drawn = nodes.map((n) => {
      const x = n.at[0] - state.focus[0], y = n.at[1] - state.focus[1], z = n.at[2] - state.focus[2];
      const x1 = x * cy + z * sy, z1 = z * cy - x * sy, y1 = y * cp - z1 * sp, z2 = z1 * cp + y * sp;
      const k = 900 / Math.max(300, 900 + z2) * fit;
      return { x: W / 2 + x1 * k, y: H / 2 + y1 * k, z: z2, k };
    });
    const q = (S.map.query || "").trim().toLowerCase();
    const hit = (n) => !q || (n.kind === "lo" && `${n.row.code} ${n.row.title} ${n.row.text} ${n.row.strand}`.toLowerCase().includes(q));
    // The foreground stands alone; everything else is a faint ghost. The foreground is: what a search found, or the
    // group that was tapped (laid out flat), or the branch under the pointer, or else whatever is turned to the front.
    const hub = q ? null : hubOf(state.pick), spread = hub === null ? null : fan(hub, W, H);
    const near = !q && !spread ? focused(state.hover) : null;
    const linked = spread && nodes[state.pick].kind === "lo" ? focused(state.pick) : null;
    if (spread) spread.forEach((to, i) => {
      const p = drawn[i], t = state.open;
      p.x += (to.x - p.x) * t; p.y += (to.y - p.y) * t; p.side = to.side; p.k = 1; p.z = 0;
    });
    const front = (z) => (z <= 0 ? 1 : Math.max(0.06, 1 - z / 90));
    const shade = (i) => {
      if (q) return hit(nodes[i]) ? 1 : GHOST;
      if (spread) {
        if (linked && linked.has(i) && nodes[i].kind === "lo") return 1;
        if (!spread.has(i)) return GHOST;
        return linked && i !== hub ? 0.4 : 1;
      }
      if (near) return near.has(i) ? 1 : GHOST;
      return nodes[i].kind === "subject" ? Math.max(0.45, front(drawn[i].z)) : front(drawn[i].z);
    };
    drawn.forEach((p, i) => { p.a = shade(i); p.box = null; });
    edges.forEach(([a, b, kind]) => {
      const p = drawn[a], r = drawn[b], link = kind === "link", weak = Math.min(p.a, r.a);
      const mine = link && (state.pick === a || state.pick === b);
      g.strokeStyle = link ? "#ffbd3a" : css.color;
      g.globalAlpha = mine ? 0.9 : weak <= 0.1 ? 0.02 : link ? 0.7 * weak : (spread || near ? 0.35 : 0.16) * weak;
      g.lineWidth = link ? 1.4 : 1;
      g.beginPath(); g.moveTo(p.x, p.y); g.lineTo(r.x, r.y); g.stroke();
      if (link && g.globalAlpha > 0.1) { const t = Math.atan2(r.y - p.y, r.x - p.x); g.beginPath(); g.moveTo(p.x, p.y); g.lineTo(p.x + 9 * Math.cos(t - 0.4), p.y + 9 * Math.sin(t - 0.4)); g.moveTo(p.x, p.y); g.lineTo(p.x + 9 * Math.cos(t + 0.4), p.y + 9 * Math.sin(t + 0.4)); g.stroke(); }
    });
    const order = nodes.map((n, i) => i).sort((a, b) => drawn[a].a - drawn[b].a || drawn[b].z - drawn[a].z);
    order.forEach((i) => {
      const n = nodes[i], p = drawn[i];
      p.r = Math.max(2.5, Math.min(n.kind === "subject" ? 17 : n.kind === "strand" ? 11 : 8, (n.kind === "subject" ? 15 : n.kind === "strand" ? 9 : 6) * p.k));
      g.globalAlpha = p.a;
      g.fillStyle = n.kind === "lo" ? TONE[n.row.tone] || TONE[""] : n.kind === "subject" ? "#63a4ff" : "#9d8cff";
      g.beginPath(); g.arc(p.x, p.y, p.r, 0, 7); g.fill();
      if (state.pick === i || (q && hit(n))) { g.strokeStyle = css.color; g.lineWidth = 2; g.beginPath(); g.arc(p.x, p.y, p.r + 4, 0, 7); g.stroke(); }
    });
    // names last, only for the foreground, a few words each, and never on top of one another
    const wants = (i) => {
      const n = nodes[i], p = drawn[i];
      if (i === state.pick) return 0;
      if (p.a < CLICKABLE) return null;                   // the faded background carries no names
      if (spread) return spread.has(i) || p.a === 1 ? 1 : null;
      if (q) return hit(n) && n.kind === "lo" ? 2 : null;
      if (near) return near.has(i) ? (n.kind === "lo" ? 2 : 1) : null;
      if (n.kind === "subject") return 1;
      if (p.a < 0.75) return null;
      if (n.kind === "strand") return state.zoom > 1.1 || S.map.subject ? 2 : null;
      return state.zoom > 2.4 ? 3 : null;
    };
    const taken = [];
    order.slice().reverse().map((i) => [wants(i), i]).filter(([w]) => w !== null).sort((a, b) => a[0] - b[0]).forEach(([, i]) => {
      const n = nodes[i], p = drawn[i], side = spread && spread.has(i) ? p.side : 0;
      let text = n.kind === "lo" ? brief(n.name) : n.name.length > 30 ? n.name.slice(0, 28) + "…" : n.name;
      g.font = `${n.kind === "subject" ? "600 14px" : i === state.pick || i === hub ? "600 13px" : "12px"} Inter, "Segoe UI", sans-serif`;
      const room = side < 0 ? p.x - p.r - 12 : side > 0 ? W - p.x - p.r - 12 : W - 8;
      while (text.length > 4 && g.measureText(text).width > room) text = text.slice(0, -2) + "…";
      const w = g.measureText(text).width;
      const x = side < 0 ? p.x - p.r - 7 - w : side > 0 ? p.x + p.r + 7 : p.x - w / 2, y = side ? p.y + 4 : p.y - p.r - 6;
      const box = [x - 3, y - 12, x + w + 3, y + 3];
      if (box[2] < 0 || box[0] > W || box[3] < 0 || box[1] > H) return;
      if (i !== state.pick && taken.some((t) => box[0] < t[2] && box[2] > t[0] && box[1] < t[3] && box[3] > t[1])) return;
      taken.push(box); p.box = box;                      // the name can be clicked too
      g.globalAlpha = p.a < 0.5 ? 0.6 : 1; g.fillStyle = css.color; g.textAlign = "left";
      g.fillText(text, x, y);
    });
    g.globalAlpha = 1;
  }
  function glide(to, zoom) {                      // moves only to take you where you tapped, then stops
    const from = state.focus.slice(), z0 = state.zoom, t0 = performance.now(), still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const opening = state.open < 1;
    const step = (now) => {
      const t = still ? 1 : Math.min(1, (now - t0) / 350), e = 1 - Math.pow(1 - t, 3);
      if (opening) state.open = e;
      state.focus = from.map((v, i) => v + (to[i] - v) * e); state.zoom = z0 + (zoom - z0) * e;
      paint(); if (t < 1) requestAnimationFrame(step);
    };
    requestAnimationFrame(step);
  }
  function pick(i) {
    if (i === state.pick) return wholeMap();                     // tapping what is open closes it
    const n = nodes[i], panel = document.getElementById("mapDetail");
    if (hubOf(i) !== hubOf(state.pick)) state.open = 0;        // a new group opens out from where it was
    state.pick = i; state.hover = null;
    if (n.kind === "lo") { glide(n.at, Math.max(state.zoom, 1.3)); detail(panel, n.row.lo_id); }
    else {
      glide(n.at, n.kind === "subject" ? 1.2 : 1.4);
      const mine = nodes.map((m, j) => [m, j]).filter(([m]) => m.kind === "lo" && m.code === n.code && (n.kind === "subject" || m.row.strand === n.name));
      panel.dataset.lo = "";
      panel.innerHTML = `<div class="eyebrow">${n.kind}</div><h3>${esc(n.name)}</h3><p class="subtle">${mine.length} objectives. Tap one.</p><div class="ex-list">` +
        mine.map(([m, j]) => `<button data-node="${j}"><i style="background:${TONE[m.row.tone] || TONE[""]}"></i>${esc(m.name)}</button>`).join("") + `</div>`;
    }
  }
  function wholeMap() { state.pick = null; state.hover = null; state.open = 1; glide([0, 0, 0], 1); const p = document.getElementById("mapDetail"); p.dataset.lo = ""; p.innerHTML = mapHelp(); }
  const mapHelp = () => `<h3>Pick a dot</h3><p class="subtle">Drag to turn the map. Scroll, or use + and −, to move closer. Tap a dot: its group comes to the front and the rest fades back.</p>` +
    `<div class="ex-legend">${WORDS.map(([t, n]) => `<span><i style="background:${TONE[t]}"></i>${n}</span>`).join("")}</div>` +
    `<p class="subtle">${edges.some((e) => e[2] === "link") ? "A yellow line is a checked link: one objective builds on the other (the arrow points to the earlier one)." : "No checked “builds on” links are loaded yet, so none are drawn."}</p>`;
  const mapSlot = () => `<article class="card ex-map"><div class="ex-stage"><canvas id="map3d" tabindex="0" aria-label="Curriculum map in three dimensions. Arrow keys turn it, plus and minus move closer. The same objectives are listed in the table below."></canvas>` +
    `<div class="ex-zoom"><button data-z="1.25" aria-label="Closer">+</button><button data-z="0.8" aria-label="Further">−</button><button data-z="0">Whole map</button></div></div><div class="ex-detail" id="mapDetail"></div></article>`;
  let lastSubject = null;
  const resized = window.ResizeObserver ? new ResizeObserver(() => requestAnimationFrame(paint)) : null;
  function map(data) {
    canvas = document.getElementById("map3d"); if (!canvas || !data.rows.length) return;
    if (resized) { resized.disconnect(); resized.observe(canvas); }
    layout(data, S.map.subject);
    if (lastSubject !== S.map.subject) { state.focus = [0, 0, 0]; state.zoom = 1; lastSubject = S.map.subject; }
    state.pick = null; state.hover = null; state.open = 1;
    document.getElementById("mapDetail").innerHTML = mapHelp();
    let from = null, moved = false;
    canvas.addEventListener("pointerdown", (e) => { from = [e.clientX, e.clientY]; moved = false; canvas.setPointerCapture(e.pointerId); });
    // what is at a point: a dot, or its name. The faded background is not there to be clicked.
    const under = (e) => {
      const r = canvas.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;
      let best = -1, near = 14;
      drawn.forEach((p, i) => { const d = Math.hypot(p.x - x, p.y - y) - p.r * 0.5; if (p.a >= CLICKABLE && d < near) { near = d; best = i; } });
      if (best >= 0) return best;
      drawn.forEach((p, i) => { const b = p.box; if (p.a >= CLICKABLE && b && x >= b[0] - 4 && x <= b[2] + 4 && y >= b[1] - 4 && y <= b[3] + 4) best = i; });
      return best;
    };
    const hover = (i) => { if (i !== state.hover) { state.hover = i; canvas.style.cursor = i === null ? "" : "pointer"; paint(); } };
    canvas.addEventListener("pointerleave", () => hover(null));
    canvas.addEventListener("pointermove", (e) => {
      if (!from) { const i = under(e); if (state.pick === null) hover(i < 0 ? null : i); else canvas.style.cursor = i < 0 ? "" : "pointer"; return; }
      const dx = e.clientX - from[0], dy = e.clientY - from[1];
      if (!moved && Math.hypot(dx, dy) < 4) return;
      moved = true; from = [e.clientX, e.clientY];
      state.yaw -= dx * 0.008; state.pitch = Math.max(-1.3, Math.min(1.3, state.pitch + dy * 0.008)); paint();
    });
    canvas.addEventListener("pointerup", (e) => {
      if (from && !moved) { const i = under(e); if (i >= 0) pick(i); }
      from = null;
    });
    const zoomBy = (k) => { state.zoom = Math.max(0.5, Math.min(5, state.zoom * k)); paint(); };
    canvas.addEventListener("wheel", (e) => { e.preventDefault(); zoomBy(e.deltaY < 0 ? 1.12 : 0.89); }, { passive: false });
    canvas.addEventListener("keydown", (e) => {
      if (e.key === "ArrowLeft" || e.key === "ArrowRight") state.yaw += e.key === "ArrowLeft" ? 0.15 : -0.15;
      else if (e.key === "ArrowUp" || e.key === "ArrowDown") state.pitch = Math.max(-1.3, Math.min(1.3, state.pitch + (e.key === "ArrowUp" ? -0.15 : 0.15)));
      else if (e.key === "+" || e.key === "=") state.zoom = Math.min(5, state.zoom * 1.2);
      else if (e.key === "-") state.zoom = Math.max(0.5, state.zoom / 1.2);
      else return;
      e.preventDefault(); paint();
    });
    canvas.closest(".ex-map").addEventListener("click", (e) => {
      const z = e.target.closest("[data-z]"), n = e.target.closest("[data-node]");
      if (z) { const k = Number(z.dataset.z); if (k) zoomBy(k); else wholeMap(); }
      if (n) pick(Number(n.dataset.node));
    });
    paint();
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

  /* ---------------------------------------------------------------- Overview: your route */
  const routeSlot = () => `<article class="card gap-bottom" id="route">${cardHead("Your route", "Drag sideways · tap a stop · tap a number above to show only those")}<div id="routeRoad"></div><div class="ex-picked" id="routePick" aria-live="polite"></div></article>`;
  function route(o) {
    const box = document.getElementById("routeRoad"); if (!box) return;
    const all = o.route || [];
    const names = { started: "started", mastered: "mastery confirmed", due: "revision due", gap: "with an open gap" };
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
      picked.innerHTML = `<span class="grow"><strong>${esc(s.title)}</strong><span class="subtle block">${esc(s.code)} · ${esc(s.subject_name)} · ${esc(s.status)}</span></span><button class="btn sm" data-preview="${s.lo_id}">Start</button>`;
    });
  }
  function routeFilter(key) { state.route = state.route === key ? "" : key; route(S.over); }

  /* ---------------------------------------------------------------- Session history: the time road */
  function timeRoad(rows) {
    const box = document.getElementById("timeRoad"); if (!box) return;
    const order = rows.slice().reverse().slice(-80);              // oldest on the left
    box.innerHTML = road(order.map((s) => ({ name: s.title || s.subject_name, sub: `${s.when} · ${s.status}`,
      colour: /missing/.test(s.status) ? TONE.missing : s.status === "completed" ? TONE.mastered : s.status === "partial" ? TONE.provisional : s.open ? TONE.learning : TONE[""] })), "No sessions to show.") +
      `<div class="ex-picked" id="timePick" aria-live="polite">${order.length ? `<span class="subtle">Drag back in time. Tap a session to open it.</span>` : ""}</div>`;
    const el = box.querySelector(".ex-road"); if (!el) return;
    slide(el); el.scrollLeft = el.scrollWidth;
    el.addEventListener("click", (e) => {
      const b = e.target.closest("[data-stop]"); if (!b) return;
      const s = order[Number(b.dataset.stop)];
      el.querySelectorAll(".ex-stop").forEach((x) => x.classList.toggle("on", x === b));
      document.getElementById("timePick").innerHTML = `<span class="grow"><strong>${esc(s.title || s.subject_name)}</strong><span class="subtle block">${esc(s.when)} · ${esc(s.subject_name)} · ${esc(s.type)} · ${esc(s.status)} · ${s.minutes} min</span></span>` +
        `${s.open ? `<button class="btn sm" data-act="resume" data-id="${s.session_id}">Resume</button>` : ""}<button class="btn secondary sm" data-act="session-open" data-id="${s.session_id}">Open</button>`;
    });
  }

  /* ---------------------------------------------------------------- Family & teacher: zoom in */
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

  /* ---------------------------------------------------------------- Practice studio: drag a topic to start */
  const traySlot = () => `<article class="card gap-bottom" id="trayCard">${cardHead("Pick a topic and drag it into the tray", "Or tap it")}<div class="ex-orbs" id="orbs"></div><div class="ex-tray" id="tray" aria-live="polite"></div></article>`;
  function tray(d) {
    const orbs = document.getElementById("orbs"); if (!orbs) return;
    const seen = new Set();
    const topics = d.recommended.map((r) => ({ lo_id: r.lo_id, title: r.title, subject: r.subject_code, why: r.reason }))
      .concat(d.mistakes.map((x) => ({ lo_id: x.lo_id, title: x.code, subject: x.subject_code, why: x.text })))
      .filter((t) => !seen.has(t.lo_id) && seen.add(t.lo_id));
    const box = document.getElementById("tray");
    function show() {
      const t = topics.find((x) => x.lo_id === state.tray);
      box.classList.toggle("full", !!t);
      box.innerHTML = t ? `<span class="grow"><strong>${esc(t.title)}</strong><span class="subtle block">${esc(t.why)}</span></span><button class="btn secondary sm" data-tray="clear">Take out</button><button class="btn" data-preview="${t.lo_id}">Set up practice →</button>`
        : `<span class="subtle">${topics.length ? "Drop a topic here." : "Nothing to recommend yet."}</span>`;
    }
    orbs.innerHTML = topics.map((t) => `<button class="ex-orb s-${esc(t.subject)}" data-orb="${t.lo_id}" title="${esc(t.why)}">${esc(t.title)}</button>`).join("");
    const choose = (id) => { state.tray = id; show(); };
    let drag = null;
    orbs.addEventListener("pointerdown", (e) => { const b = e.target.closest("[data-orb]"); if (!b) return; drag = { b, x: e.clientX, y: e.clientY, ghost: null }; b.setPointerCapture(e.pointerId); });
    orbs.addEventListener("pointermove", (e) => {
      if (!drag) return;
      if (!drag.ghost && Math.hypot(e.clientX - drag.x, e.clientY - drag.y) < 6) return;
      if (!drag.ghost) { drag.ghost = drag.b.cloneNode(true); drag.ghost.classList.add("ghost"); document.body.appendChild(drag.ghost); }
      drag.ghost.style.left = e.clientX + "px"; drag.ghost.style.top = e.clientY + "px";
      const r = box.getBoundingClientRect();
      box.classList.toggle("over", e.clientX > r.left && e.clientX < r.right && e.clientY > r.top && e.clientY < r.bottom);
    });
    const end = (e) => {
      if (!drag) return;
      const over = box.classList.contains("over"), dragged = !!drag.ghost;
      if (drag.ghost) drag.ghost.remove();
      box.classList.remove("over");
      if (e.type === "pointerup" && (over || !dragged)) choose(Number(drag.b.dataset.orb));
      drag = null;
    };
    orbs.addEventListener("pointerup", end); orbs.addEventListener("pointercancel", end);
    orbs.addEventListener("keydown", (e) => { const b = e.target.closest("[data-orb]"); if (b && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); choose(Number(b.dataset.orb)); } });
    box.addEventListener("click", (e) => { if (e.target.closest("[data-tray]")) choose(null); });
    show();
  }

  /* ---------------------------------------------------------------- Settings: stretch and move the lesson */
  const stripSlot = () => `<p class="subtle">Drag a block to move it. Drag its right edge to make it longer or shorter. Then save.</p><div class="ex-blocks" id="blocks"></div>`;
  function blocks() {
    const box = document.getElementById("blocks"); if (!box || !S.plan) return;
    const rows = S.plan.rows;
    box.innerHTML = rows.map((r, i) => (r.skip ? "" : `<div class="ex-block" data-block="${i}" style="flex:${Math.max(1, Number(r.minutes) || 1)} 1 0" title="${esc(r.title)}: ${r.minutes} minutes"><b>${esc(r.title)}</b><small>${r.minutes} min</small><span class="ex-grip" aria-hidden="true"></span></div>`)).join("");
    let drag = null;
    box.addEventListener("pointerdown", (e) => {
      const b = e.target.closest("[data-block]"); if (!b) return;
      const i = Number(b.dataset.block), total = Math.max(1, planTotal());
      drag = { b, i, x: e.clientX, grow: !!e.target.closest(".ex-grip"), minutes: Number(rows[i].minutes) || 1, per: box.clientWidth / total };
      b.setPointerCapture(e.pointerId); b.classList.add("moving"); e.preventDefault();
    });
    box.addEventListener("pointermove", (e) => {
      if (!drag) return;
      const dx = e.clientX - drag.x;
      if (drag.grow) {
        const v = Math.max(1, Math.min(90, Math.round(drag.minutes + dx / drag.per)));
        rows[drag.i].minutes = v;
        drag.b.style.flexGrow = v; drag.b.querySelector("small").textContent = v + " min";
        document.getElementById("planTotal").textContent = planTotal() + " minutes";
      } else drag.b.style.transform = `translateX(${dx}px)`;
    });
    const end = (e) => {
      if (!drag) return;
      if (!drag.grow && e.type === "pointerup" && Math.abs(e.clientX - drag.x) > 8) {
        const others = [...box.children].filter((c) => c !== drag.b);
        const after = others.filter((c) => { const r = c.getBoundingClientRect(); return e.clientX > r.left + r.width / 2; });
        const [moved] = rows.splice(drag.i, 1);
        const target = after.length ? Number(after[after.length - 1].dataset.block) : null;
        const at = target === null ? (others.length ? Number(others[0].dataset.block) - (Number(others[0].dataset.block) > drag.i ? 1 : 0) : 0) : target - (target > drag.i ? 1 : 0) + 1;
        rows.splice(at, 0, moved);
      }
      drag = null;
      keepScroll(renderSettings);
    };
    box.addEventListener("pointerup", end); box.addEventListener("pointercancel", end);
  }

  window.addEventListener("resize", paint);
  return { meaning, bindMeaning, mapSlot, map, paint, routeSlot, route, routeFilter, timeRoad, familySlot, family, monthSlot, months, traySlot, tray, stripSlot, blocks,
    seen: () => ({ nodes, drawn, state }) };
})();
