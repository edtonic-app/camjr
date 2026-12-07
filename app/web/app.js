/* CamJr - new screens (v0.8.0). Plain JavaScript; data comes from the app through window.bridge. */
"use strict";

const S = {
  shell: null, active: "today", screen: "today", today: null, wallet: { state: "off" }, ledgerAll: false,
  learn: { subject: null, strand: null, topic: null, lo: null, type: null, data: null, obj: null },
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
function ring(pct, key, size = 104, inner = null, txt = null, label = "") {
  const r = 52, c = 2 * Math.PI * r, r2 = 38, c2 = 2 * Math.PI * r2;
  const col = key.startsWith("var") ? key : `var(--${key})`;
  let s = `<svg width="${size}" height="${size}" viewBox="0 0 120 120" role="img" aria-label="${esc(label)}">` +
    `<circle cx="60" cy="60" r="${r}" fill="none" stroke="var(--track)" stroke-width="10"/>` +
    `<circle cx="60" cy="60" r="${r}" fill="none" stroke="${col}" stroke-width="10" stroke-linecap="${pct ? "round" : "butt"}" stroke-dasharray="${(c * pct / 100).toFixed(1)} ${c.toFixed(1)}" transform="rotate(-90 60 60)" style="transition: stroke-dasharray .6s"/>`;
  if (inner !== null) s += `<circle cx="60" cy="60" r="${r2}" fill="none" stroke="var(--track)" stroke-width="5"/>` +
    `<circle cx="60" cy="60" r="${r2}" fill="none" stroke="${col}" stroke-opacity="0.5" stroke-width="5" stroke-linecap="round" stroke-dasharray="${(c2 * inner / 100).toFixed(1)} ${c2.toFixed(1)}" transform="rotate(-90 60 60)"/>`;
  s += `<text x="60" y="68" text-anchor="middle" fill="var(--text)" font-family="Inter" font-size="24" font-weight="700">${esc(txt ?? pct + "%")}</text></svg>`;
  return s;
}
function mini(pct) {
  const c = 2 * Math.PI * 16;
  return `<svg width="36" height="36" viewBox="0 0 40 40" aria-hidden="true"><circle cx="20" cy="20" r="16" fill="none" stroke="var(--track)" stroke-width="5"/>` +
    `<circle cx="20" cy="20" r="16" fill="none" stroke="var(--k)" stroke-width="5" stroke-linecap="round" stroke-dasharray="${(c * pct / 100).toFixed(1)} ${c.toFixed(1)}" transform="rotate(-90 20 20)"/></svg>`;
}
const LEVELS = ["Not started", "Getting started", "Developing", "Secure", "Mastered"];
const meter = (lvl) => `<span class="meter" title="${LEVELS[lvl]}">${[0, 1, 2, 3].map((i) => `<span class="${i < lvl ? "on" : ""}"></span>`).join("")}</span>`;
const badge = (o) => `<span class="badge k-${o.subject}" title="${esc(o.code)} · ${esc(o.strand)}\n${esc(o.text)}">${ic(o.icon, 13, 2)}<span>${esc(o.short_code)}</span></span>`;
const tile = (o) => `<span class="tile k-${o.subject}" title="${esc(o.code)} · ${esc(o.strand)}">${ic(o.icon, 17, 2)}</span>`;
const chip = (icon, text, cls = "", title = "") => `<span class="chip ${cls}" ${title ? `title="${esc(title)}"` : ""}>${ic(icon, 14)}${esc(text)}</span>`;

// v0.11.1: Student computers get the curriculum with the content from the Studio, not from the Library.
const loadCurriculumBtn = () => ((S.shell || {}).role === "student"
  ? `<button class="btn" data-act="sharing">${ic("cloud", 16, 2)}Get content</button>`
  : `<button class="btn" data-legacy="curriculum">${ic("upload", 16, 2)}Load curriculum</button>`);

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

// ------------------------------------------------------------------ sidebar
const TIERS = [["lite", "Lite", "Essential support"], ["standard", "Standard", "Balanced guidance"], ["premium", "Premium", "Deep, adaptive"]];
const tierName = (id) => (TIERS.find((t) => t[0] === id) || [id, id || "–"])[1];
const levelOf = (r) => String(r.level || "").split("/")[0];          // the server records "lite/MATH"
const subjectOf = (r) => ({ MATH: "Maths", ENG: "English", SCI: "Science" })[String(r.level || "").split("/")[1]] || "";
const credits = (paise) => (Math.abs(paise || 0) / 100).toLocaleString("en-IN", { maximumFractionDigits: 2 });
const NAV = [["today", "home", "Dashboard"], ["learn", "learn", "Learn"], ["progress", "progress", "Progress"],
  ["review", "review", "Review"], ["library", "library", "Library"], ["credits", "wallet", "Credits"]];
function renderSide() {
  const sh = S.shell || {};
  const role = { standalone: "Standalone", studio: "Studio", student: "Student" }[sh.role] || "Standalone";
  const extra = [];
  if (sh.update) extra.push(`<button class="pill-btn" data-act="update">${ic("spark", 16)}Update ${esc(sh.update)}</button>`);
  if (sh.content) extra.push(`<button class="pill-btn" data-act="content">${ic("cloud", 16)}New content v${esc(sh.content)}</button>`);
  // v0.11.1: CamJr (Student) has no Library - books and sources stay on the Studio.
  const nav = NAV.filter(([k]) => !(k === "review" && !sh.show_review) && !(k === "library" && sh.role === "student") && !(k === "credits" && (S.wallet || {}).state === "off"));
  // v0.16.1: CamJr Studio is for content only - Library (with Overview first) and Settings.
  const studioApp = sh.role === "studio" && sh.role_fixed;
  const shownNav = studioApp ? nav.filter(([k]) => k === "library") : nav;
  const countOn = studioApp ? "library" : "review";
  // v0.11.1: the two products have a fixed mode, so the mode/data button is gone (demo data: Settings > Data).
  const modeBtn = sh.role_fixed ? "" :
    `<button class="mode" data-menu="mode" title="Data and how this computer shares content">${ic(sh.role === "standalone" ? "home" : "cloud", 16, 1.8, `style="color: var(--${sh.demo ? "hlInk" : "good"})"`)}` +
    `<b>${sh.demo ? "Demo data" : role}</b><span>${sh.content_version ? "v" + sh.content_version : ""}</span>${ic("chev", 14, 2, 'style="transform: rotate(-90deg)"')}</button>`;
  if (sh.role_fixed && sh.demo) extra.push(`<button class="pill-btn" data-nav="settings" title="Demo data is on. Switch back in Settings > Data">${ic("spark", 16)}Demo data</button>`);
  $("#side").innerHTML = `<div class="brand"><div class="mark">C</div>${esc(sh.app_name || "CamJr")}</div>` +
    shownNav.map(([k, icon, text]) => `<button class="nav ${S.active === k ? "on" : ""}" data-nav="${k}" ${S.active === k ? 'aria-current="page"' : ""}>` +
      `${ic(icon, 18)}${text}${k === countOn && sh.review ? `<span class="count">${sh.review}</span>` : ""}</button>`).join("") +
    `<div class="side-gap"></div>${extra.join("")}${modeBtn}${studioApp ? "" : sideMoney()}` +
    `<div class="side-row"><button class="nav grow ${S.active === "settings" ? "on" : ""}" data-nav="settings">${ic("gear", 18)}Settings</button>` +
    `<button class="icon-btn" data-act="theme" aria-label="Switch light or dark" title="Switch light or dark">${ic(document.body.classList.contains("t-light") ? "moon" : "sun", 18)}</button></div>`;
}
// the tutor level and credits at the foot of the sidebar
function sideMoney() {
  const sh = S.shell || {};
  if (sh.role === "studio") return "";
  const tiers = TIERS.map(([id, name, blurb]) => `<button class="tier ${sh.tutor_level === id ? "on" : ""}" role="radio" aria-checked="${sh.tutor_level === id}" data-level="${id}">` +
    `<b>${name}</b><span>${blurb}</span></button>`).join("");
  return `<div class="tierbox" role="radiogroup" aria-label="Tutor level"><span class="faint small">Tutor level</span>${tiers}</div>`;   // no balance here: see Credits
}
const isLow = (w) => w.state === "ok" && w.balance_paise < 5000;
async function loadWallet() {
  const w = await api("wallet");
  if (w) showWallet(w);
}
function showWallet(w) {
  S.wallet = w; renderSide();
  if (S.screen === "credits" && S.active === "credits") {
    const top = $("#view").scrollTop; $("#view").innerHTML = renderCredits(); $("#view").scrollTop = top;
  }
}
// the one place where money is shown
function renderCredits() {
  const w = S.wallet || {};
  if (w.state === "off") return `<div class="page"><h1 class="h1 serif">Credits</h1><div class="panel empty">This computer is not linked to an account.</div></div>`;
  return `<div class="page dash"><h1 class="h1 serif">Credits</h1>${walletCard()}${usageCards()}</div>`;
}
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
function applyTheme(theme, hc) {
  document.body.className = hc ? "t-hc" : (theme === "light" ? "t-light" : "t-dark");
}

// ------------------------------------------------------------------ navigation
async function go(screen, opts = {}) {
  closeMenus();
  if (["today", "learn", "credits"].includes(screen)) {
    S.active = screen; S.screen = screen;
    if (!opts.fromApp) api("show_web", { screen });
    renderSide();
    if (screen === "today") await loadToday();
    else if (screen === "credits") { $("#view").innerHTML = renderCredits(); loadWallet(); }
    else await loadLearn(opts);
    if (!opts.keepScroll) $("#view").scrollTop = 0;
  } else {
    S.active = screen; renderSide();
    api("open_legacy", { page: screen });
  }
}

// ------------------------------------------------------------------ today
async function loadToday() {
  const d = await api("today");
  if (!d) return;
  S.today = d;
  $("#view").innerHTML = renderToday(d);
}
function walletCard() {
  const w = S.wallet || {};
  if (w.state === "off") return "";
  let body;
  if (w.state === "loading") body = `<span class="faint">Checking your credits…</span>`;
  else if (w.state === "error") body = `<span class="muted">${esc(w.message)}</span><div><button class="ghost" data-act="wallet">${ic("revise", 15)}Try again</button></div>`;
  else {
    const month = new Date(); month.setDate(1); month.setHours(0, 0, 0, 0);
    const used = (w.recent || []).filter((r) => r.amount < 0 && (r.kind === "chat" || r.kind === "voice") && r.at * 1000 >= month.getTime()).reduce((a, r) => a - r.amount, 0);
    const partial = (w.recent || []).length >= 20 && w.recent[w.recent.length - 1].at * 1000 >= month.getTime();
    body = `<div class="row wrap" style="justify-content: space-between; align-items: flex-end; gap: 16px">
        <div><div class="balance">${credits(w.balance_paise)}</div><span class="faint small">credits available · ₹1 = 1 credit</span></div>
        <div style="text-align: right"><span class="faint small">Used this month</span><br><b>${partial ? "at least " : ""}${credits(used)}</b></div></div>
      <div class="row wrap" style="justify-content: space-between">
        <span class="small ${isLow(w) ? "warn-text" : "faint"}">${w.blocked ? "This account is paused." : isLow(w) ? "Low balance" : "Warns below 50 credits"}</span>
        ${w.topup ? `<button class="btn" data-act="topup">Add credits</button>` : ""}</div>`;
  }
  return `<article class="panel card"><h3 class="card-h serif">Credit wallet</h3>${body}</article>`;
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
function usageCards() {
  const w = S.wallet || {};
  if (w.state !== "ok") return "";
  const range = S.range || (S.range = rangeOf("month"));
  const inRange = (r) => { const d = ymd(new Date(r.at * 1000)); return (!range.from || d >= range.from) && (!range.to || d <= range.to); };
  const every = w.recent || [], shown = every.filter(inRange);
  const all = shown.filter(USED), rows = S.ledgerAll ? all : all.slice(0, 10);
  const total = all.reduce((a, r) => a - r.amount, 0);
  const added = shown.filter((r) => !USED(r) && r.amount > 0).reduce((a, r) => a + r.amount, 0);
  const when = (at) => new Date(at * 1000).toLocaleString("en-IN", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });
  const name = (r) => (r.lesson || r.session ? "Lesson" : LEDGER_NAME[r.kind] || r.kind);
  const body = rows.map((r) => `<tr><td><b>${esc(name(r))}</b>${r.title ? ` <span class="faint">· ${esc(r.title)}</span>` : ""}${subjectOf(r) ? ` <span class="faint">· ${subjectOf(r)}</span>` : ""}</td><td>${when(r.at)}</td><td>${r.level ? esc(tierName(levelOf(r))) : "–"}</td>` +
    `<td class="num debit">${credits(r.amount)}</td></tr>`).join("") ||
    `<tr><td colspan="4" class="faint">No sessions in these dates.</td></tr>`;
  const use = TIERS.map(([id, label]) => [id, label, all.filter((r) => levelOf(r) === id).reduce((a, r) => a - r.amount, 0)]);
  const tot = use.reduce((a, u) => a + u[2], 0);
  // the server sends only the latest lines: say so when the dates chosen reach further back than they do
  const oldest = every.length ? ymd(new Date(every[every.length - 1].at * 1000)) : "";
  const short = every.length >= 15 && (!range.from || range.from < oldest);
  const chip = (key, text) => `<button class="ghost ${range.key === key ? "on" : ""}" data-act="range" data-v="${key}" aria-pressed="${range.key === key}">${text}</button>`;
  const date = (id, text, v) => `<label class="faint small">${text} <input type="date" data-range="${id}" value="${v}"></label>`;
  return `<article class="panel card"><div class="row wrap range">${chip("month", "This month")}${chip("last", "Last month")}${chip("30", "Last 30 days")}${chip("all", "All")}
      <span class="grow"></span>${date("from", "From", range.from)}${date("to", "To", range.to)}</div></article>
    <div class="grid2 mid">
    <article class="panel card"><div class="row" style="justify-content: space-between"><h3 class="card-h serif">Credit usage</h3>
        <span><span class="faint small">${all.length} session${all.length === 1 ? "" : "s"} · used </span><b>${credits(total)}</b>${added ? ` <span class="faint small">· added ${credits(added)}</span>` : ""}</span></div>
      <table class="ledger"><thead><tr><th>Session</th><th>When</th><th>Level</th><th class="num">Credits</th></tr></thead><tbody>${body}</tbody></table>
      ${all.length > 10 ? `<div><button class="ghost" data-act="ledger">${S.ledgerAll ? "Show less" : "Show more"}</button></div>` : ""}
      ${short ? `<span class="faint small">The list goes back to ${new Date(every[every.length - 1].at * 1000).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" })}.</span>` : ""}</article>
    <article class="panel card"><h3 class="card-h serif">Usage by level</h3>
      <div class="split">${use.map(([id, , v]) => `<span class="t-${id}" style="width: ${tot ? (100 * v / tot).toFixed(1) : 0}%"></span>`).join("")}</div>
      ${use.map(([id, label, v]) => `<div class="row"><i class="swatch t-${id}"></i><span class="grow">${label}</span><b>${credits(v)}</b></div>`).join("")}</article></div>`;
}
function syllabusCard(d) {
  const y = d.syllabus;
  const rows = d.subjects.map((s) => `<button class="subj-row k-${s.key}" data-subject="${s.code}" title="${esc(s.name)}: ${s.started} of ${s.total} started, ${s.mastered} mastered">` +
    `<span>${esc(s.name)}</span><span class="dualbar"><span class="cov" style="width: ${s.pct}%"></span><span style="width: ${s.mastered_pct}%"></span></span>` +
    `<span class="small vals">${s.pct}% · <b>${s.mastered_pct}%</b></span></button>`).join("");
  return `<article class="panel card" aria-label="Syllabus"><div class="row" style="justify-content: space-between"><h3 class="card-h serif">Syllabus</h3>
      <button class="ghost" data-nav="progress">Progress</button></div>
    <div class="row wrap" style="gap: 20px">
      <div class="ringbox">${ring(y.pct, "math", 112, null, null, `${y.pct}% of objectives started`)}<span class="faint small">Started</span></div>
      <div class="ringbox">${ring(y.mastered_pct, "good", 112, null, null, `${y.mastered_pct}% mastered`)}<span class="faint small">Mastered</span></div>
      <div class="subj-rows">${rows}</div></div>
    <span class="faint small">${y.started} of ${y.total} objectives started · ${y.mastered} mastered</span></article>`;
}
function weekCard(d) {
  const mins = d.week_days.reduce((a, w) => a + w.minutes, 0), mx = Math.max(30, ...d.week_days.map((w) => w.minutes));
  return `<article class="panel card"><div class="row" style="justify-content: space-between"><h3 class="card-h serif">This week</h3><b>${Math.floor(mins / 60)} h ${mins % 60} m</b></div>
    <div class="weekchart">${d.week_days.map((w) => `<div class="${w.today ? "today" : ""}" title="${w.minutes} min" style="height: ${(100 * w.minutes / mx).toFixed(0)}%"></div>`).join("")}</div>
    <div class="days">${d.week_days.map((w) => `<span>${w.label}</span>`).join("")}</div>
    <span class="muted small">${d.streak ? d.streak + "-day streak" : "Start a streak today"}</span></article>`;
}
// the latest three only, in a small card: paused sessions must never take over the Dashboard
function pausedCard(d) {
  if (!d.unfinished.length) return "";
  const rows = d.unfinished.slice(0, 3).map((u) => `<div class="att"><span class="grow"><b>${esc(u.subject_name)}</b><span class="faint small">${esc(u.codes || "")}</span></span>` +
    `<button class="ghost" data-act="resume" data-id="${u.session_id}">Resume</button>` +
    `<button class="ghost sq" data-menu="unfinished" data-id="${u.session_id}" aria-label="More">${ic("chev", 14, 2, 'style="transform: rotate(90deg)"')}</button></div>`).join("");
  const older = d.unfinished.length - 3;
  return `<article class="panel card paused" aria-label="Paused sessions"><h3 class="card-h serif">Paused sessions</h3><div>${rows}</div>` +
    `${older > 0 ? `<span class="faint small">${older} older not shown</span>` : ""}</article>`;
}
function forecastCard(d) {
  const f = d.forecast;
  const attention = d.attention.map((a) => `<div class="att"><span class="grow"><b title="${esc(a.text)}">${esc(a.title)}</b><span class="faint small">${esc(a.subject_name)} · ${a.why}</span></span>` +
    `<button class="ghost" data-start='${esc(JSON.stringify({ subject: a.subject_code, lo_id: a.lo_id, session_type: a.session_type }))}'>Practise</button></div>`).join("") ||
    `<span class="faint small">Nothing needs attention.</span>`;
  return `<article class="panel card"><h3 class="card-h serif">Forecast</h3>
    <div class="forecast serif">${f.date || "–"}</div>
    <span class="muted small">${f.date ? `Every objective started by then, at ${f.per_week} new a week (last 4 weeks)` : f.remaining ? "Finish a few lessons to see a forecast." : "Every objective has been started."}</span>
    <h3 class="card-h serif" style="margin-top: 8px">Needs attention</h3>${attention}</article>`;
}
function renderToday(d, anim = "enter") {
  if (!d.curriculum) {
    return `<div class="page enter"><div><span class="faint small">${esc(d.date)}</span><h1 class="h1 serif">${esc(d.greeting)}.</h1></div>` +
      `<div class="panel empty">${ic("learn", 34, 1.6)}<b style="font-size: 17px">${(S.shell || {}).role === "student" ? "Get the content to begin" : "Load the curriculum to begin"}</b>` +
      loadCurriculumBtn() + `</div></div>`;
  }
  const todo = d.plan.filter((p) => !p.done), done = d.plan.filter((p) => p.done);
  const first = todo[0];
  const bars = d.plan.map((p) => `<span style="width: 22px; height: 6px; border-radius: 3px; background: ${p.done ? "var(--hl)" : "var(--track)"}"></span>`).join("");
  const nextCard = first ? `<article class="panel hero">
      <div class="row wrap">${badge(first)}${chip(first.kind_icon, first.kind)}${chip("clock", first.minutes + " min")}${first.questions ? chip("doc", first.questions, "", first.questions + " questions from your books") : ""}</div>
      <h2 class="h2 serif" title="${esc(first.text)}">${esc(first.title)}</h2>
      <div class="row"><button class="btn" data-start='${esc(JSON.stringify({ subject: first.subject_code, lo_id: first.lo_id, session_type: first.session_type }))}'>${ic("play", 15)}Start</button>
      <button class="ghost sq" data-act="choose" data-subject="${first.subject_code}" aria-label="Choose something else" title="Choose something else">${ic("shuffle", 18)}</button></div>
    </article>` : `<article class="panel hero"><span class="row">${ic("check", 22, 2.4, 'style="color: var(--good)"')}<h2 class="h2 serif">All done today</h2></span>
      <div><button class="ghost" data-act="choose">${ic("learn", 16)}Learn something else</button></div></article>`;
  const rows = todo.slice(1).map((p) => `<div class="li">${tile(p)}<span class="grow" style="font-weight: 600" title="${esc(p.text)}">${esc(p.title)}</span>${chip(p.kind_icon, p.kind, "flat")}` +
    `<button class="ghost sq" aria-label="Start" data-start='${esc(JSON.stringify({ subject: p.subject_code, lo_id: p.lo_id, session_type: p.session_type }))}'>${ic("play", 14)}</button></div>`)
    .concat(done.map((p) => `<div class="li">${tile(p)}<span class="grow done-title" title="${esc(p.text)}">${esc(p.title)}</span>${ic("check", 20, 2.4, 'style="color: var(--good)" role="img" aria-label="Done"')}</div>`)).join("");
  const side =
    ((S.shell || {}).review ? `<button class="panel" data-nav="review" style="all: unset; cursor: pointer; box-sizing: border-box; background: var(--surf); border: 1px solid var(--line); border-radius: 14px; padding: 16px 18px; display: flex; gap: 14px; align-items: center">
      <span class="tile" style="background: var(--hlSoft); color: var(--hlInk); width: 40px; height: 40px">${ic("review", 20)}</span>
      <span class="grow row" style="align-items: baseline; gap: 8px"><span style="font-size: 26px; font-weight: 700">${S.shell.review}</span><span class="muted">to check</span></span>${ic("chev", 16, 2, 'class="faint"')}</button>` : "") +
    (d.missing_reports ? `<button class="panel" data-legacy="history" style="all: unset; cursor: pointer; box-sizing: border-box; background: var(--surf); border: 1px solid var(--line); border-radius: 14px; padding: 14px 18px; display: flex; gap: 12px; align-items: center">
      ${ic("paste", 18)}<span class="grow"><b>${d.missing_reports}</b> <span class="muted">reports missing</span></span>${ic("chev", 16, 2)}</button>` : "");
  return `<div class="page dash ${anim}">
    <header class="row wrap" style="justify-content: space-between; gap: 24px">
      <div style="display: flex; flex-direction: column; gap: 4px"><span class="faint small">${esc(d.date)}</span>
      <h1 class="h1 serif">${esc(d.greeting)}${d.name ? ", " + esc(d.name) : ""}.</h1></div>
      <div class="row" style="gap: 18px"><span class="row" style="gap: 5px" title="${done.length} of ${d.plan.length} planned sessions done today">${bars}<span class="small muted" style="margin-left: 6px; font-variant-numeric: tabular-nums">${done.length}/${d.plan.length}</span></span>
      ${first ? `<button class="btn" data-start='${esc(JSON.stringify({ subject: first.subject_code, lo_id: first.lo_id, session_type: first.session_type }))}'>${ic("play", 15)}Start</button>` : ""}</div>
    </header>
    <div class="grid2 one">${syllabusCard(d)}</div>
    <div class="grid3">
      <section class="stack main-col" aria-label="Continue">${nextCard}${rows ? `<div class="panel list">${rows}</div>` : ""}${side}</section>
      <div class="stack">${weekCard(d)}${pausedCard(d)}</div>${forecastCard(d)}
    </div></div>`;
}

// ------------------------------------------------------------------ learn
async function loadLearn(opts = {}) {
  const L = S.learn;
  if (opts.subject) { if (opts.subject !== L.subject) { L.strand = L.topic = L.lo = null; } L.subject = opts.subject; }
  if (!L.subject) L.subject = "MATH";
  if (opts.lo_id) L.lo = opts.lo_id;
  const d = await api("learn", { subject: L.subject });
  if (!d) return;
  L.data = d;
  // choose what to show: the asked-for objective, else the top suggestion, else the first strand
  const all = d.strands.flatMap((s) => s.chapters.flatMap((c) => c.objectives.map((o) => ({ s, c, o }))));
  const want = L.lo || d.top[0];
  const hit = all.find((x) => x.o.lo_id === want);
  if (hit && (!L.strand || opts.lo_id)) { L.strand = hit.s.name; L.topic = hit.c.topic_id; L.lo = hit.o.lo_id; }
  if (!L.strand && d.strands.length) { L.strand = d.strands[0].name; }
  const st = d.strands.find((s) => s.name === L.strand) || d.strands[0];
  if (st && !st.chapters.find((c) => c.topic_id === L.topic)) {
    const ch = st.chapters.find((c) => c.suggested) || st.chapters.find((c) => c.level < 4) || st.chapters[0];
    L.topic = ch ? ch.topic_id : null;
  }
  const ch = st ? st.chapters.find((c) => c.topic_id === L.topic) : null;
  if (ch && !ch.objectives.find((o) => o.lo_id === L.lo)) {
    const best = ch.objectives.filter((o) => o.rank !== null).sort((a, b) => a.rank - b.rank)[0] || ch.objectives.find((o) => o.state !== "done") || ch.objectives[0];
    L.lo = best ? best.lo_id : null;
  }
  L.obj = L.lo ? await api("objective", { lo_id: L.lo }) : null;
  L.type = L.obj ? L.obj.session_type : null;
  $("#view").innerHTML = renderLearn();
}
function renderLearn(anim = "enter") {
  const L = S.learn, d = L.data;
  const key = d.key;
  const tabs = [["MATH", "math", "Maths"], ["ENG", "eng", "English"], ["SCI", "sci", "Science"]].map(([c, k, n]) =>
    `<button class="tab ${c === L.subject ? "on" : ""}" role="tab" aria-selected="${c === L.subject}" data-learn-subject="${c}"><span class="dot k-${k}"></span>${n}</button>`).join("");
  if (!d.strands.length) {
    return `<div class="page enter"><div class="tabs" role="tablist">${tabs}</div><div class="panel empty">${ic("learn", 34, 1.6)}<b>No objectives for this subject yet</b>` +
      loadCurriculumBtn() + `</div></div>`;
  }
  const st = d.strands.find((s) => s.name === L.strand) || d.strands[0];
  const ch = st.chapters.find((c) => c.topic_id === L.topic) || st.chapters[0];
  const strands = d.strands.map((s) => `<button class="strand k-${key} ${s.name === st.name ? "on" : ""}" data-strand="${esc(s.name)}" title="${s.started} of ${s.total} started">` +
    `<span class="mini">${mini(s.pct)}<span class="ic">${ic(s.icon, 14, 2)}</span></span>` +
    `<span class="grow" style="display: flex; flex-direction: column; gap: 5px; text-align: left"><span>${esc(s.name)}</span>${meter(s.level)}</span>` +
    `${s.suggested ? `<span title="Suggested" style="color: var(--hlInk)">${ic("star", 14, 2)}</span>` : ""}</button>`).join("");
  const pills = st.chapters.map((c) => `<button class="cpill ${c.topic_id === ch.topic_id ? "on" : ""}" data-topic="${c.topic_id}">${esc(c.name)} <span style="opacity: .6">${c.started}/${c.total}</span></button>`).join("");
  const nodes = ch.objectives.map((o) => {
    const isNext = L.data.top[0] === o.lo_id;
    const state = isNext ? "next" : o.state;
    const icon = o.state === "done" ? ic("check", 18, 2.8) : o.state === "review" ? ic("flag", 15, 2) : o.state === "due" ? ic("revise", 15, 2) : "";
    const titles = { done: "Mastered", next: "Up next", once: "80% once, confirm on a later day", review: "Needs another look", due: "Revision due", learning: "In progress", new: "Not started" };
    return `<li><button class="node k-${key} ${o.lo_id === L.lo ? "sel" : ""} ${isNext ? "next" : ""}" data-lo="${o.lo_id}">` +
      `<span class="ns ${state}" title="${titles[state]}">${isNext ? "" : icon}</span>` +
      `<span class="grow" style="font-weight: 600; text-align: left" title="${esc(o.text)}">${esc(o.title)}</span>` +
      `${isNext ? `<span class="small" style="color: var(--hlInk); font-weight: 600">Up next</span>` : ""}${badge(o)}</button></li>`;
  }).join("");
  return `<div class="page ${anim}" style="gap: 22px; max-width: none">
    <div class="tabs" role="tablist" aria-label="Subject">${tabs}</div>
    <div class="learn">
      <section class="strands" aria-label="Strands">${strands}</section>
      <section class="chapter-col" id="chapter" aria-label="${esc(ch.name)}">${renderChapterBody(st, ch, pills, nodes)}</section>
      <aside class="panel detail" id="detail" aria-label="Objective">${renderDetail()}</aside>
    </div></div>`;
}
function renderChapterBody(st, ch, pills, nodes) {
  return `<div><span class="faint small">${esc(st.name)}</span><h1 class="h2 serif" style="font-size: 42px">${esc(ch.name)}</h1></div>
    <div class="row wrap" style="gap: 8px">${pills}</div><ol class="path">${nodes}</ol>`;
}
function renderDetail() {
  const o = S.learn.obj;
  if (!o) return `<span class="faint">Choose an objective</span>`;
  const types = o.types.filter((t) => ["retrieval", "practice", "tutoring"].includes(t.key) || t.key === o.session_type).slice(0, 3);
  if (!types.find((t) => t.key === S.learn.type)) types[types.length - 1] = o.types.find((t) => t.key === S.learn.type) || types[types.length - 1];
  const kinds = types.map((t) => `<button class="kind ${t.key === S.learn.type ? "on" : ""}" data-type="${t.key}" aria-pressed="${t.key === S.learn.type}">${ic(t.icon, 16)}${t.word}</button>`).join("");
  const stateChip = { due: chip("revise", "Revision due", "warn"), review: chip("flag", "Needs another look", "warn"), done: chip("star", "Mastered", "flat"), once: chip("target", "Confirm later", "flat") }[o.state] || "";
  const pre = o.prerequisites.length ? `<span class="row faint" style="margin-left: auto; gap: 4px" title="Builds on">${ic("link", 14)}${o.prerequisites.slice(0, 2).map(badge).join("")}</span>` : "";
  return `<div class="row wrap" style="gap: 8px">${badge(o)}${stateChip}</div>
    <h2 class="h3 serif">${esc(o.title)}</h2>
    <div class="stats3">
      <div class="stat" title="Last assessment score"><span class="faint">${ic("target", 16)}</span><b>${o.last_score === null || o.last_score === undefined ? "–" : Math.round(o.last_score) + "%"}</b></div>
      <div class="stat" title="Sessions so far"><span class="faint">${ic("chat", 16)}</span><b>${o.sessions}</b></div>
      <div class="stat" title="Questions from your books"><span class="faint">${ic("doc", 16)}</span><b>${o.questions}</b></div></div>
    <div class="kinds" role="group" aria-label="Kind of session">${kinds}</div>
    <div class="row">${chip("chat", o.tutor)}${chip("clock", o.minutes + " min")}${pre}</div>
    <button class="btn block" data-start='${esc(JSON.stringify({ subject: o.subject_code, lo_id: o.lo_id }))}' data-use-type="1">${ic("play", 15)}Start</button>
    <details><summary>Official wording</summary><p>${esc(o.text)}</p>${o.reason ? `<p class="faint">${esc(o.reason)}</p>` : ""}</details>`;
}
async function pickObjective(lo) {
  S.learn.lo = lo;
  S.learn.obj = await api("objective", { lo_id: lo });
  S.learn.type = S.learn.obj ? S.learn.obj.session_type : null;
  document.querySelectorAll(".node").forEach((n) => n.classList.toggle("sel", Number(n.dataset.lo) === lo));
  const det = $("#detail"); det.innerHTML = renderDetail(); det.classList.remove("enter-r"); void det.offsetWidth; det.classList.add("enter-r");
}

// ------------------------------------------------------------------ clicks
document.addEventListener("change", (e) => {                 // v0.26.0: the Credits date range
  const id = e.target.dataset && e.target.dataset.range;
  if (!id) return;
  S.range = { ...(S.range || rangeOf("month")), key: "", [id]: e.target.value };
  S.ledgerAll = false;
  showWallet(S.wallet);
});
document.addEventListener("click", async (e) => {
  const t = e.target.closest("button, a");
  if (!t) return;
  const ds = t.dataset;
  if (ds.nav) { go(ds.nav); return; }
  if (ds.level) { await api("set_level", { level: ds.level }); return; }
  if (ds.legacy) { api("open_legacy", { page: ds.legacy }); return; }
  if (ds.menu === "mode") { modeMenu(t); return; }
  if (ds.menu === "unfinished") {
    openMenu(t, `<button data-act="end-later" data-id="${ds.id}">${ic("pause", 16)}End now, add report later</button>` +
      `<button data-act="abandon" data-id="${ds.id}" style="color: var(--bad)">${ic("stop", 16)}Abandon session</button>`);
    return;
  }
  if (ds.start) {
    const a = JSON.parse(ds.start);
    if (ds.useType && S.learn.type) a.session_type = S.learn.type;
    t.disabled = true; await api("start", a); t.disabled = false;
    return;
  }
  if (ds.subject && t.classList.contains("subj-row")) { go("learn", { subject: ds.subject }); return; }
  if (ds.learnSubject) { go("learn", { subject: ds.learnSubject }); return; }
  if (ds.strand) {
    const L = S.learn; L.strand = ds.strand; L.topic = null; L.lo = null;
    const st = L.data.strands.find((s) => s.name === ds.strand);
    const ch = st.chapters.find((c) => c.suggested) || st.chapters.find((c) => c.level < 4) || st.chapters[0];
    L.topic = ch.topic_id;
    const best = ch.objectives.filter((o) => o.rank !== null).sort((a, b) => a.rank - b.rank)[0] || ch.objectives.find((o) => o.state !== "done") || ch.objectives[0];
    L.lo = best.lo_id; L.obj = await api("objective", { lo_id: L.lo }); L.type = L.obj ? L.obj.session_type : null;
    $("#view").innerHTML = renderLearn("");
    $("#chapter").classList.add("enter-r"); $("#detail").classList.add("enter-r");
    return;
  }
  if (ds.topic) {
    const L = S.learn; L.topic = Number(ds.topic);
    const st = L.data.strands.find((s) => s.name === L.strand);
    const ch = st.chapters.find((c) => c.topic_id === L.topic);
    const best = ch.objectives.filter((o) => o.rank !== null).sort((a, b) => a.rank - b.rank)[0] || ch.objectives.find((o) => o.state !== "done") || ch.objectives[0];
    L.lo = best.lo_id; L.obj = await api("objective", { lo_id: L.lo }); L.type = L.obj ? L.obj.session_type : null;
    $("#view").innerHTML = renderLearn("");
    $("#chapter").classList.add("enter-r"); $("#detail").classList.add("enter-r");
    return;
  }
  if (ds.lo) { pickObjective(Number(ds.lo)); return; }
  if (ds.type) { S.learn.type = ds.type; $("#detail").innerHTML = renderDetail(); return; }
  switch (ds.act) {
    case "theme": {
      const light = !document.body.classList.contains("t-light");
      const theme = light ? "light" : "dark";
      await api("set_theme", { theme });
      if (!(S.shell || {}).high_contrast) applyTheme(theme, false);
      S.shell = Object.assign(S.shell || {}, { theme });
      renderSide(); break;
    }
    case "data": closeMenus(); await api("set_data", { demo: ds.v === "1" }); break;
    case "role": closeMenus(); await api("set_role", { role: ds.v }); break;
    case "sharing": closeMenus(); go("settings"); api("open_legacy", { page: "settings", card: "content" }); break;
    case "resume": api("resume", { session_id: Number(ds.id) }); break;
    case "end-later": closeMenus(); await api("end_later", { session_id: Number(ds.id) }); break;
    case "abandon": closeMenus(); await api("abandon", { session_id: Number(ds.id) }); break;
    case "choose": go("learn", ds.subject ? { subject: ds.subject } : {}); break;
    case "update": api("open_update"); break;
    case "topup": await api("topup"); break;
    case "wallet": showWallet({ state: "loading" }); loadWallet(); break;
    case "ledger": S.ledgerAll = !S.ledgerAll; showWallet(S.wallet); break;
    case "range": S.range = rangeOf(ds.v); S.ledgerAll = false; showWallet(S.wallet); break;
    case "content": api("open_content"); break;
  }
});

// ------------------------------------------------------------------ events from the app
function onEvent(name, payload) {
  let p = null; try { p = payload ? JSON.parse(payload) : null; } catch (e) { p = payload; }
  if (name === "shell") {
    S.shell = p; applyTheme(p.theme, p.high_contrast); document.body.dataset.learner = p.learner ? "1" : ""; renderSide();
  } else if (name === "wallet") {
    showWallet(p);
  } else if (name === "data") {
    if (S.screen === "today" && S.active === "today") loadToday();
    else if (S.screen === "learn" && S.active === "learn") loadLearn({});
  } else if (name === "go") {
    go(p.screen, Object.assign({ fromApp: true }, p.args || {}));
  } else if (name === "active") {
    S.active = p.group; renderSide();
  }
}

function boot() {
  new QWebChannel(qt.webChannelTransport, async (ch) => {
    bridge = ch.objects.bridge;
    bridge.event.connect(onEvent);
    const sh = await api("shell");
    if (sh) { S.shell = sh; applyTheme(sh.theme, sh.high_contrast); document.body.dataset.learner = sh.learner ? "1" : ""; }
    renderSide();
    loadWallet();
    await go("today", { fromApp: true });
    document.body.dataset.ready = "1";
    api("ready");
  });
}
if (window.qt && window.qt.webChannelTransport) boot();
