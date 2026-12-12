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
  today: "Overview", preparation: "My preparation", curriculum: "Curriculum map", practice: "Practice studio", history: "Session history",
  family: "Family & teacher", credits: "Credit usage", help: "Help", settings: "Settings", review: "Review", library: "Library",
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
  const learning = ["today", "preparation", "curriculum", "practice", "history"];
  const account = ["family", "credits", "help", "settings"];
  const extraNav = [sh.show_review ? "review" : null, isStudent() ? null : "library"].filter(Boolean);
  const extra = [];
  if (sh.update) extra.push(`<button class="pill-btn" data-act="update">Update ${esc(sh.update)}</button>`);
  if (sh.content) extra.push(`<button class="pill-btn" data-act="content">New content v${esc(sh.content)}</button>`);
  if (sh.role_fixed && sh.demo) extra.push(`<button class="pill-btn" data-nav="settings">Demo data is on</button>`);
  const mode = sh.role_fixed ? "" : `<button class="mode" data-menu="mode" title="Data and how this computer shares content">` +
    `<b>${sh.demo ? "Demo data" : ({ standalone: "Standalone", studio: "Studio", student: "Student" }[sh.role] || "Standalone")}</b></button>`;
  const name = sh.name || "Learner";
  const group = (label, keys) => `<div class="nav-group-label">${label}</div><nav class="nav-list">${keys.map(nav).join("")}</nav>`;
  const top = studioApp ? `<nav class="nav-list">${nav("library")}${nav("settings")}</nav>`
    : group("Learning space", learning) + sideTutor() + sideTheme();
  const bottom = studioApp ? "" : sideCredits() + group("Insights &amp; account", account.concat(extraNav)) +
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
    `<div class="credit-foot"><span>${usedThisMonth(w)} used this month</span><button class="link-btn" data-nav="credits">View usage ↗</button></div></div>`;
}
const isLow = (w) => w.state === "ok" && w.balance_paise < 5000;
function renderTop() {
  const sh = S.shell || {};
  if (sh.role === "studio") { $("#topbar").innerHTML = ""; return; }
  $("#topbar").innerHTML = `<div class="crumb">CamJr / <strong>${esc(SCREENS[S.active] || "")}</strong></div><div class="topbar-actions">` +
    `${sh.demo ? `<span class="pill demo-pill">Demo data</span>` : ""}<span class="pill">Year 9 · Checkpoint</span>` +
    `<button class="btn sm" data-act="suggested" ${waitingForTopics() ? "disabled" : ""}>Open learning session</button></div>`;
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
  S.wallet = w; renderSide();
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
    if (d && !stale()) { S.today = d; S.over = o; renderTop(); put(renderToday(d, o)); if (o) Explore.route(o); }
  } else if (screen === "preparation") {
    const d = await api("preparation");
    if (d && !stale()) { S.prep = d; renderPreparation(); }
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
// the latest three only: paused sessions must never take over the screen
function pausedRows(d) {
  const rows = d.unfinished.slice(0, 3).map((u) => `<div class="task-item">${subjectIcon({ math: "MATH", eng: "ENG", sci: "SCI" }[u.subject])}` +
    `<div class="grow"><strong>${esc(u.subject_name)}</strong><p>${esc(u.codes || "")}</p></div>` +
    `<button class="btn secondary sm" data-act="resume" data-id="${u.session_id}">Resume</button>` +
    `<button class="btn secondary sm" data-menu="unfinished" data-id="${u.session_id}" aria-label="More">⋯</button></div>`).join("");
  const older = d.unfinished.length - 3;
  return `<div class="task-list">${rows || `<span class="subtle">Nothing is waiting.</span>`}</div>` +
    `${older > 0 ? `<div class="subtle">${older} older not shown</div>` : ""}<button class="link-btn" data-nav="history">All sessions</button>`;
}
const objectiveRows = (list, empty, action) => `<div class="task-list">` + (list.map((p) => `<div class="task-item">${subjectIcon(p.subject_code)}` +
  `<div class="grow"><strong title="${esc(p.code)}">${esc(p.title)}</strong><p>${esc(p.subject_name)}</p></div>${chipS(p.status, p.tone)}` +
  `<button class="btn secondary sm" data-preview="${p.lo_id}">${action}</button></div>`).join("") || `<span class="subtle">${empty}</span>`) + `</div>`;
function progressTabs(d, o) {
  const tabs = [["continue", "Pick up where you left off", d.unfinished.length], ["progress", "In progress", o.in_progress_total], ["passed", "Going well", o.passed_total]];
  const cur = S.homeTab || (d.unfinished.length ? "continue" : o.in_progress_total || !o.passed_total ? "progress" : "passed");
  const bodies = { continue: `<div class="paused">${pausedRows(d)}</div>`,
    progress: objectiveRows(o.in_progress, "Nothing in progress yet.", "Continue") + `<button class="link-btn" data-nav="curriculum">Curriculum map</button>`,
    passed: objectiveRows(o.passed, "Nothing here yet.", "Review") };
  return `<article class="card gap-bottom" id="homeTabs"><div class="tab-group" role="tablist">${tabs.map(([k, name, n]) => `<button class="tab-btn ${k === cur ? "active" : ""}" role="tab" aria-selected="${k === cur}" data-home-tab="${k}">${name} (${n})</button>`).join("")}</div>` +
    tabs.map(([k]) => `<div data-home-panel="${k}" ${k === cur ? "" : "hidden"}>${bodies[k]}</div>`).join("") + `</article>`;
}
function nextCard(first) {
  if (!first) return `<article class="focus-card hero next"><div class="eyebrow">Suggested next step</div><h3>All done today</h3><button class="btn secondary" data-nav="curriculum">Choose something else</button></article>`;
  return `<article class="focus-card hero next"><div class="tag-row"><span class="eyebrow">Suggested next step</span>${chipS(SUBJECT_NAME[first.subject_code] || "")}${chipS(first.kind)}</div>` +
    `<h3 title="${esc(first.text)}">${esc(first.title)}</h3><p>${esc(first.reason || "")}</p>` +
    `<div class="row wrap"><button class="btn lg" data-start="${startData(first)}">Open learning session →</button><button class="link-btn" data-preview="${first.lo_id}">Preview practice</button></div>` +
    `<details class="codes"><summary>Curriculum details</summary><p><span class="code-tag">${esc(first.code)}</span> ${esc(first.text)}</p></details></article>`;
}
function planList(d) {
  const done = d.plan.filter((p) => p.done).length;
  return `<article class="card today-plan">${cardHead("Today's plan", `${done} of ${d.plan.length} done`)}<div class="task-list">` +
    d.plan.map((p) => `<div class="task-item ${p.done ? "is-done" : ""}"><span class="tickbox" aria-label="${p.done ? "Done" : "Not done yet"}">${p.done ? "✓" : ""}</span>` +
      `<div class="grow"><strong class="${p.done ? "done-title" : ""}" title="${esc(p.code)}">${esc(p.title)}</strong><p>${esc(SUBJECT_NAME[p.subject_code] || "")} · ${esc(p.kind)}</p></div>` +
      `${p.done ? "" : `<button class="btn secondary sm" data-start="${startData(p)}">Start</button>`}</div>`).join("") +
    `</div><div class="subject-bar"><span class="subject-fill" style="width:${d.plan.length ? 100 * done / d.plan.length : 0}%;background:var(--status-success-text)"></span></div>` +
    `<p class="subtle">Ticks itself when your progress is updated.</p></article>`;
}
function renderToday(d, o) {
  const hello = `${d.greeting}${d.name ? ", " + d.name : ""}.`;
  const head = header("Your learning, in focus", hello, "A clear view of what you know, what you are building, and what comes next.", `<span class="pill">${esc(d.date)}</span>`);
  if (!d.curriculum || !o) return head + noCurriculum();
  const st = o.stats;
  const stat = (label, value, foot, key) => `<button class="stat-card pick" data-route="${key}" aria-pressed="false"><span class="stat-label">${label}</span><span class="stat-value">${value}</span><span class="stat-foot">${foot}</span></button>`;
  const stats = `<div class="grid stats-grid">${stat("Objectives started", `${st.started} <small>/ ${st.total}</small>`, "Mathematics, English &amp; Science", "started")}` +
    stat("Still strong", st.mastered, "On your own, on different days", "mastered") + stat("Revision checks due", st.due, st.due ? "Worth doing soon" : "Nothing due right now", "due") +
    stat("Open learning gaps", st.gaps, "Misconceptions worth revisiting", "gap") + `</div>`;
  const subjects = o.subjects.map((s) => `<button class="subject-row" data-subject="${s.code}">${subjectIcon(s.code)}<span class="grow"><strong>${esc(s.name)}</strong>` +
    `<span class="subtle block">${s.started} of ${s.total} objectives started${s.errors ? ` · ${s.errors} open difficulties` : ""}</span>` +
    `<span class="subject-bar"><span class="subject-fill s-${s.code}" style="width:${s.pct}%"></span></span></span>` +
    `<span class="right"><strong>${s.pct}%</strong><span class="subtle block">${s.started ? "Started" : "Not started"}</span></span></button>`).join("");
  const mins = d.week_days.reduce((a, w) => a + w.minutes, 0), mx = Math.max(30, ...d.week_days.map((w) => w.minutes));
  const rhythm = `<article class="card">${cardHead("Learning rhythm", `${Math.floor(mins / 60)} h ${mins % 60} m in the last seven days · ${d.streak ? d.streak + "-day streak" : "start a streak today"}`)}` +
    `<div class="rhythm-bars">${d.week_days.map((w) => `<div class="rhythm-day" title="${w.minutes} min" data-rhythm="${w.minutes}" tabindex="0"><div class="rhythm-bar ${w.today ? "today" : ""}" style="height:${(80 * w.minutes / mx).toFixed(0)}%"></div><span>${w.label}</span></div>`).join("")}</div></article>`;
  const first = d.plan.filter((p) => !p.done)[0];
  const plan = o.planner && d.plan.length ? planList(d) : "";
  const missing = d.missing_reports ? `<button class="card notice gap-bottom" data-nav="history"><b>${d.missing_reports}</b> session report${d.missing_reports === 1 ? "" : "s"} missing</button>` : "";
  const evidence = `<article class="card gap-top">${cardHead("Evidence first")}<p class="subtle">Coverage, mastery and revision are tracked separately. Time spent is shown for information and is not a measure of achievement.</p></article>`;
  return head + progressCards(o) + `<div class="grid ${plan ? "two-col" : ""} gap-bottom home-top">${nextCard(first)}${plan}</div>` + missing + progressTabs(d, o) + stats +
    moreView("route", "Your route", "The same objectives on a road you can drag. Tap a number above to show only those.", Explore.routeSlot()) +
    `<div class="grid two-col"><article class="card syllabus">${cardHead("Curriculum progress", "Objectives started, by subject", `<button class="link-btn" data-nav="curriculum">Explore curriculum ↗</button>`)}<div class="subject-list">${subjects}</div></article>${rhythm}</div>` + evidence;
}

// ------------------------------------------------------------------ 0.39.0 my preparation, and Update my progress
const answersWord = (n) => `${n} new answer${n === 1 ? "" : "s"}`;
function renderPreparation() {
  const d = S.prep, head = header("Your preparation", "My preparation",
    "Each square is how you do now, never “finished”. A strong square fades if you have not used it for a while.");
  if (!d.topics.length) return put(head + `<div class="card empty">Your map fills in once you have answered some questions and pressed <b>Update my progress</b>.</div>`);
  const key = `<div class="prep-key">${Object.entries(d.words).map(([k, w]) => `<span class="prep-cell s-${k}">${w}</span>`).join("")}</div>`;
  const cell = (v, kind, r) => `<span class="prep-cell s-${v}" role="cell" aria-label="${esc(r.title)}, ${kind}: ${d.words[v]}">${d.words[v]}</span>`;
  const cards = d.topics.map((t) => {
    const note = t.new_answers ? `<b>${answersWord(t.new_answers)}.</b> ${t.suggest ? "A good time to update." : "An update tells you more after a few."}` :
      t.updated ? `Updated ${esc(t.updated)}` : "";
    const buttons = !d.lesson || !t.session_id ? "" :
      (t.new_answers ? `<button class="btn sm ${t.suggest ? "" : "secondary"}" data-act="update-progress" data-id="${t.session_id}" title="Checks your new answers. Uses a little credit.">Update my progress</button>` : "") +
      `<button class="btn sm secondary" data-act="resume" data-id="${t.session_id}">Continue</button>` +
      `<button class="btn sm secondary" data-act="start-again" data-id="${t.session_id}" title="A fresh lesson on this topic">Start again</button>`;
    return `<article class="card gap-bottom prep-card"><div class="prep-head"><div class="grow"><h2>${esc(t.name)}</h2><span class="subtle">${esc(t.subject_name)}${note ? " · " : ""}${note}</span></div>` +
      `<div class="row wrap">${buttons}</div></div><div class="prep-grid" role="table" aria-label="${esc(t.name)}">` +
      `<span></span><span class="prep-col">Know it</span><span class="prep-col">Use it</span><span class="prep-col">Explain it</span><span class="prep-col">Tried</span>` +
      t.rows.map((r) => `<button class="prep-name" data-preview="${r.lo_id}" title="${esc(r.text)}">${esc(r.title)}</button>${cell(r.know, "know it", r)}${cell(r.use, "use it", r)}${cell(r.explain, "explain it", r)}<span class="prep-n">${r.tried}</span>`).join("") +
      `</div>${t.try_next ? `<p class="prep-next"><b>Try next:</b> ${esc(t.try_next)}</p>` : ""}</article>`;
  }).join("");
  put(head + key + cards);
}
function progressCards(o) {
  return (o.waiting || []).map((w) => `<article class="card gap-bottom prep-head"><div class="grow"><strong>${answersWord(w.new_answers)} in ${esc(w.title)}</strong>` +
    `<span class="subtle block">${w.suggest ? "A good time to see what has changed." : "See what has changed, whenever you like."}</span></div>` +
    `<button class="btn ${w.suggest ? "" : "secondary"}" data-act="update-progress" data-id="${w.session_id}" title="Checks your new answers. Uses a little credit.">Update my progress</button>` +
    `<button class="btn secondary" data-act="resume" data-id="${w.session_id}">Continue</button></article>`).join("");
}
function showProgress(p) {
  document.querySelectorAll(".progress-busy").forEach((m) => m.remove());
  if (p.state === "busy") {
    const m = document.createElement("div"); m.className = "progress-busy"; m.setAttribute("role", "status");
    m.innerHTML = `<div class="card"><b>Updating your progress…</b><p class="subtle">Your tutor is checking your new answers. This takes a moment.</p><div class="busy-bar" aria-hidden="true"><i></i></div></div>`;
    document.body.appendChild(m);
    return;
  }
  if (p.state === "failed") toast(p.message);
  else if (p.quiet) toast("Your progress is up to date.");
  if (p.state === "done" && !p.quiet) go("preparation"); else if (["today", "preparation"].includes(S.active)) load(S.active);
}

// ------------------------------------------------------------------ curriculum map
const SUBJECT_TABS = [["", "All subjects"], ["MATH", "Mathematics"], ["ENG", "English"], ["SCI", "Science"]];
function mapRows() {
  const m = S.map, q = m.query.trim().toLowerCase();
  return m.data.rows.filter((r) => (!m.subject || r.subject_code === m.subject) && (!q || `${r.code} ${r.title} ${r.text} ${r.strand}`.toLowerCase().includes(q)));
}
function mapTable() {
  return table(["Code", "Learning objective", "Subject", "Strand", "Status", "Action"], mapRows().map((r) =>
    `<tr><td><span class="code-tag">${esc(r.code)}</span></td><td title="${esc(r.text)}">${esc(r.title)}</td><td>${esc(r.subject_name)}</td><td>${esc(r.strand)}</td>` +
    `<td>${chipS(r.status, r.tone)}</td><td><button class="btn secondary sm" data-preview="${r.lo_id}">Practise</button></td></tr>`).join(""),
    S.map.data.rows.length ? "No objectives match." : "No objectives yet.");
}
function renderMap() {
  const m = S.map;
  const strands = m.data.strands.filter((s) => m.subject && s.subject_code === m.subject).map((s) =>
    `<div class="stat-card"><div class="stat-label">${esc(s.name)}</div><div class="stat-value">${s.started} <small>/ ${s.total}</small></div>` +
    `<span class="subject-bar"><span class="subject-fill s-${s.subject_code}" style="width:${s.total ? 100 * s.started / s.total : 0}%"></span></span></div>`).join("");
  put(header("Cambridge Checkpoint pathway", "Curriculum map", "Explore Year 9 objectives by subject and strand. Status reflects accepted learning evidence, not time spent.") +
    `<div class="tab-group" role="tablist">${SUBJECT_TABS.map(([c, n]) => `<button class="tab-btn ${m.subject === c ? "active" : ""}" role="tab" aria-selected="${m.subject === c}" data-map-subject="${c}">${n}</button>`).join("")}</div>` +
    (strands ? `<div class="grid strand-grid">${strands}</div>` : "") +
    (m.data.rows.length ? Explore.mapSlot() : noCurriculum()) +
    `<article class="card">${cardHead("Objective explorer", "Search by objective code or description", `<input class="input-control" type="search" id="mapSearch" data-search="map" placeholder="Search objectives" value="${esc(m.query)}" aria-label="Search objectives">`)}<div id="mapTable">${mapTable()}</div></article>`);
  Explore.map(m.data);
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

// ------------------------------------------------------------------ family & teacher
function renderFamily() {
  const d = S.family;
  const li = (items, empty) => items.length ? `<ul class="bullets">${items.join("")}</ul>` : `<p class="subtle">${empty}</p>`;
  const rows = (S.familyAll ? d.readiness : d.readiness.slice(0, 12)).map((r) => `<tr><td><button class="link-btn code-tag" data-act="objective-open" data-id="${r.lo_id}" title="${esc(r.title)}">${esc(r.code)}</button></td>` +
    `<td>${chipS(r.status, r.tone)}</td><td>${esc(r.evidence)}</td><td>${esc(r.independent)}</td><td>${r.gaps}</td><td>${esc(r.next)}</td></tr>`).join("");
  put(header("A shared view of progress", "Family & teacher", "Strengths, priority learning gaps and practical support, from the same records the learner sees.") +
    `<article class="card">${cardHead(`Learning overview · Last ${d.days} days`, "", chipS(`${d.sessions} completed or partial session${d.sessions === 1 ? "" : "s"}`))}<p class="subtle">` +
    `${Object.entries(d.minutes).map(([k, v]) => `${esc(k)}: ${v} minutes`).join(" · ")}. <b>Time spent is descriptive only and is not a measure of achievement.</b></p></article>` +
    `<div class="grid three-col gap-top"><article class="card">${cardHead("Strengths")}${li(d.strengths.map((s) => `<li><b>${esc(s.subject_name)} · ${esc(s.code)}:</b> ${esc(s.title)} (${esc(s.status)})</li>`), "No objective has reached 80% on a qualifying assessment yet.")}</article>` +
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
    `<article class="card">${cardHead("Revision planner")}<div class="task-list">${toggle("plOn", "Show a weekly plan on Overview that mixes new objectives with due revision", "", d.planner)}` +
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
    helpCard("How a lesson works", "Read the question and answer in your own words or with maths. Press <b>Hint</b> for a small clue, <b>I don't know this</b> to be shown how, or <b>New question</b> for a different one. <b>Exit</b> saves your work, and you can carry on later. <b>Update my progress</b> checks your new answers and fills in <b>My preparation</b>.") +
    helpCard("For parents", "You set CamJr up once by signing in with Google. You can link up to 3 computers for a child, remove them, and take your consent back under Settings, Account.") +
    helpCard("Credits and payments", "Lessons use credit. A stronger tutor uses more for each answer. Credits never expire and cannot be cashed out.") +
    helpCard("Privacy and complaints", "Write to privacy@edtonic.com.") + `</div>`);
}

// ------------------------------------------------------------------ clicks and typing
document.addEventListener("click", async (e) => {
  const t = e.target.closest("[data-nav],[data-act],[data-start],[data-preview],[data-modal-type],[data-subject],[data-map-subject],[data-practice-subject],[data-legacy],[data-menu],[data-setting],[data-plan-move],[data-route],[data-rhythm],[data-home-tab],[data-more],[data-session],[data-hist-view],[data-level],[data-theme-pick],[data-video]");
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
  if (ds.homeTab) {
    S.homeTab = ds.homeTab;
    document.querySelectorAll("[data-home-tab]").forEach((b) => { const on = b === t; b.classList.toggle("active", on); b.setAttribute("aria-selected", String(on)); });
    document.querySelectorAll("[data-home-panel]").forEach((p) => { p.hidden = p.dataset.homePanel !== ds.homeTab; });
    return;
  }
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
    case "update-progress": await api("update_progress", { session_id: Number(ds.id) }); break;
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
  if (ds.search === "map") { S.map.query = e.target.value; $("#mapTable").innerHTML = mapTable(); Explore.paint(); }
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
