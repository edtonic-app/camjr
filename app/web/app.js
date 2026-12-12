/* CamJr screens (0.29.0). Plain JavaScript; data comes from the app through window.bridge. */
"use strict";

const S = {
  shell: null, active: "today", wallet: { state: "off" }, ledgerAll: false, range: null,
  map: { data: null, subject: "", query: "" }, hist: { data: null, subject: "", status: "", query: "" },
  familyAll: false, settings: null, plan: null, updateStatus: "", token: 0,
};
let bridge = null;

// ------------------------------------------------------------------ helpers
const $ = (sel) => document.querySelector(sel);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
function ic(name, size = 16, sw = 1.8, extra = "") {
  return `<svg class="i" width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="${sw}" ` +
    `stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" ${extra}>${(window.ICONS || {})[name] || ""}</svg>`;
}
function api(method, args = {}) {
  return new Promise((resolve) => {
    if (!bridge) { resolve(null); return; }
    bridge.call(method, JSON.stringify(args), (r) => {
      let o; try { o = JSON.parse(r); } catch (e) { o = { ok: false, error: String(e) }; }
      if (!o.ok) { if (o.error) toast(o.error); resolve(null); } else resolve(o.data);
    });
  });
}
function toast(text) {
  document.querySelectorAll(".toast").forEach((t) => t.remove());
  const t = document.createElement("div"); t.className = "toast"; t.textContent = text; document.body.appendChild(t);
  setTimeout(() => t.remove(), 3200);
}
// ------------------------------------------------------------------ menus
function closeMenus() { document.querySelectorAll(".menu").forEach((m) => m.remove()); }
function openMenu(anchor, html, above = false) {
  closeMenus();
  const m = document.createElement("div"); m.className = "menu"; m.innerHTML = html; document.body.appendChild(m);
  const r = anchor.getBoundingClientRect();
  m.style.left = Math.min(r.left, innerWidth - m.offsetWidth - 12) + "px";
  m.style.top = (above ? r.top - m.offsetHeight - 6 : r.bottom + 6) + "px";
  return m;
}
document.addEventListener("click", (e) => { if (!e.target.closest(".menu") && !e.target.closest("[data-menu]")) closeMenus(); });
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeMenus(); });

const TIERS = [["lite", "Lite"], ["standard", "Standard"], ["premium", "Premium"]];
const tierName = (id) => (TIERS.find((t) => t[0] === id) || [id, id || "–"])[1];
const levelOf = (r) => String(r.level || "").split("/")[0];          // the server records "lite/MATH"
const subjectOf = (r) => ({ MATH: "Maths", ENG: "English", SCI: "Science" })[String(r.level || "").split("/")[1]] || "";
const credits = (paise) => (Math.abs(paise || 0) / 100).toLocaleString("en-IN", { maximumFractionDigits: 2 });

// ------------------------------------------------------------------ frame
const SCREENS = {
  today: "Home", preparation: "My progress", curriculum: "Curriculum map", practice: "Practise", history: "Session history",
  family: "For parents", credits: "Credit usage", help: "Help", settings: "Settings", review: "Review", library: "Library",
};
const GLYPH = { today: "◫", preparation: "▦", curriculum: "⌘", practice: "◈", history: "◷", family: "◉", credits: "◎", help: "?", settings: "⚙", review: "✓", library: "▤" };
const SUBJECT_GLYPH = { MATH: "Σ", ENG: "Aa", SCI: "⚗" };
const LEGACY = ["review", "library"];
const DIAMOND = '<svg width="8" height="8" viewBox="0 0 10 10" aria-hidden="true"><rect x="5" y="1" width="5.6" height="5.6" transform="rotate(45 5 1)" fill="none" stroke="currentColor" stroke-width="1.2"/></svg>';
const isStudent = () => (S.shell || {}).role === "student";
const isLight = () => document.body.classList.contains("t-light");
const subjectIcon = (code) => `<span class="subject-icon s-${esc(code)}" aria-hidden="true">${SUBJECT_GLYPH[code] || "•"}</span>`;
const chipS = (text, tone = "") => `<span class="status-chip ${tone}">${esc(text)}</span>`;
const startData = (o) => esc(JSON.stringify({ subject: o.subject_code, lo_id: o.lo_id, session_type: o.session_type }));
const header = (eyebrow, title, desc = "", right = "") => `<div class="page-header"><div><div class="eyebrow">${esc(eyebrow)}</div>` +
  `<h1 class="page-title">${esc(title)}</h1>${desc ? `<p class="page-desc">${esc(desc)}</p>` : ""}</div>${right}</div>`;
const cardHead = (title, sub = "", right = "") => `<div class="card-header"><div><h2>${esc(title)}</h2>${sub ? `<div class="subtle">${esc(sub)}</div>` : ""}</div>${right}</div>`;
const table = (heads, rows, empty) => `<div class="table-wrap"><table><thead><tr>${heads.map((h) => `<th>${h}</th>`).join("")}</tr></thead><tbody>` +
  `${rows || `<tr><td colspan="${heads.length}" class="subtle">${esc(empty)}</td></tr>`}</tbody></table></div>`;

function renderSide() {
  const sh = S.shell || {};
  const studioApp = sh.role === "studio" && sh.role_fixed;
  const nav = (k) => `<button class="nav ${S.active === k ? "on" : ""}" data-nav="${k}" ${S.active === k ? 'aria-current="page"' : ""}>` +
    `<span class="nav-icon" aria-hidden="true">${GLYPH[k]}</span>${SCREENS[k]}` +
    `${k === (studioApp ? "library" : "review") && sh.review ? `<span class="count">${sh.review}</span>` : ""}</button>`;
  const learning = ["today", "curriculum", "practice", "preparation"];
  const account = ["family", "help", "settings"];       // credit usage and session history are reached from there
  const extraNav = [sh.show_review ? "review" : null, isStudent() ? null : "library"].filter(Boolean);
  const extra = [];
  if (sh.update) extra.push(`<button class="pill-btn" data-act="update">Update ${esc(sh.update)}</button>`);
  if (sh.content) extra.push(`<button class="pill-btn" data-act="content">New content v${esc(sh.content)}</button>`);
  if (sh.role_fixed && sh.demo) extra.push(`<button class="pill-btn" data-nav="settings">Demo data is on</button>`);
  const mode = sh.role_fixed ? "" : `<button class="mode" data-menu="mode" title="Data and how this computer shares content">` +
    `<b>${sh.demo ? "Demo data" : ({ standalone: "Standalone", studio: "Studio", student: "Student" }[sh.role] || "Standalone")}</b></button>`;
  const name = sh.name || "Learner";
  const group = (label, keys) => `${label ? `<div class="nav-group-label">${label}</div>` : ""}<nav class="nav-list">${keys.map(nav).join("")}</nav>`;
  const top = studioApp ? `<nav class="nav-list">${nav("library")}${nav("settings")}</nav>`
    : group("Learning space", learning) + sideTutor() + sideTheme();
  const bottom = studioApp ? "" : sideCredits() + group("", account.concat(extraNav)) +
    `<div class="student-card"><div class="avatar">${esc(name.slice(0, 1).toUpperCase())}</div><div><strong>${esc(name)}</strong><small>Year 9 · Checkpoint</small></div></div>`;
  $("#side").innerHTML = `<div class="brand"><svg class="mark" viewBox="0 0 160 160" width="34" height="34" role="img" aria-label="CamJr"><rect width="160" height="160" rx="36" fill="#1b7a74"/><path d="M117 56A44 44 0 1 0 117 104" fill="none" stroke="#fff" stroke-width="22" stroke-linecap="round"/><circle cx="122" cy="80" r="12" fill="#ffd95a"/></svg><div><strong>${esc(sh.app_name || "CamJr")}</strong><small>CHECKPOINT ${DIAMOND} YEAR 9</small></div></div>` +
    top + `<div class="side-gap"></div>${extra.join("")}${mode}` + bottom;
}
function sideTutor() {
  const sh = S.shell || {};
  if (sh.role === "studio") return "";
  const level = sh.tutor_level || "lite";
  return `<div class="widget-card"><div class="widget-label">AI tutor</div><div class="seg" role="group" aria-label="Tutor level">` +
    TIERS.map(([id, n]) => `<button type="button" data-level="${id}" aria-pressed="${id === level}">${n}</button>`).join("") + `</div></div>`;
}
const sideTheme = () => `<div class="seg theme-seg" role="group" aria-label="Light or dark">` +
  `<button type="button" data-theme-pick="light" aria-pressed="${isLight()}">☀ Light</button>` +
  `<button type="button" data-theme-pick="dark" aria-pressed="${!isLight()}">☾ Dark</button></div>`;
const usedThisMonth = (w) => {
  const month = new Date(); month.setDate(1); month.setHours(0, 0, 0, 0);
  const used = (w.recent || []).filter((r) => r.amount < 0 && USED(r) && r.at * 1000 >= month.getTime()).reduce((a, r) => a - r.amount, 0);
  const partial = (w.recent || []).length >= 20 && w.recent[w.recent.length - 1].at * 1000 >= month.getTime();
  return (partial ? "at least " : "") + credits(used);
};
function sideCredits() {
  const w = S.wallet || {};
  if (w.state !== "ok") return "";
  return `<div class="widget-card side-credits ${isLow(w) ? "low" : ""}"><div class="widget-label">My credits</div>` +
    `<div class="credit-row"><strong>${credits(w.balance_paise)}</strong><span>${isLow(w) ? "Low balance" : "available"}</span></div>` +
    (isLow(w) ? `<div class="credit-ask">${w.balance_paise <= 0 ? "Ask a parent to recharge." : "Tell a parent to recharge."}</div>` : "") +
    `<div class="credit-foot"><span>${usedThisMonth(w)} used this month</span><button class="link-btn" data-nav="credits">View usage ↗</button></div></div>`;
}
const isLow = (w) => w.state === "ok" && w.balance_paise < 5000;
function renderTop() {
  const sh = S.shell || {};
  if (sh.role === "studio") { $("#topbar").innerHTML = ""; return; }
  $("#topbar").innerHTML = `<div class="crumb">CamJr / <strong>${esc(SCREENS[S.active] || "")}</strong></div><div class="topbar-actions">` +
    `${sh.demo ? `<span class="pill demo-pill">Demo data</span>` : ""}<span class="pill">Year 9 · Checkpoint</span>` +
    (S.active === "today" ? "" : `<button class="btn sm" data-act="suggested" ${waitingForTopics() ? "disabled" : ""}>Open learning session</button>`) + `</div>`;
}
function put(html) { $("#page").innerHTML = html; }
function modeMenu(anchor) {
  const sh = S.shell || {};
  const tick = (on) => (on ? `<span class="tick">${ic("check", 15, 2.4)}</span>` : "");
  openMenu(anchor, `<h6>Data</h6>` +
    `<button data-act="data" data-v="0">${ic("home", 16)}Real data${tick(!sh.demo)}</button>` +
    `<button data-act="data" data-v="1">${ic("spark", 16)}Demo data (practice)${tick(sh.demo)}</button>` +
    (sh.role_fixed ? "" :
    `<h6>This computer</h6>` +
    `<button data-act="role" data-v="standalone">${ic("home", 16)}Standalone, this computer only${tick(sh.role === "standalone")}</button>` +
    `<button data-act="role" data-v="studio">${ic("library", 16)}Studio, publishes content${tick(sh.role === "studio")}</button>` +
    `<button data-act="role" data-v="student">${ic("learn", 16)}Student, receives content${tick(sh.role === "student")}</button>`) +
    `<hr><button data-act="sharing">${ic("cloud", 16)}Shared content settings</button>`, true);
}
const LEDGER_NAME = { chat: "Tutor", voice: "Tutor voice", topup: "Top-up", admin: "Added by CamJr", starter: "Welcome credit", transfer: "Credit moved", consent: "Consent payment" };
// v0.26.0: usage is listed by session, for the dates chosen
const USED = (r) => (r.kind === "chat" || r.kind === "voice");
const ymd = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
function rangeOf(key) {
  const now = new Date(), y = now.getFullYear(), m = now.getMonth();
  if (key === "month") return { key, from: ymd(new Date(y, m, 1)), to: ymd(now) };
  if (key === "last") return { key, from: ymd(new Date(y, m - 1, 1)), to: ymd(new Date(y, m, 0)) };
  if (key === "30") return { key, from: ymd(new Date(y, m, now.getDate() - 29)), to: ymd(now) };
  return { key: "all", from: "", to: "" };
}

function applyTheme(theme, hc) {
  document.body.className = (theme === "light" ? "t-light" : "t-dark") + (hc ? " hc" : "");
}
async function loadWallet() {
  const w = await api("wallet");
  if (w) showWallet(w);
}
function showWallet(w) {
  const was = isLow(S.wallet || {});
  S.wallet = w; renderSide();
  if (S.active === "today" && S.over && was !== isLow(w)) put(renderToday(S.today, S.over));
  if (S.active === "credits") keepScroll(renderCredits);
}
function keepScroll(draw) { const top = $("#view").scrollTop; draw(); $("#view").scrollTop = top; }

// ------------------------------------------------------------------ navigation
async function go(screen, opts = {}) {
  closeMenus(); closeModal();
  if (screen === "learn") screen = "curriculum";
  S.active = screen; renderSide(); renderTop();
  if (LEGACY.includes(screen)) { api("open_legacy", { page: screen }); return; }
  if (!opts.fromApp) api("show_web", { screen });
  if (opts.subject) S.map.subject = opts.subject;
  if (screen === "settings") { S.plan = null; S.updateStatus = ""; }
  await load(screen);
  if (!opts.keepScroll) $("#view").scrollTop = 0;
}
async function load(screen) {
  const token = ++S.token, stale = () => token !== S.token || S.active !== screen;
  if (screen === "today") {
    const d = await api("today"), o = d && d.curriculum ? await api("overview") : null;
    if (d && !stale()) { S.today = d; S.over = o; renderTop(); put(renderToday(d, o)); }
  } else if (screen === "preparation") {
    const d = await api("preparation"), t = d ? await api("today") : null, o = t && t.curriculum ? await api("overview") : null;
    if (d && !stale()) { S.prep = d; S.today = t; S.over = o; renderPreparation(); }
  } else if (screen === "curriculum") {
    const d = await api("curriculum_map");
    if (d && !stale()) { S.map.data = d; renderMap(); }
  } else if (screen === "practice") {
    const d = await api("practice");
    if (d && !stale()) { S.practice = d; drawPractice(); }
  } else if (screen === "history") {
    const d = await api("history");
    if (d && !stale()) { S.hist.data = d; renderHistory(); }
  } else if (screen === "family") {
    const d = await api("family"), tree = d ? await api("curriculum_map") : null;
    if (d && !stale()) { S.family = d; S.tree = tree; renderFamily(); }
  } else if (screen === "credits") {
    renderCredits(); loadWallet();
  } else if (screen === "help") {
    renderHelp();
  } else if (screen === "settings") {
    const d = await api("settings");
    const p = d && d.lessons && !S.plan ? await api("plan", {}) : S.plan;
    if (d && !stale()) { S.settings = d; S.plan = p; renderSettings(); }
  }
}

// ------------------------------------------------------------------ overview
/* 0.38.0: a learner's computer gets its topics by itself, so there is nothing for them to press */
const waitingForTopics = () => isStudent() && !!S.today && !S.today.curriculum;
const noCurriculum = () => isStudent() ? `<div class="card empty topics-wait" role="status"><b>Getting your topics</b><p>This happens by itself. Keep CamJr open and connected to the internet.</p><div class="busy-bar" aria-hidden="true"><i></i></div></div>` : `<div class="card empty"><b>Load the curriculum to begin</b>` +
  (isStudent() ? `<p>Your topics arrive by themselves once a parent has signed in. Keep CamJr open and connected to the internet.</p>` : `<button class="btn" data-legacy="curriculum">Load curriculum</button>`) + `</div>`;
// a second way to look at something: shut until asked for, and then it stays as the learner left it
const opened = {};
const moreView = (key, title, sub, body) => `<article class="card gap-bottom more" id="more-${key}"><button class="more-head" data-more="${key}" aria-expanded="${!!opened[key]}">` +
  `<span class="grow"><strong>${title}</strong><span class="subtle block">${sub}</span></span><span class="more-word">${opened[key] ? "Hide" : "Show"}</span></button>` +
  `<div class="more-body" ${opened[key] ? "" : "hidden"}>${body}</div></article>`;
function openMore(key, on) {
  opened[key] = on;
  const card = $(`#more-${key}`); if (!card) return;
  card.querySelector("[data-more]").setAttribute("aria-expanded", String(on));
  card.querySelector(".more-word").textContent = on ? "Hide" : "Show";
  card.querySelector(".more-body").hidden = !on;
}
const SUBJECT_NAME = { MATH: "Mathematics", ENG: "English", SCI: "Science" };
function planList(d) {
  const done = d.plan.filter((p) => p.done).length;
  return `<article class="card today-plan">${cardHead("Today's plan", `${done} of ${d.plan.length} done`)}<div class="task-list">` +
    d.plan.map((p) => `<div class="task-item ${p.done ? "is-done" : ""}"><span class="tickbox" aria-label="${p.done ? "Done" : "Not done yet"}">${p.done ? "✓" : ""}</span>` +
      `<div class="grow"><strong class="${p.done ? "done-title" : ""}" title="${esc(p.code)}">${esc(p.title)}</strong><p>${esc(SUBJECT_NAME[p.subject_code] || "")} · ${esc(p.kind)}</p></div>` +
      `${p.done ? "" : `<button class="btn secondary sm" data-start="${startData(p)}">Start</button>`}</div>`).join("") +
    `</div><div class="subject-bar"><span class="subject-fill" style="width:${d.plan.length ? 100 * done / d.plan.length : 0}%;background:var(--status-success-text)"></span></div>` +
    `<p class="subtle">Ticks itself when your progress is updated.</p></article>`;
}
// ------------------------------------------------------------------ 0.40.0 Home
const answersWord = (n) => `${n} new answer${n === 1 ? "" : "s"}`;
/* the line for answers no update has counted yet; nothing to say when there are none */
function updateLine(u, lesson) {
  if (!lesson || !u || !u.answers) return "";
  return `<article class="card gap-bottom line-card"><div class="grow"><strong>${u.auto ? `Your progress updates by itself after ${u.auto} answers` : answersWord(u.answers)}</strong>` +
    `<span class="subtle block">${u.answers} so far</span></div><button class="btn secondary" data-act="update-progress" title="Your tutor marks your new answers, then your levels are worked out. Uses a little credit.">Update now</button></article>`;
}
function creditBanner() {
  const w = S.wallet || {};
  if (!isLow(w)) return "";
  return `<div class="card credit-banner gap-bottom" role="status"><b>${w.balance_paise <= 0 ? "No credits left." : "Your credits are running low."}</b> ` +
    `${w.balance_paise <= 0 ? "Ask a parent to recharge to carry on. Your work is saved." : "Tell a parent to recharge."}</div>`;
}
const lessonRow = (u, first) => `<div class="lesson-row ${first ? "first" : ""}">${subjectIcon(u.subject_code)}<div class="grow"><strong>${esc(u.title)}</strong><span class="subtle block">${esc(u.subject_name)}</span></div>` +
  `<button class="btn ${first ? "" : "secondary sm"}" data-act="resume" data-id="${u.session_id}">Continue</button>` +
  `<button class="btn secondary sm" data-menu="unfinished" data-id="${u.session_id}" aria-label="More for ${esc(u.title)}">⋯</button></div>`;
function renderToday(d, o) {
  const hello = `${d.greeting}${d.name ? ", " + d.name : ""}.`;
  const head = `<div class="home-head"><h1>${esc(hello)}</h1><span class="pill">${esc(d.date)}</span></div>`;
  if (!d.curriculum || !o) return head + noCurriculum();
  const missing = d.missing_reports ? `<button class="card notice gap-bottom" data-nav="history"><b>${d.missing_reports}</b> session report${d.missing_reports === 1 ? "" : "s"} missing</button>` : "";
  if (!o.started) {
    return head + creditBanner() + missing + `<article class="card pick-subject"><h2>What are you working on?</h2><p class="subtle">Pick a subject. You can change any time.</p><div class="subject-picks">` +
      Object.entries(SUBJECT_NAME).map(([code, n]) => `<button class="btn secondary" data-subject="${code}">${subjectIcon(code)} ${n}</button>`).join("") + `</div></article>`;
  }
  const all = o.lessons, shown = S.homeAll ? all : all.slice(0, 3);
  const next = d.plan.find((p) => !p.done);
  const carry = all.length
    ? `<article class="card gap-bottom"><div class="eyebrow">Carry on</div>${shown.map((u, i) => lessonRow(u, !i)).join("")}` +
      (all.length > 3 ? `<button class="link-btn" data-act="home-all">${S.homeAll ? "Show less" : `All ${all.length} lessons`}</button>` : "") + `</article>`
    : next
      ? `<article class="card gap-bottom"><div class="eyebrow">Try this next</div><div class="lesson-row first"><div class="grow"><strong title="${esc(next.code)}">${esc(next.title)}</strong>` +
        `<span class="subtle block">${esc(SUBJECT_NAME[next.subject_code] || "")} · ${esc(next.kind)}</span></div><button class="btn" data-start="${startData(next)}">Start</button></div></article>`
      : "";
  const go = [o.mistakes ? `${o.mistakes} mistake${o.mistakes === 1 ? "" : "s"}` : "", o.due ? `${o.due} topic${o.due === 1 ? "" : "s"} due again` : ""].filter(Boolean).join(" · ");
  const two = `<div class="grid ${go ? "two-col" : ""} gap-bottom"><article class="card line-card"><div class="grow"><strong>Something else</strong><span class="subtle block">School topic, or a test coming</span></div>` +
    `<button class="btn secondary" data-nav="curriculum">Choose a topic</button></article>` +
    (go ? `<article class="card line-card"><div class="grow"><strong>Go over my mistakes</strong><span class="subtle block">${go}</span></div><button class="btn secondary" data-act="go-over" data-where="${o.mistakes ? "practice" : "preparation"}">Go over</button></article>` : "") + `</div>`;
  return head + creditBanner() + missing + carry + two + updateLine(o.update, o.lesson);
}

// ------------------------------------------------------------------ 0.40.0 My progress
const stateWord = (d, t) => d.words[t.state] + (t.early ? " (early)" : "");
const square = (d, t) => `<span class="sq s-${t.state}${t.early ? " early" : ""}" role="img" aria-label="${esc(t.title)}: ${stateWord(d, t)}" title="${esc(t.title)}: ${stateWord(d, t)}. ${esc(d.meaning[t.state])}"></span>`;
function levelCell(d, t, key) {
  const v = t.levels[key];
  const word = { new: "Not tried", begun: `${v.answers} of ${d.need}`, working: "Not yet", early: "Yes, early", reached: "Yes", again: "Check again" }[v.state];
  const tone = v.state === "reached" || v.state === "early" ? { recall: "basic", explain: "basic", use: "use", work: "strong", make: "strong" }[key] + (v.state === "early" ? " early" : "") : v.state;
  const why = v.answers ? `${v.good} of ${v.answers} right on your own. This is your practice here, not an exam grade.` : d.meaning.new;
  return `<span class="prep-cell s-${tone}" role="cell" title="${why}" aria-label="${esc(t.title)}, ${d.names[key]}: ${word}">${word}</span>`;
}
function meanings() {
  const d = S.prep; if (!d) return;
  closeModal();
  const m = document.createElement("div"); m.className = "modal-backdrop";
  m.innerHTML = `<div class="modal-card" role="dialog" aria-modal="true" aria-labelledby="mTitle"><div class="modal-head"><h2 id="mTitle">What do these mean?</h2><button class="icon-btn" data-act="close" aria-label="Close">×</button></div>` +
    Object.entries(d.words).map(([k, w]) => `<div class="meaning-row"><span class="sq s-${k}" aria-hidden="true"></span><strong>${w}</strong><span>${esc(d.meaning[k])}</span></div>`).join("") +
    `<p class="subtle"><b>Recall:</b> remember a fact or method. <b>Explain:</b> say what it means. <b>Use:</b> solve a problem with it. <b>Work it out:</b> handle new or harder problems.<br>A paler square is an early result: good on one day so far.<br>This is your practice here, not an exam grade.</p></div>`;
  document.body.appendChild(m);
  m.querySelector("button").focus();
}
const WEAK = ["working", "again", "begun", "new", "basic", "use"];       // weakest first
function renderPreparation() {
  const d = S.prep, t = S.today, o = S.over, head = `<div class="home-head"><h1>My progress</h1></div>`;
  if (!d.subjects.length) return put(head + noCurriculum());
  const subject = d.subjects.find((s) => s.code === S.pSubject) || d.subjects[0];
  const unit = subject.units.find((u) => u.name === S.pUnit) || subject.units.find((u) => u.topics.some((x) => x.tried)) || subject.units[0];
  const cards = d.subjects.map((s) => {
    const topics = s.units.flatMap((u) => u.topics), total = topics.length;
    const seg = Object.keys(d.words).reverse().filter((k) => k !== "new").map((k) => {
      const n = topics.filter((x) => x.state === k).length;
      return n ? `<i class="s-${k}" style="width:${(100 * n / total).toFixed(2)}%" title="${d.words[k]}: ${n}"></i>` : "";
    }).join("");
    return `<button class="card subject-card ${s.code === subject.code ? "on" : ""}" data-psubject="${s.code}" aria-pressed="${s.code === subject.code}"><span class="row-between"><strong>${esc(s.name)}</strong><span class="subtle">${topics.filter((x) => x.tried).length} of ${total} tried</span></span><span class="seg-bar">${seg}</span></button>`;
  }).join("");
  const key = `<div class="prep-key">${Object.entries(d.words).map(([k, w]) => `<span class="key-item" title="${esc(d.meaning[k])}"><span class="sq s-${k}" aria-hidden="true"></span>${w}</span>`).join("")}<button class="link-btn" data-act="meanings">What do these mean?</button></div>`;
  const units = `<article class="card units"><div class="eyebrow">${esc(subject.name)} by unit · one square is one topic</div>` + subject.units.map((u) =>
    `<button class="unit-row ${u === unit ? "on" : ""}" data-punit="${esc(u.name)}" aria-pressed="${u === unit}"><span>${esc(u.name)}</span><span class="squares">${u.topics.map((x) => square(d, x)).join("")}</span></button>`).join("") + `</article>`;
  const levels = ["recall", "explain", "use", "work"].concat(unit.topics.some((x) => x.levels.make.answers) ? ["make"] : []);
  const rows = unit.topics.map((x) => `<button class="prep-name" data-preview="${x.lo_id}" title="${esc(x.text)}">${esc(x.title)}</button>` +
    levels.map((k) => levelCell(d, x, k)).join("") +
    `<span class="row">${d.lesson && x.session_id ? `<button class="btn sm secondary" data-act="resume" data-id="${x.session_id}">Continue</button><button class="btn sm secondary" data-act="start-again" data-id="${x.session_id}" title="A fresh lesson on this topic">Start again</button>` : ""}</span>`).join("");
  const detail = `<article class="card gap-bottom"><h2>${esc(unit.name)}</h2><div class="prep-grid" style="grid-template-columns: minmax(130px, 1.5fr) repeat(${levels.length}, minmax(64px, 1fr)) auto" role="table" aria-label="${esc(unit.name)}"><span></span>` +
    levels.map((k) => `<span class="prep-col">${d.names[k]}</span>`).join("") + `<span></span>${rows}</div>${unit.try_next ? `<p class="prep-next"><b>Try next:</b> ${esc(unit.try_next)}</p>` : ""}</article>`;
  const nextUp = unit.topics.filter((x) => WEAK.includes(x.state)).sort((a, b) => WEAK.indexOf(a.state) - WEAK.indexOf(b.state)).slice(0, 2);
  const next = nextUp.length ? `<article class="card gap-bottom"><div class="eyebrow">Next in this unit</div>` + nextUp.map((x) =>
    `<div class="lesson-row"><div class="grow"><strong>${esc(x.title)}</strong><span class="subtle block">${d.words[x.state]}</span></div><button class="btn sm secondary" data-preview="${x.lo_id}">Practise</button></div>`).join("") + `</article>` : "";
  const every = d.subjects.flatMap((s) => s.units.flatMap((u) => u.topics.map((x) => ({ ...x, subject: s.code, subjectName: s.name }))));
  const list = (title, rows, empty) => `<div><div class="eyebrow">${title} (${rows.length})</div>` + (rows.map((x) =>
    `<div class="lesson-row">${subjectIcon(x.subject)}<div class="grow"><strong>${esc(x.title)}</strong><span class="subtle block">${esc(x.subjectName)} · ${stateWord(d, x)}</span></div>` +
    `<button class="btn sm secondary" data-preview="${x.lo_id}">Open</button></div>`).join("") || `<p class="subtle">${empty}</p>`) + `</div>`;
  const under = every.filter((x) => ["begun", "working", "again"].includes(x.state) || (x.session_id && x.state === "new"));
  const well = every.filter((x) => ["basic", "use", "strong"].includes(x.state));
  let more = moreView("lists", "In progress and going well", `${under.length} in progress · ${well.length} going well`,
    `<div class="grid two-col">${list("In progress", under, "Nothing in progress yet.")}${list("Going well", well, "Nothing here yet.")}</div>`);
  if (t && t.curriculum && o) {
    const mins = t.week_days.reduce((a, w) => a + w.minutes, 0), mx = Math.max(30, ...t.week_days.map((w) => w.minutes));
    const week = `<div class="rhythm-bars">${t.week_days.map((w) => `<div class="rhythm-day" title="${w.minutes} min" data-rhythm="${w.minutes}" tabindex="0"><div class="rhythm-bar ${w.today ? "today" : ""}" style="height:${(80 * w.minutes / mx).toFixed(0)}%"></div><span>${w.label}</span></div>`).join("")}</div>`;
    const chips = `<div class="tab-group">${[["started", "Started"], ["mastered", "Can work it out"], ["due", "Revision due"], ["gap", "Mistakes"]].map(([k, n]) => `<button class="tab-btn" data-route="${k}" aria-pressed="false">${n}</button>`).join("")}</div>`;
    more += (o.planner && t.plan.length ? moreView("plan", "Today's plan", `${t.plan.filter((p) => p.done).length} of ${t.plan.length} done`, planList(t)) : "") +
      moreView("week", "This week", `${Math.floor(mins / 60)} h ${mins % 60} m in the last seven days · ${t.streak ? t.streak + "-day streak" : "start a streak today"}`, week) +
      moreView("route", "My route", "Your topics on a road you can drag.", chips + Explore.routeSlot());
  }
  put(head + updateLine(d.update, d.lesson) + `<div class="grid subject-cards gap-bottom">${cards}</div>` + key +
    `<div class="progress-cols">${units}<div>${detail}${next}</div></div>` + more +
    `<button class="btn secondary" data-nav="history">Past lessons</button>`);
  if (o) Explore.route(o);
}
function showProgress(p) {
  document.querySelectorAll(".progress-busy").forEach((m) => m.remove());
  if (p.state === "busy") {
    const m = document.createElement("div"); m.className = "progress-busy"; m.setAttribute("role", "status");
    m.innerHTML = `<div class="card"><b>Updating your progress…</b><p class="subtle">Your tutor is marking your new answers. This takes a moment.</p><div class="busy-bar" aria-hidden="true"><i></i></div></div>`;
    document.body.appendChild(m);
    return;
  }
  if (p.state === "failed" || (p.message && !p.quiet)) toast(p.message);
  else if (p.quiet) toast("Your progress is up to date.");
  if (p.state === "done" && !p.quiet) go("preparation"); else if (["today", "preparation"].includes(S.active)) load(S.active);
}

// ------------------------------------------------------------------ curriculum map
const SUBJECT_TABS = [["", "All subjects"], ["MATH", "Mathematics"], ["ENG", "English"], ["SCI", "Science"]];
/* the units of the subject on screen, and the topics of the one opened; a search looks through them all */
function mapUnits() {
  const m = S.map, rows = m.data.rows.filter((r) => !m.subject || r.subject_code === m.subject), units = new Map();
  rows.forEach((r) => { const k = `${r.subject_code}|${r.unit}`; if (!units.has(k)) units.set(k, []); units.get(k).push(r); });
  return units;
}
function mapRows() {
  const m = S.map, q = m.query.trim().toLowerCase(), units = mapUnits();
  if (q) return m.data.rows.filter((r) => (!m.subject || r.subject_code === m.subject) && `${r.code} ${r.title} ${r.text} ${r.unit} ${r.strand}`.toLowerCase().includes(q));
  return units.get(units.has(m.unit) ? m.unit : units.keys().next().value) || [];
}
function mapTable() {
  return table(["Topic", "Code", "Where you are", ""], mapRows().map((r) =>
    `<tr><td title="${esc(r.text)}">${esc(r.title)}</td><td><span class="code-tag">${esc(r.code)}</span></td>` +
    `<td>${chipS(r.status, r.tone)}</td><td><button class="btn secondary sm" data-preview="${r.lo_id}">Open</button></td></tr>`).join(""),
    S.map.data.rows.length ? "No topic matches." : "No topics yet.");
}
function renderMap() {
  const m = S.map, view = m.view || "list", units = mapUnits(), open = units.has(m.unit) ? m.unit : units.keys().next().value;
  const head = `<div class="home-head"><h1>Curriculum map</h1><input class="input-control" type="search" id="mapSearch" data-search="map" placeholder="Search a topic" value="${esc(m.query)}" aria-label="Search topics"></div>`;
  const tabs = `<div class="row-between gap-bottom"><div class="tab-group" role="tablist">${SUBJECT_TABS.map(([c, n]) => `<button class="tab-btn ${m.subject === c ? "active" : ""}" role="tab" aria-selected="${m.subject === c}" data-map-subject="${c}">${n}</button>`).join("")}</div>` +
    `<div class="tab-group" role="group" aria-label="View">${[["list", "List"], ["map", "Map"]].map(([k, n]) => `<button class="tab-btn ${view === k ? "active" : ""}" aria-pressed="${view === k}" data-map-view="${k}">${n}</button>`).join("")}</div></div>`;
  if (!m.data.rows.length) return put(head + tabs + noCurriculum());
  if (view === "map") { put(head + tabs + Explore.mapSlot() + `<div id="mapTable">${m.query ? mapTable() : ""}</div>`); Explore.map(m.data); return; }
  const list = [...units].map(([k, rows]) => `<button class="unit-row ${k === open && !m.query ? "on" : ""}" data-map-unit="${esc(k)}"><span>${esc(rows[0].unit)}${m.subject ? "" : `<small class="subtle block">${esc(rows[0].subject_name)}</small>`}</span><span class="subtle">${rows.length}</span></button>`).join("");
  put(head + tabs + `<div class="map-cols"><article class="card units"><div class="eyebrow">Units</div>${list}</article><article class="card"><div id="mapTable">${mapTable()}</div></article></div>`);
}

// ------------------------------------------------------------------ practise window
function closeModal() { document.querySelectorAll(".modal-backdrop").forEach((m) => m.remove()); }
// the topic card (0.32.4): title, a few words, a cartoon, where you stand, and one clear way to begin
async function preview(loId) {
  const o = await api("objective", { lo_id: loId });
  if (!o || !o.lo_id) return;
  closeModal();
  const go = (type) => esc(JSON.stringify({ subject: o.subject_code, lo_id: o.lo_id, session_type: type }));
  const actions = `<div class="ex-actions"><button class="btn lg" data-start="${go("tutoring")}">Start learning →</button>` +
    `<div class="other-steps" role="group" aria-label="Other ways to work on this">` +
    `<button class="link-btn" data-start="${go("retrieval")}">Revise</button><button class="link-btn" data-start="${go("practice")}">Practise</button><button class="link-btn" data-start="${go("reassessment")}">Test myself</button></div></div>`;
  const m = document.createElement("div"); m.className = "modal-backdrop";
  m.innerHTML = `<div class="modal-card topic-card" role="dialog" aria-modal="true" aria-labelledby="mTitle">` +
    `<div class="modal-head"><div><div class="eyebrow">${esc(o.code)} · ${esc(o.strand)}</div><h2 id="mTitle">${esc(o.title)}</h2></div>` +
    `<button class="icon-btn" data-act="close" aria-label="Close" title="Close">×</button></div>` +
    `${Explore.meaning(o, { actions })}</div>`;
  document.body.appendChild(m);
  m.querySelector(".btn.lg").focus({ preventScroll: true });
}

// ------------------------------------------------------------------ practice studio
// all subjects: two suggestions each; one subject: its five
function practiceShown(d) {
  const want = S.practiceSubject || "", count = {};
  const recommended = d.recommended.filter((r) => (!want || r.subject_code === want) && (count[r.subject_code] = (count[r.subject_code] || 0) + 1) <= (want ? 5 : 2));
  return { recommended, mistakes: d.mistakes.filter((m) => !want || m.subject_code === want) };
}
function topicList(d) {
  const want = S.practiceSubject || "", q = (S.practiceQuery || "").trim().toLowerCase();
  const found = d.topics.filter((t) => (!want || t.subject_code === want) && (!q || `${t.code} ${t.title} ${t.text} ${t.strand}`.toLowerCase().includes(q)));
  if (!found.length) return `<span class="subtle">${d.topics.length ? "No topic matches." : "No objectives are loaded yet."}</span>`;
  const strands = [...new Set(found.map((t) => `${t.subject_code}|${t.strand}`))];
  return strands.map((key) => {
    const mine = found.filter((t) => `${t.subject_code}|${t.strand}` === key), [code, name] = key.split("|");
    return `<details class="topic-group" ${q ? "open" : ""}><summary>${subjectIcon(code)}<span class="grow">${esc(name)}</span><span class="subtle">${mine.length}</span></summary><div class="task-list">` +
      mine.map((t) => `<div class="task-item"><div class="grow"><strong title="${esc(t.code + " · " + t.text)}">${esc(t.title)}</strong></div><button class="btn secondary sm" data-preview="${t.lo_id}">Practise</button></div>`).join("") + `</div></details>`;
  }).join("");
}
function drawPractice() {
  put(renderPractice(S.practice));
  Explore.tray(practiceShown(S.practice));
}
function renderPractice(all) {
  const level = tierName((S.shell || {}).tutor_level || "lite");
  const d = practiceShown(all), want = S.practiceSubject || "";
  const tabs = `<div class="tab-group" role="tablist">${SUBJECT_TABS.map(([c, n]) => `<button class="tab-btn ${want === c ? "active" : ""}" role="tab" aria-selected="${want === c}" data-practice-subject="${c}">${n}</button>`).join("")}</div>`;
  const empty = (all.subjects || []).filter((s) => !s.total && (!want || s.code === want));
  const missing = empty.length ? `<div class="card notice">No ${empty.map((s) => esc(s.name)).join(" or ")} objectives are loaded on this computer, so nothing can be suggested for ${empty.length > 1 ? "them" : "it"} yet.</div>` : "";
  const list = d.recommended.map((r) => `<div class="task-item">${subjectIcon(r.subject_code)}<div class="grow"><strong title="${esc(r.code)}">${esc(r.title)}</strong><p>${esc(r.subject_name)} · ${esc(r.reason)}</p></div>` +
    `<button class="btn secondary sm" data-preview="${r.lo_id}">${esc(r.action)}</button></div>`).join("") || `<span class="subtle">Nothing to recommend yet.</span>`;
  const shown = S.allMistakes ? d.mistakes : d.mistakes.slice(0, 3);
  const mistakes = shown.map((m) => `<div class="task-item mistake">${subjectIcon(m.subject_code)}<div class="grow"><strong>${esc(m.text)}</strong><p title="${esc(m.code)}">${esc(m.subject_name)} · ${esc(m.title)}${m.times > 1 ? ` · seen ${m.times} times` : ""}</p></div>` +
    `<button class="btn secondary sm" data-start="${esc(JSON.stringify({ subject: m.subject_code, lo_id: m.lo_id, session_type: "practice" }))}">Practise this</button></div>`).join("") || `<span class="subtle">No misconceptions recorded.</span>`;
  const more = d.mistakes.length > 3 ? `<button class="btn secondary sm gap-top" data-act="mistakes-all">${S.allMistakes ? "Show the top 3" : `Show all ${d.mistakes.length}`}</button>` : "";
  return header("Think · try · reflect", "Practice studio", "Focused activities built around Cambridge Checkpoint objectives and recorded misconceptions.") + tabs + missing +
    `<article class="card gap-bottom">${cardHead("Practise any topic", "Open a strand, or search", `<input class="input-control" type="search" id="topicSearch" data-search="topics" placeholder="Search topics" value="${esc(S.practiceQuery || "")}" aria-label="Search topics">`)}<div id="topicList">${topicList(all)}</div></article>` +
    `<article class="card gap-bottom" id="mistakes">${cardHead("Common misconceptions to revisit", d.mistakes.length > 3 && !S.allMistakes ? "The top 3 from your recorded learning evidence" : "From your recorded learning evidence")}<div class="task-list">${mistakes}</div>${more}</article>` +
    `<div class="grid two-col gap-bottom"><article class="card">${cardHead("Recommended practice", `Selected AI tutor: ${level}`, chipS("AI-guided", "provisional"))}<div class="task-list">${list}</div></article>` +
    `<div class="focus-card"><div class="eyebrow">Practice principle</div><h3>Understand it. Explain it. Use it.</h3><p>Checkpoint readiness is not just about the final answer. Build confidence by showing your method, selecting precise evidence and explaining ideas clearly.</p>` +
    `<div class="tag-row">${chipS("Worked examples")}${chipS("Hints when needed")}${chipS("Reflection prompts")}</div></div></div>` +
    moreView("tray", "Topic tray", "Drag a suggested topic into the tray to set up practice.", Explore.traySlot());
}

// ------------------------------------------------------------------ session history
const levelForRef = (ref) => { const r = ((S.wallet || {}).recent || []).find((x) => x.lesson === ref); return r && r.level ? tierName(levelOf(r)) : "–"; };
function historyRows() {
  const h = S.hist, q = h.query.trim().toLowerCase();
  return h.data.sessions.filter((s) => (!h.subject || s.subject_code === h.subject) && (!h.status || s.outcome === h.status) &&
    (!q || `${s.ref} ${s.codes} ${s.title}`.toLowerCase().includes(q)));
}
function drawHistory() {
  if (!$("#histList")) return;
  $("#histList").innerHTML = historyList();
  if (S.hist.view === "road") Explore.timeRoad(historyRows()); else $("#timeRoad").innerHTML = "";
}
// What went well, what to watch and the chat: read from the saved report only when a row is opened
function recap(s) {
  const d = (S.hist.detail || {})[s.session_id];
  if (!d) return `<div class="recap"><span class="subtle">Opening…</span></div>`;
  const part = (cls, title, text) => text ? `<div class="recap-part ${cls}"><h4>${title}</h4><p>${esc(text)}</p></div>` : "";
  const parts = part("good", "What went well", d.well) + part("watch", "What to watch", d.watch.join("\n")) + part("", "What to practise next", d.next);
  const chat = d.chat.length ? `<details class="codes"><summary>Chat transcript</summary><div class="chat">${d.chat.map((m) => `<p class="${m.who}"><b>${m.who === "you" ? "You" : "Tutor"}</b><span>${esc(m.text)}</span></p>`).join("")}</div></details>`
    : `<p class="subtle">No chat is saved for this session.</p>`;
  return `<div class="recap">${parts || `<p class="subtle">No summary is saved for this session.</p>`}` +
    `${d.available ? `<p class="subtle">Marks counted: ${+d.awarded.toFixed(1)} of ${+d.available.toFixed(1)}</p>` : ""}${chat}` +
    `<details class="codes"><summary>Curriculum details</summary>${d.objectives.map((o) => `<p><span class="code-tag">${esc(o.code)}</span> ${esc(o.text)}</p>`).join("")}<p>Session reference <span class="code-tag">${esc(d.ref)}</span></p></details>` +
    `<div class="row wrap"><button class="btn secondary sm" data-act="session-open" data-id="${s.session_id}">Open</button>` +
    `<button class="btn secondary sm" data-act="session-delete" data-id="${s.session_id}" aria-label="Delete session ${esc(s.ref)}">Delete</button></div></div>`;
}
function historyList() {
  const h = S.hist, rows = historyRows();
  if (!rows.length) return `<p class="subtle">${h.data.sessions.length ? "No sessions match these filters." : "No sessions yet."}</p>`;
  return rows.map((s) => {
    const on = h.open === s.session_id, level = levelForRef(s.ref);
    const meta = [s.when, s.minutes ? `${s.minutes} min` : "", s.type, level === "–" ? "" : `${level} tutor`].filter(Boolean).join(" · ");
    return `<div class="session ${on ? "open" : ""}"><div class="session-row"><button class="session-head" data-session="${s.session_id}" aria-expanded="${on}">${subjectIcon(s.subject_code)}` +
      `<span class="grow"><strong>${esc(s.title || s.subject_name)}</strong><span class="subtle block">${esc(s.subject_name)} · ${esc(meta)}</span></span>${chipS(s.outcome, s.tone)}<span class="caret" aria-hidden="true">${on ? "▾" : "▸"}</span></button>` +
      `${s.open ? `<button class="btn sm" data-act="resume" data-id="${s.session_id}">Resume</button>` : ""}</div>${on ? recap(s) : ""}</div>`;
  }).join("");
}
async function toggleSession(id) {
  const h = S.hist;
  h.open = h.open === id ? null : id;
  drawHistory();
  if (h.open === null) return;
  const d = await api("session_detail", { session_id: id });
  if (d) { h.detail = Object.assign({}, h.detail, { [id]: d }); if (S.active === "history") drawHistory(); }
}
function renderHistory() {
  const h = S.hist;
  h.view = h.view || "list";
  const option = (v, text, cur) => `<option value="${esc(v)}" ${v === cur ? "selected" : ""}>${esc(text)}</option>`;
  const statuses = [...new Set(h.data.sessions.map((s) => s.outcome))].sort();
  const tab = (attr, v, cur, text) => `<button class="tab-btn ${cur === v ? "active" : ""}" ${attr}="${v}" aria-pressed="${cur === v}">${text}</button>`;
  put(header("Your learning trail", "Session history", "Review earlier practice and tutoring sessions. Missing reports are shown as missing.") +
    `<div class="filter-bar"><select class="input-control" data-change="hist-subject" aria-label="Subject">${SUBJECT_TABS.map(([c, n]) => option(c, n, h.subject)).join("")}</select>` +
    `<select class="input-control" data-change="hist-status" aria-label="Status">${option("", "Any status", h.status)}${statuses.map((s) => option(s, s, h.status)).join("")}</select>` +
    `<input class="input-control grow" type="search" data-search="hist" placeholder="Search objective or session reference" value="${esc(h.query)}" aria-label="Search sessions"></div>` +
    `<div class="tab-group" aria-label="View">${tab("data-hist-view", "list", h.view, "List")}${tab("data-hist-view", "road", h.view, "Time road")}</div>` +
    `<article class="card gap-bottom" id="roadCard" ${h.view === "road" ? "" : "hidden"}>${cardHead("Your time road", "Oldest on the left")}<div id="timeRoad"></div></article>` +
    `<article class="card" id="listCard" ${h.view === "list" ? "" : "hidden"}>${cardHead("Sessions", "Newest first")}<div id="histList">${historyList()}</div></article>`);
  if (h.view === "road") Explore.timeRoad(historyRows());
  // the records may have changed since the row was opened
  if (h.open) { const id = h.open; h.open = null; if (h.data.sessions.some((x) => x.session_id === id)) toggleSession(id); }
}

// ------------------------------------------------------------------ for parents
function weekLine(w) {
  if (!w || !w.answers) return "No marked answers in the last seven days.";
  return `${w.answers} marked answer${w.answers === 1 ? "" : "s"} on ${w.topics} topic${w.topics === 1 ? "" : "s"}.` +
    (w.strongest.length ? ` <b>Strongest:</b> ${w.strongest.map(esc).join(", ")}.` : "") + (w.needs.length ? ` <b>Needs work:</b> ${w.needs.map(esc).join(", ")}.` : "");
}
function renderFamily() {
  const d = S.family;
  const li = (items, empty) => items.length ? `<ul class="bullets">${items.join("")}</ul>` : `<p class="subtle">${empty}</p>`;
  const rows = (S.familyAll ? d.readiness : d.readiness.slice(0, 12)).map((r) => `<tr><td><button class="link-btn code-tag" data-act="objective-open" data-id="${r.lo_id}" title="${esc(r.title)}">${esc(r.code)}</button></td>` +
    `<td>${chipS(r.status, r.tone)}</td><td>${esc(r.evidence)}</td><td>${esc(r.independent)}</td><td>${r.gaps}</td><td>${esc(r.next)}</td></tr>`).join("");
  put(header("A shared view of progress", "For parents", "Practice here, from the same records the learner sees. It is not an exam grade.") +
    `<article class="card gap-bottom"><h2>The last seven days</h2><p>${weekLine(d.week)}</p><div class="row wrap"><button class="btn secondary sm" data-nav="credits">Credit usage</button><button class="btn secondary sm" data-nav="history">Session history</button></div></article>` +
    `<article class="card">${cardHead(`Learning overview · Last ${d.days} days`, "", chipS(`${d.sessions} completed or partial session${d.sessions === 1 ? "" : "s"}`))}<p class="subtle">` +
    `${Object.entries(d.minutes).map(([k, v]) => `${esc(k)}: ${v} minutes`).join(" · ")}. <b>Time spent is descriptive only and is not a measure of achievement.</b></p></article>` +
    `<div class="grid three-col gap-top"><article class="card">${cardHead("Strengths")}${li(d.strengths.map((s) => `<li><b>${esc(s.subject_name)} · ${esc(s.code)}:</b> ${esc(s.title)} (${esc(s.status)})</li>`), "No topic has a level yet.")}</article>` +
    `<article class="card">${cardHead("Priority learning gaps")}${li(d.gaps.map((g) => `<li><b>${esc(g.subject_name)} · ${esc(g.code)}:</b> ${esc(g.text)}</li>`), "No evidence-supported gaps recorded.")}</article>` +
    `<article class="card">${cardHead("Recommended support")}${li(d.support.map((s) => `<li><b>${esc(s.subject_name)}:</b> ${esc(s.text)}</li>`), "Nothing to suggest yet.")}</article></div>` +
    (S.tree ? Explore.familySlot() : "") +
    `<article class="card gap-top">${cardHead("Readiness to move on", "Objectives worked on, and the next one in each subject")}` +
    table(["Objective", "Status", "Evidence", "Independent", "Open gaps", "Next step"], rows, "No evidence yet.") +
    (d.readiness.length > 12 ? `<button class="btn secondary sm gap-top" data-act="family-all">${S.familyAll ? "Show less" : `Show all ${d.readiness.length}`}</button>` : "") + `</article>`);
  if (S.tree) Explore.family(S.tree);
}

// ------------------------------------------------------------------ credit usage
function renderCredits() {
  const w = S.wallet || {};
  const head = header("Account · AI usage", "Credit usage", "Your balance and what each session used. ₹1 = 1 credit.");
  if (w.state === "off") return put(head + `<div class="card empty">This computer is not linked to an account.</div>`);
  if (w.state === "loading") return put(head + `<div class="card empty">Checking your credits…</div>`);
  if (w.state === "error") return put(head + `<div class="card empty">${esc(w.message)}<button class="btn secondary" data-act="wallet">Try again</button></div>`);
  const range = S.range || (S.range = rangeOf("month"));
  const inRange = (r) => { const d = ymd(new Date(r.at * 1000)); return (!range.from || d >= range.from) && (!range.to || d <= range.to); };
  const every = w.recent || [], shown = every.filter(inRange);
  const all = shown.filter(USED), rows = S.ledgerAll ? all : all.slice(0, 10);
  const total = all.reduce((a, r) => a - r.amount, 0);
  const added = shown.filter((r) => !USED(r) && r.amount > 0).reduce((a, r) => a + r.amount, 0);
  const when = (at) => new Date(at * 1000).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });
  const name = (r) => (r.progress ? "Progress update" : r.lesson || r.session ? "Lesson" : LEDGER_NAME[r.kind] || r.kind);
  const body = rows.map((r) => `<tr><td><b>${esc(name(r))}</b>${r.title ? ` · ${esc(r.title)}` : ""}${subjectOf(r) ? ` · ${subjectOf(r)}` : ""}</td><td>${r.level ? esc(tierName(levelOf(r))) : "–"}</td><td>${when(r.at)}</td><td class="num debit">${credits(r.amount)}</td></tr>`).join("");
  const use = TIERS.map(([id, label]) => [id, label, all.filter((r) => levelOf(r) === id).reduce((a, r) => a - r.amount, 0)]);
  const tot = use.reduce((a, u) => a + u[2], 0);
  // the server sends only the latest lines: say so when the dates chosen reach further back than they do
  const oldest = every.length ? ymd(new Date(every[every.length - 1].at * 1000)) : "";
  const short = every.length >= 15 && (!range.from || range.from < oldest);
  const chip = (key, text) => `<button class="tab-btn ${range.key === key ? "active" : ""}" data-act="range" data-v="${key}" aria-pressed="${range.key === key}">${text}</button>`;
  const date = (id, text, v) => `<label class="subtle">${text} <input class="input-control" type="date" data-range="${id}" value="${v}"></label>`;
  const stat = (label, value, foot) => `<div class="stat-card"><div class="stat-label">${label}</div><div class="stat-value">${value}</div><div class="stat-foot">${foot}</div></div>`;
  // 0.32.0: recharge stands at the top of the page, always in the same place; it says why when it can't be used
  const recharge = `<article class="card recharge"><div class="grow"><h2>Add credits</h2><p>${w.blocked ? "This account is paused, so it can't be topped up."
    : w.topup ? "Pay by UPI. ₹1 = 1 credit." : "Top-ups are not switched on just now."}</p></div>` +
    `<button class="btn lg" data-act="topup" ${w.topup ? "" : "disabled"}>Recharge now</button></article>`;
  put(head + recharge + `<div class="grid stats-grid">${stat("Available credits", `<span class="balance">${credits(w.balance_paise)}</span>`, w.blocked ? "This account is paused" : isLow(w) ? "Low balance" : "Warns below 50 credits")}` +
    stat("Used this month", usedThisMonth(w), "Lessons and tutor voice") + stat("Used in these dates", credits(total), `${all.length} session${all.length === 1 ? "" : "s"}${added ? ` · added ${credits(added)}` : ""}`) +
    stat("Current AI tutor", tierName((S.shell || {}).tutor_level || "lite"), "Same as the left sidebar") + `</div>` +
    Explore.monthSlot() + `<div class="grid two-col"><article class="card">${cardHead("Usage by level", "In the dates chosen")}` +
    `<div class="split">${use.map(([id, , v]) => `<span class="t-${id}" style="width:${tot ? (100 * v / tot).toFixed(1) : 0}%"></span>`).join("")}</div>` +
    use.map(([id, label, v]) => `<div class="row"><i class="swatch t-${id}"></i><span class="grow">${label}</span><b>${credits(v)}</b></div>`).join("") + `</article>` +
    `<div class="focus-card"><div class="eyebrow">Credit tip</div><h3>Make each session count</h3><p>Focus on one objective at a time.</p><button class="btn" data-nav="practice">Explore practice studio →</button></div></div>` +
    `<article class="card gap-top">${cardHead("Usage history", "Latest first")}<div class="filter-bar">${chip("month", "This month")}${chip("last", "Last month")}${chip("30", "Last 30 days")}${chip("all", "All")}<span class="grow"></span>${date("from", "From", range.from)}${date("to", "To", range.to)}</div>` +
    table(["Activity", "AI tutor", "Date", `<span class="num block">Credits</span>`], body, "No sessions in these dates.") +
    (all.length > 10 ? `<button class="btn secondary sm gap-top" data-act="ledger">${S.ledgerAll ? "Show less" : "Show more"}</button>` : "") +
    (short ? `<p class="subtle">The list goes back to ${new Date(every[every.length - 1].at * 1000).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" })}.</p>` : "") + `</article>`);
  Explore.months(every);
}

// ------------------------------------------------------------------ settings
const toggle = (id, title, note, on) => `<label class="toggle-card"><span><strong>${title}</strong>${note ? `<small>${note}</small>` : ""}</span><input type="checkbox" id="${id}" ${on ? "checked" : ""}></label>`;
const action = (name, text, cls = "secondary") => `<button class="btn ${cls} sm" data-setting="${name}">${text}</button>`;
// the software's own step (Close and report) is not counted: the learner sets only their own parts
function planTotal() { return S.plan.rows.filter((r) => !r.skip && !r.fixed).reduce((a, r) => a + (Number(r.minutes) || 0), 0); }
// give a new total: every ticked part is scaled to fit it, whole minutes, at least 1 each. Only this button does that.
function planFit(total) {
  const mine = S.plan.rows.filter((r) => !r.skip && !r.fixed), sum = planTotal();
  if (!mine.length || !sum) return;
  total = Math.max(mine.length, Math.min(90 * mine.length, Math.round(total)));
  mine.forEach((r) => { r.minutes = Math.max(1, Math.min(90, Math.round((Number(r.minutes) || 1) * total / sum))); });
  for (let guard = 0; planTotal() !== total && guard < 500; guard++) {
    const diff = total - planTotal(), r = mine.slice().sort((a, b) => (diff > 0 ? a.minutes - b.minutes : b.minutes - a.minutes)).find((x) => (diff > 0 ? x.minutes < 90 : x.minutes > 1));
    if (!r) break; r.minutes += diff > 0 ? 1 : -1;
  }
}
function planCard() {
  const p = S.plan, d = S.settings;
  if (!p) return "";
  const pick = (key, items, cur) => `<select class="input-control" data-change="${key}" aria-label="${key === "plan-subject" ? "Subject" : "Lesson type"}">${items.map(([v, n]) => `<option value="${v}" ${v === cur ? "selected" : ""}>${esc(n)}</option>`).join("")}</select>`;
  const mine = p.rows.filter((r) => !r.fixed);
  const rows = p.rows.map((r, i) => r.fixed
    ? `<div class="sp-row fixed"><span></span><strong>${esc(r.title)}</strong><span class="subtle">by the software</span><span class="sp-desc">${esc(r.purpose)} The software closes the lesson when the work is done, so you do not set this.</span><span></span></div>`
    : `<div class="sp-row ${r.skip ? "disabled" : ""}"><input type="checkbox" data-plan-do="${i}" ${r.skip ? "" : "checked"} aria-label="Include ${esc(r.title)}">` +
    `<strong>${esc(r.title)}</strong><input class="input-control" type="number" min="1" max="90" value="${r.minutes}" data-plan-min="${i}" aria-label="Minutes for ${esc(r.title)}">` +
    `<span class="sp-desc">${esc(r.purpose)}</span><span class="sp-order"><button class="btn secondary sm" data-plan-move="${i}" data-dir="-1" ${i === 0 ? "disabled" : ""} aria-label="Move ${esc(r.title)} up">↑</button>` +
    `<button class="btn secondary sm" data-plan-move="${i}" data-dir="1" ${i === mine.length - 1 ? "disabled" : ""} aria-label="Move ${esc(r.title)} down">↓</button></span></div>`).join("");
  return `<article class="card span-full" id="planCard"><div class="card-header"><div><div class="eyebrow">Tutoring format</div><h2>Session plan</h2><div class="subtle">The activities in each lesson, for each subject and lesson type.</div></div>` +
    `<div class="row wrap">${pick("plan-subject", d.subjects.map((s) => [s.code, s.name]), p.subject)}${pick("plan-type", d.types.map((t) => [t.key, t.name]), p.session_type)}<label class="row" style="gap:6px">Total <input class="input-control" type="number" min="1" max="600" id="planTotal" value="${planTotal()}" style="width:80px" aria-label="Total minutes"> minutes</label><button class="btn secondary sm" data-act="plan-fit" title="Scale every part so they add up to this total (also done when you change the total)">Fit parts to total</button></div></div>` +
    Explore.stripSlot() + `<div class="session-plan-table"><div class="sp-head"><span>Do</span><span>Activity</span><span>Minutes</span><span>Purpose</span><span>Order</span></div>${rows}</div>` +
    `<div class="modal-actions"><button class="btn" data-act="plan-save">Save session plan</button></div></article>`;
}
// which tools the lesson screen offers, subject by subject
function toolsCard(d) {
  const t = d.tools;
  if (!t) return "";
  const rows = t.groups.map((g) => `<tr class="tool-group"><th colspan="${d.subjects.length + 1}">${esc(g.name)}</th></tr>` +
    g.items.map((i) => `<tr><td>${esc(i.label)}</td>` + d.subjects.map((s) =>
      `<td class="mid"><input type="checkbox" data-tool-box="${esc(i.key)}" data-for="${s.code}" aria-label="${esc(i.label)} for ${esc(s.name)}" ${t.chosen[s.code].includes(i.key) ? "checked" : ""}></td>`).join("") + `</tr>`).join("")).join("");
  return `<article class="card wide">${cardHead("Lesson tools", "Tick what the lesson screen should offer in each subject.")}` +
    `<div class="table-wrap"><table class="tool-table"><thead><tr><th>Tool</th>${d.subjects.map((s) => `<th class="mid">${esc(s.name)}</th>`).join("")}</tr></thead><tbody>${rows}</tbody></table></div>` +
    `<div class="modal-actions"><button class="btn secondary" data-act="tools-default">Back to the usual set</button><button class="btn secondary" data-act="tools-none">Quiet screen (none)</button><button class="btn" data-act="tools-save">Save</button></div></article>`;
}
// a heading that opens and closes what is under it
const fold = (key, title, body, open) => { const on = S.folds && key in S.folds ? S.folds[key] : open; return `<button class="fold-head" data-fold="${key}" aria-expanded="${on}">${title}</button><div class="fold${on ? "" : " shut"}"><div>${body}</div></div>`; };
function newsPart(d) {
  const [now, ...older] = d.news || [];
  if (!now) return "";
  const list = (n) => `<ul>${n.notes.map((t) => `<li>${esc(t)}</li>`).join("")}</ul>`;
  return `<div class="news">${fold("new", "What is new in this version", list(now), true)}` +
    `${older.length ? fold("older", "Earlier updates", `<div class="fold-older">${older.map((n) => `<h4>${esc(n.version)}</h4>${list(n)}`).join("")}</div>`, false) : ""}</div>`;
}
document.addEventListener("click", (e) => {
  const b = e.target.closest("[data-fold]"); if (!b) return;
  const open = b.getAttribute("aria-expanded") !== "true";
  S.folds = Object.assign({}, S.folds, { [b.dataset.fold]: open });
  b.setAttribute("aria-expanded", String(open)); b.nextElementSibling.classList.toggle("shut", !open);
});
// the update text and its button show only when an update has been released; installing happens here, no dialog box
function updateBox() {
  const v = (S.shell || {}).update, u = S.updating;
  if (!v) return S.updateStatus ? `<p class="subtle" id="updateStatus">${esc(S.updateStatus)}</p>` : "";
  if (u) return `<div class="update-ready"><p><b>Installing version ${esc(v)}</b></p><p class="${u.error ? "bad" : "subtle"}">${esc(u.text)}</p>` +
    `${u.busy && u.pct !== null && u.pct !== undefined ? `<progress max="100" value="${u.pct}"></progress>` : ""}` +
    `${u.busy ? "" : `<button class="btn" data-act="update-install">Try again</button>`}</div>`;
  return `<div class="update-ready"><p><b>Version ${esc(v)} is available.</b></p><p class="subtle">Your learning records and settings are kept. A backup is made first, and the app restarts by itself when the update is done.</p>` +
    `<button class="btn" data-act="update-install">Update to ${esc(v)}</button></div>`;
}
function showUpdateBox() { const el = $("#updateBox"); if (el) el.innerHTML = updateBox(); }
function renderSettings() {
  const d = S.settings;
  put(header("Control centre", "Settings", "Updates, display, data, consent, session plan and revision planning.") +
    `<div class="settings-grid">` +
    `<article class="card">${cardHead("Updates")}<p><button class="plain" data-setting="version_tap"><b>${esc(d.app_name)} ${esc(d.version)}</b></button></p>` +
    `<div id="updateBox">${updateBox()}</div>${action("updates", "Check for updates", "")}${newsPart(d)}</article>` +
    `<article class="card">${cardHead("Profile and display")}<div class="form-grid"><div class="field"><label for="pName">Display name</label><input class="input-control" id="pName" value="${esc(d.name)}" placeholder="No full legal name needed"></div>` +
    `<div class="field"><label for="pFont">Text size (pt)</label><input class="input-control" id="pFont" type="number" min="9" max="22" value="${d.font_size}"></div>` +
    `<div class="field"><label for="pDate">Date format</label><select class="input-control" id="pDate">${d.date_formats.map((f) => `<option value="${esc(f.value)}" ${f.value === d.date_format ? "selected" : ""}>${f.label}</option>`).join("")}</select></div></div>` +
    `<div class="modal-actions"><button class="btn" data-act="profile-save">Apply</button></div></article>` +
    `<article class="card">${cardHead("Data", d.demo ? "Using DEMO data (separate files; invented content)." : "Using real student data.")}<div class="folder-box">${esc(d.data_folder)}</div>` +
    `<div class="row wrap">${action("data_folder", "Open data folder")}${action("change_folder", "Change data folder…")}${action("integrity", "Check data integrity")}${action("switch_data", "Switch real / demo data")}${action("reset_demo", "Reset demo data")}</div></article>` +
    `<article class="card">${cardHead("Consent")}<p>${d.consent ? `Consent given for <b>${esc(d.consent)}</b>.` : "No consent yet. A parent or guardian signs in with Google under Account."}</p>${action("account", "Account… ↗")}</article>` +
    planCard() +
    toolsCard(d) +
    `<article class="card">${cardHead("Revision planner")}<div class="task-list">${toggle("plOn", "Show a weekly plan in My progress that mixes new objectives with due revision", "", d.planner)}` +
    `<div class="field"><label for="plN">Sessions per study day</label><input class="input-control" id="plN" type="number" min="1" max="4" value="${d.per_day}"></div></div>` +
    `<p class="subtle">Revision checks are placed on the day they fall due; the rest is filled from the recommended next objectives.</p><div class="modal-actions"><button class="btn" data-act="planner-save">Save</button></div></article>` +
    `<article class="card">${cardHead("Diagnostics and deletion")}<div class="row wrap">${action("log_folder", "Open log folder")}${action("export_logs", "Export logs…")}</div>` +
    `<div class="danger-zone"><span class="subtle">Removes every learning record on this computer.</span>${action("delete_all", "Delete all student data…", "danger")}</div></article></div>` +
    `<div class="settings-footer"><button class="link-btn" data-setting="privacy">Privacy</button> · <button class="link-btn" data-setting="tutor_note">About the AI tutor and disclaimer</button>` +
    `${d.support || d.more ? ` · <button class="link-btn" data-act="sharing">${d.support ? "Support tools" : "More settings"}</button>` : ""}</div>`);
  Explore.blocks();
}

// ------------------------------------------------------------------ help (0.38.0)
const helpCard = (title, body, video = "") => `<article class="card help-card">${cardHead(title)}<p class="subtle">${body}</p>` +
  (video ? `<div class="modal-actions"><button class="btn" data-video="${video}">▶ Play</button></div>` : "") + `</article>`;
function renderHelp() {
  put(header("Help", "How can we help?", "Short answers for students and parents.") + `<div class="grid two-col">` +
    helpCard("Student video", "A short tour of your tutor. You can pause or skip it.", "student") +
    helpCard("Parent video", "What your child gets, what you can see and what it costs.", "parent") +
    helpCard("How a lesson works", "Read the question and answer in your own words or with maths. Press <b>Hint</b> for a small clue, <b>I don't know this</b> to be shown how, or <b>New question</b> for a different one. <b>Exit</b> saves your work, and you can carry on later. Your new answers are counted by themselves, or when you press <b>Update now</b>. See how you are doing in <b>My progress</b>.") +
    helpCard("For parents", "You set CamJr up once by signing in with Google. You can link up to 3 computers for a child, remove them, and take your consent back under Settings, Account. <b>For parents</b> shows the last seven days.") +
    helpCard("Credits and payments", "Lessons use credit. A stronger tutor uses more for each answer. Credits never expire and cannot be cashed out.") +
    helpCard("Privacy and complaints", "Write to privacy@edtonic.com.") + `</div>`);
}

// ------------------------------------------------------------------ clicks and typing
document.addEventListener("click", async (e) => {
  const t = e.target.closest("[data-nav],[data-act],[data-start],[data-preview],[data-modal-type],[data-subject],[data-map-subject],[data-practice-subject],[data-legacy],[data-menu],[data-setting],[data-plan-move],[data-route],[data-rhythm],[data-psubject],[data-punit],[data-map-unit],[data-map-view],[data-more],[data-session],[data-hist-view],[data-level],[data-theme-pick],[data-video]");
  if (!t) { if (e.target.classList.contains("modal-backdrop")) closeModal(); return; }
  const ds = t.dataset;
  if (ds.nav) { go(ds.nav); return; }
  if (ds.level) { await api("set_level", { level: ds.level }); return; }
  if (ds.video) { api("play_video", { kind: ds.video }); return; }
  if (ds.themePick) {
    if ((ds.themePick === "light") !== isLight()) {
      await api("set_theme", { theme: ds.themePick });
      S.shell = Object.assign(S.shell || {}, { theme: ds.themePick });
      applyTheme(ds.themePick, S.shell.high_contrast); renderSide(); renderTop();
    }
    return;
  }
  if (ds.route) { openMore("route", true); Explore.routeFilter(ds.route); return; }
  if (ds.more) { openMore(ds.more, !opened[ds.more]); return; }
  if (ds.psubject) { S.pSubject = ds.psubject; S.pUnit = ""; keepScroll(renderPreparation); return; }
  if (ds.punit !== undefined) { S.pUnit = ds.punit; keepScroll(renderPreparation); return; }
  if (ds.mapUnit !== undefined) { S.map.unit = ds.mapUnit; S.map.query = ""; keepScroll(renderMap); return; }
  if (ds.mapView) { S.map.view = ds.mapView; keepScroll(renderMap); return; }
  if (ds.session) { toggleSession(Number(ds.session)); return; }
  if (ds.histView) { S.hist.view = ds.histView; keepScroll(renderHistory); return; }
  if (ds.rhythm !== undefined) { toast(`${t.querySelector("span").textContent}: ${ds.rhythm} minutes of learning`); return; }
  if (ds.legacy) { api("open_legacy", { page: ds.legacy }); return; }
  if (ds.menu === "mode") { modeMenu(t); return; }
  if (ds.menu === "unfinished") {
    openMenu(t, `<button data-act="end-later" data-id="${ds.id}">End now, add report later</button><button data-act="abandon" data-id="${ds.id}" class="danger-text">Abandon session</button>`);
    return;
  }
  if (ds.start) { t.disabled = true; closeModal(); await api("start", JSON.parse(ds.start)); t.disabled = false; return; }
  if (ds.preview) { preview(Number(ds.preview)); return; }
  if (ds.subject) { go("curriculum", { subject: ds.subject }); return; }
  if (ds.mapSubject !== undefined) { S.map.subject = ds.mapSubject; keepScroll(renderMap); return; }
  if (ds.practiceSubject !== undefined) { S.practiceSubject = ds.practiceSubject; S.allMistakes = false; keepScroll(drawPractice); return; }
  if (ds.planMove !== undefined) {
    const i = Number(ds.planMove), j = i + Number(ds.dir), rows = S.plan.rows;
    if (j >= 0 && j < rows.length) { [rows[i], rows[j]] = [rows[j], rows[i]]; keepScroll(renderSettings); }
    return;
  }
  if (ds.setting) {
    await api("settings_action", { name: ds.setting });
    if (S.active === "settings") { const d = await api("settings"); if (d && S.active === "settings") { S.settings = d; keepScroll(renderSettings); } }
    return;
  }
  switch (ds.act) {
    case "suggested": t.disabled = true; await api("suggested"); t.disabled = false; break;
    case "close": closeModal(); break;
    case "data": closeMenus(); await api("set_data", { demo: ds.v === "1" }); break;
    case "role": closeMenus(); await api("set_role", { role: ds.v }); break;
    case "sharing": closeMenus(); S.active = "settings"; renderSide(); api("open_legacy", { page: "settings", card: "content" }); break;
    case "resume": api("resume", { session_id: Number(ds.id) }); break;
    case "update-progress": await api("update_progress"); break;
    case "meanings": meanings(); break;
    case "go-over": await go(ds.where); { const el = $("#mistakes"); if (el) el.scrollIntoView(); } break;
    case "home-all": S.homeAll = !S.homeAll; put(renderToday(S.today, S.over)); break;
    case "start-again": t.disabled = true; await api("start_again", { session_id: Number(ds.id) }); t.disabled = false; break;
    case "end-later": closeMenus(); await api("end_later", { session_id: Number(ds.id) }); break;
    case "abandon": closeMenus(); await api("abandon", { session_id: Number(ds.id) }); break;
    case "session-open": await api("session_open", { session_id: Number(ds.id) }); break;
    case "session-delete": await api("session_delete", { session_id: Number(ds.id) }); break;
    case "objective-open": await api("objective_open", { lo_id: Number(ds.id) }); break;
    case "mistakes-all": S.allMistakes = !S.allMistakes; keepScroll(drawPractice); break;
    case "family-all": S.familyAll = !S.familyAll; keepScroll(renderFamily); break;
    case "update": go("settings"); break;
    case "update-install": S.updating = { text: "Starting...", pct: null, busy: true, error: false }; showUpdateBox(); api("install_update"); break;
    case "content": api("open_content"); break;
    case "topup": await api("topup"); break;
    case "wallet": showWallet({ state: "loading" }); loadWallet(); break;
    case "ledger": S.ledgerAll = !S.ledgerAll; keepScroll(renderCredits); break;
    case "range": S.range = rangeOf(ds.v); S.ledgerAll = false; keepScroll(renderCredits); break;
    case "plan-fit": { planFit(Number($("#planTotal").value) || planTotal()); keepScroll(renderSettings); break; }
    case "plan-save": {
      const p = await api("plan_save", { subject: S.plan.subject, session_type: S.plan.session_type, rows: S.plan.rows });
      if (p) { S.plan = p; keepScroll(renderSettings); toast("Session plan saved. New lessons use it."); }
      break;
    }
    case "profile-save": {
      const ok = await api("save_profile", { name: $("#pName").value.trim(), font_size: Number($("#pFont").value) || 11, date_format: $("#pDate").value });
      if (ok) toast("Display settings saved.");
      break;
    }
    case "tools-default":
      document.querySelectorAll("[data-tool-box]").forEach((b) => { b.checked = S.settings.tools.defaults[b.dataset.for].includes(b.dataset.toolBox); });
      toast("Press Save to keep the usual set"); break;
    case "tools-none":
      document.querySelectorAll("[data-tool-box]").forEach((b) => { b.checked = false; });
      toast("Press Save to keep the quiet screen"); break;
    case "tools-save": {
      const tools = {};
      document.querySelectorAll("[data-tool-box]").forEach((b) => { (tools[b.dataset.for] = tools[b.dataset.for] || []); if (b.checked) tools[b.dataset.for].push(b.dataset.toolBox); });
      const saved = await api("save_tools", { tools });
      if (saved) { S.settings.tools = saved; toast("Saved. The next lesson uses these tools."); }
      break;
    }
    case "planner-save": {
      const ok = await api("save_planner", { enabled: $("#plOn").checked, per_day: Number($("#plN").value) || 1 });
      if (ok) toast("Planner settings saved.");
      break;
    }
  }
});
document.addEventListener("input", (e) => {
  const ds = e.target.dataset;
  if (ds.search === "map") { S.map.query = e.target.value; $("#mapTable").innerHTML = mapTable(); if (S.map.view === "map") Explore.paint(); }
  else if (ds.search === "hist") { S.hist.query = e.target.value; drawHistory(); }
  else if (ds.search === "topics") { S.practiceQuery = e.target.value; $("#topicList").innerHTML = topicList(S.practice); }
  else if (ds.planMin !== undefined) {
    S.plan.rows[Number(ds.planMin)].minutes = Number(e.target.value); $("#planTotal").value = planTotal();
    const b = $(`[data-block="${ds.planMin}"]`); if (b) { b.style.width = Math.max(1, Number(e.target.value) || 1) / Math.max(90, planTotal()) * 100 + "%"; b.querySelector("small").textContent = (e.target.value || 0) + " min"; }
  }
});
document.addEventListener("change", async (e) => {
  const ds = e.target.dataset, v = e.target.value;
  if (e.target.id === "planTotal") { planFit(Number(v) || planTotal()); keepScroll(renderSettings); return; }     // a new total scales the parts; editing a part never touches another
  if (ds.range) { S.range = Object.assign({}, S.range || rangeOf("all"), { key: "", [ds.range]: v }); S.ledgerAll = false; keepScroll(renderCredits); }
  else if (ds.change === "hist-subject") { S.hist.subject = v; drawHistory(); }
  else if (ds.change === "hist-status") { S.hist.status = v; drawHistory(); }
  else if (ds.change === "plan-subject" || ds.change === "plan-type") {
    const p = await api("plan", { subject: ds.change === "plan-subject" ? v : S.plan.subject, session_type: ds.change === "plan-type" ? v : S.plan.session_type });
    if (p) { S.plan = p; keepScroll(renderSettings); }
  } else if (ds.planDo !== undefined) { S.plan.rows[Number(ds.planDo)].skip = !e.target.checked; keepScroll(renderSettings); }
});
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeModal(); });

// ------------------------------------------------------------------ events from the app
function onEvent(name, payload) {
  let p = null; try { p = payload ? JSON.parse(payload) : null; } catch (e) { p = payload; }
  if (name === "shell") {
    S.shell = p; applyTheme(p.theme, p.high_contrast); renderSide(); renderTop(); showUpdateBox();
    if (S.active === "practice") load("practice");
  } else if (name === "progress") {
    showProgress(p);
  } else if (name === "wallet") {
    showWallet(p);
  } else if (name === "data") {
    // a screen being typed in is left alone
    if (!LEGACY.includes(S.active) && !["settings", "credits"].includes(S.active)) load(S.active);
  } else if (name === "update_status") {
    S.updateStatus = p; showUpdateBox();
  } else if (name === "update_progress") {
    S.updating = p; showUpdateBox();
  } else if (name === "go") {
    go(p.screen, Object.assign({ fromApp: true }, p.args || {}));
  } else if (name === "active") {
    S.active = p.group; renderSide(); renderTop();
  }
}

function boot() {
  new QWebChannel(qt.webChannelTransport, async (ch) => {
    bridge = ch.objects.bridge;
    bridge.event.connect(onEvent);
    const sh = await api("shell");
    if (sh) { S.shell = sh; applyTheme(sh.theme, sh.high_contrast); }
    renderSide(); renderTop();
    loadWallet();
    await go("today", { fromApp: true });
    document.body.dataset.ready = "1";
    api("ready");
  });
}
if (window.qt && window.qt.webChannelTransport) boot();
