/* The lesson screen. The app calls Lesson.set(...) with what to show (see app/premium/notebook.py); the page sends
   back only what the learner did. The tutor's line is revealed in step with the app's voice and stays until it says something new; the
   notebook stays and is never read aloud. Everything from the tutor is shown as text; a diagram is shown as a picture
   (an image cannot run anything). */
"use strict";
const Lesson = (() => {
  const $ = (id) => document.getElementById(id);
  const app = $("app"), voiceEl = $("voice"), boardEl = $("board"), answer = $("answer"), scroller = $("scroll");
  let data = { board: [], say: "", state: "open", canType: false, canEnd: false, waiting: false };
  let host = null, shownTurn = "", shownBoard = "", viewing = null, seenTurns = -1;
  const post = (msg) => { if (host) host.post(JSON.stringify(msg)); else (window.sent = window.sent || []).push(msg); };

  /* ---------------------------------------------------------------- the ring */
  const Ring = (() => {
    const c = $("ring"), g = c.getContext("2d");
    let mode = "idle", phase = 0, energy = 0, target = 0;
    function draw() {
      const w = c.clientWidth || 88, dpr = window.devicePixelRatio || 1;
      if (c.width !== Math.round(w * dpr)) { c.width = c.height = Math.round(w * dpr); }
      g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, w);
      const m = w / 2, r = w * 0.31, warm = document.body.classList.contains("light"), rgb = mode === "thinking" ? (warm ? "176,112,16" : "240,182,99") : (warm ? "138,75,18" : "139,216,245");
      phase += mode === "thinking" ? 0.032 : mode === "speaking" ? 0.065 : 0.014;
      energy += ((mode === "speaking" ? target : 0) - energy) * 0.16;
      const halo = g.createRadialGradient(m, m, r * 0.3, m, m, r * 1.5);
      halo.addColorStop(0, `rgba(${rgb},${mode === "thinking" ? 0.16 : 0.09})`); halo.addColorStop(1, `rgba(${rgb},0)`);
      g.fillStyle = halo; g.beginPath(); g.arc(m, m, r * 1.5, 0, 7); g.fill();
      for (let i = 0; i < 36; i++) {
        const a = i / 36 * Math.PI * 2 + phase * (mode === "thinking" ? 0.25 : 0.08), major = i % 9 === 0, r1 = r * 1.24, r2 = r1 + (major ? 4.5 : 2);
        g.strokeStyle = `rgba(${rgb},${major ? 0.38 : 0.14})`; g.lineWidth = 1; g.beginPath();
        g.moveTo(m + Math.cos(a) * r1, m + Math.sin(a) * r1); g.lineTo(m + Math.cos(a) * r2, m + Math.sin(a) * r2); g.stroke();
      }
      g.beginPath();
      for (let i = 0; i <= 120; i++) {
        const a = i / 120 * Math.PI * 2;
        const off = mode === "speaking"
          ? (Math.sin(a * 5 + phase * 3.1) * 0.55 + Math.sin(a * 9 - phase * 4.4) * 0.3 + Math.cos(a * 13 + phase * 2.2) * 0.15) * (1.2 + energy * 6.2)
          : mode === "thinking" ? Math.sin(a * 3 + phase * 2.2) * 1.6 + Math.sin(phase * 1.8) * 1.4 : Math.sin(phase * 1.2) * 0.8;
        g[i ? "lineTo" : "moveTo"](m + Math.cos(a) * (r + off), m + Math.sin(a) * (r + off));
      }
      g.closePath(); g.strokeStyle = `rgba(${rgb},${mode === "idle" ? 0.65 : 0.92})`; g.lineWidth = 1.5; g.stroke();
      g.beginPath(); g.arc(m, m, r * 0.68, 0, 7); g.strokeStyle = `rgba(${rgb},.22)`; g.lineWidth = 1; g.stroke();
      g.beginPath(); g.arc(m, m, 1.9, 0, 7); g.fillStyle = `rgba(${rgb},.85)`; g.fill();
      requestAnimationFrame(draw);
    }
    requestAnimationFrame(draw);
    return {
      set(next) { mode = next; const l = $("ringLabel"); l.className = "ring-label " + next; l.textContent = next === "thinking" ? "Thinking" : ""; },
      pulse(s) { target = s; },
      get mode() { return mode; },
    };
  })();

  /* ---------------------------------------------------------------- the voice zone */
  const Voice = (() => {
    let run = 0, timers = [], utterance = 0, current = null, speaking = false, held = false;
    // a long line scrolls with the word being said, unless the learner has scrolled it themselves
    const zone = voiceEl.parentElement;
    ["wheel", "touchstart", "pointerdown"].forEach((e) => zone.addEventListener(e, () => { held = true; }, { passive: true }));
    const later = (fn, ms) => { const mine = run; timers.push(setTimeout(() => { if (mine === run) fn(); }, ms)); return timers[timers.length - 1]; };
    const pause = (w) => 215 + Math.min(w.length, 10) * 18 + (/[.!?]["')]?$/.test(w) ? 420 : /[,;:—–]$/.test(w) ? 220 : 0);
    function stop(keep) {
      run++; timers.forEach(clearTimeout); timers = []; current = null;
      if (speaking) post({ type: "hush" });
      speaking = false;
      if (!keep) { voiceEl.textContent = ""; voiceEl.classList.remove("drifting"); }
      else voiceEl.querySelectorAll("span").forEach((s) => s.classList.add("shown"));
      if (Ring.mode === "speaking") Ring.set("idle");
    }
    function reveal(spec, upto) {
      for (let i = 0; i <= upto && i < spec.spans.length; i++) spec.spans[i].classList.add("shown");
      Ring.pulse(/[.!?]$/.test(spec.words[upto] || "") ? 0.08 : 0.55 + Math.min((spec.words[upto] || "").length, 8) * 0.06);
      // the words still to come already take up room, so follow the word just shown, not the end of the box
      const word = spec.spans[Math.min(upto, spec.spans.length - 1)];
      if (word && !held) {
        const below = word.getBoundingClientRect().bottom - zone.getBoundingClientRect().bottom;
        if (below > 0) zone.scrollTop += below + 4;
      }
    }
    function say(text, opts = {}) {
      stop(false);
      held = false; zone.scrollTop = 0;
      // a new sentence only after a stop followed by a space, so "1.25" is not cut in two
      const sentences = String(text || "").replace(/\s+/g, " ").trim().split(/(?<=[.!?]["')]?) /).filter(Boolean);
      if (!sentences.length) return;
      voiceEl.className = "voice-text" + (text.length > 170 ? " long" : "");
      const specs = sentences.map((s) => {
        const words = s.trim().split(" "), spans = [];
        for (const w of words) {
          const sp = document.createElement("span"); sp.textContent = w + " "; voiceEl.appendChild(sp); spans.push(sp);
        }
        return { text: s.trim(), words, spans };
      });
      speaking = true; Ring.set("speaking");
      const play = (n) => {
        if (n >= specs.length) {
          speaking = false; current = null; if (Ring.mode === "speaking") Ring.set("idle");
          // 0.32.4: the line stays on screen until the tutor says something new
          return;
        }
        const spec = specs[n];
        let settled = false, timed = [], t = 0;
        const clear = () => { timed.forEach(clearTimeout); timed = []; };
        const end = () => {
          if (settled) return;
          settled = true; clear(); reveal(spec, spec.words.length - 1); current = null;
          later(() => play(n + 1), 260);
        };
        // the words appear one by one; `length` (ms) stretches them to the sound, without it they run at reading pace
        const type = (length) => {
          const total = spec.words.reduce((sum, w) => sum + pause(w), 0);
          const scale = length ? (length * 0.92) / total : 1;
          clear(); t = 0;
          spec.words.forEach((w, i) => { timed.push(later(() => reveal(spec, i), t)); t += pause(w) * scale; });
        };
        const quiet = () => { current = null; type(0); timed.push(later(end, t + 220)); };
        if (data.voiceOn && !opts.stay) {
          const id = ++utterance;
          let begun = false;
          const waiting = later(() => { if (current && current.id === id) quiet(); }, 7500);   // the app has gone quiet
          current = {
            id, end,
            // the length may be a guess (the sound is still arriving), so only a very late end is forced
            started(length) { begun = true; clearTimeout(waiting); type(length); timed.push(later(end, length * 2 + 6000)); },
            silent() { if (!begun) { clearTimeout(waiting); quiet(); } },
          };
          post({ type: "speak", id, text: spec.text, next: specs[n + 1] ? specs[n + 1].text : "" });
        } else quiet();
      };
      play(0);
    }
    /* 0.38.0: a lesson that was left for later opens with the tutor's last words on the screen, not spoken */
    function show(text) {
      stop(false);
      held = false; zone.scrollTop = 0;
      if (!String(text || "").trim()) return;
      voiceEl.className = "voice-text" + (text.length > 170 ? " long" : "");
      const sp = document.createElement("span"); sp.textContent = text; sp.className = "shown"; voiceEl.appendChild(sp);
    }
    return {
      say, stop, show,
      started(id, length) { if (current && current.id === id) current.started(length); },
      silent(id) { if (current && current.id === id) current.silent(); },
      done(id) { if (current && current.id === id) current.end(); },
      get speaking() { return speaking; },
    };
  })();

  /* ---------------------------------------------------------------- the notebook */
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
  // maths as it is written: stacked fractions and raised powers. Units such as m/s and dates are left alone.
  const MATHS = /\^(\([^()]*\)|-?[0-9a-z]+)|(?<![\w\/.])(\([^()\n]+\)|\d+(?:\.\d+)?[a-z]?)\/(\([^()\n]+\)|\d+(?:\.\d+)?[a-z]?|[a-z](?![\w]))(?![\w\/])/g;
  const bare = (s) => (s[0] === "(" && s.endsWith(")") ? s.slice(1, -1) : s);
  function maths(node, text) {
    node.textContent = "";
    let from = 0;
    for (const m of String(text).matchAll(MATHS)) {
      node.append(String(text).slice(from, m.index));
      if (m[1] !== undefined) node.append(el("sup", "", bare(m[1])));
      else { const f = el("span", "frac"); f.setAttribute("aria-label", m[0]); f.append(el("span", "", bare(m[2])), el("span", "", bare(m[3]))); node.append(f); }
      from = m.index + m[0].length;
    }
    node.append(String(text).slice(from));
    return node;
  }
  function block(b) {
    const d = el("div", "block b-" + b.type);
    if (b.type === "answer") {
      d.append(el("h3", "", "Your answer"), el("div", "", b.text));
      if (b.right !== undefined) {                 // 0.38.0: did that one work?
        d.classList.add(b.right ? "right" : "wrong");
        d.appendChild(el("span", "verdict", b.right ? "✓ Correct" : "↻ Not yet"));
      }
      return d;
    }
    if (b.type === "said") { d.append(el("h3", "", "You said"), el("div", "", b.text)); return d; }   // 0.32.6: not an attempt
    if (b.type === "tip") { d.append(el("b", "", "Exam tip."), el("span", "", b.text)); return d; }          // 0.39.0
    if (b.type === "passage") b.lines.forEach((t, i) => { const row = el("div", "line"); row.append(el("i", "", i + 1), el("span", "", t)); d.appendChild(row); });
    else if (b.type === "table") {
      const table = el("table");
      b.rows.forEach((cells, r) => {
        const tr = el("tr");
        cells.forEach((c, i) => {
          const td = maths(el(r ? "td" : "th"), c);
          // a cell the tutor left empty (or marked "?") is for the learner to fill in
          if (r && /^\s*(\?|_+|…)?\s*$/.test(c)) {
            td.textContent = ""; td.dataset.fill = `${b.rows[0].join("|")}#${r},${i}`; td.contentEditable = "plaintext-only";
            td.setAttribute("aria-label", `Fill in row ${r}, ${b.rows[0][i] || "column " + (i + 1)}`);
          }
          tr.appendChild(td);
        });
        table.appendChild(tr);
      });
      d.appendChild(table);
    } else if (b.type === "choices") b.options.forEach((o) => { const btn = el("button", "", o); btn.addEventListener("click", () => send(o)); d.appendChild(btn); });
    else if (b.type === "diagram") {
      const img = el("img"); img.alt = "Diagram";
      let svg = b.svg;
      if (!/\sxmlns=/.test(svg)) svg = svg.replace("<svg", '<svg xmlns="http://www.w3.org/2000/svg"');
      img.src = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
      img.onerror = () => d.remove();
      d.appendChild(img);
    } else maths(d, b.text);
    return d;
  }
  let shownText = "";
  function drawBoard() {
    const old = viewing === null ? null : (data.earlier || []).find((p) => p.page === viewing);
    const blocks = old ? old.blocks : data.board, fresh = old ? blocks.length : data.fresh || 0;
    // a reading text sits on the left; every question on it, earlier ones too, stays on the right
    const textOf = (list) => JSON.stringify(list.filter((b) => b.type === "passage").map((b) => b.lines));
    const passage = textOf(blocks), two = passage !== "[]";
    const before = two && !old ? (data.earlier || []).filter((p) => p.page !== data.page && textOf(p.blocks) === passage)
      .flatMap((p) => p.blocks.filter((b) => b.type !== "passage")) : [];
    const key = JSON.stringify([before, blocks]) + (old ? "old" : "");
    if (key === shownBoard) return;
    const first = shownBoard === "" || shownBoard === "[]";
    shownBoard = key;
    const at = boardEl.querySelector(".col-text")?.scrollTop || 0, same = passage === shownText;      // before the page is cleared
    boardEl.textContent = ""; $("sheet").style.height = "";
    shownText = passage;
    boardEl.classList.toggle("two", two);
    boardEl.style.height = two && !matchMedia("(max-width: 900px)").matches ? `${Math.max(240, scroller.clientHeight - pads())}px` : "";
    const left = two ? el("div", "col-text") : boardEl, right = two ? el("div", "col-questions") : boardEl;
    if (two) boardEl.append(left, right);
    before.forEach((b) => right.appendChild(block(b)));
    let target = null;
    blocks.forEach((b, i) => {
      const d = block(b);
      if (!old && (i >= fresh || first)) d.classList.add("fresh");
      if (i === fresh || (!old && b.type === "answer" && i === blocks.length - 1)) target = d;
      (b.type === "passage" ? left : right).appendChild(d);
    });
    // 0.38.0: the question being asked now stands out; the ones before it on this page step back
    const asked = [...boardEl.querySelectorAll(".b-question")];
    if (!old) asked.forEach((q, i) => {
      const now = i === asked.length - 1;
      q.classList.add(now ? "now" : "past");
      q.insertBefore(el("h3", "", now ? "Question now" : "Earlier"), q.firstChild);
    });
    // bring the new part into view; a long passage above a new question scrolls out of the way, not the question
    scroller.scrollTop = 0;
    if (two) {                                   // the reader's place in the text is kept; the questions move to the new one
      left.scrollTop = same ? at : 0;
      if (target && target.parentElement === right) right.scrollTop = target.offsetTop - right.offsetTop - 16;
    }
    if (!two && target && scroller.scrollHeight > scroller.clientHeight)
      scroller.scrollTop = target.getBoundingClientRect().top - scroller.getBoundingClientRect().top - 16;
  }
  function pads() { const c = getComputedStyle(scroller); return parseFloat(c.paddingTop) + parseFloat(c.paddingBottom) + 4; }
  /* earlier questions: nothing the learner wrote is lost when the tutor turns the page */
  function drawEarlier() {
    const list = data.earlier || [], ul = $("earlierList");
    $("earlier").hidden = !list.length;
    $("earlierBtn").textContent = `Earlier questions (${list.length})`;
    $("backNow").hidden = viewing === null;
    ul.textContent = "";
    list.forEach((p, n) => {
      const li = el("li"), b = el("button", "", `${n + 1}. ${p.label}`);
      if (p.page === viewing) b.setAttribute("aria-current", "true");
      b.addEventListener("click", () => show(p.page));
      li.appendChild(b); ul.appendChild(li);
    });
  }
  function openList(open) { $("earlierList").hidden = !open; $("earlierBtn").setAttribute("aria-expanded", String(open)); }
  function show(page) {
    viewing = page; openList(false); drawEarlier(); drawBoard(); Tools.page(page === null ? data.page || 0 : page); controls();
  }

  /* ---------------------------------------------------------------- the learning board */
  function drawLearned() {
    const list = data.learned || [], ul = $("learned");
    const got = list.filter((w) => w.how === "got").length;
    $("count").textContent = list.length ? `${got} on your own · ${list.length - got} to practise` : "What you learn in this lesson appears here.";
    const key = JSON.stringify(list);
    if (ul.dataset.key === key) return;
    ul.dataset.key = key; ul.textContent = "";
    list.forEach((w) => {
      const li = el("li", w.how), words = el("div", "", w.text);
      words.appendChild(el("small", "", w.how === "got" ? "You got this" : "Shown to you · practise again"));
      li.append(el("i", "", w.how === "got" ? "✓" : "○"), words);
      ul.appendChild(li);
    });
    ul.parentElement.scrollTop = ul.parentElement.scrollHeight;
  }
  function grow() {}                               // the answer box grows by itself
  /* the learner's work goes to the tutor as a picture, with the answer, only when the learner ticks the box */
  let lastAttach = false;
  function work() {
    const box = $("workBox"), tick = $("workChk"), here = viewing === null && Tools.worked();
    box.hidden = !here;
    $("sendBox").classList.toggle("with", here);
    if (!here) { tick.checked = false; return; }
    tick.disabled = data.pictures === false;
    if (tick.disabled) tick.checked = false;
    $("workWords").textContent = tick.disabled ? "This tutor level cannot see drawings" : "Include drawings and writing";
  }
  function insert(text) { MathBox.insert(text); }

  /* ---------------------------------------------------------------- state */
  function controls() {
    const ready = data.canType && !data.waiting;
    answer.disabled = !data.canType && !data.waiting;
    $("send").disabled = !ready;
    $("later").classList.toggle("done", data.state === "finished");      // the tutor says it is a good place to stop
    $("next").hidden = !(ready && (data.state === "solved" || data.state === "shown"));
    // the learner can always drop a question they find unfair or poor (0.27.0)
    const askedNow = ready && data.state === "open" && viewing === null && data.board.some((b) => b.type === "question");
    // Power Up: the learner answers, or goes to the whole lesson. There is nothing in between (owner, 30 Dec 2026).
    const power = !!data.power;
    $("toLesson").hidden = !(power && ready && viewing === null && data.state !== "finished");
    answer.dataset.placeholder = power ? "Type your answer" : "Type an answer, ask a question, or say you are stuck";
    $("change").hidden = !askedNow || power; $("hint").hidden = !askedNow || power;
    // stuck on an idea or a broken screen can happen with no question up
    $("dunno").hidden = !(ready && viewing === null && data.state !== "finished") || power;
    // Power Up: a finished part moves on by itself
    if (data.plan && data.plan.offer) $("next").hidden = true;
    moveOn();
    // also after answering, when it is the marking that looks wrong
    $("wrong").hidden = !(ready && viewing === null && data.state !== "finished" && data.board.some((b) => b.type === "question"));
    boardEl.querySelectorAll("button").forEach((b) => { b.disabled = !ready || viewing !== null; });
    $("mute").classList.toggle("on", !!data.voiceOn);
    const voiceWords = data.downloading ? "Cancel download" : data.voiceOn ? "Voice on: press to turn it off" : "Turn voice on";
    $("mute").dataset.tip = voiceWords; $("mute").setAttribute("aria-label", voiceWords);
    $("mute").setAttribute("aria-pressed", String(!!data.voiceOn));
    $("mute").hidden = !data.voice;
    $("voiceNote").textContent = data.voiceNote || "";
    $("again").disabled = !data.say || data.waiting;
    document.body.classList.toggle("light", data.theme === "light");
    work();
  }
  /* ---------------------------------------------------------------- Power Up: the timeline, and moving along it */
  let moveTimer = 0;
  const moveDue = () => !!(data.plan && data.plan.offer && !data.waiting && viewing === null);
  function moveOn() {
    if (!moveDue()) { clearTimeout(moveTimer); moveTimer = 0; return; }
    if (moveTimer) return;
    // long enough to read what the tutor said last
    const words = String(data.say || "").split(/\s+/).length;
    const wait = (ms) => {
      moveTimer = setTimeout(() => {
        moveTimer = 0;
        if (!moveDue() || !$("ending").hidden) return;
        if (Voice.speaking || answer.value.trim()) { wait(1000); return; }     // still talking, or the learner is writing
        post({ type: "next_part" });
      }, ms);
    };
    wait(Math.min(12000, Math.max(4000, words * 300)));
  }
  function drawParts() {
    const p = data.plan, ol = $("parts");
    ol.hidden = !p || p.parts.length < 2;
    ol.textContent = "";
    if (ol.hidden) return;
    p.parts.forEach((part, i) => {
      const li = el("li", part.done ? "done" : i === p.at ? "now" : "", part.label);
      if (i === p.at) li.setAttribute("aria-current", "step");
      ol.appendChild(li);
    });
  }

  /* ---------------------------------------------------------------- the steps of loading and saving (0.31.0) */
  // each step lights as it is reached and ticks when done; while opening, the one running counts its seconds (not while saving)
  function stepList(ul, steps, step, seconds = true) {
    const key = (steps || []).join("|");
    if (ul.dataset.key !== key) {
      ul.dataset.key = key; ul.textContent = "";
      (steps || []).forEach((t) => { const li = el("li"); li.append(el("span", "", t), el("small")); ul.appendChild(li); });
      ul.dataset.step = "";
    }
    if (ul.dataset.step === String(step)) return;
    ul.dataset.step = String(step);
    clearInterval(ul.timer);
    [...ul.children].forEach((li, i) => { li.className = i < step ? "done" : i === step ? "now" : ""; li.lastChild.textContent = ""; });
    const now = ul.children[step], from = Date.now();
    if (now && seconds) ul.timer = setInterval(() => { const s = Math.round((Date.now() - from) / 1000); now.lastChild.textContent = s >= 3 ? `${s} s` : ""; }, 500);
  }
  let loadWait = 0;
  function loading(l) {
    const box = $("loading");
    if (!l) {
      if (box.hidden) return;
      box.hidden = true; clearTimeout(loadWait); loadWait = 0; stepList($("loadSteps"), [], 0);
      app.inert = !$("ending").hidden;
      if (data.canType && !data.waiting && !app.inert) answer.focus();
      return;
    }
    if (box.hidden) { $("loadLater").hidden = true; loadWait = setTimeout(() => { $("loadLater").hidden = false; }, 8000); }
    box.hidden = false; app.inert = true;
    $("loadTitle").textContent = l.title || "";
    $("loadTopic").textContent = l.topic || "";
    $("loadNote").textContent = l.note || "";
    stepList($("loadSteps"), l.steps, l.step);
  }

  /* ---------------------------------------------------------------- the end of the lesson (0.24.0) */
  function ending(e) {
    const box = $("ending");
    app.inert = !!e || !$("loading").hidden;
    if (!e) { box.hidden = true; stepList($("endSteps"), [], 0); return; }
    Voice.stop(false);
    box.hidden = false; box.dataset.kind = e.kind;
    $("endTitle").textContent = e.title || "";
    $("endTopic").textContent = e.topic || "";
    $("endNote").textContent = e.note || "";
    stepList($("endSteps"), e.steps, e.step, false);
    $("endScore").hidden = !(e.score || e.meta);
    $("endScore").querySelector("b").textContent = e.score || "";
    $("endScore").querySelector("span").textContent = e.meta || "";
    const cards = $("endCards"); cards.textContent = "";
    [["good", "You did well", e.good], ["practise", "Practise next", e.practise]].forEach(([cls, head, text]) => {
      if (!text) return;
      const c = el("section", cls); c.append(el("h2", "", head), el("p", "", text)); cards.appendChild(c);
    });
    const row = $("endButtons"); row.textContent = "";
    (e.buttons || []).forEach((b) => {
      const btn = el("button", b.primary ? "primary" : "", b.label);
      btn.addEventListener("click", () => post({ type: "ending", action: b.id }));
      row.appendChild(btn);
    });
    const first = row.querySelector("button"); if (first) first.focus();
  }

  /* d: {subject, levels, title, board, fresh, say, state, turns, waiting, canType, canEnd, voice, voiceOn, downloading, voiceNote, speak} */
  function set(d) {
    data = Object.assign({}, data, d);
    $("topic").textContent = data.title || "";
    $("tier").textContent = data.tier || "";
    app.classList.toggle("opening", !data.board.length);
    if (d.fresh_lesson) {
      answer.value = ""; grow(); $("calc").hidden = true; viewing = null; lastAttach = false; $("workChk").checked = false;
      clearTimeout(moveTimer); moveTimer = 0;
      $("moreTools").hidden = true; $("sidesMenu").hidden = true; $("moreBtn").setAttribute("aria-expanded", "false");   // tools start closed
      Picture.reset(); Tools.load(d.marks || {});
    }
    if (d.turns !== undefined && d.turns !== seenTurns) { seenTurns = d.turns; viewing = null; }     // a new reply: back to now
    if (d.waiting) viewing = null;
    drawParts();
    drawEarlier();
    drawBoard();
    drawLearned();
    Tools.page(viewing === null ? data.page || 0 : viewing);
    if (data.waiting) {
      Voice.stop(true); Ring.set("thinking");              // what the tutor last said stays while it thinks
      if (!data.board.length) Voice.say("Let's begin. Give me a moment.", { stay: true });
    } else {
      if (Ring.mode === "thinking") Ring.set("idle");
      if (data.title + data.turns !== shownTurn) {
        shownTurn = data.title + data.turns;
        if (data.speak) Voice.say(data.say); else Voice.show(data.say);
      } else if (!data.board.length) Voice.stop(false);
    }
    controls();
    Subjects.set(data);
    work();
    if (d.fresh_lesson) $("symbols").hidden = !data.maths || innerHeight < 700 || $("symbolsBtn").hidden;   // maths starts with the keys on show, if there is room
    $("symbolsBtn").setAttribute("aria-expanded", String(!$("symbols").hidden));
    if (data.canType && !data.waiting && !app.inert && !boardEl.parentElement.classList.contains("typing") && !answer.contains(document.activeElement) && $("drawer").hidden) answer.focus();
  }
  function send(text, own) {
    let t = String(text || "").trim();
    if (!data.canType || data.waiting) return;
    const attach = own && !$("workBox").hidden && $("workChk").checked;
    const filled = own && viewing === null ? Picture.tables() : "";
    if (!t && !attach && !filled) { if (own && !$("workBox").hidden) $("workChk").focus(); return; }
    if (filled) t = (t ? t + "\n\n" : "") + filled;
    const message = { type: "send", text: t || "Here is my work." };
    if (attach) {
      const picture = Picture.make();
      if (picture) message.picture = picture;
    }
    lastAttach = attach; $("workChk").checked = false;
    Voice.stop(false);
    answer.value = ""; grow();
    post(message);
    work();
  }

  /* ---------------------------------------------------------------- "I'm stuck": first what kind, then what exactly.
     The words sent start with "I'm stuck with", which the screen knows is not an answer. */
  const STUCK = [
    { title: "The question", about: "I don't understand what it's asking me to do.", items: [
      ["A word or phrase in it", "I'm stuck with the question: I don't understand a word or phrase in it."],
      ["What I have to find", "I'm stuck with the question: I don't know what I have to find."],
      ["What the numbers or drawing tell me", "I'm stuck with the question: I don't understand what the numbers or the drawing tell me."],
      ["How to start", "I'm stuck with the question: I don't know how to start."]] },
    { title: "The concept", about: "I don't understand the idea being explained.", items: [
      ["What the idea means", "I'm stuck with the concept: I don't understand what the idea means."],
      ["Why it works", "I'm stuck with the concept: I don't understand why it works."],
      ["When to use it", "I'm stuck with the concept: I don't know when to use it."],
      ["A step in the method", "I'm stuck with the concept: I'm lost at a step in the method."]] },
    { title: "Something technical", about: "Something isn't loading, displaying or working properly.", items: [
      ["A drawing isn't showing properly", "I'm stuck with something technical: the drawing isn't showing properly."],
      ["The page looks wrong or stopped working", () => location.reload(), "Loads this lesson again"],
      ["The voice isn't working", () => { post({ type: "voice", on: true }); setTimeout(() => Voice.say(data.say), 300); }, "Turns the voice on and repeats the last words"],
      ["The question or the marking looks wrong", "Something is wrong with this question."]] },
  ];
  function stuckShut() {
    if ($("stuck").hidden) return;
    $("stuck").hidden = true; app.inert = false; $("dunno").focus();
  }
  function stuckOpen(kind) {
    if (!data.canType || data.waiting) return;
    $("stuckTitle").textContent = kind ? kind.title : "What are you stuck with?";
    $("stuckSub").textContent = kind ? "Which is closest?" : "Choose one option so I can help you.";
    $("stuckBack").hidden = !kind;
    const list = $("stuckList"); list.textContent = "";
    (kind ? kind.items : STUCK).forEach((item) => {
      const b = el("button", "stuck-item");
      const label = kind ? item[0] : item.title, note = kind ? item[2] : item.about;
      b.append(el("b", "", label)); if (note) b.append(el("span", "", note));
      b.addEventListener("click", () => {
        if (!kind) { stuckOpen(item); return; }
        stuckShut();
        if (typeof item[1] === "string") send(item[1]); else item[1]();
      });
      list.appendChild(b);
    });
    $("stuck").hidden = false; app.inert = true; list.querySelector("button").focus();
  }

  $("earlierBtn").addEventListener("click", () => openList($("earlierList").hidden));
  $("backNow").addEventListener("click", () => show(null));
  $("send").addEventListener("click", () => send(answer.value, true));
  $("next").addEventListener("click", () => send("Next, please."));
  $("change").addEventListener("click", () => send("Give me a different question."));   // the server knows these words
  $("hint").addEventListener("click", () => send("Give me a hint."));                    // ... and these
  $("dunno").addEventListener("click", () => stuckOpen(null));
  $("stuckBack").addEventListener("click", () => stuckOpen(null));
  $("stuckClose").addEventListener("click", stuckShut);
  $("stuck").addEventListener("keydown", (e) => { if (e.key === "Escape") stuckShut(); });
  $("stuck").addEventListener("click", (e) => { if (e.target === $("stuck")) stuckShut(); });
  $("toLesson").addEventListener("click", () => { Voice.stop(false); post({ type: "lesson" }); });
  $("wrong").addEventListener("click", () => send("Something is wrong with this question."));
  $("later").addEventListener("click", () => { Voice.stop(false); post({ type: "later" }); });
  $("loadLater").addEventListener("click", () => { Voice.stop(false); post({ type: "later" }); });
  $("again").addEventListener("click", () => Voice.say(data.say));
  $("mute").addEventListener("click", () => {
    // the app decides: turning on may first mean asking to download the voice
    post({ type: "voice", on: !(data.voiceOn || data.downloading) });
  });
  // Enter sends; Shift+Enter starts a new line
  answer.addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(answer.value, true); } });
  answer.addEventListener("input", grow);
  /* 0.38.0: the drawing tools and helps that are not used in every lesson open beside the rail */
  $("moreBtn").addEventListener("click", () => {
    const open = $("moreTools").hidden;
    $("moreTools").hidden = !open; $("moreBtn").setAttribute("aria-expanded", String(open));
    if (!open) $("sidesMenu").hidden = true;
  });
  $("papers").querySelectorAll("[data-paper]").forEach((b) => b.addEventListener("click", () => {
    $("paper").value = b.dataset.paper; $("paper").dispatchEvent(new Event("change"));
  }));
  /* a press held on an icon shows its name, for touch screens */
  let held = 0;
  document.addEventListener("pointerdown", (e) => {
    const b = e.target.closest("[data-tip]");
    if (b && e.pointerType === "touch") held = setTimeout(() => b.classList.add("tip-on"), 450);
  });
  ["pointerup", "pointercancel"].forEach((n) => document.addEventListener(n, () => {
    clearTimeout(held); setTimeout(() => document.querySelectorAll(".tip-on").forEach((b) => b.classList.remove("tip-on")), 900);
  }));
  MathBox.init(answer, $("symbols"));
  $("symbolsBtn").addEventListener("click", () => { $("symbols").hidden = !$("symbols").hidden; $("symbolsBtn").setAttribute("aria-expanded", String(!$("symbols").hidden)); });
  answer.addEventListener("input", () => { if (Voice.speaking && answer.value) Voice.stop(true); });   // typing stops the tutor

  if (window.qt && window.QWebChannel) new QWebChannel(qt.webChannelTransport, (ch) => {
    host = ch.objects.lesson;
    host.started.connect((id, length) => Voice.started(id, length));
    host.done.connect((id) => Voice.done(id));
    host.silent.connect((id) => Voice.silent(id));
    host.read.connect((text, problem) => Tools.read(text, problem));
    post({ type: "ready" });
  });

  Tools.init({ post, insert, work });
  Geometry.init();
  Subjects.init({ insert });
  return {
    set, send, ending, loading,
    quickImage(url) { Subjects.setQuick(url); },
    controls(d) {
      const was = !!data.voiceOn;
      data = Object.assign(data, d); controls();
      if (d.theme) Tools.redraw();
      if (was && !data.voiceOn) Voice.stop(true);
      else if (!was && data.voiceOn && data.say && !data.waiting) Voice.say(data.say);   // hear the line on screen straight away
    },
    restore(text) { answer.value = text; Picture.reset(); grow(); work(); $("workChk").checked = lastAttach && !$("workBox").hidden; },
    hush() { Voice.stop(true); },
  };
})();
