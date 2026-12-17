/* 0.52.0: villains in Power Up. The card on the Power Up page, and the six games. The questions come from the AI, already
   checked for shape by the app; everything here only draws and plays them. Three lives: lose them and the villain gets away. */
const Villains = (() => {
  let card = null, B = null, run = 0, lives = 3, box = null, want = null;
  let coll = { subject: "", kind: "", rows: null };
  let loading3d = null, three = false;
  /** 0.54.0: the 3D world behind the games. A computer that can't draw it plays the games as they were. */
  function load3d() {
    loading3d = loading3d || new Promise((ok) => {
      const s = document.createElement("script"); s.src = "villains3d.js";
      s.onload = () => ok(!!window.Villains3D && window.Villains3D.supported()); s.onerror = () => ok(false);
      document.head.appendChild(s);
    });
    return loading3d;
  }
  const fx = (name, data) => { if (three) window.Villains3D.event(name, data); };
  function stop3d() { if (three) window.Villains3D.stop(); three = false; if (box) box.classList.remove("three"); }
  async function start3d() {
    if (three || !(await load3d()) || !box || !B) return;
    try {
      const w = window.Villains3D.start(box, { game: B.game, art: B.art, art3d: B.art3d || {} });
      w.lost(() => stop3d());
      three = true; box.classList.add("three");
    } catch (err) { console.error("3D", err); stop3d(); }
  }
  const e = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const q = (s) => box.querySelector(s);
  const shuffle = (a) => a.map((x) => [Math.random(), x]).sort((p, r) => p[0] - r[0]).map((x) => x[1]);
  const later = (ms, f) => { const r = run; setTimeout(() => { if (r === run && box) f(); }, ms); };

  function cardHtml() {
    if (!card || card.state === "none") return "";
    if (card.state === "done") return `<article class="card vl-card vl-rest"><div class="eyebrow">Villains</div><strong>That's all for today.</strong><p class="subtle">You faced ${card.per_day}. More tomorrow.</p></article>`;
    const v = card.villain, img = v.art && v.art.taunting;
    return `<article class="card vl-card vl-${e(String(v.rarity || "").toLowerCase())}"><div class="vl-top"><strong>${e(v.name)}</strong><span>${e(v.rarity)}</span></div>
      <div class="vl-art">${img ? `<img src="${img}" alt="">` : `<span>?</span>`}</div>
      <p><span class="subtle">Lurks in</span> ${e(v.lurks)}</p>
      ${v.series ? `<p><span class="subtle">Spotted in</span> ${v.series} exam series</p>` : ""}
      <button class="btn lg vl-go" data-vl="tackle">${card.started ? "Back to the battle" : "Tackle the Villain"}</button>
      <p class="subtle vl-count">Villain ${card.done + 1} of ${card.per_day} today</p></article>`;
  }
  function paint() {
    const slot = document.getElementById("vl-slot"), c = document.getElementById("vl-coll");
    if (slot) slot.innerHTML = cardHtml();
    if (c) c.innerHTML = collHtml();
    renderSide();
  }
  async function refresh() {
    card = await api("villain_card");
    paint();
    if (coll.kind) loadDeck();
  }
  const dot = () => !!(card && card.dot);
  function badgeHtml() {
    const r = card && card.rank;
    if (!r) return "";
    return `<button type="button" class="vl-badge" data-vl="rank" title="Your Hunter rank"><span aria-hidden="true">⚔</span><b>${e(r.rank)}</b><small>${r.xp} XP</small></button>`;
  }
  function rankPop() {
    closeSheet();
    const r = card.rank, pct = r.next ? Math.round(100 * (r.xp - r.floor) / (r.next_at - r.floor)) : 100;
    sheet(`<div class="vl-pop"><div class="eyebrow">Hunter rank</div><h3>${e(r.rank)}</h3>
      <div class="vl-track"><i style="width:${pct}%"></i></div>
      <p>${r.xp} XP${r.next ? ` · ${r.next_at - r.xp} XP to ${e(r.next)}` : " · top rank"}</p><p>${r.caught} villain${r.caught === 1 ? "" : "s"} caught</p>
      <button class="btn" data-vl="collection">See my Collection</button></div>`);
  }
  function sheet(html) {
    const d = document.createElement("div"); d.id = "vl-sheet"; d.dataset.vl = "shut"; d.innerHTML = html;
    document.body.appendChild(d);
  }
  function closeSheet() { document.getElementById("vl-sheet")?.remove(); }

  // ---- Collections: decks by subject, then Captured and Uncaptured, then the cards in topic rows
  function collHtml() {
    const decks = (card && card.decks) || [];
    const head = (crumb) => `<div class="vl-coll-head"><h3>Collections</h3>${crumb}</div>`;
    if (!card) return "";
    if (!decks.length) return head("") + `<p class="subtle">Tackle a villain to start your collection.</p>`;
    const d = decks.find((x) => x.code === coll.subject);
    if (!d) return head("") + `<div class="vl-decks">${decks.map((x) => `<button class="vl-deck" data-vl="subject" data-code="${e(x.code)}"><b>${e(x.name)}</b><span>${x.captured} captured · ${x.uncaptured} uncaptured</span></button>`).join("")}</div>`;
    const back = `<button class="vl-link" data-vl="subject" data-code="">All subjects</button>`;
    if (!coll.kind) return head(back + `<span>${e(d.name)}</span>`) + `<div class="vl-decks">
      <button class="vl-deck" data-vl="kind" data-kind="captured"><b>Captured Cards</b><span>${d.captured}</span></button>
      <button class="vl-deck away" data-vl="kind" data-kind="uncaptured"><b>Uncaptured Cards</b><span>${d.uncaptured}</span></button></div>`;
    const crumb = back + `<button class="vl-link" data-vl="subject" data-code="${e(d.code)}">${e(d.name)}</button><span>${coll.kind === "captured" ? "Captured" : "Uncaptured"}</span>`;
    if (!coll.rows) return head(crumb) + `<p class="subtle">Opening…</p>`;
    if (!coll.rows.length) return head(crumb) + `<p class="subtle">${coll.kind === "captured" ? "No villains caught here yet." : "Nothing has got away from you here."}</p>`;
    return head(crumb) + coll.rows.map((row, i) => `<div class="vl-row"><h4>${e(row.topic)}</h4><div class="vl-spread">${row.cards.map((v, j) => {
      const img = v.art && v.art[coll.kind === "captured" ? "defeated" : "taunting"] || (v.art && v.art.taunting);
      return `<button class="vl-mini vl-${e(String(v.rarity || "").toLowerCase())}" data-vl="open-card" data-row="${i}" data-n="${j}"><span class="vl-art">${img ? `<img src="${img}" alt="">` : "?"}</span><b>${e(v.name)}</b></button>`; }).join("")}</div></div>`).join("");
  }
  async function loadDeck() {
    const at = coll, rows = await api("villain_deck", { subject: at.subject, kind: at.kind });
    if (at !== coll) return;
    coll.rows = rows || [];
    paint();
  }
  function bigCard(v) {
    const caught = coll.kind === "captured", img = v.art && v.art.taunting;
    sheet(`<div class="vl-flip"><div class="vl-inner">
      <div class="vl-face vl-${e(String(v.rarity || "").toLowerCase())}"><div class="vl-top"><strong>${e(v.name)}</strong><span>${e(v.rarity)}</span></div>
        <div class="vl-art">${img ? `<img src="${img}" alt="">` : "<span>?</span>"}</div>
        <p>Lurks in ${e(v.lurks)}</p>${v.series ? `<p>Spotted in ${v.series} exam series</p>` : ""}
        ${caught ? `<button class="btn" data-vl="flip">Turn the card over</button>` : `<button class="btn" data-vl="rematch" data-id="${e(v.id)}">Go after it (half XP)</button>`}</div>
      ${caught ? `<div class="vl-face back"><div class="eyebrow">Examiner's note</div><p class="vl-long">${e(v.note)}</p><button class="btn" data-vl="flip">Turn it back</button></div>` : ""}</div></div>`);
  }

  function open(name) {
    if (box) return;
    box = document.createElement("div"); box.id = "vl-battle";
    box.innerHTML = `<div class="vl-wrap"><div class="vl-bar"><button data-vl="leave">← Power Up</button><button data-vl="wrong" hidden>Something's wrong</button></div>
      <div class="vl-head"><b id="vl-name">${e(name || "")}</b><span id="vl-game"></span><span id="vl-lives"></span></div>
      <div id="vl-how"></div><div class="vl-stage"><div id="vl-body"><div class="vl-wait">The villain is getting ready…</div></div><div id="vl-big"></div></div></div>`;
    document.body.appendChild(box);
  }
  function close() { run++; stop3d(); if (box) box.remove(); box = null; B = null; want = null; refresh(); }
  async function tackle(vid) {
    closeSheet();
    open(vid ? "" : card && card.villain ? card.villain.name : "");
    want = { vid: vid || null, id: null };
    const mine = want, r = await api("villain_tackle", vid ? { vid } : {});
    if (mine !== want) return;
    if (!r) { close(); return; }
    mine.id = r.id;
    if (r.ready) begin(r.ready);
  }
  function arrived(out) {
    if (!box || B || !want || (want.id && out.id !== want.id)) return;
    if (out.error) { q("#vl-body").innerHTML = `<div class="vl-q">${e(out.error)}<button class="vl-btn go" data-vl="retry">Try again</button></div>`; return; }
    if (out.ready) begin(out.ready);
  }
  function begin(battle) {
    B = battle; run++; load3d(); lives = B.lives == null ? 3 : B.lives;
    q("#vl-name").textContent = B.name; q("#vl-game").textContent = B.game_name; q("#vl-how").textContent = B.how;
    q('[data-vl="wrong"]').hidden = false;
    hearts();
    if (lives <= 0) { end(false); return; }
    q("#vl-body").innerHTML = `<div class="vl-q vl-ready">${B.art.taunting ? `<img src="${B.art.taunting}" alt="">` : ""}<button class="vl-btn go" data-vl="start">START</button></div>`;
  }
  function hearts() { q("#vl-lives").textContent = "❤".repeat(Math.max(0, lives)) + "♡".repeat(3 - Math.max(0, lives)); }
  function big(t, c) { const b = q("#vl-big"); b.textContent = t; b.style.color = c; b.classList.remove("pop"); void b.offsetWidth; b.classList.add("pop"); }
  const hit = (t, data) => { big(t || "YES", "#7ee8fa"); fx(t === "LIAR" ? "liar" : "good", data); };
  /** A miss costs a life. Returns false when that was the last one, and ends the battle. */
  function miss(at) {
    lives--; hearts(); big("MISSED", "#e4405f"); fx("bad");
    api("villain_miss", { vid: B.id, rematch: !!B.rematch, at: at == null ? null : at });
    const s = q(".vl-stage"); s.classList.remove("shake"); void s.offsetWidth; s.classList.add("shake");
    if (lives <= 0) { later(1400, () => end(false)); return false; }
    return true;
  }
  async function end(won) {
    const mine = ++run;
    if (three) {      // let the ending play out in the world before the words come up
      fx(won ? "win" : "lose"); box.classList.add("finale");
      await new Promise((ok) => setTimeout(ok, won ? 3400 : 2200));
      if (mine !== run || !box) return;
      box.classList.remove("finale");
    }
    const b = B, art = won ? b.art.defeated || b.art.hurt || b.art.taunting : b.art.taunting;
    q('[data-vl="wrong"]').hidden = true; q("#vl-how").textContent = "";
    q("#vl-body").innerHTML = `<div class="vl-q vl-end">${art ? `<img src="${art}" alt="">` : ""}
      <h2>${won ? "Caught!" : "It got away."}</h2>${won ? `<div class="vl-xp">+${b.xp || 0} XP</div>` : ""}
      ${won ? `<p class="vl-note"><b>Examiner's note</b><br>${e(b.note)}</p>` : `<p class="vl-note">${e(b.name)} is in your Uncaptured cards. You can go after it again later.</p>`}
      <button class="vl-btn go" data-vl="done" disabled>Saving…</button></div>`;
    card = await api("villain_end", { vid: b.id, won, rematch: !!b.rematch });
    paint();
    const btn = box && q('[data-vl="done"]');
    if (btn) { btn.disabled = false; btn.textContent = !b.rematch && card && card.state === "ready" ? "Next villain" : "Done"; }
  }
  function hurt() { const p = q("#vl-face"); if (p && B.art.hurt) p.src = B.art.hurt; }

  // ---- figures: the AI gives coordinates (0 to 10, y up), the app draws them
  const X = (x) => 20 + x * 26, Y = (y) => 280 - y * 26;
  function figure(d) {
    if (!d) return "";
    const txt = (x, y, s) => `<text x="${x}" y="${y}" text-anchor="middle" dominant-baseline="middle">${e(s)}</text>`;
    const lines = (d.lines || []).map(([a, b, c, f, s]) => {
      let out = `<line x1="${X(a)}" y1="${Y(b)}" x2="${X(c)}" y2="${Y(f)}"/>`;
      if (s) { const len = Math.hypot(c - a, f - b) || 1; out += txt((X(a) + X(c)) / 2 - 15 * (f - b) / len, (Y(b) + Y(f)) / 2 - 15 * (c - a) / len, s); }
      return out; }).join("");
    const circles = (d.circles || []).map(([x, y, r, s]) => `<circle cx="${X(x)}" cy="${Y(y)}" r="${Math.max(0, r) * 26}"/>${s ? txt(X(x), Y(y), s) : ""}`).join("");
    const labels = (d.labels || []).map(([x, y, s]) => txt(X(x), Y(y), s)).join("");
    return `<svg class="vl-fig" viewBox="0 0 300 300" role="img" aria-label="Diagram">${lines}${circles}${labels}</svg>`;
  }
  function asDiagram(b) {
    const d = { lines: b.lines.map((l) => [...l, ""]), circles: [], labels: b.parts.map((p) => [p.at[0], p.at[1], p.icon]) };
    return figure(d);
  }
  /** Is her drawing the same picture as the target? Same corners joined up, every line pointing the same way (within 20°),
      parts and the right angle on the right corners. Size and position on the grid don't matter; which way it faces does. */
  function samePicture(t, mine) {
    const key = (p) => p[0] + "," + p[1];
    const points = (lines) => [...new Map(lines.flatMap((l) => [[key([l[0], l[1]]), [l[0], l[1]]], [key([l[2], l[3]]), [l[2], l[3]]]])).values()];
    const T = points(t.lines), M = points(mine.lines);
    if (!mine.lines.length) return "Draw the lines first.";
    if (T.length !== M.length || t.lines.length !== mine.lines.length) return "Not the right shape yet.";
    const has = new Set(mine.lines.flatMap((l) => [key(l.slice(0, 2)) + "|" + key(l.slice(2)), key(l.slice(2)) + "|" + key(l.slice(0, 2))]));
    const ix = (p) => T.findIndex((q2) => key(q2) === key(p));
    const edges = t.lines.map((l) => [ix(l.slice(0, 2)), ix(l.slice(2))]);
    const near = (a, b, c, d) => { let x = Math.atan2(b[1] - a[1], b[0] - a[0]) - Math.atan2(d[1] - c[1], d[0] - c[0]); x = Math.abs(Math.atan2(Math.sin(x), Math.cos(x))); return x < Math.PI / 9; };
    let why = "The shape is facing the wrong way.";
    const map = [], used = new Set();
    function fits(i) {
      if (i === T.length) {
        for (const p of t.parts) if (!mine.parts.some((m) => m.name === p.name && key(m.at) === key(M[map[ix(p.at)]]))) { why = `Check where the ${p.name} goes.`; return false; }
        if (mine.parts.length !== t.parts.length) { why = "There's something in the picture that shouldn't be."; return false; }
        if (t.right_angle && (!mine.right_angle || key(mine.right_angle) !== key(M[map[ix(t.right_angle)]]))) { why = "Check where the right angle is."; return false; }
        return true;
      }
      for (let j = 0; j < M.length; j++) {
        if (used.has(j)) continue;
        map[i] = j;
        if (edges.every(([a, b]) => Math.max(a, b) !== i || (has.has(key(M[map[a]]) + "|" + key(M[map[b]])) && near(T[a], T[b], M[map[a]], M[map[b]])))) {
          used.add(j); if (fits(i + 1)) return true; used.delete(j);
        }
      }
      return false;
    }
    return fits(0) ? "" : why;
  }
  const DECOYS = [["tree", "🌳"], ["house", "🏠"], ["car", "🚗"], ["flag", "🚩"], ["ladder", "🪜"], ["ball", "⚽"], ["boat", "⛵"], ["person", "🧍"]];
  function builder(d, solved) {
    const t = d.build, mine = { lines: [], parts: [], right_angle: null }, undo = [];
    let tool = "line", from = null, part = null, lock = false;
    const extra = shuffle(DECOYS.filter(([n, i]) => !t.parts.some((p) => p.name === n || p.icon === i))).slice(0, t.parts.length ? 2 : 0);
    const tray = shuffle([...t.parts.map((p) => [p.name, p.icon]), ...extra]);
    q("#vl-body").innerHTML = `<div class="vl-q">${e(d.ask)}<small>First draw the picture. Which way it faces matters; how big doesn't. Draw each side in one go.</small></div>
      <div class="vl-tools"><button data-tool="line" class="on">✏️ Line</button><button data-tool="angle">∟ Right angle</button><button data-tool="undo">↶ Undo</button></div>
      ${tray.length ? `<div class="vl-tray">${tray.map(([n, i]) => `<button data-part="${e(n)}" data-icon="${e(i)}"><span>${e(i)}</span>${e(n)}</button>`).join("")}</div>` : ""}
      <svg id="vl-board" viewBox="0 0 300 300"></svg><button class="vl-btn go" id="vl-check">CHECK MY PICTURE</button>`;
    const svg = q("#vl-board");
    const dotAt = (ev) => {
      const m = svg.getScreenCTM(); if (!m) return null;
      const p = new DOMPoint(ev.clientX, ev.clientY).matrixTransform(m.inverse()), x = Math.round((p.x - 20) / 26), y = Math.round((280 - p.y) / 26);
      return x >= 0 && x <= 10 && y >= 0 && y <= 10 ? [x, y] : null;
    };
    const draw = (to) => {
      let h = `<text x="150" y="8" class="c">N</text><text x="150" y="296" class="c">S</text><text x="6" y="152" class="c">W</text><text x="294" y="152" class="c">E</text>`;
      for (let x = 0; x <= 10; x++) for (let y = 0; y <= 10; y++) h += `<circle class="d" cx="${X(x)}" cy="${Y(y)}" r="2.4"/>`;
      h += mine.lines.map(([a, b, c, f]) => `<line x1="${X(a)}" y1="${Y(b)}" x2="${X(c)}" y2="${Y(f)}"/>`).join("");
      if (from && to) h += `<line class="ghost" x1="${X(from[0])}" y1="${Y(from[1])}" x2="${X(to[0])}" y2="${Y(to[1])}"/>`;
      if (from) h += `<circle class="sel" cx="${X(from[0])}" cy="${Y(from[1])}" r="7"/>`;
      if (mine.right_angle) h += `<rect class="ra" x="${X(mine.right_angle[0]) - 9}" y="${Y(mine.right_angle[1]) - 9}" width="18" height="18"/>`;
      h += mine.parts.map((p) => `<text class="p" x="${X(p.at[0])}" y="${Y(p.at[1])}">${e(p.icon)}</text>`).join("");
      svg.innerHTML = h;
    };
    const keep = () => undo.push(JSON.stringify(mine));
    const place = (p, at) => { keep(); mine.parts = mine.parts.filter((x) => x.name !== p.name); mine.parts.push({ name: p.name, icon: p.icon, at }); part = null; box.querySelectorAll(".vl-tray button").forEach((b) => b.classList.remove("on")); draw(); };
    const addLine = (a, b) => {
      const same = (l, x, y) => l[0] === x[0] && l[1] === x[1] && l[2] === y[0] && l[3] === y[1];
      if (!mine.lines.some((l) => same(l, a, b) || same(l, b, a))) { keep(); mine.lines.push([...a, ...b]); }
      from = null; draw();
    };
    svg.addEventListener("pointerdown", (ev) => {
      if (lock) return;
      const p = dotAt(ev); if (!p) return;
      if (part) { place(part, p); return; }
      if (tool === "angle") { keep(); mine.right_angle = p; draw(); return; }
      if (from && (from[0] !== p[0] || from[1] !== p[1])) { addLine(from, p); return; }
      from = p; svg.setPointerCapture(ev.pointerId); draw();
    });
    svg.addEventListener("pointermove", (ev) => { if (from && ev.buttons) draw(dotAt(ev)); });
    svg.addEventListener("pointerup", (ev) => {
      if (!from || tool !== "line") return;
      const p = dotAt(ev);
      if (p && (p[0] !== from[0] || p[1] !== from[1])) addLine(from, p);      // dragged; a tap leaves the dot chosen for a second tap
    });
    box.querySelectorAll(".vl-tools button").forEach((b) => (b.onclick = () => {
      if (lock) return;
      if (b.dataset.tool === "undo") { if (undo.length) Object.assign(mine, JSON.parse(undo.pop())); from = null; draw(); return; }
      tool = b.dataset.tool; from = null; part = null;
      box.querySelectorAll(".vl-tools button, .vl-tray button").forEach((x) => x.classList.toggle("on", x === b));
      draw();
    }));
    box.querySelectorAll(".vl-tray button").forEach((b) => b.addEventListener("pointerdown", (ev) => {
      if (lock) return;
      ev.preventDefault();
      const p = { name: b.dataset.part, icon: b.dataset.icon }, ghost = document.createElement("div");
      ghost.className = "vl-ghost"; ghost.textContent = p.icon;
      const move = (m) => { ghost.style.left = m.clientX + "px"; ghost.style.top = m.clientY + "px"; };
      move(ev); box.appendChild(ghost);
      const up = (u) => {
        document.removeEventListener("pointermove", move); document.removeEventListener("pointerup", up); ghost.remove();
        if (!box || !svg.isConnected) return;
        const at = dotAt(u);
        if (at) { place(p, at); return; }
        part = p; from = null;                                                  // tapped: the next tap on a dot places it
        box.querySelectorAll(".vl-tray button").forEach((x) => x.classList.toggle("on", x === b));
      };
      document.addEventListener("pointermove", move); document.addEventListener("pointerup", up);
    }));
    q("#vl-check").onclick = () => {
      if (lock) return;
      if (!mine.lines.length) { big("Draw it first", "#ffd166"); return; }
      const why = samePicture(t, mine);
      if (!why) { lock = true; hit("THAT'S IT", { drawn: true }); later(1400, solved); return; }
      if (!miss()) { lock = true; return; }
      later(1300, () => big(why, "#ffd166"));
    };
    draw();
  }

  const games = {
    imposters() {
      const list = shuffle(B.content.items); let i = 0;
      const body = q("#vl-body"); body.innerHTML = "";
      function bomb() {
        if (i >= list.length) { end(true); return; }
        const it = list[i], secs = Math.round(12 + it.text.length * 0.07);
        body.innerHTML = `<div class="vl-bomb"><small>Bomb ${i + 1} of ${list.length}</small><p>${e(it.text)}</p>
          <div class="vl-fuse"><i></i></div><b class="vl-secs">${secs}</b>
          <button class="vl-btn" data-say="1">There's a mistake. Cut the wire.</button>
          <button class="vl-btn" data-say="0">It's correct. Leave it.</button></div>`;
        const r = run, t0 = performance.now(), bar = body.querySelector(".vl-fuse i"), num = body.querySelector(".vl-secs"); let over = false;
        function done(said) {
          over = true; i++;
          body.querySelectorAll("button").forEach((b) => (b.disabled = true));
          let alive = true;
          if (said === it.fake) { big(said ? "DEFUSED" : "SAFE", "#7ee8fa"); fx("good"); } else alive = miss();
          later(1500, () => { if (alive) bomb(); });
        }
        body.querySelectorAll("[data-say]").forEach((b) => (b.onclick = () => { if (!over) done(b.dataset.say === "1"); }));
        (function tick(now) {
          if (over || r !== run || !bar.isConnected) return;
          const left = 1 - (now - t0) / (secs * 1000);
          bar.style.width = Math.max(0, left) * 100 + "%"; num.textContent = Math.max(0, Math.ceil(left * secs));
          if (left <= 0) { done(null); return; }
          requestAnimationFrame(tick);
        })(t0);
      }
      if (three) { q("#vl-how").textContent = "Each bomb carries a statement. Cut the wire if it has a mistake in it. Leave it if it's correct."; bomb(); return; }
      function spawn() {
        if (i >= list.length) { end(true); return; }
        const it = list[i], el = document.createElement("button");
        el.className = "vl-fall"; el.textContent = it.text; body.appendChild(el);
        const r = run, t0 = performance.now(), ms = 7000 + it.text.length * 40; let over = false;
        function done(slashed) {
          over = true; el.style.pointerEvents = "none"; el.classList.add(slashed ? "slash" : "pass"); i++;
          let alive = true;
          if (slashed === it.fake) { if (slashed) hit("SLASH"); } else alive = miss();
          later(1000, () => { el.remove(); if (alive) spawn(); });
        }
        el.onclick = () => { if (!over) done(true); };
        (function step(now) { if (over || r !== run || !el.isConnected) return; const k = (now - t0) / ms; el.style.top = 20 + k * 300 + "px"; if (k >= 1) { done(false); return; } requestAnimationFrame(step); })(t0);
      }
      spawn();
    },
    duel() {
      const R = B.content.rounds; let n = 0;
      function round() {
        const d = R[n]; let played = [], lock = false;
        q("#vl-body").innerHTML = `<div class="vl-q">The villain attacks with<b class="vl-attack">${e(d.attack)}</b>${figure(d.diagram)}<small>Round ${n + 1} of ${R.length}</small></div><div class="vl-slots"><div class="vl-slot">First move</div><div class="vl-slot">Second move</div></div><div class="vl-hand"></div>`;
        const slots = box.querySelectorAll(".vl-slot");
        shuffle([...d.right, ...d.wrong]).forEach((c) => {
          const b = document.createElement("button"); b.className = "vl-cardm"; b.textContent = c;
          b.onclick = () => {
            if (lock || played.length > 1) return;
            slots[played.length].innerHTML = ""; slots[played.length].appendChild(b); b.disabled = true; played.push(c);
            if (played.length < 2) return;
            lock = true;
            later(700, () => {
              if (played[0] === d.right[0] && played[1] === d.right[1]) { hit("BLOCKED"); n++; later(1400, () => (n < R.length ? round() : end(true))); }
              else if (miss()) later(1400, round);
            });
          };
          q(".vl-hand").appendChild(b);
        });
      }
      round();
    },
    escape() {
      const C = B.content, O = shuffle(C.items);
      q("#vl-body").innerHTML = `<div class="vl-q">${e(C.rule)}${figure(C.diagram)}</div><div class="vl-grid"></div><button class="vl-btn go" id="vl-open">OPEN THE DOOR</button>`;
      const pick = O.map(() => -1);
      O.forEach((o, k) => {
        const b = document.createElement("button"); b.className = "vl-ob";
        b.innerHTML = `${e(o.label)}${o.detail ? `<small>${e(o.detail)}</small>` : ""}<em>tap</em>`;
        b.onclick = () => { pick[k] = pick[k] === 0 ? 1 : 0; b.dataset.v = pick[k]; b.querySelector("em").textContent = C.bins[pick[k]]; };
        q(".vl-grid").appendChild(b);
      });
      let lock = false;
      q("#vl-open").onclick = () => {
        if (lock) return;
        if (pick.includes(-1)) { big("Choose for all", "#ffd166"); return; }
        const wrong = O.filter((o, k) => o.bin !== pick[k]).length;
        if (!wrong) { lock = true; hit("CLICK"); later(1400, () => end(true)); return; }
        if (!miss()) { lock = true; return; }
        later(1300, () => big("Not all right yet", "#ffd166"));
      };
    },
    interrogation() {
      const R = B.content.rounds; let n = 0;
      function round() {
        const d = R[n]; let lock = false;
        q("#vl-body").innerHTML = `<div class="vl-who">🕵️</div><div class="vl-q">“I will tell you three things. One is a lie.”${figure(d.diagram)}<small>Round ${n + 1} of ${R.length} · tap the lie</small></div><div id="vl-opts"></div>`;
        shuffle(d.says.map((t, k) => [t, k])).forEach(([t, k]) => {
          const b = document.createElement("button"); b.className = "vl-say"; b.textContent = t;
          b.onclick = () => {
            if (lock) return; lock = true;
            if (k !== d.lie) { if (miss()) later(1400, round); return; }
            b.classList.add("crack"); hit("LIAR");
            later(1300, () => {
              lock = false;
              const o = q("#vl-opts"); o.innerHTML = `<div class="vl-q">“You can't prove it.” <b>Pick your evidence.</b></div>`;
              shuffle(d.evidence.map((x, j) => [x, j])).forEach(([x, j]) => {
                const c = document.createElement("button"); c.className = "vl-btn vl-ev"; c.textContent = x;
                c.onclick = () => {
                  if (lock) return; lock = true;
                  if (j === d.proof) { hit("PROVED"); n++; later(1500, () => (n < R.length ? round() : end(true))); }
                  else if (miss()) later(1400, round);
                };
                o.appendChild(c);
              });
            });
          };
          q("#vl-opts").appendChild(b);
        });
      }
      round();
    },
    river() {
      // Five right before three wrong. A question she gets wrong is explained and thrown away, so the answer is no use to her.
      const R = B.content.rounds, NEED = 5;
      let i = B.at == null ? 0 : B.at + 1, got = Math.max(0, i - (3 - lives));
      if (three) fx("start", { got });
      function round() {
        if (got >= NEED) { end(true); return; }
        const d = R[i];
        if (!d) { end(false); return; }
        fx("round", { kind: d.kind, icons: d.things.map((t) => t.icon) });
        q("#vl-body").innerHTML = `<div class="vl-q">${e(d.ask)}<small>${got} of ${NEED} good throws</small></div><div class="vl-things"></div>`;
        let lock = false;
        shuffle(d.things.map((t, k) => [t, k])).forEach(([t, k]) => {
          const b = document.createElement("button"); b.className = "vl-thing";
          b.innerHTML = `<span>${e(t.icon)}</span><b>${e(t.name)}</b>${t.detail ? `<small>${e(t.detail)}</small>` : ""}`;
          b.onclick = () => {
            if (lock) return; lock = true;
            box.querySelectorAll(".vl-thing").forEach((x) => { x.disabled = true; x.classList.toggle("on", x === b); });
            const right = k === d.answer;
            fx("throw", { i: k, right });
            later(three ? 2500 : 500, () => {
              if (right) { got++; hit("YES"); i++; later(three ? 1500 : 1100, round); return; }
              const alive = miss(i); i++;
              q("#vl-body").innerHTML = `<div class="vl-q">It was <b>${e(d.things[d.answer].icon)} ${e(d.things[d.answer].name)}</b><p>${e(d.why)}</p></div>${alive ? '<button class="vl-btn go" id="vl-on">NEXT</button>' : ""}`;
              if (alive) q("#vl-on").onclick = round;
            });
          };
          q(".vl-things").appendChild(b);
        });
      }
      round();
    },
    trap() {
      const R = B.content.rounds; let n = 0, s = 0;
      function show() {
        const d = R[n].steps[s]; let lock = false;
        q("#vl-body").innerHTML = `<div class="vl-lane"><div id="vl-rival">😎</div><div id="vl-jaw">🪤</div></div><div class="vl-q">You are the villain now. A smug rival is coming.<b>${e(d.ask)}</b>${figure(R[n].diagram)}<small>Trap ${n + 1} of ${R.length} · step ${s + 1} of 3</small></div><div id="vl-opts"></div>`;
        shuffle(d.options.map((t, k) => [t, k])).forEach(([t, k]) => {
          const b = document.createElement("button"); b.className = "vl-btn vl-ev"; b.textContent = t;
          b.onclick = () => {
            if (lock) return; lock = true;
            if (k !== d.answer) { s = 0; if (miss()) later(1400, show); return; }
            if (s < 2) { s++; fx("step", { at: s, of: 3 }); show(); return; }
            q("#vl-rival").style.left = "calc(100% - 92px)";
            later(1900, () => { q("#vl-jaw").classList.add("snap"); q("#vl-rival").textContent = "😵"; hit("SNAP", { last: n + 1 >= R.length }); s = 0; n++; later(1800, () => (n < R.length ? show() : end(true))); });
          };
          q("#vl-opts").appendChild(b);
        });
      }
      show();
    },
    boss() {
      const R = B.content.rounds; let n = 0;
      function round(drawn) {
        const d = R[n]; let spell = [], lock = false;
        if (d.build && !drawn) { builder(d, () => round(true)); return; }
        q("#vl-body").innerHTML = `<div class="vl-hp">${R.map((_, k) => `<i class="${k < n ? "off" : ""}"></i>`).join("")}</div>
          ${B.art.taunting ? `<img id="vl-face" src="${n && B.art.hurt ? B.art.hurt : B.art.taunting}" alt="">` : ""}
          <div class="vl-q">${e(d.ask)}${d.build ? asDiagram(d.build) : figure(d.diagram)}</div><div id="vl-spell"></div><div class="vl-tiles"></div><button class="vl-btn go" id="vl-cast">CAST</button>`;
        const tiles = shuffle(d.tiles.map((t, k) => [t, k]));
        const draw = () => {
          const s = q("#vl-spell"); s.innerHTML = spell.length ? "" : "Tap the pieces in order";
          spell.forEach((k, i) => { const b = document.createElement("button"); b.className = "vl-t"; b.textContent = d.tiles[k]; b.onclick = () => { if (lock) return; spell.splice(i, 1); draw(); }; s.appendChild(b); });
          const t = q(".vl-tiles"); t.innerHTML = "";
          tiles.forEach(([x, k]) => { const b = document.createElement("button"); b.className = "vl-t"; b.textContent = x; b.disabled = spell.includes(k); b.onclick = () => { if (lock) return; spell.push(k); draw(); }; t.appendChild(b); });
        };
        draw();
        q("#vl-cast").onclick = () => {
          if (lock || !spell.length) return;
          const made = JSON.stringify(spell.map((k) => d.tiles[k]));
          if (!d.answers.some((a) => JSON.stringify(a) === made)) { if (miss()) { spell = []; draw(); } else lock = true; return; }
          lock = true; hit("CRACK", { of: R.length }); n++; hurt();
          box.querySelectorAll(".vl-hp i")[n - 1].classList.add("off");
          later(1700, () => (n < R.length ? round(false) : end(true)));
        };
      }
      round(false);
    },
  };

  function reportPanel() {
    if (q(".vl-report")) return;
    const p = document.createElement("div"); p.className = "vl-report";
    p.innerHTML = `<div><b>What's wrong?</b>${["The answer it wants is wrong", "The question doesn't make sense", "Something won't work when I tap", "Something else"].map((r) => `<button class="vl-btn" data-vl="reason">${e(r)}</button>`).join("")}<button class="vl-btn" data-vl="cancel">Never mind</button></div>`;
    box.appendChild(p);
  }
  document.addEventListener("click", async (ev) => {
    const t = ev.target.closest("[data-vl]");
    if (!t) return;
    const what = t.dataset.vl;
    if (what === "tackle") tackle();
    else if (what === "rematch") tackle(t.dataset.id);
    else if (what === "leave") close();
    else if (what === "shut") { if (ev.target === t) closeSheet(); }
    else if (what === "rank") rankPop();
    else if (what === "collection") { closeSheet(); coll = { subject: "", kind: "", rows: null }; await go("practice", { home: true }); document.getElementById("vl-coll")?.scrollIntoView({ behavior: "smooth" }); }
    else if (what === "subject") { coll = { subject: t.dataset.code, kind: "", rows: null }; paint(); }
    else if (what === "kind") { coll = { subject: coll.subject, kind: t.dataset.kind, rows: null }; paint(); loadDeck(); }
    else if (what === "open-card") bigCard(coll.rows[+t.dataset.row].cards[+t.dataset.n]);
    else if (what === "flip") t.closest(".vl-inner").classList.toggle("turned");
    else if (what === "retry") { const vid = want && want.vid; q("#vl-body").innerHTML = `<div class="vl-wait">The villain is getting ready…</div>`; const r = await api("villain_tackle", vid ? { vid } : {}); if (r && r.ready) begin(r.ready); }
    else if (what === "start") { t.disabled = true; const r = run; await start3d(); if (r === run && box && B) games[B.game](); }
    else if (what === "wrong") reportPanel();
    else if (what === "cancel") q(".vl-report").remove();
    else if (what === "reason") { api("villain_report", { vid: B.id, reason: t.textContent }); q(".vl-report").remove(); toast("Thank you. That's been sent."); }
    else if (what === "done") { const again = !B.rematch && card && card.state === "ready"; run++; stop3d(); box.remove(); box = null; B = null; want = null; await refresh(); if (again) tackle(); }
  });

  const css = document.createElement("style");
  css.textContent = `
.nav .vl-dot{margin-left:auto;width:9px;height:9px;border-radius:50%;background:#e4405f;box-shadow:0 0 8px #e4405f}
.vl-badge{display:flex;align-items:center;gap:8px;width:100%;margin-top:10px;padding:8px 12px;border-radius:999px;border:1px solid #b0815066;background:#b0815014;font:inherit;color:inherit;cursor:pointer}
.vl-badge small{margin-left:auto;opacity:.7}
#vl-sheet{position:fixed;inset:0;z-index:900;background:#0008;display:grid;place-items:center;padding:20px}
.vl-pop{background:#fffaf0;color:#3a2a16;border-radius:18px;padding:20px;width:100%;max-width:320px;text-align:center}
.t-dark .vl-pop{background:#241d15;color:#f1e7d8}
.vl-pop h3{margin:6px 0 12px;font:700 26px Georgia,serif}.vl-pop p{margin:8px 0}
.vl-track{height:10px;border-radius:99px;background:#b0815026;overflow:hidden}.vl-track i{display:block;height:100%;background:#8a4b12}
#vl-coll{margin-top:22px}
.vl-coll-head{display:flex;align-items:baseline;gap:12px;flex-wrap:wrap}.vl-coll-head h3{margin:0}
.vl-link{background:none;border:0;padding:0;font:inherit;color:inherit;text-decoration:underline;cursor:pointer;opacity:.75}
.vl-decks{display:flex;gap:16px;flex-wrap:wrap;margin-top:14px}
.vl-deck{min-width:200px;text-align:left;padding:18px;border-radius:16px;border:2px solid #b08150;background:#fffaf0;color:inherit;font:inherit;cursor:pointer;box-shadow:5px 5px 0 -1px #f0e0c8,5px 5px 0 1px #b0815066,10px 10px 0 -1px #e8d4b4,10px 10px 0 1px #b0815044}
.vl-deck.away{border-style:dashed}
.t-dark .vl-deck{background:#241d15;box-shadow:none}
.vl-deck b{display:block;font-size:16px}.vl-deck span{display:block;margin-top:6px;font-size:13px;opacity:.75}
.vl-row h4{margin:18px 0 10px}
.vl-spread{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:12px}
.vl-mini{display:flex;flex-direction:column;gap:7px;padding:8px;border-radius:14px;border:2px solid #b08150;background:#fffaf0;color:inherit;font:inherit;cursor:pointer;text-align:left}
.t-dark .vl-mini{background:#241d15}
.vl-mini.vl-rare,.vl-face.vl-rare{border-color:#9aa3ad}.vl-mini.vl-legendary,.vl-face.vl-legendary{border-color:#d4a321}
.vl-mini b{font-size:13px}.vl-mini .vl-art{border-radius:9px;font-size:30px}
.vl-flip{width:100%;max-width:340px;perspective:1200px}
.vl-inner{display:grid;transform-style:preserve-3d;transition:transform .6s}
.vl-inner.turned{transform:rotateY(180deg)}
.vl-face{grid-area:1/1;backface-visibility:hidden;display:flex;flex-direction:column;gap:10px;padding:16px;border-radius:20px;border:3px solid #b08150;background:linear-gradient(160deg,#2a2118,#110d09);color:#f3eefc}
.vl-face p{margin:0}.vl-face.back{transform:rotateY(180deg)}.vl-long{line-height:1.55;flex:1;overflow-y:auto}
.vl-xp{font-weight:700;font-size:20px;color:#7ee8fa;margin-bottom:10px}
.vl-fig{display:block;width:100%;max-width:280px;margin:12px auto 4px;background:#0b0712;border:1px solid #2d2740;border-radius:12px}
.vl-fig line,.vl-fig circle{stroke:#f3eefc;stroke-width:2.5;fill:none;stroke-linecap:round}.vl-fig text{fill:#ffd166;font-size:15px;font-weight:600}
.vl-tools{display:flex;gap:8px;margin-top:10px}
#vl-battle .vl-tools button,#vl-battle .vl-tray button{flex:1;min-height:42px;border-radius:11px;border:1px solid #4a3f66;background:#1d1630;font-size:13px}
#vl-battle .vl-tools button.on,#vl-battle .vl-tray button.on{border-color:#ffd166;box-shadow:0 0 12px #ffd16655}
.vl-tray{display:flex;gap:8px;margin-top:8px}.vl-tray button{touch-action:none}.vl-tray span{display:block;font-size:26px}
.vl-ghost{position:fixed;z-index:20;transform:translate(-50%,-50%);font-size:38px;pointer-events:none}
#vl-board{display:block;width:100%;max-width:400px;margin:10px auto 0;background:#0b0712;border:1px solid #2d2740;border-radius:14px;touch-action:none;user-select:none;cursor:crosshair}
#vl-board .d{fill:#4a3f66}#vl-board line{stroke:#7ee8fa;stroke-width:3.5;stroke-linecap:round}
#vl-board line.ghost{opacity:.4}#vl-board .sel{fill:none;stroke:#ffd166;stroke-width:2}
#vl-board .ra{fill:none;stroke:#ffd166;stroke-width:2.5}
#vl-board text.p{font-size:28px;text-anchor:middle;dominant-baseline:central}
#vl-board text.c{font-size:10px;fill:#9d93b5;text-anchor:middle}
.vl-col{display:flex;flex-direction:column;gap:16px;min-width:0}
.vl-card{display:flex;flex-direction:column;gap:8px;border:2px solid #b08150;background:linear-gradient(160deg,#fffaf0,#f4e6d2)}
.t-dark .vl-card{background:linear-gradient(160deg,#2a2118,#17120d)}
.vl-card.vl-rare{border-color:#9aa3ad}.vl-card.vl-legendary{border-color:#d4a321}
.vl-card p{margin:0}.vl-top{display:flex;justify-content:space-between;align-items:baseline;gap:8px}.vl-top strong{font-size:18px}
.vl-top span{font-size:11px;letter-spacing:1px;text-transform:uppercase;opacity:.75}
.vl-art{aspect-ratio:5/4;border-radius:12px;overflow:hidden;background:#140d1c;display:grid;place-items:center;color:#6b5a80;font-size:54px}
.vl-art img{width:100%;height:100%;object-fit:cover}.vl-go{width:100%}.vl-count{text-align:center;font-size:12px}
#vl-battle{position:fixed;inset:0;z-index:1000;background:#07060d;color:#f3eefc;overflow-y:auto;display:flex;justify-content:center}
#vl-battle button{font:inherit;color:inherit;cursor:pointer}
.vl-wrap{width:100%;max-width:620px;padding:14px 16px 40px}
.vl-bar{display:flex;justify-content:space-between}.vl-bar button{background:none;border:0;text-decoration:underline;color:#9d93b5!important;padding:8px 0}
.vl-head{display:flex;align-items:baseline;gap:10px;margin-top:6px}.vl-head b{font:700 22px Georgia,serif}
#vl-game{font-size:11px;color:#9d93b5;letter-spacing:1.5px;text-transform:uppercase}#vl-lives{margin-left:auto;color:#e4405f;font-size:20px;letter-spacing:3px}
#vl-how{margin:6px 0 10px;font-size:13px;color:#9d93b5;min-height:18px}
.vl-stage{position:relative;border:1px solid #2d2740;border-radius:18px;background:radial-gradient(120% 90% at 50% 10%,#2a1230,#0b0712 70%);min-height:440px;overflow:hidden;padding:12px}
#vl-body{position:relative;min-height:410px}
.vl-wait{text-align:center;padding-top:180px;color:#9d93b5;animation:vl-pulse 1.4s infinite}
@keyframes vl-pulse{50%{opacity:.35}}
.vl-q{background:#120d1e;border:1px solid #2d2740;border-radius:14px;padding:12px;font-size:16px;line-height:1.5;text-align:center;margin-top:10px}
.vl-q b{display:block;margin-top:6px}.vl-q small{display:block;color:#9d93b5;font-size:12px;margin-top:6px}
.vl-q img{display:block;width:100%;max-width:340px;margin:0 auto 12px;border-radius:14px}
.vl-q h2{font:700 32px Georgia,serif;margin:0 0 10px;color:#ffd166}.vl-note{margin:0 0 6px;color:#cfc6e4}
.vl-attack{font:700 26px Georgia,serif}
#vl-battle .vl-btn{display:block;width:100%;min-height:46px;border-radius:12px;border:1px solid #4a3f66;background:linear-gradient(#271f3b,#181126);padding:8px 12px;margin-top:10px}
#vl-battle .vl-btn.go{background:linear-gradient(90deg,#e4405f,#a3218e);border:0;font-weight:700;letter-spacing:1px;margin-top:14px}
#vl-battle .vl-btn:disabled{opacity:.5}
#vl-big{position:absolute;inset:0;display:grid;place-items:center;pointer-events:none;font:700 46px Georgia,serif;opacity:0;z-index:8;text-align:center;text-shadow:0 0 24px currentColor}
#vl-big.pop{animation:vl-big 1.2s}
@keyframes vl-big{15%{opacity:1;transform:scale(1.2)}70%{opacity:1;transform:scale(1)}}
.vl-stage.shake{animation:vl-shake .5s}
@keyframes vl-shake{20%{transform:translate(-7px,4px)}40%{transform:translate(7px,-4px)}60%{transform:translate(-5px,-3px)}80%{transform:translate(4px,3px)}}
#vl-battle .vl-fall{position:absolute;left:0;right:0;top:20px;width:100%;background:#f3eefc;color:#17101f;border:0;border-radius:14px;padding:16px;font-size:17px;font-weight:600;box-shadow:0 6px 24px #0009}
.vl-fall.slash{animation:vl-slash .6s forwards}
@keyframes vl-slash{30%{background:#e4405f;color:#fff}100%{opacity:0;transform:rotate(-9deg) scale(.6,.05);filter:blur(4px)}}
.vl-fall.pass{animation:vl-pass .6s forwards}
@keyframes vl-pass{100%{opacity:0;transform:scale(1.1)}}
.vl-slots{display:flex;gap:10px;justify-content:center;margin:16px 0}
.vl-slot{flex:1;min-height:92px;border:1.5px dashed #4a3f66;border-radius:14px;display:grid;place-items:center;color:#9d93b5;font-size:12px}
.vl-hand{display:grid;grid-template-columns:1fr 1fr;gap:10px}
#vl-battle .vl-cardm{min-height:92px;border-radius:14px;border:2px solid #ffd166;background:linear-gradient(160deg,#3a1232,#120716);font:600 18px Georgia,serif;padding:8px;animation:vl-deal .5s backwards}
.vl-slot .vl-cardm{width:100%;height:100%}
@keyframes vl-deal{from{opacity:0;transform:translateY(120px) rotate(25deg)}}
.vl-grid{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-top:12px}
#vl-battle .vl-ob{min-height:108px;font-size:13px;line-height:1.3;border-radius:12px;padding:8px 6px;background:#1d1630;border:1px solid #4a3f66}
.vl-ob small{display:block;color:#9d93b5;font-size:11px;margin-top:3px}.vl-ob em{display:block;font-style:normal;font-weight:700;font-size:11px;margin-top:6px;color:#9d93b5}
#vl-battle .vl-ob[data-v="0"]{border-color:#7ee8fa;box-shadow:0 0 12px #7ee8fa66}.vl-ob[data-v="0"] em{color:#7ee8fa}
#vl-battle .vl-ob[data-v="1"]{border-color:#ffd166;box-shadow:0 0 12px #ffd16666}.vl-ob[data-v="1"] em{color:#ffd166}
.vl-who{font-size:54px;text-align:center;animation:vl-bob 3s ease-in-out infinite}
@keyframes vl-bob{50%{transform:translateY(-6px) scale(1.04)}}
#vl-battle .vl-say{display:block;width:100%;text-align:left;margin-top:10px;border-radius:14px 14px 14px 3px;border:0;background:#f3eefc;color:#17101f;padding:12px;font-size:15px;font-weight:600}
.vl-say.crack{animation:vl-crack .9s forwards}
@keyframes vl-crack{25%{background:#e4405f;color:#fff;transform:scale(1.04)}100%{opacity:0;transform:rotate(4deg) translateY(30px)}}
#vl-battle .vl-ev{text-align:left}
.vl-lane{position:relative;height:110px;border-bottom:2px solid #4a3f66;overflow:hidden}
#vl-rival{position:absolute;bottom:2px;left:-60px;font-size:50px;transition:left 1.8s linear}
#vl-jaw{position:absolute;bottom:0;right:28px;font-size:54px}
#vl-jaw.snap{animation:vl-snap .8s}
@keyframes vl-snap{30%{transform:scale(1.7) rotate(-20deg)}}
.vl-hp{display:flex;gap:6px}.vl-hp i{flex:1;height:11px;border-radius:4px;background:#e4405f;box-shadow:0 0 10px #e4405f;transition:opacity .5s}.vl-hp i.off{opacity:.12}
#vl-face{display:block;width:200px;margin:10px auto 0;border-radius:14px;animation:vl-bob 3s ease-in-out infinite}
#vl-spell{margin-top:10px;min-height:56px;border:1.5px dashed #4a3f66;border-radius:14px;display:flex;align-items:center;justify-content:center;gap:6px;flex-wrap:wrap;padding:6px;color:#9d93b5;font-size:13px}
.vl-tiles{display:flex;gap:7px;justify-content:center;flex-wrap:wrap;margin-top:10px}
#vl-battle .vl-t{min-width:46px;min-height:44px;border-radius:11px;border:1px solid #4a3f66;background:#1d1630;font-size:18px;font-weight:600;padding:4px 10px}
#vl-battle .vl-t:disabled{opacity:.2}
.vl-report{position:fixed;inset:0;background:#040208d9;display:grid;place-items:center;z-index:10;padding:20px}
.vl-report>div{width:100%;max-width:380px;background:#120d1e;border:1px solid #2d2740;border-radius:16px;padding:16px;text-align:center}
@media (prefers-reduced-motion:reduce){#vl-battle *{animation-duration:.01s!important}}
#vl-battle.three{overflow:hidden;justify-content:flex-end}
#vl-battle .vl-3d{position:absolute;inset:0;width:100%;height:100%;display:block}
#vl-battle.three .vl-wrap{position:relative;z-index:2;box-sizing:border-box;width:min(440px,42%);max-width:none;margin:14px;padding:12px 16px 18px;border-radius:20px;background:rgba(10,8,22,.78);border:1px solid rgba(170,130,255,.35);backdrop-filter:blur(10px);overflow-y:auto;align-self:center;max-height:calc(100% - 28px);min-height:0;height:auto;transition:opacity .4s}
#vl-battle.three.finale .vl-wrap{opacity:0;pointer-events:none}
#vl-battle.three .vl-stage{min-height:0}
#vl-battle.three .vl-who,#vl-battle.three .vl-lane,#vl-battle.three #vl-face{display:none}
#vl-battle.three .vl-end img{max-height:26vh;width:auto}
@media (max-width:899px){#vl-battle.three{align-items:flex-end;justify-content:center}#vl-battle.three .vl-wrap{width:calc(100% - 16px);margin:8px;align-self:flex-end;max-height:56%}}
#vl-battle .vl-things{display:grid;gap:10px;margin-top:12px}
#vl-battle .vl-thing{display:grid;grid-template-columns:44px 1fr;align-items:center;column-gap:10px;text-align:left;padding:10px 12px;border-radius:14px;border:1.5px solid #4a3f66;background:#1d1630}
#vl-battle .vl-thing span{font-size:30px;grid-row:span 2;text-align:center}
#vl-battle .vl-thing b{font-size:16px}
#vl-battle .vl-thing small{opacity:.75;font-size:13px}
#vl-battle .vl-thing:disabled{opacity:.4;cursor:default}
#vl-battle .vl-thing.on{opacity:1;border-color:#ffd166;box-shadow:0 0 14px #ffd16655}
#vl-battle .vl-q p{font-weight:400;font-size:15px;line-height:1.45}
.vl-bomb{text-align:center}
.vl-bomb small{opacity:.7;letter-spacing:.14em;text-transform:uppercase;font-size:11px}
.vl-bomb p{background:#f3eefc;color:#17101f;border-radius:14px;padding:16px;font-size:17px;font-weight:600;margin:10px 0 14px;text-align:left}
.vl-fuse{height:10px;border-radius:99px;background:#ffffff14;overflow:hidden}
.vl-fuse i{display:block;height:100%;width:100%;background:linear-gradient(90deg,#e4405f,#ffb020)}
.vl-secs{display:block;margin-top:6px;font:700 26px ui-monospace,Consolas,monospace;color:#ff6b5e}
`;
  document.head.appendChild(css);
  return { cardHtml, collHtml, refresh, arrived, dot, badgeHtml };
})();
