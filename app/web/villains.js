/* Villains in Power Up: the card, the collection, and the battle. The battle itself (three levels, in 3D) is drawn by
   villain_levels.js, which is only loaded when a battle starts. */
const Villains = (() => {
  let card = null, B = null, run = 0, box = null, want = null, game = null, loading = null;
  let coll = { subject: "", kind: "", rows: null };
  function load() {
    loading = loading || new Promise((ok, no) => {
      const s = document.createElement("script"); s.src = "villain_levels.js";
      s.onload = () => ok(window.VillainLevels); s.onerror = () => { loading = null; s.remove(); no(new Error("villain_levels.js")); };
      document.head.appendChild(s);
    });
    return loading;
  }
  function stopGame() { if (game) game.stop(); game = null; if (box) box.classList.remove("playing"); }
  const e = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const q = (s) => box.querySelector(s);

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

  function place() {
    const side = document.getElementById("side");
    if (box) box.style.left = (side ? Math.round(side.getBoundingClientRect().right) : 0) + "px";
  }
  window.addEventListener("resize", place);
  function open(name) {
    if (box) return;
    box = document.createElement("div"); box.id = "vl-battle";
    box.innerHTML = `<div class="vl-bar"><button data-vl="leave">← Power Up</button><b id="vl-name">${e(name || "")}</b><button data-vl="wrong" hidden>Something's wrong</button></div>
      <div id="vl-body"><div class="vl-wait">The villain is getting ready…</div></div>`;
    document.body.appendChild(box);
    place();
  }
  function close() { run++; stopGame(); if (box) box.remove(); box = null; B = null; want = null; refresh(); }
  // any way of going somewhere else from the menu leaves the battle
  document.addEventListener("click", (ev) => { if (box && ev.target.closest("#side [data-nav]")) close(); }, true);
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
  async function begin(battle) {
    B = battle; const mine = ++run;
    q("#vl-name").textContent = B.name;
    if (B.lives != null && B.lives <= 0) { end(false); return; }
    let V;
    try { V = await load(); if (!V.supported()) throw new Error("no webgl"); } catch (err) {
      if (mine !== run || !box) return;
      console.error(err);
      B = null;
      q("#vl-body").innerHTML = `<div class="vl-q">The game couldn't open on this computer. Close CamJr, open it again and try once more.</div>`;
      return;
    }
    if (mine !== run || !box) return;
    q('[data-vl="wrong"]').hidden = false;
    q("#vl-body").innerHTML = "";
    box.classList.add("playing");
    const b = B, who = { vid: b.id, rematch: !!b.rematch };
    game = V.start(q("#vl-body"), { content: b.content, level: b.level, lives: b.lives, art: b.art || {}, art3d: b.art3d || {},
      onMiss: () => api("villain_miss", who),
      onLevel: (n) => api("villain_level", { ...who, level: n }),
      onEnd: (won) => end(won) });
    window.__villainGame = game;
  }
  async function end(won) {
    const mine = ++run;
    stopGame();
    const b = B, art = (won ? b.art.defeated || b.art.hurt || b.art.taunting : b.art.taunting);
    q('[data-vl="wrong"]').hidden = true;
    q("#vl-body").innerHTML = `<div class="vl-q vl-end">${art ? `<img src="${art}" alt="">` : ""}
      <h2>${won ? "Caught!" : "It got away."}</h2>${won ? `<div class="vl-xp">+${b.xp || 0} XP</div>` : ""}
      ${won ? `<p class="vl-note"><b>Examiner's note</b><br>${e(b.note)}</p>` : `<p class="vl-note">${e(b.name)} is in your Uncaptured cards. You can go after it again later.</p>`}
      <button class="vl-btn go" data-vl="done" disabled>Saving…</button></div>`;
    const c = await api("villain_end", { ...{ vid: b.id, rematch: !!b.rematch }, won });
    if (c) card = c;
    paint();
    const btn = box && mine === run && q('[data-vl="done"]');
    if (btn) { btn.disabled = false; btn.textContent = !b.rematch && card && card.state === "ready" ? "Next villain" : "Done"; }
  }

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
    else if (what === "wrong") reportPanel();
    else if (what === "cancel") q(".vl-report").remove();
    else if (what === "reason") { api("villain_report", { vid: B.id, reason: t.textContent }); q(".vl-report").remove(); toast("Thank you. That's been sent."); }
    else if (what === "done") { const again = !B.rematch && card && card.state === "ready"; run++; stopGame(); box.remove(); box = null; B = null; want = null; await refresh(); if (again) tackle(); }
  });

  const css = document.createElement("style");
  css.textContent = `
.nav .vl-dot{margin-left:auto;width:7px;height:7px;border-radius:50%;background:var(--accent-warm,var(--accent));flex:none}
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
.vl-col{display:flex;flex-direction:column;gap:16px;min-width:0}
.vl-card{display:flex;flex-direction:column;gap:8px;border:2px solid #b08150;background:linear-gradient(160deg,#fffaf0,#f4e6d2)}
.t-dark .vl-card{background:linear-gradient(160deg,#2a2118,#17120d)}
.vl-card.vl-rare{border-color:#9aa3ad}.vl-card.vl-legendary{border-color:#d4a321}
.vl-card p{margin:0}.vl-top{display:flex;justify-content:space-between;align-items:baseline;gap:8px}.vl-top strong{font-size:18px}
.vl-top span{font-size:11px;letter-spacing:1px;text-transform:uppercase;opacity:.75}
.vl-art{aspect-ratio:5/4;border-radius:12px;overflow:hidden;background:#140d1c;display:grid;place-items:center;color:#6b5a80;font-size:54px}
.vl-art img{width:100%;height:100%;object-fit:cover}.vl-go{width:100%}.vl-count{text-align:center;font-size:12px}
#vl-battle{position:fixed;top:0;right:0;bottom:0;left:0;z-index:500;background:#fff;color:#2b2118;display:flex;flex-direction:column}
#vl-battle button{font:inherit;color:inherit;cursor:pointer}
.vl-bar{display:flex;align-items:baseline;gap:14px;padding:12px 20px 0}.vl-bar b{font:700 21px Georgia,serif}
.vl-bar button{background:none;border:0;text-decoration:underline;color:#7a6f60!important;padding:6px 0}.vl-bar button[data-vl="wrong"]{margin-left:auto}
.vl-bar button[hidden]{display:none}
#vl-body{flex:1;display:flex;flex-direction:column;min-height:0}
#vl-battle:not(.playing) #vl-body{overflow-y:auto;justify-content:safe center;align-items:center;padding:16px}
.vl-wait{text-align:center;color:#7a6f60;animation:vl-pulse 1.4s infinite}
@keyframes vl-pulse{50%{opacity:.35}}
.vl-q{background:#fffdf5;border:1px solid #e6dcc4;border-radius:16px;padding:18px;font-size:16px;line-height:1.5;text-align:center;width:min(480px,100%);box-sizing:border-box}
.vl-q img{display:block;max-width:100%;max-height:34vh;margin:0 auto 12px;border-radius:14px}
.vl-q h2{font:700 32px Georgia,serif;margin:0 0 10px;color:#c01822}.vl-note{margin:0 0 6px;color:#4d4236}
.vl-xp{font-weight:700;font-size:20px;color:#16a34a;margin-bottom:10px}
#vl-battle .vl-btn{display:block;width:100%;min-height:46px;border-radius:12px;border:1px solid #e6dcc4;background:#fff;padding:8px 12px;margin-top:10px}
#vl-battle .vl-btn.go{background:#c01822;color:#fff;border:0;font-weight:600;margin-top:14px}
#vl-battle .vl-btn:disabled{opacity:.5}
.vl-report{position:fixed;inset:0;background:#0006;display:grid;place-items:center;z-index:10;padding:20px}
.vl-report>div{width:100%;max-width:380px;background:#fff;border-radius:16px;padding:16px;text-align:center}
`;
  document.head.appendChild(css);
  return { cardHtml, collHtml, refresh, arrived, dot, badgeHtml };
})();
