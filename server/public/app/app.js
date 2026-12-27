/* CamJr screens (0.29.0). Plain JavaScript; data comes from the app through window.bridge. */
"use strict";

const S = {
  shell: null, active: "today", wallet: { state: "off" }, ledgerAll: false, range: null,
  map: { data: null, subject: "", query: "" }, hist: { data: null, subject: "", status: "", query: "" },
  familyAll: false, settings: null, plan: null, updateStatus: "", token: 0,
  practice: null, pu: { page: "", kind: "", record: null, subject: "" },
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
  today: "Home", preparation: "My progress", curriculum: "Study", practice: "Power Up", genqp: "Practice papers", history: "Session history",
  family: "For parents", credits: "Credit usage", help: "Help", settings: "Settings", review: "Review", library: "Library",
};
// Sidebar icons: the same line-icon set as the rest of the app (icons.js), not text symbols.
const NAV_ICON = { genqp: "doc", today: "home", preparation: "progress", curriculum: "learn", practice: "bolt", history: "clock", family: "users", credits: "wallet", help: "help", settings: "gear", review: "review", library: "library" };
const GLYPH = new Proxy({}, { get: (_, k) => ic(NAV_ICON[k] || "hash", 18, 1.7) });
const SUBJECT_GLYPH = { MATH: "Σ", ENG: "Aa", SCI: "⚗" };
const LEGACY = ["review", "library"];
// "Ed" bold, "tonic" light, so the d and t stay apart; addresses are left as typed
const brandName = (html) => html.replace(/(^|[^@\w./])Edtonic(?!\w|\.com)/g, '$1<b>Ed</b><span style="font-weight:300">tonic</span>');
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
    `${k === "practice" && Villains.dot() ? `<span class="vl-dot" title="A villain is waiting"></span>` : ""}` +
    `${k === (studioApp ? "library" : "review") && sh.review ? `<span class="count">${sh.review}</span>` : ""}</button>`;
  const learning = ["today", "curriculum", "practice", "genqp", "preparation"];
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
    : group("", learning) + sideTutor() + sideTheme() + Villains.badgeHtml();
  const bottom = studioApp ? "" : sideCredits() + group("", account.concat(extraNav)) +
    `<div class="student-card"><div class="avatar">${esc(name.slice(0, 1).toUpperCase())}</div><div><strong>${esc(name)}</strong></div></div>`;
  $("#side").innerHTML = `<div class="brand"><svg class="mark" viewBox="0 0 160 160" width="34" height="34" role="img" aria-label="CamJr"><rect width="160" height="160" rx="36" fill="#1b7a74"/><path d="M117 56A44 44 0 1 0 117 104" fill="none" stroke="#fff" stroke-width="22" stroke-linecap="round"/><circle cx="122" cy="80" r="12" fill="#ffd95a"/></svg><div><strong>${esc(sh.app_name || "CamJr")}</strong></div></div>` +
    top + `<div class="side-gap"></div>${extra.join("")}${mode}` + bottom;
}
function sideTutor() {
  const sh = S.shell || {};
  if (sh.role === "studio" || sh.show_level === false) return "";      // 0.65.0: a parent can hide it under For parents
  const level = sh.tutor_level || "lite";
  return `<div class="tutor-pick"><div class="widget-label">AI tutor</div><div class="seg" role="group" aria-label="Tutor level">` +
    TIERS.map(([id, n]) => `<button type="button" data-level="${id}" aria-pressed="${id === level}">${n}</button>`).join("") + `</div></div>`;
}
const SUN = '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M2 12h2M20 12h2M5 5l1.5 1.5M17.5 17.5L19 19M19 5l-1.5 1.5M6.5 17.5L5 19"/></svg>';
const MOON = '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linejoin="round" aria-hidden="true"><path d="M20 14.5A8 8 0 0 1 9.500 4a8 8 0 1 0 10.500 10.500z"/></svg>';
const sideTheme = () => `<div class="seg theme-seg" role="group" aria-label="Light or dark">` +
  `<button type="button" data-theme-pick="light" aria-pressed="${isLight()}" aria-label="Light" title="Light">${SUN}</button>` +
  `<button type="button" data-theme-pick="dark" aria-pressed="${!isLight()}" aria-label="Dark" title="Dark">${MOON}</button></div>`;
const usedThisMonth = (w) => {
  const month = new Date(); month.setDate(1); month.setHours(0, 0, 0, 0);
  const used = (w.recent || []).filter((r) => r.amount < 0 && USED(r) && r.at * 1000 >= month.getTime()).reduce((a, r) => a - r.amount, 0);
  const partial = (w.recent || []).length >= 20 && w.recent[w.recent.length - 1].at * 1000 >= month.getTime();
  return (partial ? "at least " : "") + credits(used);
};
function sideCredits() {
  const w = S.wallet || {};
  if (w.state !== "ok") return "";
  return `<button type="button" class="widget-card side-credits ${isLow(w) ? "low" : ""}" data-nav="credits"><div class="widget-label">My credits</div>` +
    `<div class="credit-row"><strong>${credits(w.balance_paise)}</strong><span>${isLow(w) ? "Low balance" : "available"}</span></div>` +
    (isLow(w) ? `<div class="credit-ask">${w.balance_paise <= 0 ? "Ask a parent to recharge." : "Tell a parent to recharge."}</div>` : "") +
    `<div class="credit-foot"><span class="credit-used">${usedThisMonth(w)} used this month</span><span class="link-btn">Usage and recharge ↗</span></div></button>`;
}
const isLow = (w) => w.state === "ok" && w.balance_paise < 5000;
function renderTop() {
  const sh = S.shell || {};
  if (sh.role === "studio") { $("#topbar").innerHTML = ""; return; }
  const items = sh.demo ? `<span class="pill demo-pill">Demo data</span>` : "";
  $("#topbar").innerHTML = items ? `<div class="topbar-actions">${items}</div>` : "";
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
  if (S.active === "family") { api("topup_view", { ats: topupRows(w).map((r) => r.at) }).then((v) => { if (v && S.active === "family") { S.fam = Object.assign({}, S.fam, { view: v }); keepScroll(renderFamily); } }); }
}
function keepScroll(draw) { const top = $("#view").scrollTop; draw(); $("#view").scrollTop = top; }

// ------------------------------------------------------------------ navigation
async function go(screen, opts = {}) {
  closeMenus(); closeModal();
  if (screen === "learn") screen = "curriculum";
  if (screen === "practice" && opts.home) S.pu = { page: "", kind: "", record: null, subject: "" };   // a finished session lands on the next plan
  S.active = screen; renderSide(); renderTop();
  if (LEGACY.includes(screen)) { api("open_legacy", { page: screen }); return; }
  if (!opts.fromApp) api("show_web", { screen });
  if (opts.subject) S.map.subject = opts.subject;
  if (screen === "settings") S.updateStatus = "";
  await load(screen);
  if (!opts.keepScroll) $("#view").scrollTop = 0;
}
async function load(screen) {
  const token = ++S.token, stale = () => token !== S.token || S.active !== screen;
  if (screen === "today") {
    const d = await api("today"), o = d && d.curriculum ? await api("overview") : null;
    if (d && o) await Home.load();
    if (d && !stale()) { S.today = d; S.over = o; renderTop(); put(renderToday(d, o)); }
  } else if (screen === "preparation") {
    const d = await api("progress_view");
    if (d && !stale()) { S.prep = d; renderPreparation(); }
  } else if (screen === "curriculum") {
    const d = await api("curriculum_map");
    if (d && !stale()) { S.map.data = d; renderMap(); }
  } else if (screen === "practice") {
    const d = await api("practice");
    if (d && !stale()) { S.practice = d; drawPractice(); Villains.refresh(); MarkHunter.refresh(); }
  } else if (screen === "genqp") {
    await GenQP.open();
  } else if (screen === "history") {
    const d = await api("history");
    if (d && !stale()) { S.hist.data = d; renderHistory(); }
  } else if (screen === "family") {
    S.famPick = S.famPick || 1000;
    renderFamily(); loadWallet();
    const set = await api("settings"), ats = topupRows(S.wallet || {}).map((r) => r.at);
    const view = await api("topup_view", { ats });
    if (!stale()) { S.fam = { consent: set ? set.consent : null, view: view || null }; renderFamily(); }
  } else if (screen === "credits") {
    renderCredits(); loadWallet();
  } else if (screen === "help") {
    renderHelp();
  } else if (screen === "settings") {
    const d = await api("settings");
    if (d && !stale()) { S.settings = d; renderSettings(); }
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
function planList(d, links = true) {
  const done = d.plan.filter((p) => p.done).length;
  return `<article class="card today-plan">${cardHead("Today's plan", `${done} of ${d.plan.length} done`)}<div class="task-list">` +
    d.plan.map((p) => `<div class="task-item ${p.done ? "is-done" : ""}"><span class="tickbox" aria-label="${p.done ? "Done" : "Not done yet"}">${p.done ? "✓" : ""}</span>` +
      `<div class="grow"><strong class="${p.done ? "done-title" : ""}" title="${esc(p.code)}">${esc(p.title)}</strong><p>${esc(SUBJECT_NAME[p.subject_code] || "")} · ${esc(p.kind)}</p></div>` +
      `${p.done || !links ? "" : `<button class="btn secondary sm" data-start="${startData(p)}">Start</button>`}</div>`).join("") +
    `</div><div class="subject-bar"><span class="subject-fill" style="width:${d.plan.length ? 100 * done / d.plan.length : 0}%;background:var(--status-success-text)"></span></div>` +
    `<p class="subtle">Ticks itself when your progress is updated.</p></article>`;
}
// ------------------------------------------------------------------ 0.40.0 Home
const answersWord = (n) => `${n} new answer${n === 1 ? "" : "s"}`;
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
  if (!d.curriculum || !o) return noCurriculum();
  const missing = d.missing_reports ? `<button class="card notice gap-bottom" data-nav="history"><b>${d.missing_reports}</b> session report${d.missing_reports === 1 ? "" : "s"} missing</button>` : "";
  if (!o.started) {
    const first = creditBanner() + missing + `<article class="card pick-subject"><h2>What are you working on?</h2><p class="subtle">Pick a subject. You can change any time.</p><div class="subject-picks">` +
      Object.entries(SUBJECT_NAME).map(([code, n]) => `<button class="btn secondary" data-subject="${code}">${subjectIcon(code)} ${n}</button>`).join("") + `</div></article>`;
    return first;
  }
  const all = o.lessons, shown = S.homeAll ? all : all.slice(0, 3);
  const carry = all.length
    ? `<article class="card gap-bottom"><div class="eyebrow">Carry on</div>${shown.map((u, i) => lessonRow(u, !i)).join("")}` +
      (all.length > 3 ? `<button class="link-btn" data-act="home-all">${S.homeAll ? "Show less" : `All ${all.length} lessons`}</button>` : "") + `</article>`
    : "";
  // 0.64.0: Today's pick (one thing, with Swap). "Choose a topic" is the Study menu item.
  // 0.64.1: the "Your progress updates by itself after 15 answers" line lives on My progress only.
  // 0.64.3: no calendar of school tests on Home.
  return creditBanner() + missing + carry + Home.pickHtml(o);
}

// ------------------------------------------------------------------ 0.62.0 My progress: four cards, one go-to button
const STEP_WORDS = ["Just started", "Know the facts", "Explain why", "Solve questions", "Handle tricky ones"];
const STEP_HELP = ["too few answers so far to say.", "you can say the facts and rules.", "you can explain it in your own words.",
  "you choose the method and solve questions you have not seen before.", "in a tricky question, you can tell which parts matter and say why."];
const FLAG = { up: ["up", "Moved forward"], revise: ["ck", "Needs revising"], early: ["nt", "Too early to say"], steady: ["st", "Steady"] };
const chip = (f) => `<span class="chip ${FLAG[f][0]}">${FLAG[f][1]}</span>`;
const pvDots = (n) => [1, 2, 3, 4].map((i) => `<span class="d ${i <= n ? "on" : ""}"></span>`).join("");
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
const CHEV = `<svg width="18" height="18" viewBox="0 0 18 18" aria-hidden="true"><path d="M4 7l5 5 5-5" fill="none" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
const ARROW = `<svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path d="M2 6h8M6.5 2.5L10 6l-3.5 3.5" fill="none" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
const BIGARROW = `<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 8h10M9 4l4 4-4 4" fill="none" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/></svg>`;
const dRow = (label, word, n) => `<div class="pv-dr"><span class="lb">${esc(label)}</span><span>${pvDots(n)}</span><span class="w">${word}</span></div>`;
function pvCards(b, all, d) {
  const card = (key, title, headline, preview, body) => {
    const open = S.pCard === key;
    return `<div class="pv-card ${open ? "open" : ""}"><button class="pv-head" data-pcard="${key}" aria-expanded="${open}"><span class="pv-top"><span class="pv-eye">${title}</span>` +
      `<span class="pv-det">Details${CHEV}</span></span><span class="pv-headline">${headline}</span>${preview}</button>` +
      (open ? `<div class="pv-body"><div class="pv-in">${body}</div></div>` : "") + `</div>`;
  };
  // 1 How far I have got
  const bars = `<span class="pv-steps">${b.stages.map((n, i) => `<span class="pv-step"><span class="bar ${n ? "on" : ""}"></span><span class="n">${n}</span><span class="l">${STEP_WORDS[i]}</span></span>`).join("")}</span>`;
  const head1 = b.started ? `You have started ${b.started} of ${b.total} topics.` : "You have not started a topic yet.";
  const sub1 = b.started ? (b.solve ? `You can already solve new questions in ${b.solve} of them.` : "Solving new questions comes after knowing the facts and why.") : "";
  const moved = b.moved ? `<span class="pv-moved">${ARROW}${plural(b.moved, "topic has", "topics have")} moved forward since your last update.</span>` : "";
  const prev1 = `${sub1 ? `<span class="pv-text">${sub1}</span>` : ""}${bars}<span class="pv-note">Topics move from left to right as you learn them. Exam questions can be tricky, so the aim is the last step.</span>${moved}`;
  const tbl = (heads, rows) => `<table class="pv-t"><thead><tr>${heads.map((h) => `<th scope="col">${h}</th>`).join("")}</tr></thead><tbody>${rows}</tbody></table>`;
  const grid = all
    ? tbl(["Subject", "Topics started", "Can solve new questions in", "Since last update"], b.by_subject.map((s) => `<tr><th scope="row">${esc(s.label)}</th><td>${s.started} of ${s.total}</td><td>${s.solve}</td><td>${s.moved ? `<span class="chip up">${plural(s.moved, "topic", "topics")} moved forward</span>` : `<span class="chip st">Steady</span>`}</td></tr>`).join("")) + `<p class="pv-p">Choose a subject above to see each topic.</p>`
    : tbl(["Topic", "Where you are", "Since last update"], b.topics.map((t) => `<tr><th scope="row">${esc(t.title)}</th><td><div style="display:flex;align-items:center">${pvDots(t.step)}<span style="margin-left:6px">${esc(t.word)}</span></div></td><td>${chip(t.flag)}</td></tr>`).join(""));
  const key = `<div class="pv-h" style="margin-top:18px">What each step means</div><div class="pv-key" style="margin-top:6px">${STEP_WORDS.map((w, i) => `<div><b>${w}:</b> ${STEP_HELP[i]}</div>`).join("")}</div>` +
    `<p class="pv-p"><b>Needs revising</b> means a step you reached has started to slip. <b>Too early to say</b> means too few answers so far.</p>`;
  const c1 = card("far", "How far I have got", head1, prev1, grid + key);
  // 2 Topics to revise
  const head2 = b.revise_count ? `${plural(b.revise_count, "topic needs", "topics need")} revising.` : "Nothing needs revising right now.";
  const tag = (r) => all ? ` <small>${esc(r.tag)}</small>` : "";
  const prev2 = b.revise.slice(0, 2).map((r) => `<span class="pv-r"><span class="nm">${esc(r.title)}${tag(r)}</span>${chip(r.flag)}</span>`).join("") +
    `<span class="pv-foot">${b.revise.length > 2 ? `and ${b.revise.length - 2} more` : (b.revise.length ? "" : "When a topic you reached starts to slip, it shows here.")}</span>` +
    (b.next ? `<span style="display:block;margin-top:6px;font-size:14px;line-height:1.45"><b>Best next step:</b> revise ${esc(b.next)}.</span>` : "");
  const body2 = b.revise.map((r) => `<div style="padding:12px 0;border-bottom:1px solid var(--line)"><div style="display:flex;align-items:center;gap:10px"><span class="pv-r nm" style="border:0;padding:0;flex:1;font-size:15px;font-weight:600">${esc(r.title)}${tag(r)}</span>${chip(r.flag)}</div><div class="pv-p" style="margin-top:4px">${esc(r.text)}</div></div>`).join("") || `<p class="pv-p">Nothing to show yet.</p>`;
  const c2 = card("revise", "Topics to revise", head2, prev2, body2 + `<p class="pv-p">Too early to say means too few answers so far.</p>`);
  // 3 Where I lose marks
  const prev3 = b.kinds.slice(0, 3).map((k) => `<span class="pv-r s9"><span class="lb">${esc(k.label)}</span><span class="wd">${k.word}</span></span>`).join("") + `<span class="pv-foot">Based on your recent answers.</span>`;
  const sec = (title, rows, gap) => `<div class="pv-h ${gap ? "gap" : ""}">${title}</div>` + (rows.map((k) => dRow(k.label, k.word, k.n)).join("") || `<p class="pv-p">Not enough answers yet.</p>`);
  const body3 = sec("What goes wrong", b.kinds, false) + sec("In which questions", b.lengths, true) + sec(all ? "In which subjects" : "In which topics", b.where, true) +
    `<p class="pv-p">The dots show how often it happens. They are not marks. Based on your recent answers.</p>`;
  const c3 = card("marks", "Where I lose marks", esc(b.slip_head || "Not enough answers yet to see a pattern."), prev3, body3);
  // 4 My activity
  const a = b.act;
  const head4 = a.days ? `You studied on ${plural(a.days, "day", "days")} in the last four weeks.` : "You have not studied in the last four weeks.";
  const rows4 = [["Study", plural(a.answers, "answer", "answers")], ["Villain battles", `${a.villains} tried · ${a.caught} caught`],
    ["Mark Hunter rounds", a.rounds ? `${a.rounds} played · ${a.won} won` : "none counted yet"], ["Practice papers", `${a.papers} done`]];
  const prev4 = rows4.map((r, i) => `<span class="pv-r s9 ${i === 3 ? "last" : ""}"><span class="lb b">${r[0]}</span><span style="font-size:14px">${r[1]}</span></span>`).join("") +
    (a.last ? `<span class="pv-note" style="margin-top:12px">Last studied ${a.last}.</span>` : "");
  const mx = Math.max(1, ...a.weeks.map((w) => w.answers)), n = a.weeks.length;
  const wk = (i) => i === n - 1 ? "This week" : `${n - 1 - i} ${n - 1 - i === 1 ? "week" : "weeks"} ago`;
  const body4 = `<div class="pv-h" style="margin-bottom:10px">Study answers each week</div><div class="pv-weeks">${a.weeks.map((w) => `<div><b>${w.answers}</b><i style="height:${Math.max(3, Math.round(110 * w.answers / mx))}px"></i></div>`).join("")}</div>` +
    `<div class="pv-wl">${a.weeks.map((w, i) => `<div>${wk(i)}<br>${plural(w.days, "day", "days")}</div>`).join("")}</div>` +
    `<div style="margin-top:24px;padding-top:18px;border-top:1px solid var(--line)"><div class="pv-h">Games and papers</div><p class="pv-p" style="margin:4px 0 0">These are kept apart from the steps above. They do not change where you are. Mark Hunter rounds are counted from this version on.</p>` +
    `<div class="pv-tiles"><div><div class="big">${a.caught} of ${a.villains}</div><div class="t1">Villains caught</div><div class="t2">Battles that spot common exam traps</div></div>` +
    `<div><div class="big">${esc(d.rank || "None yet")}</div><div class="t1">Hunter rank</div><div class="t2">Grows as you win battles and rounds</div></div>` +
    `<div><div class="big">${a.won}</div><div class="t1">Mark Hunter rounds won</div><div class="t2">Judging answers like an examiner</div></div>` +
    `<div><div class="big">${a.papers}</div><div class="t1">Practice papers done</div><div class="t2">Full papers made for you</div></div></div></div>`;
  const c4 = card("activity", "My activity", head4, prev4, body4);
  return `<div class="pv-grid ${S.pCard ? "has-open" : ""}">${c1}${c2}${c3}${c4}</div>`;
}
function renderPreparation() {
  const d = S.prep, head = `<h1>My progress</h1><p class="sub">A look at how you are getting on.</p>`;
  const wrap = (x) => put(`<div class="pv">${x}</div>`);
  if (!d || !d.has) return wrap(head + `<div class="pv-card" style="margin-top:24px"><div class="pv-head" style="cursor:default">` + (d && d.lesson && d.update && d.update.answers
    ? `<span class="pv-headline">${plural(d.update.answers, "answer is", "answers are")} waiting to be checked.</span><span class="pv-text">Your tutor marks them, then your progress appears here. Uses a little credit.</span><button class="pv-upd" data-act="update-progress">Update now</button>`
    : `<span class="pv-headline">Nothing to show yet.</span><span class="pv-text">Study a topic and your progress will appear here.</span>`) + `</div></div>`);
  const code = d.order.includes(S.pSubject) ? S.pSubject : "all", b = d.blocks[code];
  const tabs = `<div class="pv-tabs" role="group" aria-label="Subject">${d.order.map((k) => `<button data-psubject="${k}" aria-pressed="${k === code}">${esc(d.names[k])}</button>`).join("")}</div>`;
  const u = d.update || { answers: 0, auto: 0 };
  const foot = d.lesson ? `<div class="pv-update"><div class="l"><span>${u.auto ? `Your progress updates by itself after ${u.auto} answers · ${u.answers} so far` : `${u.answers} new answers so far`}</span>` +
    (u.auto ? `<span class="pv-bar" aria-hidden="true"><i style="width:${Math.min(100, 100 * u.answers / u.auto).toFixed(0)}%"></i></span>` : "") +
    `</div><button class="pv-upd" data-act="update-progress" title="Your tutor marks your new answers, then your steps are worked out. Uses a little credit.">Update now</button></div>` : "";
  const goBtn = b.go && d.lesson ? `<button class="pv-go" data-start="${esc(JSON.stringify({ subject: b.go.subject, lo_id: b.go.lo_id, session_type: b.go.session_type }))}">${esc(b.go.label)}${BIGARROW}</button>` : "";
  wrap(head + tabs + pvCards(b, code === "all", d) + foot + goBtn);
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
  const head = `<div class="home-head"><h1>Study</h1><input class="input-control" type="search" id="mapSearch" data-search="map" placeholder="Search a topic" value="${esc(m.query)}" aria-label="Search topics"></div>`;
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

// ------------------------------------------------------------------ Power Up (0.42.0): the mistakes, and cracking them
// S.pu: which page of Power Up is on show (the next session, everything to pick from, one kind, or one record)
const puSubject = () => (S.pu.subject ? S.practice.items.filter((i) => i.subject_code === S.pu.subject) : S.practice.items);
const puKind = (key) => S.practice.meter.find((k) => k.key === key);
const puChip = (i) => (i.came_back ? chipS("One more round", "learning") : chipS(i.stage_word, { cracked: "mastered", nearly: "mastered", training: "provisional", checked: "learning" }[i.stage] || ""));
const puGo = (i, cls = "secondary sm") => (!i.button ? "" : `<button class="btn ${cls}" data-power="${i.id}">${esc(i.button)}</button>`);
const puStrip = (steps, now) => `<ol class="pu-strip">${steps.map((n, k) => `<li class="${k < now || now === steps.length - 1 ? "done" : k === now ? "now" : ""}" ${k === now ? 'aria-current="step"' : ""}>${esc(n)}${k === now && k < steps.length - 1 ? " (now)" : ""}</li>`).join("")}</ol>`;
const puBack = (text = "Power Up") => `<button class="link-btn pu-back" data-pu-back>← ${esc(text)}</button>`;
const puRow = (i) => `<article class="card gap-bottom line-card"><div class="grow"><strong>${esc(i.text)}</strong><span class="subtle block">${puChip(i)} ${esc(i.subject_name)}` +
  `${i.times > 1 ? ` · seen ${i.times} times` : ""}${i.last ? ` · last ${esc(i.last)}` : ""}</span></div><button class="link-btn" data-pu-record="${i.id}">My record</button>${puGo(i)}</article>`;
// 0.44.0: the next session first, filled by what matters most; picking for yourself is one press away
const puBar = (bar) => (bar ? `<span class="pu-bar" aria-hidden="true">${Array.from({ length: 10 }, (_, n) => `<i class="${n < bar ? "on" : ""}"></i>`).join("")}</span>` : `<span class="pu-bar none" aria-hidden="true"></span>`);
const puMeter = (meter) => `<article class="card pu-meter"><div class="eyebrow">Your progress</div>` + meter.map((k) =>
  `<div class="pu-vital"><div><span><strong>${esc(k.name)}</strong> <span class="subtle">${esc(k.scope)}</span></span><span class="subtle">${esc(k.word)}</span></div>${puBar(k.bar)}</div>`).join("") +
  `<p class="subtle">Shows only what has been checked. It is not a mark.</p></article>`;
const puPart = (p) => `<li><span class="pu-subject">${esc(p.subject_name)}</span><span class="grow"><strong>${esc(p.text)}</strong><span class="subtle block">${esc(p.next)}</span></span>` +
  `<span class="subtle">${p.questions} questions · ${p.minutes} min</span></li>`;
const PU_WHY = {
  unchecked: ["We have not checked you yet", () => "There are too few answers to find what needs work. This does not mean there is nothing to work on.", "curriculum", "Go to Study"],
  waiting: ["Nothing is due yet", (r) => `What is open is waiting for a check-back${r.date ? `. The next one is on ${r.date}` : ""}. Asking sooner would not show that it has stayed.`, "manage", "Manage on my own"],
  clear: ["No open mistakes", () => "Nothing found so far is waiting. This covers only what has been checked.", "curriculum", "Go to Study"],
};
function puPlanCard(d) {
  if (!d.plan.length) {
    const [title, words, to, label] = PU_WHY[(d.reason || { key: "unchecked" }).key];
    return `<article class="card pu-next"><div class="eyebrow">No session right now</div><h2>${esc(title)}</h2><p>${esc(words(d.reason || {}))}</p>` +
      `<button class="btn lg" ${to === "manage" ? "data-pu-manage" : `data-nav="${to}"`}>${label}</button></article>`;
  }
  const main = d.plan.filter((p) => p.kind === "misconception"), rest = d.plan.filter((p) => p.kind !== "misconception");
  const group = (title, note, parts) => (parts.length ? `<div class="pu-group"><strong>${title}</strong><span class="subtle">${note}</span></div><ul class="pu-parts">${parts.map(puPart).join("")}</ul>` : "");
  return `<article class="card pu-next"><div class="eyebrow">Session plan ${d.number} for today</div><h2>About ${d.minutes} minutes · about ${d.questions} questions</h2>` +
    group("First: mix-ups", "What matters most", main) +
    group(main.length ? "Then: a little of the rest" : "What matters most now", "More comes in later sessions", rest) +
    `<div class="pu-start"><button class="btn lg" data-pu-start>Get started</button><span class="subtle">Can't finish? Don't worry. The rest comes next session. Long gaps make it harder to keep.</span></div></article>`;
}
function puHome() {
  const d = S.practice;
  return `<div class="home-head"><div><h1>Power Up</h1><p class="page-desc">Your next session. Take as many as you like.</p></div>` +
    `<button class="link-btn" data-pu-manage>Manage on my own</button></div><div class="pu-layout">${puMeter(d.meter)}${puPlanCard(d)}</div><div class="pu-games"><div id="vl-slot">${Villains.cardHtml()}</div><div id="mh-slot">${MarkHunter.cardHtml()}</div></div><section id="vl-coll">${Villains.collHtml()}</section>`;
}
function puManage() {
  const d = S.practice;
  const card = (k) => `<button class="card pu-kind" data-pu-kind="${k.key}"><strong>${esc(k.name)}</strong><span class="subtle">${esc(k.scope)}</span><span class="pu-word">${esc(k.word)}</span>${puBar(k.bar)}</button>`;
  const tabs = `<div class="tab-group gap-bottom" role="tablist">${SUBJECT_TABS.map(([c, n]) => `<button class="tab-btn ${S.pu.subject === c ? "active" : ""}" role="tab" aria-selected="${S.pu.subject === c}" data-practice-subject="${c}">${n}</button>`).join("")}</div>`;
  const mine = puSubject(), open = mine.filter((i) => i.stage !== "cracked"), done = mine.filter((i) => i.stage === "cracked");
  return puBack() + `<div class="home-head"><div><h1>Manage on my own</h1><p class="page-desc">Listed by what matters most.</p></div></div>` +
    `<div class="pu-grid gap-bottom">${d.meter.map(card).join("")}</div>` + tabs +
    (open.map(puRow).join("") || `<p class="subtle">Nothing open here.</p>`) +
    (done.length ? `<div class="eyebrow">Cracked (${done.length})</div>${done.map(puRow).join("")}` : "");
}
function puKindPage() {
  const k = puKind(S.pu.kind);
  const tabs = `<div class="tab-group gap-bottom" role="tablist">${SUBJECT_TABS.map(([c, n]) => `<button class="tab-btn ${S.pu.subject === c ? "active" : ""}" role="tab" aria-selected="${S.pu.subject === c}" data-practice-subject="${c}">${n}</button>`).join("")}</div>`;
  const mine = puSubject().filter((i) => i.kind === S.pu.kind);
  const open = mine.filter((i) => i.stage !== "cracked"), done = mine.filter((i) => i.stage === "cracked");
  return puBack("Back") + `<div class="home-head"><div><h1>${esc(k.name)}</h1><p class="page-desc">${esc(k.line)}.</p></div></div>` + tabs +
    (open.map(puRow).join("") || `<p class="subtle">Nothing open here.</p>`) +
    (done.length ? `<div class="eyebrow">Cracked (${done.length})</div>${done.map(puRow).join("")}` : "");
}
function puRecord(i) {
  const d = S.practice;
  const showed = i.question || i.answer ? `<article class="card gap-bottom"><div class="eyebrow">Where it showed</div>${i.question ? `<p>${esc(i.question)}</p>` : ""}${i.answer ? `<p class="subtle">You wrote: ${esc(i.answer)}</p>` : ""}</article>` : "";
  const history = i.history.map((h) => `<li><strong>${esc(h.when)}</strong><span>${esc(h.text)}${h.detail ? ` <span class="subtle">· ${esc(h.detail)}</span>` : ""}</span></li>`).join("");
  return puBack("Back") + `<div class="home-head"><div><h1>My record</h1><p class="page-desc">${esc(i.text)} · ${esc(i.subject_name)}</p></div></div>` +
    `<article class="card gap-bottom"><div class="eyebrow">Where you are</div>${puStrip(d.stages, i.stage_no)}</article>` +
    `<article class="card gap-bottom line-card"><div class="grow"><div class="eyebrow">What happens next</div><strong>${esc(i.next)}</strong>` +
    `${i.came_back ? `<span class="subtle block">It popped up again, so this is one more round.</span>` : ""}</div>${puGo(i, "")}</article>` +
    showed + `<article class="card"><div class="eyebrow">History</div><ol class="pu-history">${history}</ol></article>`;
}
function drawPractice() {
  const record = S.pu.record && S.practice.items.find((i) => i.id === S.pu.record);
  const page = S.pu.kind && puKind(S.pu.kind) ? puKindPage : S.pu.page === "manage" ? puManage : puHome;
  put(record ? puRecord(record) : page());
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
    `${chat}` +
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
      `</div>${on ? recap(s) : ""}</div>`;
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
function papersCard(rows) {
  const day = (at) => new Date(at * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" });
  const body = rows.map((r) => `<tr><td><b>${esc(r.name)}</b></td><td>${day(r.at)}</td><td>${r.score} out of ${r.total}</td><td>${r.minutes} minutes</td></tr>`).join("");
  return `<article class="card gap-top" id="family-papers">${cardHead("Practice papers", "Full papers from Practice papers. Marked by the app: practice marks, not Cambridge marks. They can be wrong.")}` +
    table(["Paper", "Date", "Score", "Time taken"], body, "No practice paper finished yet.") + `</article>`;
}
// 0.65.0: For parents is credits and account. No progress here (that is My progress), nothing links into a lesson.
const rupees = (paise) => "₹" + credits(paise);
// Oldest credit is spent first, so each top-up shows what was taken from its own credit. The server works this out from the whole
// ledger. From an older server only the latest lines are known, and credit before the oldest line is counted as carried over.
function topupRows(w) {
  // 0.65.0: the server sends every top-up with what is spent of it; an older server does not, so the latest lines are used
  if (Array.isArray(w.topups)) return w.topups.map((t) => ({ at: t.at, paise: t.amount, used: t.used }));
  const every = (w.recent || []).slice().sort((a, b) => a.at - b.at);
  const lots = [], carry = (w.balance_paise || 0) - every.reduce((a, r) => a + (r.amount || 0), 0);
  if (carry > 0) lots.push({ kind: "carry", paise: carry, used: 0 });
  for (const r of every) {
    if (r.amount > 0) lots.push({ at: r.at, kind: r.kind, paise: r.amount, used: 0 });
    else if (r.amount < 0) {
      let need = -r.amount;
      for (const l of lots) { const take = Math.min(need, l.paise - l.used); l.used += take; need -= take; if (!need) break; }
    }
  }
  return lots.filter((l) => l.kind === "topup").reverse();
}
const FAM_AMOUNTS = [50000, 100000, 200000, 300000];
function renderFamily() {
  const kid = esc((S.shell || {}).name || "your child");
  const w = S.wallet || {}, f = S.fam || {}, v = f.view || null, sh = S.shell || {};
  const level = sh.tutor_level || "lite", show = sh.show_level !== false;
  const day = (at) => new Date(at * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
  const idle = v && v.idle_days !== null && v.idle_days >= 5
    ? `<div class="card gap-bottom" role="status"><b>No study for ${v.idle_days} days.</b> Your credit is safe and does not expire.</div>` : "";
  let credit;
  if (w.state === "off") credit = `<div class="card empty">This computer is not linked to an account.</div>`;
  else if (w.state === "error") credit = `<div class="card empty">${esc(w.message)}<button class="btn secondary" data-act="wallet">Try again</button></div>`;
  else if (w.state !== "ok") credit = `<div class="card empty">Checking your credits…</div>`;
  else {
    const amounts = (w.amounts && w.amounts.length ? w.amounts : FAM_AMOUNTS);
    const pick = amounts.includes(S.famPick) ? S.famPick : amounts[Math.min(1, amounts.length - 1)];
    credit = `<article class="card"><div class="row">${cardHead("Credit", "", isLow(w) ? chipS("Low balance", "warning") : "")}</div>` +
      `<div class="fam-balance">${rupees(w.balance_paise)}</div><p class="subtle">${w.blocked ? "This account is paused." :
        isLow(w) ? `Under ₹50, so ${kid}'s menu asks them to tell a parent. Credit never expires.` : "Credit never expires."}</p>` +
      (w.held_paise ? `<p class="subtle">${rupees(w.held_paise)} more is kept aside for a practice paper that isn't finished.</p>` : "") +
      `<div class="filter-bar">${amounts.map((a) => `<button class="tab-btn ${a === pick ? "active" : ""}" data-fam-amt="${a}" aria-pressed="${a === pick}">${rupees(a).replace(".00", "")}</button>`).join("")}</div>` +
      `<div class="row wrap"><button class="btn" data-act="topup-amt" data-v="${pick}" ${w.topup ? "" : "disabled"}>Recharge ${rupees(pick).replace(".00", "")}</button>` +
      `<span class="subtle">${w.topup ? "Pay with UPI." : "Top-ups are not switched on just now."}</span></div></article>`;
  }
  const level_card = `<article class="card">${cardHead("AI tutor level")}<div class="seg" role="group" aria-label="Tutor level">` +
    TIERS.map(([id, n]) => `<button type="button" data-level="${id}" aria-pressed="${id === level}">${n}</button>`).join("") + `</div>` +
    `<p class="subtle">${{ lite: "The lightest tutor. Uses credit slowest.", standard: "In between. Uses credit at a middle rate.", premium: "The strongest tutor. Uses credit fastest." }[level]}</p>` +
    `<label class="toggle-card"><span><strong>Show the AI tutor level in ${kid}'s menu</strong><small>${show ? `${kid} can change the level from the menu.` : `${kid} cannot change the level. It stays on ` + esc(tierName(level)) + "."}</small></span>` +
    `<input type="checkbox" id="famShowLevel" ${show ? "checked" : ""}></label></article>`;
  const rows = topupRows(w), nowT = v ? v.topics_now : null;
  const body = rows.map((r, i) => {
    const key = String(r.at), left = r.paise - r.used, whole = left <= 0;
    const then = v ? v.topics_then[key] : null;
    const next = rows[i - 1] ? (v ? v.topics_then[String(rows[i - 1].at)] : null) : nowT;      // rows run newest first
    const topics = then === null || then === undefined || next === null || next === undefined ? `<b>–</b><div class="subtle">not recorded then</div>`
      : `<b>${then} → ${next}</b>${i === 0 ? `<div class="subtle">so far</div>` : ""}`;
    return `<tr><th scope="row"><b>${day(r.at)}</b><div class="subtle">${rupees(r.paise).replace(".00", "")}</div></th>` +
      `<td>${rupees(r.used).replace(".00", "")} used${whole ? "" : `<div class="usebar"><i style="width:${Math.round(100 * r.used / r.paise)}%"></i></div><div class="subtle">${rupees(left).replace(".00", "")} left</div>`}</td>` +
      `<td><b>${v ? v.answers[key] : "…"}</b></td><td>${topics}</td></tr>`;
  }).join("");
  const bought = `<article class="card">${cardHead("What your credit bought", "Each top-up, newest first. Oldest credit is spent first.")}` +
    table(["Top-up", "Credit used", "Answers practised", "Topics they can use"], body, w.state === "ok" ? "No top-up in the latest records yet." : "Waiting for your credits.") +
    `<p class="subtle">Topics they can use: topics where ${kid} can use what they know, before the top-up and now. A top-up made before this version shows “not recorded then”. </p>` +
    `<div class="row wrap"><button class="btn secondary sm" data-nav="credits">See every charge</button><button class="btn secondary sm" data-nav="history">Session history</button></div></article>`;
  const links = `<button class="link-btn" data-setting="privacy">Privacy notice</button><button class="link-btn" data-setting="terms">Terms</button>`;
  // On the website, consent is given once; managing it sits quietly behind the parent's own sign-in.
  const account = ON_WEB ? `<article class="card">${cardHead("Account")}<div class="row wrap">${links}</div>` +
    `<div class="row wrap gap-top"><button class="link-btn" data-setting="web_account">Parent account settings</button>` +
    `<button class="link-btn" data-setting="web_signout">Sign out</button></div></article>` :
    `<article class="card">${cardHead("Account")}` +
    `<p>${f.consent ? `Consent given for <b>${esc(f.consent)}</b>.` : "No consent yet. A parent or guardian signs in with Google."}</p>` +
    `<p class="subtle">Computers linked (up to 3), the parent sign-in and removing a computer are in the account window.</p>` +
    `<div class="row wrap"><button class="btn secondary sm" data-setting="account">Computers and sign-in… ↗</button></div>` +
    `<div class="row wrap gap-top"><button class="link-btn" data-setting="privacy">Privacy notice</button><button class="link-btn" data-setting="terms">Terms</button>` +
    `<button class="link-btn" data-setting="account">Take back consent…</button></div></article>`;
  put(header("Credits and account", "For parents", "Credit, tutor level and account.") + idle +
    `<div class="grid two-col">${credit}${level_card}</div><div class="grid two-col gap-top">${bought}${account}</div>`);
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
    `<div class="focus-card"><div class="eyebrow">Credit tip</div><h3>Make each session count</h3><p>Focus on one objective at a time.</p><button class="btn" data-nav="practice">Open Power Up →</button></div></div>` +
    `<article class="card gap-top">${cardHead("Usage history", "Latest first")}<div class="filter-bar">${chip("month", "This month")}${chip("last", "Last month")}${chip("30", "Last 30 days")}${chip("all", "All")}<span class="grow"></span>${date("from", "From", range.from)}${date("to", "To", range.to)}</div>` +
    table(["Activity", "AI tutor", "Date", `<span class="num block">Credits</span>`], body, "No sessions in these dates.") +
    (all.length > 10 ? `<button class="btn secondary sm gap-top" data-act="ledger">${S.ledgerAll ? "Show less" : "Show more"}</button>` : "") +
    (short ? `<p class="subtle">The list goes back to ${new Date(every[every.length - 1].at * 1000).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" })}.</p>` : "") + `</article>`);
  Explore.months(every);
}

// ------------------------------------------------------------------ settings
const toggle = (id, title, note, on) => `<label class="toggle-card"><span><strong>${title}</strong>${note ? `<small>${note}</small>` : ""}</span><input type="checkbox" id="${id}" ${on ? "checked" : ""}></label>`;
const ON_WEB = !!window.CAMJR_WEB;      // the website sets this; the Windows app does not
const action = (name, text, cls = "secondary") => `<button class="btn ${cls} sm" data-setting="${name}">${text}</button>`;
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
  const list = (n) => `<ul>${n.notes.map((t) => `<li>${brandName(esc(t))}</li>`).join("")}</ul>`;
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
    `<div id="updateBox">${updateBox()}</div>${ON_WEB ? "" : action("updates", "Check for updates", "")}${newsPart(d)}</article>` +
    `<article class="card">${cardHead("Profile and display")}<div class="form-grid"><div class="field"><label for="pName">Display name</label><input class="input-control" id="pName" value="${esc(d.name)}" placeholder="No full legal name needed"></div>` +
    `<div class="field"><label for="pFont">Text size (pt)</label><input class="input-control" id="pFont" type="number" min="9" max="22" value="${d.font_size}"></div>` +
    `<div class="field"><label for="pDate">Date format</label><select class="input-control" id="pDate">${d.date_formats.map((f) => `<option value="${esc(f.value)}" ${f.value === d.date_format ? "selected" : ""}>${f.label}</option>`).join("")}</select></div></div>` +
    `<div class="modal-actions"><button class="btn" data-act="profile-save">Apply</button></div></article>` +
    (ON_WEB ? `<article class="card">${cardHead("Your data")}<p>Your lessons and progress are kept safely for you. A parent can see and manage them.</p></article>` :
    `<article class="card">${cardHead("Data", d.demo ? "Using DEMO data (separate files; invented content)." : "Using real student data.")}<div class="folder-box">${esc(d.data_folder)}</div>` +
    `<div class="row wrap">${action("data_folder", "Open data folder")}${action("change_folder", "Change data folder…")}${action("integrity", "Check data integrity")}${action("switch_data", "Switch real / demo data")}${action("reset_demo", "Reset demo data")}</div></article>` +
    `<article class="card">${cardHead("Consent")}<p>${d.consent ? `Consent given for <b>${esc(d.consent)}</b>.` : "No consent yet. A parent or guardian signs in with Google under Account."}</p>${action("account", "Account… ↗")}</article>`) +
    toolsCard(d) +
    `<article class="card">${cardHead("Revision planner")}<div class="task-list">${toggle("plOn", "Show a weekly plan in My progress that mixes new objectives with due revision", "", d.planner)}` +
    `<div class="field"><label for="plN">Sessions per study day</label><input class="input-control" id="plN" type="number" min="1" max="4" value="${d.per_day}"></div></div>` +
    `<p class="subtle">Revision checks are placed on the day they fall due; the rest is filled from the recommended next objectives.</p><div class="modal-actions"><button class="btn" data-act="planner-save">Save</button></div></article>` +
    (ON_WEB ? "" : `<article class="card">${cardHead("Diagnostics and deletion")}<div class="row wrap">${action("log_folder", "Open log folder")}${action("export_logs", "Export logs…")}</div>` +
    `<div class="danger-zone"><span class="subtle">Removes every learning record on this computer.</span>${action("delete_all", "Delete all student data…", "danger")}</div></article>`) + `</div>` +
    `<div class="settings-footer"><button class="link-btn" data-setting="privacy">Privacy</button> · <button class="link-btn" data-setting="tutor_note">About the AI tutor and disclaimer</button>` +
    `${d.support || d.more ? ` · <button class="link-btn" data-act="sharing">${d.support ? "Support tools" : "More settings"}</button>` : ""}</div>`);
}

// ------------------------------------------------------------------ help (0.38.0)
const helpCard = (title, body, video = "") => `<article class="card help-card">${cardHead(title)}<p class="subtle">${body}</p>` +
  (video ? `<div class="modal-actions"><button class="btn" data-video="${video}">▶ Play</button></div>` : "") + `</article>`;
function renderHelp() {
  put(header("Help", "How can we help?", "Short answers for students and parents.") + `<div class="grid two-col">` +
    helpCard("Student video", "A short tour of your tutor. You can pause or skip it.", "student") +
    helpCard("Parent video", "What your child gets, what you can see and what it costs.", "parent") +
    helpCard("How a lesson works", "Read the question and answer in your own words or with maths. Press <b>Hint</b> for a small clue, <b>I'm stuck</b> to say what you are stuck with and be shown, or <b>New question</b> for a different one. <b>Exit</b> saves your work, and you can carry on later. Your new answers are counted by themselves, or when you press <b>Update now</b>. See how you are doing in <b>My progress</b>.") +
    helpCard("For parents", (ON_WEB ? "You set CamJr up once by signing in with Google. Parent account settings are on the For parents page." : "You set CamJr up once by signing in with Google. You can link up to 3 computers for a child, remove them, and take your consent back under Settings, Account.") + " <b>For parents</b> is where you add credit, choose the tutor level and see what each top-up bought.") +
    helpCard("Credits and payments", "Lessons use credit. A stronger tutor uses more for each answer. Credits never expire and cannot be cashed out.") +
    helpCard("Privacy and complaints", "Write to privacy@edtonic.com.") + `</div>`);
}


// ------------------------------------------------------------------ Top up (0.66.0): the payment window, as a page in the app
// Steps: choose an amount, scan the code and wait, then a receipt (or "this code has expired"). The window asks the app every
// 5 seconds; the app asks the server on the side, so nothing here ever freezes.
const Topup = (() => {
  const POLL = 5000, LOW = 300;
  let st = null, poll = null, clock = null;
  const plain = (p) => rupees(p).replace(".00", "");
  const root = () => document.querySelector(".tp-backdrop");
  const stop = () => { clearInterval(poll); clearInterval(clock); poll = clock = null; };
  function shell(body, step) {
    let m = root();
    if (!m) { m = document.createElement("div"); m.className = "modal-backdrop tp-backdrop"; document.body.appendChild(m); }
    m.innerHTML = `<div class="modal-card tp-card" role="dialog" aria-modal="true" aria-labelledby="tpTitle">` +
      `<button class="icon-btn tp-x" data-act="tp-done" aria-label="Close" title="Close">×</button>${body}</div>`;
    const f = m.querySelector("[autofocus]"); if (f) f.focus({ preventScroll: true });
    return m;
  }
  function choose(note) {
    const i = st.info, amts = i.amounts.map((a) => `<button class="tp-amt ${a === st.amount ? "on" : ""}" data-act="tp-pick" data-v="${a}" aria-pressed="${a === st.amount}">${esc(plain(a))}</button>`).join("");
    const bad = st.amount < i.min_paise || st.amount > i.max_paise;
    shell(`<div class="eyebrow">Top up</div><h2 id="tpTitle">Add credit</h2>` +
      `<p class="tp-sub">Account <strong>${esc(i.account)}</strong> · Balance <strong>${esc(rupees(i.balance_paise))}</strong></p>` +
      `<div class="tp-label">Choose an amount</div><div class="tp-amts">${amts}</div>` +
      `<label class="tp-other"><span>Or type another amount</span><span class="tp-inp"><b>₹</b><input id="tpOther" type="number" inputmode="numeric" min="${i.min_paise / 100}" max="${i.max_paise / 100}" step="100" value="${st.amount / 100}"></span></label>` +
      `<p class="tp-hint">From ${esc(plain(i.min_paise))} to ${esc(plain(i.max_paise))}</p>` +
      `<div class="tp-after">Balance after: <strong>${esc(rupees(i.balance_paise + st.amount))}</strong></div>` +
      (note ? `<p class="tp-note" role="alert">${esc(note)}</p>` : "") +
      `<button class="btn lg tp-main" data-act="tp-pay" ${bad ? "disabled" : ""} autofocus>Pay ${esc(plain(st.amount))} with UPI</button>` +
      `<p class="tp-foot">Use GPay, PhonePe, Paytm or BHIM. The full amount is added to your credit.</p>`);
    const o = $("#tpOther");
    o.addEventListener("input", () => { const v = Math.round(Number(o.value) * 100); if (v > 0) { st.amount = v; st.typed = true; const ok = v >= i.min_paise && v <= i.max_paise; const b = $(".tp-main"); b.disabled = !ok; b.textContent = `Pay ${plain(v)} with UPI`; $(".tp-after strong").textContent = rupees(i.balance_paise + v); document.querySelectorAll(".tp-amt").forEach((x) => { x.classList.toggle("on", Number(x.dataset.v) === v); x.setAttribute("aria-pressed", Number(x.dataset.v) === v); }); } });
    o.addEventListener("keydown", (e) => { if (e.key === "Enter" && !$(".tp-main").disabled) pay(); });
  }
  function clockText() { const l = Math.max(st.left, 0), m = Math.floor(l / 60), s = l % 60; return `${m}:${String(s).padStart(2, "0")} left`; }
  function waiting() {
    const L = st.link, amt = rupees(L.amount_paise);
    const how = L.upi
      ? `<ol class="tp-steps"><li><span>1</span>Open GPay, PhonePe, Paytm or BHIM on your phone</li><li><span>2</span>Choose <strong>Scan any QR code</strong></li><li><span>3</span>Pay <strong>${esc(amt)}</strong></li></ol>`
      : `<p class="tp-sub">Pay <strong>${esc(amt)}</strong>: scan this code with your phone's camera, or choose <strong>Open the payment page</strong>. It shows a UPI QR code for GPay, PhonePe, Paytm or BHIM.</p>`;
    shell(`<button class="link-btn tp-back" data-act="tp-back">← Change amount</button><h2 id="tpTitle">Pay ${esc(plain(L.amount_paise))}</h2><p class="tp-sub">Scan with any UPI app</p>` +
      `<div class="tp-qr">${L.qr ? `<img alt="QR code to pay ${esc(amt)}" src="${L.qr}">` : `<p class="tp-sub">The code could not be drawn here. Use the payment page.</p>`}</div>${how}` +
      `<div class="tp-status" aria-live="polite"><span class="tp-dot"></span><strong>Waiting for your payment</strong><span class="tp-clock" id="tpClock">${clockText()}</span></div>` +
      `<p class="tp-note" id="tpNote" hidden></p>` +
      `<button class="btn lg tp-main" data-act="tp-check" autofocus>I've paid, check now</button>` +
      (L.url ? `<button class="link-btn tp-page" data-act="tp-page">Can't scan? Open the payment page</button>` : "") +
      `<p class="tp-foot">Payments are processed by Razorpay. Your credit is added once, and only after the payment arrives.</p>`);
  }
  function say(t) { const n = $("#tpNote"); if (n) { n.textContent = t || ""; n.hidden = !t; } }
  function expired() {
    stop();
    shell(`<h2 id="tpTitle">This code has expired</h2><p class="tp-sub">Codes work for one hour. Nothing was charged. If you paid a moment ago, your balance updates by itself once the payment arrives. Choose an amount to get a new code.</p>` +
      `<button class="btn lg tp-main" data-act="tp-back" autofocus>Make a new code</button>`);
    loadWallet();
  }
  function paid(r) {
    stop();
    const amt = Number(r.amount_paise || st.link.amount_paise), when = r.paid_at ? new Date(r.paid_at * 1000) : new Date();
    const date = when.toLocaleString("en-IN", { day: "numeric", month: "short", year: "numeric", hour: "numeric", minute: "2-digit", hour12: true });
    const rows = [["Paid with", "UPI"], ["Amount", rupees(amt)], ["Reference", r.payment_id || st.link.id], ["Date and time", date], ["Account", st.info.account]]
      .map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join("");
    shell(`<div class="tp-tick" aria-hidden="true">✓</div><h2 id="tpTitle" class="tp-center">${esc(plain(amt))} added</h2>` +
      `<p class="tp-sub tp-center">Your new balance is <strong>${esc(rupees(r.balance_paise))}</strong></p><dl class="tp-receipt">${rows}</dl>` +
      `<button class="btn lg tp-main" data-act="tp-done" autofocus>Done</button><button class="link-btn tp-page" data-act="tp-back">Add more credit</button>`);
    loadWallet();
  }
  async function tick() {
    if (!st || !st.link) return;
    const r = await api("topup_check", { topup_id: st.link.id });
    if (!st || !st.link || !r) return;
    if (r.status === "paid") paid(r);
    else if (r.status === "expired" || r.status === "cancelled") expired();
    else if (r.error) say(`Could not check yet (${r.error}). Trying again...`);
    else if (st.manual && !r.pending) { say("Not received yet. Banks can take a minute, so we keep checking. Please don't pay twice."); st.manual = false; }
    else if (!st.manual && $("#tpNote") && !$("#tpNote").hidden && !r.error) say("");
  }
  async function pay() {
    const b = $(".tp-main"); if (b) b.disabled = true;
    const link = await api("topup_start", { amount_paise: st.amount });
    if (!link) { if (b) b.disabled = false; return; }
    st.link = link; st.left = link.seconds || 3600; st.manual = false; st.ticks = 0;
    waiting(); stop();
    poll = setInterval(() => { st.ticks++; if (st.ticks > 720) expired(); else tick(); }, POLL);
    clock = setInterval(() => {
      st.left--; const c = $("#tpClock");
      if (c) { c.textContent = clockText(); c.classList.toggle("low", st.left <= LOW); }
      if (st.left <= 0) expired();
    }, 1000);
    tick();
  }
  async function open(amount) {
    const info = await api("topup_info");
    if (!info) return false;
    closeModal(); stop();
    st = { info, amount: amount || info.amounts[0] || Math.max(info.min_paise, 10000), link: null, manual: false };
    if (amount && amount >= info.min_paise && amount <= info.max_paise) { choose(); await pay(); } else choose();
    return true;
  }
  function pick(v) { st.amount = v; choose(); }
  function back() { stop(); st.link = null; choose(); }
  function checkNow() { st.manual = true; say("Checking..."); tick(); }
  function close() { stop(); const m = root(); if (m) m.remove(); st = null; loadWallet(); }
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && root()) close(); });
  return { open, pick, pay, back, checkNow, close };
})();

// ------------------------------------------------------------------ clicks and typing
document.addEventListener("click", async (e) => {
  const t = e.target.closest("[data-nav],[data-act],[data-start],[data-power],[data-pu-kind],[data-pu-record],[data-pu-back],[data-pu-manage],[data-pu-start],[data-preview],[data-modal-type],[data-subject],[data-map-subject],[data-practice-subject],[data-legacy],[data-menu],[data-setting],[data-route],[data-rhythm],[data-psubject],[data-pcard],[data-map-unit],[data-map-view],[data-more],[data-session],[data-hist-view],[data-level],[data-fam-amt],[data-theme-pick],[data-video]");
  if (!t) { if (e.target.classList.contains("tp-backdrop")) return; if (e.target.classList.contains("modal-backdrop")) closeModal(); return; }
  const ds = t.dataset;
  if (ds.nav) { if (ds.nav === "practice") S.pu = { page: "", kind: "", record: null, subject: "" }; go(ds.nav); return; }
  if (ds.power) { t.disabled = true; await api("power_up", { error_id: Number(ds.power) }); t.disabled = false; return; }
  if (ds.puStart !== undefined) { t.disabled = true; await api("power_plan"); t.disabled = false; return; }
  const puShow = (change) => { Object.assign(S.pu, change); drawPractice(); $("#view").scrollTop = 0; };
  if (ds.puManage !== undefined) { puShow({ page: "manage", kind: "", record: null, subject: "" }); return; }
  if (ds.puKind) { puShow({ page: "manage", kind: ds.puKind, record: null, subject: "" }); return; }
  if (ds.puRecord) { puShow({ record: Number(ds.puRecord) }); return; }
  if (ds.puBack !== undefined) {
    puShow(S.pu.record ? { record: null } : S.pu.kind ? { kind: "" } : { page: "", subject: "" });
    return;
  }
  if (ds.famAmt) { S.famPick = Number(ds.famAmt); keepScroll(renderFamily); return; }
  if (ds.level) { await api("set_level", { level: ds.level }); if (S.active === "family") keepScroll(renderFamily); return; }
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
  if (ds.psubject) { S.pSubject = ds.psubject; keepScroll(renderPreparation); return; }
  if (ds.pcard) { S.pCard = S.pCard === ds.pcard ? "" : ds.pcard; keepScroll(renderPreparation); return; }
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
  if (ds.practiceSubject !== undefined) { S.pu.subject = ds.practiceSubject; keepScroll(drawPractice); return; }
  if (ds.setting) {
    await api("settings_action", { name: ds.setting });
    if (S.active === "settings") { const d = await api("settings"); if (d && S.active === "settings") { S.settings = d; keepScroll(renderSettings); } }
    return;
  }
  switch (ds.act) {
    case "close": closeModal(); break;
    case "data": closeMenus(); await api("set_data", { demo: ds.v === "1" }); break;
    case "role": closeMenus(); await api("set_role", { role: ds.v }); break;
    case "sharing": closeMenus(); S.active = "settings"; renderSide(); api("open_legacy", { page: "settings", card: "content" }); break;
    case "resume": api("resume", { session_id: Number(ds.id) }); break;
    case "update-progress": await api("update_progress"); break;
    case "home-all": S.homeAll = !S.homeAll; put(renderToday(S.today, S.over)); break;
    case "end-later": closeMenus(); await api("end_later", { session_id: Number(ds.id) }); break;
    case "abandon": closeMenus(); await api("abandon", { session_id: Number(ds.id) }); break;
    case "session-open": await api("session_open", { session_id: Number(ds.id) }); break;
    case "session-delete": await api("session_delete", { session_id: Number(ds.id) }); break;
    case "objective-open": await api("objective_open", { lo_id: Number(ds.id) }); break;
    case "family-all": S.familyAll = !S.familyAll; keepScroll(renderFamily); break;
    case "topup-amt": t.disabled = true; await Topup.open(Number(ds.v)); t.disabled = false; break;
    case "tp-pick": Topup.pick(Number(ds.v)); break;
    case "tp-pay": Topup.pay(); break;
    case "tp-back": Topup.back(); break;
    case "tp-check": Topup.checkNow(); break;
    case "tp-page": api("topup_open_page"); break;
    case "tp-done": Topup.close(); break;
    case "update": go("settings"); break;
    case "update-install": S.updating = { text: "Starting...", pct: null, busy: true, error: false }; showUpdateBox(); api("install_update"); break;
    case "content": api("open_content"); break;
    case "topup": await Topup.open(); break;
    case "wallet": showWallet({ state: "loading" }); loadWallet(); break;
    case "ledger": S.ledgerAll = !S.ledgerAll; keepScroll(renderCredits); break;
    case "range": S.range = rangeOf(ds.v); S.ledgerAll = false; keepScroll(renderCredits); break;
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
});
document.addEventListener("change", async (e) => {
  const ds = e.target.dataset, v = e.target.value;
  if (e.target.id === "famShowLevel") { await api("set_show_level", { show: e.target.checked }); return; }
  if (ds.range) { S.range = Object.assign({}, S.range || rangeOf("all"), { key: "", [ds.range]: v }); S.ledgerAll = false; keepScroll(renderCredits); }
  else if (ds.change === "hist-subject") { S.hist.subject = v; drawHistory(); }
  else if (ds.change === "hist-status") { S.hist.status = v; drawHistory(); }
});
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeModal(); });

// ------------------------------------------------------------------ events from the app
function onEvent(name, payload) {
  let p = null; try { p = payload ? JSON.parse(payload) : null; } catch (e) { p = payload; }
  if (name === "shell") {
    S.shell = p; applyTheme(p.theme, p.high_contrast); renderSide(); renderTop(); showUpdateBox();
    if (S.active === "family") keepScroll(renderFamily);
    if (S.active === "practice") load("practice"); else Villains.refresh();
  } else if (name === "progress") {
    showProgress(p);
  } else if (name === "qp") {
    GenQP.event(p);
  } else if (name === "villain") {
    Villains.arrived(p);
  } else if (name === "villain_art") {
    Villains.refresh();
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
    Villains.refresh();
    document.body.dataset.ready = "1";
    api("ready");
  });
}
if (window.qt && window.qt.webChannelTransport) boot();
