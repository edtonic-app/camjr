/* 0.52.0: villains in Power Up. The card on the Power Up page, and the six games. The questions come from the AI, already
   checked for shape by the app; everything here only draws and plays them. Three lives: lose them and the villain gets away. */
const Villains = (() => {
  let card = null, B = null, run = 0, lives = 3, box = null;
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
  async function refresh() {
    card = await api("villain_card");
    const slot = document.getElementById("vl-slot");
    if (slot) slot.innerHTML = cardHtml();
  }

  function open() {
    if (box) return;
    box = document.createElement("div"); box.id = "vl-battle";
    box.innerHTML = `<div class="vl-wrap"><div class="vl-bar"><button data-vl="leave">← Power Up</button><button data-vl="wrong" hidden>Something's wrong</button></div>
      <div class="vl-head"><b id="vl-name">${e(card && card.villain ? card.villain.name : "")}</b><span id="vl-game"></span><span id="vl-lives"></span></div>
      <div id="vl-how"></div><div class="vl-stage"><div id="vl-body"><div class="vl-wait">The villain is getting ready…</div></div><div id="vl-big"></div></div></div>`;
    document.body.appendChild(box);
  }
  function close() { run++; if (box) box.remove(); box = null; B = null; refresh(); }
  async function tackle() {
    open();
    const r = await api("villain_tackle");
    if (!r) { close(); return; }
    if (r.ready) begin(r.ready);
  }
  function arrived(out) {
    if (!box || B) return;
    if (out.error) { q("#vl-body").innerHTML = `<div class="vl-q">${e(out.error)}<button class="vl-btn go" data-vl="retry">Try again</button></div>`; return; }
    if (out.ready) begin(out.ready);
  }
  function begin(battle) {
    B = battle; run++; lives = 3;
    q("#vl-name").textContent = B.name; q("#vl-game").textContent = B.game_name; q("#vl-how").textContent = B.how;
    q('[data-vl="wrong"]').hidden = false;
    hearts();
    q("#vl-body").innerHTML = `<div class="vl-q vl-ready">${B.art.taunting ? `<img src="${B.art.taunting}" alt="">` : ""}<button class="vl-btn go" data-vl="start">START</button></div>`;
  }
  function hearts() { q("#vl-lives").textContent = "❤".repeat(Math.max(0, lives)) + "♡".repeat(3 - Math.max(0, lives)); }
  function big(t, c) { const b = q("#vl-big"); b.textContent = t; b.style.color = c; b.classList.remove("pop"); void b.offsetWidth; b.classList.add("pop"); }
  const hit = (t) => big(t || "YES", "#7ee8fa");
  /** A miss costs a life. Returns false when that was the last one, and ends the battle. */
  function miss() {
    lives--; hearts(); big("MISSED", "#e4405f");
    const s = q(".vl-stage"); s.classList.remove("shake"); void s.offsetWidth; s.classList.add("shake");
    if (lives <= 0) { later(1400, () => end(false)); return false; }
    return true;
  }
  async function end(won) {
    run++;
    const b = B, art = won ? b.art.defeated || b.art.hurt || b.art.taunting : b.art.taunting;
    q('[data-vl="wrong"]').hidden = true; q("#vl-how").textContent = "";
    q("#vl-body").innerHTML = `<div class="vl-q vl-end">${art ? `<img src="${art}" alt="">` : ""}
      <h2>${won ? "Caught!" : "It got away."}</h2>
      ${won ? `<p class="vl-note"><b>Examiner's note</b><br>${e(b.note)}</p>` : `<p class="vl-note">${e(b.name)} is in your Uncaptured cards. You can go after it again later.</p>`}
      <button class="vl-btn go" data-vl="done" disabled>Saving…</button></div>`;
    card = await api("villain_end", { vid: b.id, won });
    const btn = box && q('[data-vl="done"]');
    if (btn) { btn.disabled = false; btn.textContent = card && card.state === "ready" ? "Next villain" : "Done"; }
  }
  function hurt() { const p = q("#vl-face"); if (p && B.art.hurt) p.src = B.art.hurt; }

  const games = {
    imposters() {
      const list = shuffle(B.content.items); let i = 0;
      const body = q("#vl-body"); body.innerHTML = "";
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
        q("#vl-body").innerHTML = `<div class="vl-q">The villain attacks with<b class="vl-attack">${e(d.attack)}</b><small>Round ${n + 1} of ${R.length}</small></div><div class="vl-slots"><div class="vl-slot">First move</div><div class="vl-slot">Second move</div></div><div class="vl-hand"></div>`;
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
      q("#vl-body").innerHTML = `<div class="vl-q">${e(C.rule)}</div><div class="vl-grid"></div><button class="vl-btn go" id="vl-open">OPEN THE DOOR</button>`;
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
        later(1300, () => big(`${wrong} in the wrong place`, "#ffd166"));
      };
    },
    interrogation() {
      const R = B.content.rounds; let n = 0;
      function round() {
        const d = R[n]; let lock = false;
        q("#vl-body").innerHTML = `<div class="vl-who">🕵️</div><div class="vl-q">“I will tell you three things. One is a lie.”<small>Round ${n + 1} of ${R.length} · tap the lie</small></div><div id="vl-opts"></div>`;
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
    trap() {
      const R = B.content.rounds; let n = 0, s = 0;
      function show() {
        const d = R[n].steps[s]; let lock = false;
        q("#vl-body").innerHTML = `<div class="vl-lane"><div id="vl-rival">😎</div><div id="vl-jaw">🪤</div></div><div class="vl-q">You are the villain now. A smug rival is coming.<b>${e(d.ask)}</b><small>Trap ${n + 1} of ${R.length} · step ${s + 1} of 3</small></div><div id="vl-opts"></div>`;
        shuffle(d.options.map((t, k) => [t, k])).forEach(([t, k]) => {
          const b = document.createElement("button"); b.className = "vl-btn vl-ev"; b.textContent = t;
          b.onclick = () => {
            if (lock) return; lock = true;
            if (k !== d.answer) { if (miss()) later(1400, show); return; }
            if (s < 2) { s++; show(); return; }
            q("#vl-rival").style.left = "calc(100% - 92px)";
            later(1900, () => { q("#vl-jaw").classList.add("snap"); q("#vl-rival").textContent = "😵"; hit("SNAP"); s = 0; n++; later(1800, () => (n < R.length ? show() : end(true))); });
          };
          q("#vl-opts").appendChild(b);
        });
      }
      show();
    },
    boss() {
      const R = B.content.rounds; let n = 0;
      function round() {
        const d = R[n]; let spell = [], lock = false;
        q("#vl-body").innerHTML = `<div class="vl-hp">${R.map((_, k) => `<i class="${k < n ? "off" : ""}"></i>`).join("")}</div>
          ${B.art.taunting ? `<img id="vl-face" src="${n && B.art.hurt ? B.art.hurt : B.art.taunting}" alt="">` : ""}
          <div class="vl-q">${e(d.ask)}</div><div id="vl-spell"></div><div class="vl-tiles"></div><button class="vl-btn go" id="vl-cast">CAST</button>`;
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
          lock = true; hit("CRACK"); n++; hurt();
          box.querySelectorAll(".vl-hp i")[n - 1].classList.add("off");
          later(1700, () => (n < R.length ? round() : end(true)));
        };
      }
      round();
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
    else if (what === "leave") close();
    else if (what === "retry") { q("#vl-body").innerHTML = `<div class="vl-wait">The villain is getting ready…</div>`; const r = await api("villain_tackle"); if (r && r.ready) begin(r.ready); }
    else if (what === "start") games[B.game]();
    else if (what === "wrong") reportPanel();
    else if (what === "cancel") q(".vl-report").remove();
    else if (what === "reason") { api("villain_report", { vid: B.id, reason: t.textContent }); q(".vl-report").remove(); toast("Thank you. That's been sent."); }
    else if (what === "done") { const again = card && card.state === "ready"; run++; box.remove(); box = null; B = null; if (again) { await refresh(); tackle(); } else refresh(); }
  });

  const css = document.createElement("style");
  css.textContent = `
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
`;
  document.head.appendChild(css);
  return { cardHtml, refresh, arrived };
})();
