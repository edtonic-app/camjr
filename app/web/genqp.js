/* Generate QP (0.57.0): a full practice paper, written live. The paper itself lives in app/core/papers.py; this draws it,
   runs the clock and saves what she types. Answers and mark schemes only arrive here once the paper is marked. */
const GenQP = (() => {
  const e = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const SUBJECTS = ["Maths", "Science", "English"];
  const KEYS = ["²", "³", "√", "π", "×", "÷", "−", "°", "≤", "≥", "≠", "/", "(", ")", "%"];
  const TYPING_FOR = 2000;          // the clock runs again this long after the last key that changed something
  let home = null, pick = { subject: "Maths", paper: "2" };
  let P = null;                     // the paper on screen, as papers.public() gives it
  let page = "home", cur = 0, err = "", lastKey = 0, lastTick = 0, typing = 0, left = 0, timer = null, saveIn = null, sinceSave = 0;
  let hide = false, calc = null, field = null, ask = "", rv = 0, marking = {}, why = {}, handing = false;

  const here = () => S.active === "genqp";
  const data = () => ({ work: P.work, ans: P.ans, flags: P.flags, at: cur, left: Math.floor(left), typing: Math.round(typing), started: P.started });
  function save() {
    clearTimeout(saveIn); saveIn = null; sinceSave = 0;
    if (P && P.status === "sitting" && !handing) api("qp_keep", { key: P.key, id: P.id, data: data() });
  }
  const soon = () => { if (!saveIn) saveIn = setTimeout(save, 800); };
  const readyCount = () => { let n = 0; for (const q of P.questions) { if (!q) break; n++; } return n; };
  const done = (i) => !!((P.ans[i] || "").trim() || (P.work[i] || "").trim());
  const clock = (s) => { s = Math.max(0, Math.ceil(s)); return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`; };
  const mins = (s) => Math.round(s / 60);

  async function open() {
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
    cur = p.at || 0; left = p.left; typing = p.typing || 0; why = {}; marking = {};
    if (p.status === "done") page = "score";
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
    if (p.status === "sitting") P.questions = p.questions;           // what she has typed is newer here than on disk
    else P = p;
    if (page === "exam") { if (!had && P.questions[cur]) draw(); else paintNav(); }
    else if (here()) draw();
  }
  function event(ev) {
    if (ev.job === "blueprints") { if (here() && page === "home") api("qp_home").then((h) => { if (h && page === "home") { home = h; draw(); } }); return; }
    if (!P || ev.key !== P.key) return;
    if (ev.error) err = ev.error;
    if (ev.job === "remark" && ev.finished) marking = {};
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
  async function handIn(timedOut) {
    if (handing) return;
    handing = true; clearTimeout(saveIn); saveIn = null;
    const p = await api("qp_hand_in", { key: P.key, id: P.id, data: data(), timed_out: !!timedOut });
    if (!p) { handing = false; return; }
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
    open();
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
    if (!home) return `<div class="card qp-card"><p>Generate QP couldn't open just now.</p></div>`;
    const it = chosen(), s = it && it.saved;
    let action;
    if (!it || !it.ready) action = `<p class="subtle">${pick.subject === "English" ? "English papers are coming later." : "This paper isn't ready yet. It appears here by itself when it is."}</p>`;
    else if (ask === "new") action = `<p><strong>Start a new one?</strong> The paper you were doing, and everything you typed in it, will be gone.</p>
      <div class="qp-row"><button class="btn" data-qp="discard-start">Yes, start a new one</button><button class="btn" data-qp="cancel">Keep my paper</button></div>`;
    else if (s && s.status === "sitting") action = `<button class="btn lg qp-main" data-qp="continue">Continue your paper · Q${s.question}, ${mins(s.left)} min left</button>
      <button class="link-btn" data-qp="ask-new">Start a new one instead</button>`;
    else if (s && s.status === "marking") action = `<button class="btn lg qp-main" data-qp="continue">Your paper is handed in · See the marking</button>`;
    else action = `<button class="btn lg qp-main" data-qp="generate">Generate my paper · needs ${it.credits} credits</button>
      <p class="subtle">You're only charged for what the paper actually uses, marking included.</p>
      ${s && s.status === "done" ? `<button class="link-btn" data-qp="continue">See my last result</button>` : ""}`;
    return `${header("Exam practice", "Generate QP", "A new paper in the shape of the real one. Written for you, timed, and marked at the end.")}
      <div class="card qp-card"><div class="widget-label">Subject</div>
        <div class="qp-picks">${SUBJECTS.map((n) => `<button type="button" class="qp-pick" data-qp="subject" data-v="${n}" aria-pressed="${n === pick.subject}">${n}</button>`).join("")}</div>
        <div class="widget-label">Paper</div>
        <div class="qp-picks">${["1", "2"].map((n) => `<button type="button" class="qp-pick" data-qp="paper" data-v="${n}" aria-pressed="${n === pick.paper}">Paper ${n}</button>`).join("")}</div>
        ${it && it.ready ? `<div class="qp-facts"><span>50 marks</span><span>${it.minutes} minutes</span><span>${it.calculator ? "Calculator allowed" : "No calculator"}</span><span>Typed answers</span></div>` : ""}
        <div class="qp-action">${action}</div></div>`;
  }
  function buildHtml() {
    const n = readyCount(), total = P.questions.length, need = Math.min(5, total);
    return `${header("CamJr practice paper", P.name)}
      <div class="card qp-card">${errBox()}
        <h2>${n >= need ? "Your paper is ready to start" : "Writing your paper…"}</h2>
        <div class="qp-track"><i style="width:${Math.round(100 * Math.min(n, need) / need)}%"></i></div>
        <p class="subtle">${n >= need ? "The rest is being written while you work." : `${n} of the first ${need} questions ready. Each one is checked before you see it.`}</p>
        <ul class="qp-rules"><li>${P.minutes} minutes, ${P.total} marks. ${P.calculator ? "You can use a calculator." : "No calculator."}</li>
          <li>Type your working and your answer. The clock pauses while you type.</li>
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
    const confirm = ask === "hand" ? `<div class="qp-ask"><p><strong>Hand in your paper?</strong> ${empty ? `${empty} question${empty === 1 ? " has" : "s have"} nothing typed.` : "You've answered every question."} You can't change it afterwards.</p>
      <div class="qp-row"><button class="btn" data-qp="hand-yes">Hand it in</button><button class="btn" data-qp="cancel">Keep working</button></div></div>` : "";
    const body = q ? `<div class="qp-text">${e(q.text)}</div>${picture(q)}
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
        ${err ? "" : `<p>Marking it now, question by question. This takes a few minutes.</p><p class="subtle">You can leave this page. Come back to Generate QP to see your score.</p>`}
        <div class="qp-row"><button class="btn" data-qp="home">Back</button></div></div>`;
  }
  const dropped = () => P.questions.map((q, i) => [q, i]).filter(([q]) => q && q.awarded < q.marks || (q && q.remark)).map(([, i]) => i);
  function scoreHtml() {
    const lost = dropped(), used = P.minutes * 60 - P.left;
    return `${header("CamJr practice paper", P.name)}
      <div class="card qp-card qp-score"><div class="qp-big">${P.score}<small> out of ${P.total}</small></div>
        <p class="subtle">Practice marks, not Cambridge marks. Your levels don't change.</p>
        <p>Thinking ${mins(used)} min · Typing ${mins(P.typing)} min</p>
        <div class="qp-action">${lost.length ? `<button class="btn lg qp-main" data-qp="review">Go through the ${lost.length === 1 ? "question" : `${lost.length} questions`} you dropped marks on</button>` : `<p><strong>You didn't drop a single mark.</strong></p>`}
        <button class="btn" data-qp="full">See the full paper</button><button class="btn" data-qp="fresh">Do another paper</button></div></div>`;
  }
  function answered(i, q) {
    const lines = (P.work[i] || "").split("\n").filter((l) => l.trim());
    return `<div class="widget-label">What you wrote</div>
      <div class="qp-wrote">${lines.map((l, k) => `<div class="${k === q.bad ? "bad" : ""}">${e(l)}${k === q.bad ? `<span class="qp-badge">It goes wrong here</span>` : ""}</div>`).join("") || `<div class="subtle">No working</div>`}
      <div><b>Answer:</b> ${e(P.ans[i] || "(left empty)")} ${P.ans[i] ? e(q.unit) : ""}</div></div>`;
  }
  function remarkHtml(i, q) {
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
        <div class="qp-text">${e(q.text)}</div>${picture(q)}${answered(i, q)}
        ${q.why ? `<div class="widget-label">What happened</div><p>${e(q.why)}</p>` : ""}
        <div class="widget-label">How the marks are earned</div><ol class="qp-scheme">${q.scheme.map((m) => `<li>${e(m)}</li>`).join("")}</ol>
        <p><b>Correct answer:</b> ${e(q.answer)} ${e(q.unit)}</p>
        ${remarkHtml(i, q)}
        <div class="qp-row qp-foot"><button class="btn" data-qp="rv" data-v="${rv - 1}" ${rv ? "" : "disabled"}>Back</button><span class="grow"></span>
          ${rv < lost.length - 1 ? `<button class="btn qp-main" data-qp="rv" data-v="${rv + 1}">Next</button>` : `<button class="btn qp-main" data-qp="score">Done</button>`}</div></div>`;
  }
  function fullHtml() {
    return `${header("CamJr practice paper", P.name, `${P.score} out of ${P.total}`)}
      ${P.questions.map((q, i) => `<div class="card qp-card qp-review"><div class="qp-qhead"><span class="eyebrow">Question ${i + 1}</span><span class="status-chip">${q.awarded} of ${marksWord(q.marks)}</span></div>
        <div class="qp-text">${e(q.text)}</div>${picture(q)}${q.scheme.length ? `${answered(i, q)}<div class="widget-label">How the marks are earned</div><ol class="qp-scheme">${q.scheme.map((m) => `<li>${e(m)}</li>`).join("")}</ol><p><b>Correct answer:</b> ${e(q.answer)} ${e(q.unit)}</p>` : ""}</div>`).join("")}
      <div class="qp-row"><button class="btn" data-qp="score">Back to my score</button></div>`;
  }
  function draw() {
    if (!here()) return;
    const pages = { home: homeHtml, build: buildHtml, exam: examHtml, marking: markingHtml, score: scoreHtml, review: reviewHtml, full: fullHtml };
    put(`<div class="qp">${pages[page]()}</div>`);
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
      case "ask-new": ask = "new"; draw(); break;
      case "discard-start": discard(chosen().key); break;
      case "cancel": ask = ""; lastTick = Date.now(); draw(); break;
      case "home": if (page === "exam") save(); open(); break;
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
    lastKey = Date.now();
    paintClock(true); paintNav(); soon();
  });
  document.addEventListener("focusin", (ev) => { if (ev.target.id === "qp-work" || ev.target.id === "qp-ans") field = ev.target; });
  document.addEventListener("mousedown", (ev) => { if (ev.target.closest && ev.target.closest('[data-qp="key"]')) ev.preventDefault(); });
  document.addEventListener("visibilitychange", () => { lastTick = Date.now(); if (document.hidden && page === "exam") save(); });

  return { open, event };
})();
