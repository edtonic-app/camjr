/* Mark Hunter in Power Up: the card beside Villain of the day, and the game. All marking is done by the app
   (app/core/markhunter.py); this only draws the answer on screen and sends what was stamped. */
const MarkHunter = (() => {
  let card = null, box = null, R = null, picks = [], busy = false;
  const e = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const HOW = { 1: "Stamp every line: does it earn a mark or not?", 2: "Stamp every line with the mark it earns.",
    3: "The marks are already given. For each line that got nothing, say why.", 4: "You are the examiner. Give the mark, and if a line gets nothing, say why." };

  function cardHtml() {
    if (!card) return "";
    const rank = card.rank ? `<span>${e(card.rank)}</span>` : "";
    const art = (inside) => `<div class="mh-art" aria-hidden="true"><div class="mh-paper"><i></i><i></i><i></i></div>${inside}</div>`;
    const wrap = (body) => `<article class="card mh-card"><div class="vl-top"><strong>Mark Hunter</strong>${rank}</div>${body}</article>`;
    if (card.state === "locked") return wrap(art(`<svg width="84" height="84" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" class="mh-lock"><rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/></svg>`) +
      `<p>Reach Work it out (Analyse) on any topic and you can mark other students' answers on it.</p><button class="btn lg vl-go" disabled>Locked</button>`);
    if (card.state === "empty") return wrap(art("") + `<p>There are no answers to mark on your topics yet. They are on their way.</p><button class="btn lg vl-go" disabled>Nothing to mark yet</button>`);
    if (card.state === "done") return wrap(art(`<b>Done</b>`) + `<p>You marked ${card.per_day} rounds today. More tomorrow.</p>`);
    return wrap(art(`<b>Mark?</b>`) + `<p><span class="subtle">Topic</span> ${e(card.topic)}</p><p><span class="subtle">Level</span> ${e(card.level)}</p>
      <button class="btn lg vl-go" data-mh="play">${card.started ? "Back to marking" : "Start marking"}</button>
      <p class="subtle vl-count">Round ${card.done + 1} of ${card.per_day} today</p>`);
  }
  function paint() { const slot = document.getElementById("mh-slot"); if (slot) slot.innerHTML = cardHtml(); }
  async function refresh() { card = await api("markhunter_card"); paint(); }

  function place() {
    const side = document.getElementById("side");
    if (box) box.style.left = (side ? Math.round(side.getBoundingClientRect().right) : 0) + "px";
  }
  window.addEventListener("resize", place);
  function close() { if (box) box.remove(); box = null; R = null; refresh(); Villains.refresh(); }
  document.addEventListener("click", (ev) => { if (box && ev.target.closest("#side [data-nav]")) close(); }, true);
  async function play() {
    if (busy) return;
    busy = true;
    const r = await api("markhunter_start");
    busy = false;
    if (!r) { refresh(); return; }
    if (!box) {
      box = document.createElement("div"); box.id = "mh-game";
      document.body.appendChild(box);
      place();
    }
    show(r);
  }
  function show(r) {
    if (r.over) { end(r.over); return; }
    if (!R || R.n !== r.n || !R.lines || r.question !== R.question || r.who !== R.who) picks = r.lines.map(() => ({ mark: "", reason: "" }));
    R = r;
    draw();
  }
  function complete() {
    return R.lines.every((l, n) => {
      const p = picks[n];
      if (R.level === 3) return !!l.given || !!p.reason;
      if (R.level === 4 && p.mark === "Nothing") return !!p.reason;
      return !!p.mark;
    });
  }
  function lineHtml(l, n) {
    const p = picks[n], m = R.marked && R.marked.lines[n];
    const pill = (kind, v) => `<button class="mh-pick${p[kind] === v ? " on" : ""}" data-mh="pick" data-n="${n}" data-kind="${kind}" data-v="${e(v)}" aria-pressed="${p[kind] === v}">${e(v)}</button>`;
    if (m) return `<div class="mh-line ${m.ok ? "ok" : "no"}"><div class="mh-said"><span>${e(l.text)}</span><em class="mh-stamp">${m.mark ? e(R.level === 1 ? "MARK" : m.mark) : "NOTHING"}</em></div>
      <p><b>${m.ok ? "You got it." : "Missed."}</b> ${m.reason ? e(m.reason) + ". " : ""}${e(m.why)}</p></div>`;
    let ask = "";
    if (R.level === 3) ask = l.given ? `<p class="mh-given">This line got ${e(l.given)}</p>` : `<small>Why does it get nothing?</small><div class="mh-picks">${l.reasons.map((x) => pill("reason", x)).join("")}</div>`;
    else {
      ask = `<div class="mh-picks">${R.choices.map((x) => pill("mark", x)).join("")}</div>`;
      if (R.level === 4 && p.mark === "Nothing") ask += `<small>Why does it get nothing?</small><div class="mh-picks">${R.all_reasons.map((x) => pill("reason", x)).join("")}</div>`;
    }
    return `<div class="mh-line"><div class="mh-said"><span>${e(l.text)}</span></div>${ask}</div>`;
  }
  function draw() {
    const top = box.scrollTop, done = R.marked;
    const last = R.n === R.of || R.pens <= 0;
    box.innerHTML = `<div class="mh-wrap"><div class="mh-bar"><button data-mh="leave">← Power Up</button><span class="mh-chip">${R.pens} ${R.pens === 1 ? "pen" : "pens"} left</span><span class="mh-chip">Streak x${Math.max(1, Math.min(3, R.streak))}</span></div>
      <div class="eyebrow">Answer ${R.n} of ${R.of}</div><h1>${e(R.level_name)}</h1><p class="mh-how">${HOW[R.level]}</p>
      <div class="mh-cols"><div class="mh-sheet"><p class="mh-q">${e(R.question)} <span>[${R.points.length} marks]</span></p><p class="mh-who">${e(R.who)} wrote:</p>
        ${R.lines.map(lineHtml).join("")}
        ${done ? `<div class="mh-foot"><b>${done.right ? "All correct. Your streak grows." : R.pens <= 0 ? "That was your last pen." : "That cost a pen."}</b><button class="mh-go" data-mh="next">${R.pens <= 0 ? "See how it ended" : last ? "Finish" : "Next answer"}</button></div>`
          : `<button class="mh-go wide" data-mh="send"${complete() ? "" : " disabled"}>${complete() ? "Send my marking" : R.level === 3 ? "Choose a reason for each empty line" : "Stamp every line first"}</button>`}</div>
        <aside><div class="mh-label">MARK SCHEME</div>${R.points.map((x) => `<div><b>${e(x.label)}</b><br>${e(x.text)}</div>`).join("")}</aside></div></div>`;
    box.scrollTop = top;
  }
  function end(o) {
    R = null;
    box.innerHTML = `<div class="mh-wrap"><div class="mh-end"><div class="mh-big${o.won ? "" : " lost"}">${o.won ? "MARKED" : "OUT OF PENS"}</div>
      <h2>${o.won ? `All five marked, ${o.pens} ${o.pens === 1 ? "pen" : "pens"} to spare` : "This one got away"}</h2>
      ${o.won ? `<div class="mh-xp">+${o.xp} XP</div><p>Added to your Hunter rank.</p>` : `<p>${o.more ? "A new round is ready when you are." : "That was the last round for today."}</p>`}
      <div class="mh-row">${o.more ? `<button class="mh-go" data-mh="again">Next round</button>` : ""}<button class="mh-go quiet" data-mh="leave">Back to Power Up</button></div></div></div>`;
    box.scrollTop = 0;
  }
  document.addEventListener("click", async (ev) => {
    const t = ev.target.closest("[data-mh]");
    if (!t) return;
    const what = t.dataset.mh;
    if (what === "play") play();
    else if (what === "leave") close();
    else if (what === "again") { await refresh(); if (card && card.state === "ready") play(); else close(); }
    else if (what === "pick" && R && !R.marked) {
      const p = picks[+t.dataset.n];
      p[t.dataset.kind] = t.dataset.v;
      if (t.dataset.kind === "mark") p.reason = "";
      draw();
    } else if ((what === "send" || what === "next") && R && !busy) {
      busy = true;
      const r = what === "send" ? await api("markhunter_mark", { picks }) : await api("markhunter_next");
      busy = false;
      if (!box) return;
      if (!r) { close(); return; }
      show(r);
      if (what === "next" && box && R) box.scrollTop = 0;
    }
  });

  const css = document.createElement("style");
  css.textContent = `
.pu-games{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(340px,100%),1fr));gap:16px;margin-top:16px;max-width:860px}
.pu-games>div{display:flex;flex-direction:column}.pu-games>div:empty{display:none}
.pu-games>div>article{flex:1}
.pu-games .vl-go,.pu-games .vl-rest{margin-top:auto}
.mh-card{display:flex;flex-direction:column;gap:8px;border:2px solid #a8412f;background:linear-gradient(160deg,#fffaf0,#f4ded2)}
.t-dark .mh-card{background:linear-gradient(160deg,#2a1b18,#17100d)}
.mh-card p{margin:0}.mh-card .vl-go{margin-top:auto}
.mh-art{aspect-ratio:5/4;border-radius:12px;background:#241a2b;color:#d9cbd6;position:relative;display:grid;place-items:center;overflow:hidden}
.mh-paper{position:absolute;width:58%;height:62%;background:#faf3e3;border-radius:8px;transform:rotate(3deg);display:flex;flex-direction:column;gap:12%;padding:11% 9%;box-sizing:border-box}
.mh-paper i{display:block;height:7%;border-radius:9px;background:#cdbb93}
.mh-art b{position:relative;border:5px solid #b3261e;color:#b3261e;border-radius:12px;padding:6px 16px;font:700 34px system-ui,sans-serif;transform:rotate(-12deg)}
.mh-lock{position:relative;background:#241a2b;border-radius:50%;padding:14px}
#mh-game{position:fixed;top:0;right:0;bottom:0;left:0;z-index:500;background:#f0e4cc;color:#3b2f1e;overflow-y:auto}
.t-dark #mh-game{background:#14100b;color:#f1e7d8}
.mh-wrap{max-width:1040px;margin:0 auto;padding:18px 28px 48px}
.mh-wrap h1{margin:4px 0 6px;font:400 36px var(--font-display,Georgia,serif)}.mh-how{margin:0 0 18px}
.mh-bar{display:flex;gap:10px;align-items:center;margin-bottom:12px}
.mh-bar button{margin-right:auto;background:none;border:0;padding:10px 0;font:inherit;color:inherit;text-decoration:underline;cursor:pointer}
.mh-chip{padding:9px 14px;border-radius:999px;background:#241a2b;color:#ffd95a;font-weight:600}
.mh-cols{display:flex;gap:18px;flex-wrap:wrap;align-items:flex-start}
.mh-sheet{flex:999 1 420px;min-width:0;background:#fffdf7;color:#3b2f1e;border:1px solid #ddcba4;border-radius:16px;padding:20px;display:flex;flex-direction:column;gap:12px}
.mh-sheet p{margin:0}.mh-q{font-weight:600;line-height:1.5}.mh-q span{color:#6b5636}.mh-who{font-size:13px;color:#6b5636}
.mh-line{border:1px solid #ddcba4;background:#faf3e3;border-radius:12px;padding:14px;display:flex;flex-direction:column;gap:10px}
.mh-line.ok{border-color:#245b2a;background:#eef5e6}.mh-line.no{border-color:#a3231b;background:#fbe9e6}
.mh-line p{font-size:14px;line-height:1.45}.mh-line.ok p{color:#245b2a}.mh-line.no p{color:#8d1e17}
.mh-line small{color:#6b5636}
.mh-given{color:#245b2a;font-weight:600}
.mh-said{display:flex;justify-content:space-between;align-items:center;gap:12px}
.mh-said span{font:400 23px var(--font-display,Georgia,serif);min-width:0;overflow-wrap:anywhere}
.mh-stamp{border:3px solid currentColor;border-radius:9px;padding:5px 12px;font:700 15px system-ui,sans-serif;font-style:normal;transform:rotate(-7deg);white-space:nowrap;animation:mh-slam .45s ease-out}
.mh-line.ok .mh-stamp{color:#245b2a}.mh-line.no .mh-stamp{color:#a3231b}
@keyframes mh-slam{from{transform:scale(2.4) rotate(-18deg);opacity:0}60%{transform:scale(.92) rotate(-7deg);opacity:1}to{transform:scale(1) rotate(-7deg)}}
.mh-picks{display:flex;flex-wrap:wrap;gap:8px}
.mh-pick{min-height:44px;padding:6px 16px;border-radius:999px;border:2px solid #7a4f1d;background:#fffdf7;color:#3b2f1e;font:600 14px inherit;font-family:inherit;cursor:pointer}
.mh-pick.on{background:#241a2b;color:#ffd95a;border-color:#241a2b}
.mh-go{min-height:48px;padding:0 24px;border:0;border-radius:999px;background:#ffd95a;color:#14305c;font:600 16px inherit;font-family:inherit;cursor:pointer}
.mh-go:disabled{background:#e6d6b4;color:#4d3d24;cursor:default}
.mh-go.quiet{background:transparent;color:inherit;border:1px solid currentColor}
.mh-foot{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
.mh-cols aside{flex:1 1 230px;background:#241a2b;color:#f4ecf2;border-radius:16px;padding:20px;display:flex;flex-direction:column;gap:14px;line-height:1.45;position:sticky;top:12px}
.mh-label{font-size:12px;font-weight:600;letter-spacing:.08em;color:#ffd95a}
.mh-end{max-width:540px;margin:60px auto;border-radius:26px;background:#241a2b;color:#f4ecf2;padding:44px 32px;display:flex;flex-direction:column;gap:18px;align-items:center;text-align:center}
.mh-end h2{margin:0;font:400 34px var(--font-display,Georgia,serif)}.mh-end p{margin:0;color:#d9cbd6}
.mh-big{border:6px solid #ffd95a;color:#ffd95a;border-radius:16px;padding:12px 26px;font:700 38px system-ui,sans-serif;transform:rotate(-7deg);animation:mh-slam .55s ease-out}
.mh-big.lost{border-color:#f08a7e;color:#f08a7e}
.mh-xp{font-size:30px;font-weight:700;color:#ffd95a}
.mh-row{display:flex;gap:10px;flex-wrap:wrap;justify-content:center}
@media (prefers-reduced-motion: reduce){.mh-stamp,.mh-big{animation:none}}
`;
  document.head.appendChild(css);
  return { cardHtml, refresh };
})();
