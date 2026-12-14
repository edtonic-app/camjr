/* CamJr Studio, the six-tab screens (10 Dec 2026). Plain JavaScript; everything comes from the app through window.bridge. */
"use strict";

const S = { view: "qp", boot: null, subject: "", rid: null, item: null, page: 1, role: "", dirty: false, filters: {},
  open: new Set(), upd: { files: new Set(), los: new Set() }, showAll: false, lo: null, mode: null, shared: null, chat: [], sim: [], chapter: "", piclo: "", picsubject: "", angle: 0, month: 0, sel: new Set(), tickets: {}, n: 0 };
let bridge = null;

const SLOW = new Set(["boot", "usage", "users", "save_user", "conf", "save_conf", "exact_prompt", "test_prompt", "simulate",
  "page", "sync_wait", "updates",
  "instructions", "voice", "notes_status", "publish_instructions", "publish_voice", "publish_notes", "undo_part", "preview_instructions"]);
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const rs = (x) => "₹" + Number(x || 0).toLocaleString("en-IN", { maximumFractionDigits: 2 });
const day = (iso) => (iso ? new Date(iso).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" }) : "");
const can = (...p) => p.some((x) => (S.boot?.me?.permissions || []).includes(x));
const subjectName = (c) => S.boot?.subjects?.[c] || c;
const badge = (cls, text) => `<span class="badge b-${cls}">${esc(text)}</span>`;
const statusBadge = (s) => badge(s, S.boot.words.status[s] || s);
const ITEM_WORDS = { auto: "Auto-accepted", review: "Needs a look", approved: "Approved", doubt: "Doubt", rejected: "Rejected" };
const opt = (value, label, chosen) => `<option value="${esc(value)}"${String(value) === String(chosen ?? "") ? " selected" : ""}>${esc(label)}</option>`;
const subjectSelect = (id, chosen, all) => `<select id="${id}" aria-label="Subject">${all ? opt("", "All subjects", chosen) : ""}${Object.entries(S.boot.subjects).map(([k, v]) => opt(k, v, chosen)).join("")}</select>`;
const chapterSelect = (id, subject, chosen) => `<select id="${id}" aria-label="Syllabus chapter">${opt("", "Not chosen", chosen)}${S.boot.chapters.filter((c) => !subject || c.subject === subject).map((c) => opt(c.key, `${subjectName(c.subject)} - ${c.name}`, chosen)).join("")}</select>`;
const val = (id) => ($("#" + id) ? $("#" + id).value.trim() : "");

function toast(msg) {
  const t = $("#toast");
  t.textContent = msg; t.classList.remove("hidden");
  clearTimeout(S.toastTimer); S.toastTimer = setTimeout(() => t.classList.add("hidden"), Math.min(9000, 2500 + msg.length * 40));
}

// ------------------------------------------------------------------ talking to the app
function raw(method, args) {
  return new Promise((resolve) => {
    bridge.call(method, JSON.stringify(args), (r) => {
      let o; try { o = JSON.parse(r); } catch (e) { o = { ok: false, error: String(e) }; }
      resolve(o);
    });
  });
}
/** The answer, or null after showing why not. */
async function api(action, args = {}) {
  let o;
  if (SLOW.has(action)) {
    const ticket = String(++S.n);
    const waiting = new Promise((resolve) => { S.tickets[ticket] = resolve; });
    const started = await raw("studio2_slow", { ticket, action, args });
    o = started.ok ? await waiting : started;
  } else o = await raw("studio2", { action, args });
  if (!o.ok) { toast(o.error); return null; }
  return o.data ?? true;
}
function onEvent(name, payload) {
  const data = payload ? JSON.parse(payload) : null;
  if (name === "studio2_done") { const f = S.tickets[data.ticket]; delete S.tickets[data.ticket]; if (f) f(data); }
  if (name === "studio2_job") showJob(data);
  if (name === "studio2_sync") showSync(data);
  if (name === "legacy") S.legacy = data && data.page;        // a classic screen is covering the area below the tabs
  if (name === "go") S.legacy = null;
}
function showJob(job) {
  const el = $("#job");
  clearTimeout(S.jobTimer);
  if (!job) { el.classList.add("hidden"); return; }
  el.classList.remove("hidden");
  el.classList.toggle("error", !!job.error);
  if (job.items) {
    S.liveRun = job;
    const box = $("#run-report");
    if (box) box.innerHTML = runReport(job);
  }
  const see = job.items && S.view !== "updates" ? `<button class="btn small" data-act="go" data-view="updates">See the list</button>` : "";
  const bar = job.items && job.running ? `<progress max="${job.items.length}" value="${job.at || 0}"></progress>` : "";
  if (job.running) { el.innerHTML = `<span class="grow"><b>${esc(job.label)}</b> · ${esc(job.progress)}</span>${see}${bar}`; S.jobRunning = true; return; }
  el.innerHTML = `<span class="grow"><b>${esc(job.label)}</b> · ${esc(job.error || job.done)}</span>${see}<button class="btn small" data-act="hide-job">Close</button>`;
  if (!job.error && !job.items) S.jobTimer = setTimeout(() => el.classList.add("hidden"), 8000);
  if (S.jobRunning) {
    S.jobRunning = false;
    if (["Signing in", "Connecting Google Drive"].includes(job.label)) start(); else if (!S.dirty) render();
  }
}
function showSync(s) {
  const el = $("#sync");
  el.textContent = s.message;
  const bad = s.state === "error" || s.state === "warn";
  el.classList.toggle("error", bad);
  el.title = bad ? `${s.message}\nClick to try again` : "Click to look for new work now";
  if (bad && s.message !== S.syncProblem) toast(s.message);       // the line at the top is too short for the whole of it
  S.syncProblem = bad ? s.message : "";
  el.classList.toggle("hidden", !s.message);
  if (!["ok", "warn"].includes(s.state) || !(s.first || s.got)) return;
  // new work has arrived: show it, unless something is being typed
  if (s.first) start();
  else if (!S.dirty && $("#modal").classList.contains("hidden") && !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) start();
}

// ------------------------------------------------------------------ frame
async function start() {
  const boot = await api("boot");
  if (!boot) return;
  S.boot = boot;
  const me = boot.me;
  $("#who").textContent = me.email ? `${me.owner ? "Owner" : me.email} · ${me.roles.join(", ").replaceAll("_", " ")}${boot.folder_ok && !boot.drive ? " · " + boot.folder : ""}` : "Not signed in";
  $("#publish-btn").classList.toggle("hidden", !can("publish"));
  if (boot.job?.running) showJob(boot.job);
  showSync(boot.drive && boot.me.email ? { state: boot.sync.state, message: boot.sync.message || "Shared Drive" } : { message: "" });
  S.mode = S.mode || boot.modes[0]?.id;
  await render();
  document.body.dataset.ready = "1";
}
function go(view, extra = {}) {
  if (S.dirty && !S.leaving) { ask("Leave without saving?", "Your edits on this screen are not saved.", "Leave", () => { S.dirty = false; go(view, extra); }); return; }
  if (S.legacy) { S.legacy = null; raw("studio_home", {}); }
  Object.assign(S, { view, rid: null, dirty: false, sel: new Set() }, extra);
  $("#main").scrollTop = 0;
  render();
}
async function render() {
  const main = $("#main");
  $$("#tabs button").forEach((b) => b.classList.toggle("on", b.dataset.view === S.view));
  if (!S.boot.me.email) {
    main.innerHTML = `<div class="card empty"><h1>Sign in to CamJr Studio</h1><p>Use the Google account your invitation was sent to.</p>
      <button class="btn gold" data-act="sign-in">Sign in with Google</button>
      <p class="small">Owner, first time on this computer: <button class="btn small ghost" data-act="app-settings">App settings</button> then type the admin key.</p></div>`;
    return;
  }
  if (!S.boot.folder_ok && !["money", "settings"].includes(S.view)) {
    main.innerHTML = S.boot.me.owner ? `<div class="card empty"><h1>Connect your Google Drive</h1>
      <p>Studio keeps the shared work in your Google Drive. You do this once; the people you invite only sign in.</p>
      <button class="btn gold" data-act="connect-drive">Connect my Google Drive</button>
      <p class="small"><button class="btn small ghost" data-act="choose-folder">Use a folder on this computer instead</button></p></div>`
      : `<div class="card empty"><h1>Not ready yet</h1>
      <p>The owner has not connected the shared Drive. Ask them to open CamJr Studio, Settings, and click “Connect my Google Drive”.</p>
      <button class="btn gold" data-act="restart">Check again</button></div>`;
    return;
  }
  if (S.boot.arriving && !["money", "settings"].includes(S.view)) {
    main.innerHTML = `<div class="card empty"><h1>Getting the shared work…</h1><p>This happens once on this computer. The line at the top shows how far it is.</p>
      <button class="btn" data-act="sync">Try again</button></div>`;
    return;
  }
  const y = main.scrollTop;
  if (S.rid) await resourceView(main);
  else await VIEWS[S.view](main);
  main.scrollTop = y;
}
function modal(html) { const m = $("#modal"); m.innerHTML = `<div class="dialog" role="dialog" aria-modal="true">${html}</div>`; m.classList.remove("hidden"); }
function closeModal() { $("#modal").classList.add("hidden"); $("#modal").innerHTML = ""; }
function ask(title, text, yes, then) {
  S.then = then;
  modal(`<h2>${esc(title)}</h2><p style="white-space:pre-wrap">${esc(text)}</p><div class="bar"><span class="grow"></span>
    <button class="btn ghost" data-act="close">Cancel</button><button class="btn gold" data-act="yes">${esc(yes)}</button></div>`);
}

// ------------------------------------------------------------------ trees: open branches, tick a whole branch
function branch(path, label, body, { check = false, count = "", open = false, all = false } = {}) {
  const shown = S.open.has(path) || (open && !S.open.has("!" + path));
  return `<details class="node" data-node="${esc(path)}"${shown ? " open" : ""}><summary>
    ${check ? `<input type="checkbox" data-all aria-label="Select all in ${esc(label)}"${all ? " checked" : ""}> ` : ""}<span class="name">${esc(label)}</span> <span class="muted small">${esc(count)}</span></summary>
    <div class="kids">${body}</div></details>`;
}
const groupBy = (list, key) => list.reduce((m, x) => { (m[key(x)] ||= []).push(x); return m; }, {});
const leafBox = (set, id, name) => `<input type="checkbox" data-sel="${esc(id)}" data-set="${set}" aria-label="Select ${esc(name)}"${ticked(set).has(id) ? " checked" : ""}>`;
const ticked = (set) => (set === "rows" ? S.sel : S.upd[set]);
/** After any tick: each branch box shows whether all, some or none of what is under it is ticked. */
function syncTree() {
  $$("details.node").reverse().forEach((d) => {
    const all = $(":scope > summary input[data-all]", d), leaves = $$("input[data-sel]", d);
    if (!all) return;
    const n = leaves.filter((x) => x.checked).length;
    all.checked = n > 0 && n === leaves.length; all.indeterminate = n > 0 && n < leaves.length;
  });
  const top = $("input[data-top]");
  if (top) { const l = $$("#main input[data-sel]"), n = l.filter((x) => x.checked).length; top.checked = n > 0 && n === l.length; top.indeterminate = n > 0 && n < l.length; }
}
function tick(box, on) { box.checked = on; ticked(box.dataset.set)[on ? "add" : "delete"](box.dataset.sel); }
function ticksChanged(box) {
  if (box.dataset.sel !== undefined) tick(box, box.checked);
  else {
    const scope = box.dataset.top !== undefined ? $$("#main input[data-sel]") : $$("input[data-sel]", box.closest("details"));
    scope.forEach((x) => tick(x, box.checked));
  }
  syncTree();
  if (S.view === "updates") runBar();
}

// ------------------------------------------------------------------ updates: what changed, what it costs, run
const NOTE_STATE = { current: ["approved", "Done"], changed: ["changed", "Material changed: redo"], new: ["draft", "Not written yet"], empty: ["draft", "Not written (no material)"], failed: ["failed", "Rejected by check"] };
const RUN_STATE = { done: ["approved", "Done"], rejected: ["failed", "Rejected by check"], failed: ["failed", "Failed"], skipped: ["draft", "Not tried"], working: ["changed", "Working now"], waiting: ["draft", "Waiting"] };
/** One line for every file and objective of a run: what happened to it, and why. */
function runReport(run) {
  if (!run?.items?.length) return "";
  const of = (...states) => run.items.filter((i) => states.includes(i.state));
  const line = (i) => `<div class="leaf"><span class="grow">${esc(i.name)}</span>${badge(...RUN_STATE[i.state])}${i.why ? `<div class="why small muted">${esc(i.why)}</div>` : ""}</div>`;
  const part = (key, label, list, open) => list.length ? branch(`run:${key}`, label, list.map(line).join(""), { count: `${list.length}`, open }) : "";
  const tally = [["Done", of("done")], ["Rejected", of("rejected")], ["Failed", of("failed")], ["Not tried", of("skipped")], ["Still to go", of("waiting", "working")]]
    .filter(([, l]) => l.length).map(([label, l]) => `<span><b>${l.length}</b>${label}</span>`).join("");
  return `<div class="card report"><h2>${run.running ? "Running now" : "Last run"}${run.at && !run.running && run.summary ? ` <span class="small muted">${day(run.at)}</span>` : ""}</h2>
    ${run.stopped ? `<div class="flag">${esc(run.stopped)}</div>` : ""}
    <div class="tally">${tally}</div>${run.running ? `<progress max="${run.items.length}" value="${of("done", "rejected", "failed").length}"></progress>` : ""}
    ${part("now", "Working now", of("working"), true)}
    ${part("bad", "Needs another run", of("rejected", "failed", "skipped"), !run.running)}
    ${part("ok", "Done", of("done"), false)}
    ${part("wait", "Waiting", of("waiting"), false)}</div>`;
}
async function updatesView(main) {
  const d = await api("updates");
  if (!d || S.view !== "updates") return;
  S.udata = d;
  S.liveRun = d.job;
  const run = d.job?.running ? d.job : d.last_run;
  const tally = (s) => d.rows.filter((r) => s.includes(r.state)).length;
  const todo = d.rows.filter((r) => r.state !== "current").length;
  const rids = new Set(d.files.map((f) => f.rid));
  S.upd.files = new Set([...S.upd.files].filter((x) => rids.has(x)));
  const rows = d.rows.filter((r) => S.showAll || r.state !== "current");
  S.upd.los = new Set([...S.upd.los].filter((x) => rows.some((r) => r.lo_code === x)));
  const files = Object.entries(groupBy(d.files, (f) => f.subject)).map(([s, list]) => branch(`uf:${s}`, subjectName(s),
    Object.entries(groupBy(list, (f) => f.type)).map(([t, l]) => branch(`uf:${s}:${t}`, HEAD[t],
      l.map((f) => `<div class="leaf">${leafBox("files", f.rid, f.title)}<span class="grow">${esc(f.title)}</span>${badge(f.why === "Reading failed" ? "failed" : "draft", f.why)}<span class="muted small">${f.pages} pages</span></div>`).join(""),
      { check: true, count: `${l.length}`, open: true })).join(""), { check: true, count: `${list.length} file(s)`, open: true })).join("");
  const los = Object.entries(groupBy(rows, (r) => r.subject)).map(([s, list]) => branch(`un:${s}`, subjectName(s),
    Object.entries(groupBy(list, (r) => r.chapter)).map(([c, l]) => branch(`un:${s}:${c}`, c,
      l.map((r) => `<div class="leaf">${leafBox("los", r.lo_code, r.lo_code)}<button class="link" data-act="see-notes" data-id="${esc(r.lo_code)}"><b>${esc(r.lo_code)}</b></button>
        <span class="grow small">${esc(r.lo_text)}<div class="muted">${esc(r.why.join(" · "))}</div></span>${badge(...NOTE_STATE[r.state])}</div>`).join(""),
      { check: true, count: `${l.length}` })).join(""),
    { check: true, count: `${list.filter((r) => r.state !== "current").length} of ${d.rows.filter((r) => r.subject === s).length} to run`, open: true })).join("");
  const select = (key, what, list, chosen, suggested) => `<select data-job="${esc(key)}" data-what="${what}"${can("settings") ? "" : " disabled"}>${list.map(([v, label]) => opt(v, label + (v && v === suggested ? " (suggested)" : ""), chosen)).join("")}</select>`;
  const models = [["", `As now (${d.ai.models.find((m) => m[0] === d.ai.default)?.[1] || "server default"})`], ...d.ai.models];
  const thinking = [["", "As now"], ...d.ai.thinking.map((t) => [t, t[0].toUpperCase() + t.slice(1)])];
  const ai = branch("u:ai", "Model and thinking", `<table><tr><th>Job</th><th>Model</th><th>Thinking</th><th>Suggested</th></tr>
      ${d.ai.jobs.map((j) => `<tr><td>${esc(j.name)}</td><td>${select(j.key, "model", models, j.model, j.suggested)}</td><td>${select(j.key, "thinking", thinking, j.thinking)}</td>
        <td class="small muted">${esc(d.ai.models.find((m) => m[0] === j.suggested)?.[1] || "")}</td></tr>`).join("")}</table>
      <div class="small muted">“As now” leaves it to the server's setting. More thinking costs more.</div>
      ${can("settings") ? `<button class="btn small" data-act="use-suggested">Use the suggested models</button>` : ""}`, {});
  const test = d.maths_test;
  const maths = d.files.some((f) => f.subject === "MATH") && !test.passed
    ? `<div class="card flag">The maths reading test has ${test.model === undefined ? "not been run" : "not passed"}. <button class="btn small" data-act="maths-run">Run it now</button></div>` : "";
  const reports = d.reports.length ? `<div class="card">${branch("u:reports", "Learners said something is wrong", d.reports.map((r) =>
      `<div class="leaf"><b>${esc(r.lo_code)}</b><span class="grow small">${esc((r.question || "").slice(0, 400))}</span><span class="muted small">${r.at ? day(r.at * 1000) : ""}</span></div>`).join(""), { count: `${d.reports.length}` })}</div>` : "";
  main.innerHTML = `<div class="bar"><h1>Updates</h1><span class="muted small">Nothing is sent to the AI until you press Run. Learners get nothing until you publish.</span><span class="grow"></span>
      ${d.cap === null || d.cap === undefined ? "" : `<span class="small">Spent this month ${rs(d.spent)} of ${rs(d.cap)}</span>`}</div>
    ${maths}<div class="card" id="notes-publish"><span class="muted small">Looking at what is on the server…</span></div>${can("publish") ? `<div class="card"><div class="bar"><b>Lesson style for learners</b><select id="u-style">${opt("lean", "Lean: goal-led, no fixed plan", d.lesson_style)}${opt("", "Old: seven-step plan", d.lesson_style)}</select>
      <span class="small muted">Learners get it from your next Publish. Compare them first: Prompt Engineering, then Compare. Not used once the tutor instructions are published.</span></div></div>` : ""}<div id="run-report">${runReport(run)}</div>
    <div class="card"><div class="tally"><span><b>${tally(["current"])}</b>Notes done</span><span><b>${tally(["new", "empty"])}</b>Not written yet</span>
      <span><b>${tally(["failed"])}</b>Rejected by check</span><span><b>${tally(["changed"])}</b>Material changed</span><span><b>${d.files.length}</b>Files to read</span></div>
      <p class="small muted">Everything listed below needs running. ${S.showAll ? "" : "What is already done is hidden."}</p>
      <div class="runbar"><span id="run-sum" class="grow">Nothing selected.</span><button class="btn gold" data-act="run-updates" disabled>Run</button></div>
      <div class="bar"><label><input type="checkbox" data-top> ${S.showAll ? "Select everything, done ones too" : "Select everything that needs running"}</label><span class="grow"></span>
      <label class="small muted"><input type="checkbox" id="u-all"${S.showAll ? " checked" : ""}> Show up-to-date objectives too</label></div>
      <h2>Files to read (${d.files.length})</h2>${files || `<div class="muted">Every file has been read.</div>`}
      <h2>Lesson notes (${todo} to run)</h2>${los || `<div class="muted">${d.rows.length ? "All notes are up to date." : "No syllabus yet. Open Studio on the computer that holds your library."}</div>`}</div>
    <div class="card">${ai}</div>${reports}`;
  syncTree();
  runBar();
  notesPublishCard();
}
/** Lesson notes have their own Publish: only the topics that differ from the server's are sent. */
async function notesPublishCard() {
  const d = await api("notes_status");
  const box = $("#notes-publish");
  if (!d || !box) return;
  box.innerHTML = `<div class="bar" style="margin:0"><b>Lesson notes for learners</b><span class="small">${d.with_notes} topic(s) with notes</span>
      ${d.without_notes ? badge("changed", `Teaching without notes: ${d.without_notes}`) : ""}<span class="grow"></span>
      ${can("publish") && !d.offline ? `<button class="btn gold" data-act="publish-notes"${d.waiting ? "" : " disabled"}>Publish lesson notes${d.waiting ? ` (${d.waiting})` : ""}</button>` : ""}</div>
    <div class="small muted">${d.offline ? esc(d.offline) : !d.rules_live ? "Learners use these once the tutor instructions are published (Prompt Engineering)." : d.waiting ? "Changed since the last publish." : "The server is up to date."}
      A topic without notes is still taught, from its goal alone.</div>`;
}
async function runBar() {
  const rids = [...S.upd.files], los = [...S.upd.los], button = $("[data-act=run-updates]");
  if (!button) return;
  button.disabled = !rids.length && !los.length;
  if (button.disabled) { $("#run-sum").textContent = "Nothing selected."; return; }
  const n = ++S.n;
  S.estimating = n;
  const e = await api("estimate", { rids, los });
  if (!e || S.estimating !== n || !$("#run-sum")) return;
  S.estimate = e;
  $("#run-sum").textContent = `${rids.length} file(s) to read, ${los.length} set(s) of notes · about ${rs(Math.max(1, Math.round(e.total)))} (estimate)`;
}

// ------------------------------------------------------------------ the three libraries
const HEAD = { qp: "Question Papers", textbook: "Textbooks", workbook: "Workbooks" };
async function libraryView(main) {
  const type = S.view;
  const rows = await api("resources", { type, subject: S.subject });
  if (!rows) return;
  const upload = !can("upload") ? "" : `<button class="btn gold" data-act="${type === "qp" ? "upload-papers" : "upload-chapter"}">${type === "qp" ? "Upload papers" : "Upload a chapter"}</button>`;
  const name = (r) => `${esc(r.title)}<div class="muted small">${r.origin === "school" ? "School paper" : "Official"} · ${r.has_qp ? "paper" : "<span class='flag'>no question paper</span>"} · ${r.has_ms ? "mark scheme" : "<span class='flag'>no mark scheme</span>"}</div>`;
  const line = (r) => `<div class="leaf">${leafBox("rows", r.id, r.title)}<button class="link grow" data-act="open" data-id="${esc(r.id)}">${type === "qp" ? name(r) : `${esc(r.chapter_no)}. ${esc(r.chapter_name)}`}</button>
    ${statusBadge(r.status)}<span class="small muted">${r.items ? r.items + " items" : ""}${r.waiting + r.checks.length ? ` · <span class="flag">${r.waiting + r.checks.length} to check</span>` : ""}${r.cost_inr ? " · " + rs(r.cost_inr) : ""} ${day(r.created_at)}</span>
    ${r.error && r.status === "failed" ? `<div class="flag">${esc(r.error)}</div>` : ""}</div>`;
  const second = (r) => (type === "qp" ? (r.year ? String(r.year) : "School and other papers") : r.book || "Book not named");
  const tree = Object.entries(groupBy(rows, (r) => r.subject)).map(([s, list]) => branch(`${type}:${s}`, subjectName(s),
    Object.entries(groupBy(list, second)).sort((a, b) => b[0].localeCompare(a[0], undefined, { numeric: true }) * (type === "qp" ? 1 : -1))
      .map(([g, l]) => branch(`${type}:${s}:${g}`, g, (type === "qp" ? l : [...l].sort((a, b) => String(a.chapter_no).localeCompare(String(b.chapter_no), undefined, { numeric: true }))).map(line).join(""),
        { check: true, count: `${l.length}` })).join(""), { check: true, count: `${list.length}`, open: true })).join("");
  main.innerHTML = `<div class="bar"><h1>${HEAD[type]}</h1>${subjectSelect("f-subject", S.subject, true)}<span class="grow"></span>
    ${can("process") && rows.length ? `<button class="btn" data-act="read-selected">Read selected with AI</button>` : ""}${upload}</div>
    <div class="card">${rows.length ? `<div class="bar"><label><input type="checkbox" data-top> Select all</label></div>${tree}`
    : `<div class="empty">Nothing here yet.${can("upload") ? " Upload a PDF, or bring in your old library from Settings." : ""}</div>`}</div>`;
  syncTree();
}

const baseName = (path) => String(path || "").split(/[\\/]/).pop();
const slotOptions = (chosen) => opt("", "- none -", chosen) + (S.pool || []).map((f) => opt(f, baseName(f), chosen)).join("");
function readPapers() {
  $$("[data-paper]").forEach((card) => {
    const x = S.papers[card.dataset.paper];
    $$("[data-f]", card).forEach((e) => { x[e.dataset.f] = e.value.trim(); });
    $$("[data-slot]", card).forEach((e) => { x[e.dataset.slot] = e.value; });
  });
}
function slotChange(select) {
  readPapers();
  const card = select.closest("[data-paper]"), slot = select.dataset.slot, path = select.value;
  if (path) S.papers.forEach((x, i) => { ["qp", "ms", "insert"].forEach((k) => { if (x[k] === path && !(String(i) === card.dataset.paper && k === slot)) x[k] = ""; }); });
  papersDialog();
}
function papersDialog() {
  const p = S.papers;
  modal(`<h2>Check what you chose</h2>${p.map((x, i) => `<div class="card" data-paper="${i}">
    <div class="grid2"><div><label class="f">Question paper</label><select data-slot="qp">${slotOptions(x.qp)}</select></div>
      <div><label class="f">Mark scheme</label><select data-slot="ms">${slotOptions(x.ms)}</select></div>
      <div><label class="f">Insert (reading texts, if any)</label><select data-slot="insert">${slotOptions(x.insert)}</select></div></div>
    ${(x.qp || x.ms) && (!x.qp || !x.ms) ? `<div class="flag small">Only the ${x.qp ? "question paper" : "mark scheme"} is here. If the ${x.qp ? "mark scheme" : "question paper"} is among the files you chose, pick it above. If you upload it later, Studio joins it to this paper by its year, session and paper number.</div>` : ""}
    <div class="grid4"><div><label class="f">Kind</label><select data-f="origin">${opt("official", "Official", x.origin)}${opt("school", "School", x.origin)}</select></div>
    <div><label class="f">Subject</label><select data-f="subject">${Object.entries(S.boot.subjects).map(([k, v]) => opt(k, v, x.subject)).join("")}</select></div>
    <div><label class="f">Year</label><input data-f="year" value="${esc(x.year)}" size="5"></div>
    <div><label class="f">Session</label><select data-f="session">${opt("", "-", x.session)}${S.boot.sessions.map((s) => opt(s, s, x.session)).join("")}</select></div>
    <div><label class="f">Paper</label><input data-f="paper" value="${esc(x.paper)}" size="3"></div>
    <div><label class="f">Variant</label><input data-f="variant" value="${esc(x.variant)}" size="3"></div>
    <div><label class="f">Title (school papers)</label><input data-f="title" value="${esc(x.title)}"></div>
    <div><label class="f">Chapter (optional)</label><select data-f="chapter">${opt("", "Not chosen", x.chapter)}${S.boot.chapters.map((c) => opt(c.key, `${subjectName(c.subject)} - ${c.name}`, x.chapter)).join("")}</select></div></div></div>`).join("")}
    <p class="muted small">Official papers need year, session and paper number. School papers need a title.</p>
    <div class="bar"><span class="grow"></span><button class="btn ghost" data-act="close">Cancel</button><button class="btn gold" data-act="add-papers">Upload</button></div>`);
}
function chapterDialog(f) {
  const subject = S.subject || "MATH";
  modal(`<h2>${S.view === "textbook" ? "Textbook" : "Workbook"} chapter</h2><div class="small muted">${esc(f.name)}</div>
    <label class="f">Subject</label>${subjectSelect("c-subject", subject, false)}
    <label class="f">Book name</label><input id="c-book" value="${esc(S.book || "")}">
    <div class="grid2"><div><label class="f">Chapter number</label><input id="c-no" value="${esc(f.chapter_no)}"></div>
    <div><label class="f">Chapter name</label><input id="c-name" value="${esc(f.chapter_name)}"></div></div>
    <label class="f">Matching syllabus chapter (optional)</label>${chapterSelect("c-chapter", "", "")}
    <div class="bar" style="margin-top:12px"><span class="grow"></span><button class="btn ghost" data-act="close">Cancel</button>
    <button class="btn gold" data-act="add-chapter" data-path="${esc(f.path)}">Upload</button></div>`);
}

function detailsDialog() {
  const r = S.res;
  const field = (id, label, value) => `<div><label class="f">${label}</label><input data-d="${id}" value="${esc(value ?? "")}" style="width:100%"></div>`;
  const select = (id, label, options) => `<div><label class="f">${label}</label><select data-d="${id}" style="width:100%">${options}</select></div>`;
  const subject = select("subject", "Subject", Object.entries(S.boot.subjects).map(([k, v]) => opt(k, v, r.subject)).join(""));
  const chapter = select("chapter", "Syllabus chapter (optional)", opt("", "Not chosen", r.chapter) + S.boot.chapters.map((c) => opt(c.key, `${subjectName(c.subject)} - ${c.name}`, r.chapter)).join(""));
  const body = r.type === "qp"
    ? select("origin", "Kind", opt("official", "Official", r.origin) + opt("school", "School", r.origin)) + subject + field("year", "Year", r.year)
      + select("session", "Session", opt("", "-", r.session) + S.boot.sessions.map((s) => opt(s, s, r.session)).join(""))
      + field("paper", "Paper number", r.paper) + field("variant", "Variant", r.variant) + field("title", "Title (school papers)", r.origin === "school" ? r.title : "") + chapter
    : subject + field("book", "Book name", r.book) + field("chapter_no", "Chapter number", r.chapter_no) + field("chapter_name", "Chapter name", r.chapter_name) + chapter;
  modal(`<h2>Edit details</h2><div class="grid2">${body}</div>
    <p class="small muted">Nothing is read again. If you change the subject, press “Match to syllabus” afterwards.</p>
    <div class="bar"><span class="grow"></span><button class="btn ghost" data-act="close">Cancel</button><button class="btn gold" data-act="save-details">Save</button></div>`);
}

// ------------------------------------------------------------------ one file: the page beside what was read
async function resourceView(main) {
  const r = await api("resource", { rid: S.rid });
  if (!r) { S.rid = null; return; }
  S.res = r;
  const roles = Object.keys(r.files);
  if (!roles.includes(S.role)) { S.role = roles[0]; S.page = 1; }
  const read = r.status !== "not_processed" && r.status !== "processing";
  const mathsWarn = r.subject === "MATH" && !S.boot.maths_test.passed
    ? `<div class="flag">The maths reading test has not been passed yet (Settings). Check numbers, fractions and powers against the page.</div>` : "";
  main.innerHTML = `<div class="bar"><button class="btn ghost" data-act="back">← Back</button><h1>${esc(r.title)}</h1>${statusBadge(r.status)}<span class="grow"></span>
      ${can("upload") && r.type === "qp" && r.has_qp && !r.has_ms ? `<button class="btn" data-act="add-ms">Add mark scheme</button>` : ""}
      ${can("upload") && r.type === "qp" && r.has_ms && !r.has_qp ? `<button class="btn" data-act="add-qp">Add question paper</button>` : ""}
      ${can("upload") && r.type === "qp" && !r.has_insert ? `<button class="btn" data-act="add-insert">Add insert</button>` : ""}
      ${can("upload") && r.type === "qp" && r.has_qp !== r.has_ms ? `<button class="btn" data-act="join">Join with ${r.has_qp ? "its mark scheme" : "its question paper"}</button>` : ""}
      ${can("process") ? `<button class="btn" data-act="read">${read ? "Read again" : "Read with AI"}</button>` : ""}
      ${can("process") && read ? `<button class="btn" data-act="match">Match to syllabus</button>` : ""}
      ${can("process") && read && r.type !== "qp" ? `<button class="btn" data-act="generate">Draft new questions</button>` : ""}
      ${can("approve") && read ? `<button class="btn good" data-act="approve-doc">Approve file</button>` : ""}
      ${can("upload") ? `<button class="btn" data-act="details">Edit details</button><button class="btn bad" data-act="remove">Remove</button>` : ""}</div>
    ${mathsWarn}
    <div class="split"><div class="card sticky"><div class="bar">${roles.map((k) => `<button class="btn small${k === S.role ? " on" : ""}" data-act="role" data-id="${k}">${{ qp: "Question paper", ms: "Mark scheme", insert: "Insert", chapter: "Chapter" }[k]}</button>`).join("")}
        <span class="grow"></span><button class="btn small" data-act="prev">‹</button><span id="pageno" class="small"></span><button class="btn small" data-act="next">›</button></div>
        <div class="page" id="page"><div class="empty">Loading the page…</div></div></div>
      <div><div class="card"><div class="bar"><span class="muted small">${esc(subjectName(r.subject))} · assigned to</span><input id="assign" value="${esc(r.assigned)}" placeholder="email" size="22">
          <button class="btn small" data-act="assign">Save</button><span class="grow"></span><span class="muted small" title="${esc(r.source_link)}">AI cost ${rs(r.cost_inr)}</span></div>
          ${r.error && r.status === "failed" ? `<div class="flag">Reading failed: ${esc(r.error)}</div>` : ""}
          ${r.checks.map((c) => `<div class="bar" style="margin:2px 0"><span class="flag">⚠ ${esc(c.text)}</span>${can("approve") ? `<button class="btn small" data-act="dismiss" data-id="${esc(c.code)}">I have checked this</button>` : ""}</div>`).join("")}
          ${r.type === "qp" && read && can("review", "approve") ? `<div class="bar" style="margin:6px 0 0"><span class="small muted">Paper total marks</span><input id="total" value="${esc(r.total_marks || "")}" size="5"><button class="btn small" data-act="set-total">Check marks</button></div>` : ""}</div>
        ${r.items.map(itemCard).join("") || `<div class="card empty">Not read yet.</div>`}</div></div>`;
  showPage();
}
function itemCard(i) {
  const m = i.mapping, paper = S.res.type === "qp";
  const name = i.origin === "generated" ? "AI draft" : paper ? `Question ${i.number}${i.sub ? " (" + i.sub + ")" : ""}` : `${i.type}${i.number ? " " + i.number : ""}`;
  const clash = i.clashes ? `<div class="flag">Two people changed this at the same time. Settle it on Review and Approval.</div>` : "";
  const open = S.item === i.id || i.status === "review";
  const edit = can("review", "approve");
  const field = (f, label, rows) => `<label class="f">${label}</label><textarea data-f="${f}" rows="${rows}"${edit ? "" : " readonly"}>${esc(i[f])}</textarea>`;
  const body = !open ? `<div class="small">${esc((i.text || i.diagram || "").slice(0, 220))}</div>` : `
    ${field("text", "Wording", Math.min(8, 2 + Math.floor((i.text || "").length / 70)))}
    ${i.diagram ? field("diagram", "Figure or table", 2) : ""}
    ${paper || i.answer ? field("answer", "Answer", 2) : ""}${paper || i.origin === "generated" ? field("mark_scheme", "Marking points", 3) : ""}
    ${paper || i.origin === "generated" ? `<label class="f">Marks</label><input data-f="marks" value="${esc(i.marks ?? "")}" size="4">` : ""}
    <label class="f">Note (needed for a doubt)</label><input data-f="note" value="${esc(i.note || "")}" style="width:100%">
    ${edit ? `<div class="bar" style="margin:8px 0 0">${can("approve") ? `<button class="btn good small" data-act="save-approve">Save and approve</button>` : ""}
      <button class="btn small" data-act="save">Save</button><button class="btn small" data-act="doubt">Doubt</button><button class="btn bad small" data-act="reject">Reject</button>
      <span class="grow"></span><button class="btn small ghost" data-act="history">History</button></div>` : ""}
    ${i.ai && i.ai.text && i.ai.text !== i.text ? `<details class="small muted"><summary>What the AI first read</summary><pre>${esc(i.ai.text)}</pre></details>` : ""}`;
  const match = `<div class="small" style="margin-top:6px">Syllabus: ${(m.outcomes || []).map((c) => `<b title="${esc(loText(c))}">${esc(c)}</b>`).join(", ") || "none"}
    ${badge(m.status, S.boot.words.mapping[m.status] || m.status)}
    ${can("map") ? `${["verify", "suggested", "auto"].includes(m.status) && (m.outcomes || []).length ? `<button class="btn small good" data-act="map-ok">Correct</button>` : ""}
      <button class="btn small" data-act="map-change">Change</button>${m.status !== "rejected" && (m.outcomes || []).length ? `<button class="btn small" data-act="map-reject">Not relevant</button>` : ""}` : ""}</div>`;
  return `<div class="card" data-item="${esc(i.id)}"><div class="bar" style="margin-bottom:4px"><button class="btn ghost small" data-act="toggle"><b>${esc(name)}</b></button>
    ${badge(i.status, ITEM_WORDS[i.status] || i.status)}<span class="grow"></span>${i.page ? `<button class="btn small ghost" data-act="see" data-page="${i.page}">Page ${i.page}</button>` : ""}
    ${i.ms_page ? `<button class="btn small ghost" data-act="see-ms" data-page="${i.ms_page}">Scheme p${i.ms_page}</button>` : ""}</div>
    ${(i.flags || []).map((f) => `<div class="flag">⚠ ${esc(f.text)}</div>`).join("")}${clash}${body}${match}</div>`;
}
const loText = (code) => S.boot.objectives.find((o) => o.lo_code === code)?.lo_text || "";
async function showPage() {
  const rid = S.rid, role = S.role, page = S.page;
  const total = S.res.files[role]?.pages || 1;
  if ($("#pageno")) $("#pageno").textContent = `${page} / ${total}`;
  const got = await api("page", { rid, role, page });
  if (!$("#page") || S.rid !== rid || S.page !== page || S.role !== role) return;
  $("#page").innerHTML = got?.image ? `<img src="${got.image}" alt="Page ${page}">` : `<div class="empty">${esc(got?.error || "The page could not be shown.")}</div>`;
}
const itemValues = (card) => Object.fromEntries($$("[data-f]", card).map((e) => [e.dataset.f, e.value]));
function mapDialog(iid) {
  const item = S.res.items.find((i) => i.id === iid);
  const chosen = new Set(item.mapping.outcomes || []);
  modal(`<h2>Which objectives?</h2><div class="small muted">${esc((item.text || "").slice(0, 200))}</div>
    <input id="lo-find" placeholder="Search code or words" style="width:100%;margin:8px 0">
    <div style="max-height:40vh;overflow:auto">${S.boot.objectives.filter((o) => o.subject === S.res.subject).sort((a, b) => chosen.has(b.lo_code) - chosen.has(a.lo_code))
      .map((o) => `<label class="lo" data-find="${esc((o.lo_code + " " + o.lo_text).toLowerCase())}"><input type="checkbox" value="${esc(o.lo_code)}"${chosen.has(o.lo_code) ? " checked" : ""}> <b>${esc(o.lo_code)}</b> ${esc(o.lo_text)}</label>`).join("")}</div>
    <label class="f">Why are you changing it?</label><input id="map-why" style="width:100%">
    <div class="bar" style="margin-top:12px"><span class="grow"></span><button class="btn ghost" data-act="close">Cancel</button><button class="btn gold" data-act="map-set" data-id="${esc(iid)}">Save</button></div>`);
}

// ------------------------------------------------------------------ review and approval
async function reviewView(main) {
  const f = S.filters;
  const d = await api("dashboard", { subject: f.subject || "", type: f.type || "", status: f.status || "", assigned: f.assigned || "", since: f.since || "" });
  if (!d) return;
  const table = (rows) => rows.length ? `<table><tr><th>Name</th><th>Subject</th><th>Status</th><th class="num">To check</th><th class="num">Doubts</th><th>Assigned</th><th>Last change</th></tr>
    ${rows.map((r) => `<tr class="click" data-act="open" data-id="${esc(r.id)}"><td>${esc(r.title)}</td><td>${esc(subjectName(r.subject))}</td><td>${statusBadge(r.status)}</td>
      <td class="num">${r.waiting + r.checks.length || ""}</td><td class="num">${r.doubts || ""}</td><td class="small">${esc(r.assigned)}</td><td class="muted small">${day(r.updated_at)} ${esc(r.updated_by || "")}</td></tr>`).join("")}</table>`
    : `<div class="muted">None.</div>`;
  main.innerHTML = `<div class="bar"><h1>Review and Approval</h1>${subjectSelect("r-subject", f.subject, true)}
      <select id="r-type" aria-label="Type">${opt("", "All types", f.type)}${opt("qp", "Question papers", f.type)}${opt("textbook", "Textbooks", f.type)}${opt("workbook", "Workbooks", f.type)}</select>
      <select id="r-assigned" aria-label="Assigned to">${opt("", "Anyone", f.assigned)}${d.people.map((p) => opt(p, p, f.assigned)).join("")}</select>
      <label class="small muted">Changed since <input type="date" id="r-since" value="${esc(f.since || "")}"></label></div>
    <div class="stats">${Object.entries(S.boot.words.status).map(([k, v]) => `<button class="stat${f.status === k ? " on" : ""}" data-act="status" data-id="${k}"><b>${d.counts[k]}</b><span class="small muted">${esc(v)}</span></button>`).join("")}</div>
    ${d.clashes.length ? `<div class="card"><h2>Clashes: two people changed the same thing</h2>${d.clashes.map((c) => Object.entries(c.fields).map(([field, vals]) => `<div style="margin-bottom:8px"><b>${esc(c.name)}</b> · ${esc(field)}
      ${vals.map((v) => `<div class="bar" style="margin:2px 0"><button class="btn small" data-act="settle" data-kind="${esc(c.kind)}" data-id="${esc(c.rid)}" data-field="${esc(field)}" data-change="${esc(v.id)}">Keep this</button><span class="small">${esc(v.by)}: ${esc(typeof v.value === "string" ? v.value.slice(0, 160) : JSON.stringify(v.value).slice(0, 160))}</span></div>`).join("")}</div>`).join("")).join("")}</div>` : ""}
    <div class="card"><h2>${f.status ? esc(S.boot.words.status[f.status]) : "All files"}</h2>${table(d.rows)}</div>
    <div class="card"><h2>Papers without a mark scheme (${d.missing_ms.length})</h2>${table(d.missing_ms)}</div>
    <div class="card"><h2>Syllabus matches to check (${d.matches})</h2>${table(d.matches_to_check)}</div>
    <div class="card"><h2>Prompts not approved or changed (${d.prompts_waiting.length})</h2>${d.prompts_waiting.map((p) => `<div class="bar" style="margin:2px 0"><button class="btn small" data-act="open-prompt" data-id="${esc(p.lo_code)}" data-mode="${esc(p.mode)}">${esc(p.lo_code)} · ${esc(p.mode)}</button><span class="small muted">${esc((p.why || []).join(" ") || "Not approved yet")}</span></div>`).join("") || `<div class="muted">None.</div>`}</div>`;
}

// ------------------------------------------------------------------ prompt engineering
async function promptsView(main) {
  S.psubject = S.psubject || "MATH";
  const d = await api("prompts", { subject: S.psubject });
  if (!d) return;
  S.pdata = d;
  S.mode = d.modes.some((m) => m.id === S.mode) ? S.mode : d.modes[0].id;
  const chapters = {};
  d.objectives.forEach((o) => (chapters[o.chapter] ||= []).push(o));
  const list = Object.entries(chapters).map(([key, los]) => branch(`p:${key}`, key.split(":").slice(1).join(":"), `
      ${can("prompts_approve") ? `<button class="btn small ghost" data-act="approve-chapter" data-id="${esc(key)}">Approve drafts</button>` : ""}
    ${los.map((o) => `<button class="lo${S.lo === o.lo_code ? " on" : ""}" data-act="lo" data-id="${esc(o.lo_code)}" title="${esc(o.lo_text)}"><b>${esc(o.lo_code)}</b>
      <span class="dots">${d.modes.map((m) => `<span class="dot ${o.states[m.id]}" title="${esc(m.name)}: ${o.states[m.id]}"></span>`).join("")}</span>
      <div class="small muted">${esc(o.lo_text.slice(0, 70))}</div></button>`).join("")}`, { count: `${los.length}`, open: los.some((o) => o.lo_code === S.lo) })).join("");
  main.innerHTML = `<div class="bar"><h1>Prompt Engineering</h1>${subjectSelect("p-subject", S.psubject, false)}<span class="grow"></span>
      <button class="btn${S.lo || S.shared !== null ? "" : " on"}" data-act="tutor">Tutor instructions</button><button class="btn" data-act="shared">Shared parts</button><button class="btn" data-act="modes">Learning modes</button></div>
    <div class="side"><div class="card sticky">${list || `<div class="muted">No syllabus yet. Open Studio on the computer that holds your library.</div>`}</div><div id="prompt"></div></div>`;
  if (S.shared !== null) sharedPanel();
  else if (S.lo && d.objectives.some((o) => o.lo_code === S.lo)) await promptPanel();
  else await instructionsPanel();
}
const when = (seconds) => day(seconds * 1000);
const liveLine = (live, offline, changed) => offline ? `<div class="flag">${esc(offline)}</div>`
  : `<div class="small muted">${live ? `On the server: version ${live.version}, published ${when(live.published_at)}.` : "Never published."} ${changed && live ? "Your wording here is different." : ""}</div>`;
async function instructionsPanel() {
  const d = await api("instructions");
  if (!d || !$("#prompt") || S.lo || S.shared !== null) return;
  S.instructions = d;
  const edit = can("prompts_edit"), ro = edit ? "" : " readonly";
  $("#prompt").innerHTML = `<div class="card"><div class="bar"><h2>Tutor instructions</h2>${badge(!d.live ? "draft" : d.changed ? "changed" : "approved", !d.live ? "Not published" : d.changed ? "Changed" : "Published")}<span class="grow"></span>
        ${edit ? `<button class="btn" data-act="save-instructions">Save draft</button>` : ""}
        ${can("publish") && !d.offline ? `<button class="btn gold" data-act="publish-instructions">Publish tutor instructions</button>` : ""}
        ${can("publish") && d.live ? `<button class="btn ghost" data-act="undo-part" data-id="rules">Undo last publish</button>` : ""}</div>
      ${liveLine(d.live, d.offline, d.changed)}
      <p class="small">What every lesson is told. Publishing this changes only this: not the voice, not the lesson notes. Until it is published once, learners' lessons stay as they are now.</p>
      <div class="small muted">Pick an objective on the left to set its highest level and additions, and to see exactly what is sent.</div></div>
    ${d.fields.map(([key, label, rows]) => `<div class="card"><label class="f">${esc(label)}</label><textarea data-r="${key}" rows="${rows}"${ro}>${esc(d.draft[key])}</textarea>
      ${key === "check_wrong_text" ? `<label><input type="checkbox" id="r-check"${d.draft.check_wrong ? " checked" : ""}${edit ? "" : " disabled"}> Check again before ever telling a learner they are wrong</label>` : ""}</div>`).join("")}
    <div class="card"><h2>Screen layout (fixed)</h2><p class="small muted">The learner's app reads replies in this shape, so it cannot be edited here.</p>
      <pre>${esc(d.layout || "Shown once the server has been updated.")}</pre></div>`;
}
const instructionValues = () => ({ ...Object.fromEntries($$("[data-r]").map((e) => [e.dataset.r, e.value])), check_wrong: $("#r-check").checked });
/** Saves what is on screen first, so what is published is what is seen. */
async function saveInstructions() {
  if (!can("prompts_edit")) return true;
  const ok = await api("save_instructions", { data: instructionValues() });
  if (ok !== null) S.dirty = false;
  return ok;
}
async function publishInstructions(safety_confirmed) {
  const r = await api("publish_instructions", { safety_confirmed });
  if (!r) return;
  if (r.confirm_safety) {
    ask(r.first ? "Publish these safety rules?" : "The safety rules have changed", `Every learner's lesson will follow exactly these. Read them before you publish.\n\n${r.confirm_safety}`, "Publish", () => publishInstructions(true));
    return;
  }
  toast(`Tutor instructions published (version ${r.version}). Lessons use them from the next message.`);
  render();
}
const notesCard = (n) => `<div class="card" id="notes"><div class="bar"><h2>Lesson notes</h2>${badge(...NOTE_STATE[n.state])}<span class="grow"></span>
    ${n.built_at ? `<span class="small muted">Written ${day(n.built_at)} · ${esc(n.model)} · ${rs(n.cost_inr)}</span>` : ""}</div>
  ${n.why.map((w) => `<div class="small muted">${esc(w)}</div>`).join("")}${n.failed && n.state !== "failed" ? `<div class="flag">The last try did not pass the check: ${esc(n.failed.problems.join(" "))}</div>` : ""}
  ${n.text ? `<pre>${esc(n.text)}</pre>` : `<div class="muted">Not written yet. Tick this objective on Updates and press Run.</div>`}
  ${n.built_from.length ? `<div class="small muted">Built from: ${n.built_from.map((s) => esc(s.title)).join(", ")}</div>` : ""}
  ${n.versions.length > 1 ? `<div class="small">Earlier versions: ${n.versions.filter((v) => v.n !== n.version).map((v) => `<button class="btn small ghost" data-act="restore-notes" data-n="${v.n}">Restore ${v.n} (${day(v.at)})</button>`).join(" ")}</div>` : ""}</div>`;
const LEVELS = ["Remember", "Understand", "Apply", "Analyse", "Evaluate", "Create"];
const topicCard = (t) => `<div class="card" id="topic"><div class="bar"><h2>This topic</h2><span class="grow"></span>
    ${can("prompts_edit") ? `<button class="btn" data-act="save-topic">Save</button><button class="btn" data-act="preview-new">Show what learners will get</button>` : ""}</div>
  <label class="f">Highest level the learner climbs to</label>
  <select id="t-top"${can("prompts_edit") ? "" : " disabled"}>${opt("", t.ai_top ? `As the AI suggests: ${t.ai_top}` : "Not suggested yet: Analyse", t.top)}${LEVELS.map((l) => opt(l, l, t.top)).join("")}</select>
  <label class="f">Your additions for this topic (they win over the AI's notes, and stay when the notes are written again)</label>
  <textarea id="t-add" rows="4"${can("prompts_edit") ? "" : " readonly"}>${esc(t.add)}</textarea>
  <div class="small muted">Saving keeps it in Studio. Learners get it when you press “Publish lesson notes” on Updates.</div></div>`;
async function promptPanel() {
  const [p, notes, topic] = await Promise.all([api("prompt", { lo_code: S.lo, mode: S.mode }), api("notes", { lo_code: S.lo }), api("topic", { lo_code: S.lo })]);
  if (!p || !$("#prompt")) return;
  S.prompt = p;
  const edit = can("prompts_edit");
  const byType = Object.fromEntries(p.parts.map((x) => [x.type, x]));
  const parts = S.boot.types.map((t) => {
    const have = byType[t.id], own = p.own[t.id];
    const from = own ? "your own text for this objective" : !have ? "empty" : t.id === "curriculum" ? "built from the syllabus and approved material" : "shared part";
    return `<details${own || t.id === "objective" ? " open" : ""}><summary>${esc(t.name)} <span class="muted small">· ${from}</span></summary>
      ${!own && have ? `<pre>${esc(have.text)}</pre>` : ""}
      ${edit && t.id !== "persona" ? `<textarea data-own="${t.id}" rows="${own ? 5 : 2}" placeholder="${t.id === "objective" ? "Instructions for this objective" : "Write here to replace this part for this objective only"}">${esc(own || "")}</textarea>` : ""}</details>`;
  }).join("");
  $("#prompt").innerHTML = `<div class="card"><div class="bar">${S.pdata.modes.map((m) => `<button class="btn small${m.id === S.mode ? " on" : ""}" data-act="mode" data-id="${esc(m.id)}">${esc(m.name)}</button>`).join("")}
        <span class="grow"></span>${badge(p.state, { none: "Not started", draft: "Draft", approved: `Approved v${p.version}`, changed: `Approved v${p.version}, changed` }[p.state])}</div>
      <div><b>${esc(S.lo)}</b> ${esc(loText(S.lo))}</div>${p.why.map((w) => `<div class="flag">⚠ ${esc(w)}</div>`).join("")}
      <div class="bar" style="margin:10px 0 0">${edit ? `<button class="btn" data-act="save-prompt">Save draft</button>` : ""}
        ${can("prompts_approve") ? `<button class="btn good" data-act="approve-prompt">Approve</button>` : ""}
        ${edit ? `<button class="btn" data-act="exact">Show the older prompt</button><button class="btn" data-act="test">Test it</button><button class="btn gold" data-act="ways">Compare</button>` : ""}</div></div>
    <div id="extra"></div>${topic ? topicCard(topic) : ""}
    <div class="small muted" style="margin:0 0 8px">Once the tutor instructions are published, the parts below are no longer sent to learners. “Show the older prompt”, “Test it” and “Compare” use these older parts.</div>
    ${p.full ? `<div class="card"><h2>Whole prompt, edited by hand</h2><textarea id="full" rows="22">${esc(p.full)}</textarea>
        <div class="bar"><span class="small muted">Used as written. Shared parts are not added.</span><span class="grow"></span><button class="btn small bad" data-act="unfull">Go back to parts</button></div></div>`
      : `<div class="card">${parts}</div><div class="card"><div class="bar"><h2>Assembled prompt</h2><span class="grow"></span>${edit ? `<button class="btn small" data-act="edit-full">Edit the whole prompt by hand</button>` : ""}</div><pre>${esc(p.assembled)}</pre></div>`}
    ${notes ? notesCard(notes) : ""}
    <div class="card"${notes?.text ? " hidden" : ""}><h2>Material used (${p.used.length}) and left out (${p.unused.length})</h2>
      <table><tr><th>From</th><th>Text</th><th>Used?</th></tr>${[...p.used, ...p.unused].map((u) => `<tr><td class="small">${esc(u.title)}${u.page ? ", p" + u.page : ""}</td><td class="small">${esc(u.text)}</td>
        <td class="small">${u.reason ? `<span class="flag">${esc(u.reason)}</span>` : "Used"}</td></tr>`).join("")}</table></div>
    ${versions("prompt", `${S.lo}|${S.mode}`, p.versions)}`;
  if (S.compareOpen === S.lo) await showCompare();
}
function versions(kind, rid, list) {
  if (!list.length) return "";
  return `<div class="card"><h2>Versions</h2>${[...list].reverse().map((v) => `<div class="bar" style="margin:2px 0"><span>Version ${v.n} · ${day(v.at)} · ${esc(v.by)}</span><span class="grow"></span>
    <button class="btn small" data-act="compare" data-kind="${kind}" data-id="${esc(rid)}" data-n="${v.n}">Compare with draft</button>
    <button class="btn small" data-act="restore" data-kind="${kind}" data-id="${esc(rid)}" data-n="${v.n}">Restore</button></div>`).join("")}</div>`;
}
function sharedPanel() {
  const types = S.boot.types.filter((t) => t.shared);
  const key = S.shared || "general||";
  const [type, subject, mode] = key.split("|");
  const have = S.pdata.shared.find((s) => s.id === key);
  $("#prompt").innerHTML = `<div class="card"><div class="bar"><h2>Shared parts</h2><span class="grow"></span><button class="btn small ghost" data-act="shared-close">Close</button></div>
    <p class="small muted">Written once, approved once, used by every objective they apply to. A part for one subject or mode wins over the general one.</p>
    <div class="bar"><select id="s-type" aria-label="Part">${types.map((t) => opt(t.id, t.name, type)).join("")}</select>
      <select id="s-subject" aria-label="Subject">${opt("", "All subjects", subject)}${Object.entries(S.boot.subjects).map(([k, v]) => opt(k, v, subject)).join("")}</select>
      <select id="s-mode" aria-label="Mode">${opt("", "All modes", mode)}${S.pdata.modes.map((m) => opt(m.id, m.name, mode)).join("")}</select>
      ${have ? badge(!have.approved ? "draft" : have.changed ? "changed" : "approved", !have.approved ? "Draft" : have.changed ? "Changed since approval" : `Approved v${have.approved}`) : ""}</div>
    <textarea id="s-text" rows="14">${esc(have?.text || "")}</textarea>
    <div class="bar" style="margin-top:8px">${can("prompts_edit") ? `<button class="btn" data-act="save-shared">Save draft</button>` : ""}
      ${can("prompts_approve") && have ? `<button class="btn good" data-act="approve-shared" data-id="${esc(key)}">Approve</button>` : ""}<span class="grow"></span>
      ${can("prompts_edit") && !S.pdata.shared.length ? `<button class="btn" data-act="seed">Start from the old lesson wording</button>` : ""}</div></div>
    <div class="card"><h2>Written so far</h2>${S.pdata.shared.map((s) => `<button class="lo" data-act="shared-open" data-id="${esc(s.id)}">${esc(types.find((t) => t.id === s.type)?.name)} · ${esc(s.subject ? subjectName(s.subject) : "all subjects")} · ${esc(s.mode || "all modes")}
      ${badge(!s.approved ? "draft" : s.changed ? "changed" : "approved", !s.approved ? "Draft" : s.changed ? "Changed" : "Approved")}</button>`).join("") || `<div class="muted">Nothing yet.</div>`}</div>
    <div id="extra"></div>${have ? versions("shared", key, have.versions) : ""}`;
}
function modesDialog() {
  const rows = [...S.pdata.modes, { id: "", name: "", session_types: [], material: true }];
  modal(`<h2>Learning modes</h2><p class="small muted">Each kind of lesson the learner's app starts uses the mode ticked for it. Clear a name to remove a mode.</p>
    <table><tr><th>Name</th>${S.boot.session_types.map((t) => `<th>${esc(t)}</th>`).join("")}<th>Uses material</th></tr>
    ${rows.map((m) => `<tr data-modeid="${esc(m.id)}"><td><input value="${esc(m.name)}" placeholder="New mode"></td>${S.boot.session_types.map((t) => `<td><input type="checkbox" data-t="${t}"${m.session_types.includes(t) ? " checked" : ""} aria-label="${t}"></td>`).join("")}
      <td><input type="checkbox" data-material${m.material ? " checked" : ""} aria-label="Uses material"></td></tr>`).join("")}</table>
    <div class="bar" style="margin-top:12px"><span class="grow"></span><button class="btn ghost" data-act="close">Cancel</button><button class="btn gold" data-act="save-modes">Save</button></div>`);
}
// Compare: the same messages taught four ways, side by side
const COMPARE_SAID = "I am ready.\nI do not know what this means.\nWhy?\nGive me one to try.";
function tutorSaid(text) {
  const say = /<say>([\s\S]*?)(?:<\/say>|(?=<notebook)|(?=<state>)|$)/.exec(text), page = /<notebook[^>]*>([\s\S]*?)(?:<\/notebook>|(?=<state>)|(?=<say>)|$)/.exec(text);
  const spoken = (say?.[1] || "").trim();
  const words = spoken.split(/\s+/).filter(Boolean).length;
  const screen = (page?.[1] || "").replace(/<svg[\s\S]*?<\/svg>/g, "[drawing]").trim();
  // nothing the AI wrote is hidden: whatever sits outside its tags is shown too
  let rest = text;
  for (const tag of [say, page]) if (tag) rest = rest.replace(tag[0], "");
  rest = rest.replace(/<(state|heard|learned|powerup|session_report)\b[^>]*>[\s\S]*?<\/\1>/g, "").replace(/<\/?(say|notebook)[^>]*>/g, "").trim();
  return `<div>${words ? esc(spoken) : "<i>No speech tags</i>"} <span class="small muted">(${words} words)</span></div>
    ${rest ? `<div class="flag">Written outside the tags:<br>${esc(rest)}</div>` : ""}${screen ? `<pre>${esc(screen)}</pre>` : ""}`;
}
function compareResults(r) {
  if (!r?.columns) return "";
  return `<p class="small muted">Run ${day(r.at)} · cost about ${rs(r.cost_inr)} · ${r.level ? `learners on ${esc(r.level)} · ` : ""}${r.model ? esc(r.model) : "usual test model"}</p>
    <div class="compare">${r.columns.map((c) => `<div class="card"><h2>${esc(c.label)}</h2>
      <div class="small muted">${c.chars ? `${c.chars.toLocaleString("en-IN")} characters sent each turn` : ""}</div>
      ${c.turns.map((t) => `<div class="turn"><div class="me">${esc(t.you)}</div>${tutorSaid(t.tutor)}</div>`).join("")}
      ${c.error ? `<div class="flag">${esc(c.error)}</div>` : ""}</div>`).join("")}</div>`;
}
async function showCompare() {
  const lo = S.lo, last = await api("last_ways", { lo_code: lo }), choice = await api("ways_models", { lo_code: lo });
  if (lo !== S.lo || !$("#extra")) return;
  S.compareOpen = lo;
  const models = choice?.models || [["", "Studio's usual test model"]];
  $("#extra").scrollIntoView?.({ block: "nearest" });
  $("#extra").innerHTML = `<div class="card"><h2>Compare on ${esc(lo)}</h2>
    <p class="small muted">The same messages go to the old lesson, and to the lean lesson with notes, textbook pieces and both. Read them side by side. Learners are not affected. It uses AI credit.</p>
    <label class="f">What the student says, one message per line (up to 6)</label>
    <textarea id="cmp-said" rows="5">${esc(S.cmpSaid ?? last?.messages?.join("\n") ?? COMPARE_SAID)}</textarea>
    <div class="bar"><select id="cmp-model">${models.map(([v, label]) => opt(v, label, S.cmpModel ?? models[0][0])).join("")}</select>
      <button class="btn gold" data-act="ways-run">Run the comparison</button></div>${choice?.problem ? `<div class="flag">${esc(choice.problem)}</div>` : ""}${compareResults(last)}</div>`;
}
const chatBox = (id, history, act, title) => `<div class="card"><div class="bar"><h2>${title}</h2><span class="grow"></span><button class="btn small ghost" data-act="clear-chat">Start again</button></div>
  <div class="chat">${history.map((m) => `<div class="${m.role === "user" ? "me" : ""}">${esc(m.content)}</div>`).join("")}</div>
  <div class="bar" style="margin:8px 0 0"><input id="${id}" class="grow" placeholder="Type as the learner would" style="flex:1" data-enter="${act}"><button class="btn gold" data-act="${act}">Send</button></div>
  <div class="small muted">A test only: nothing live changes. Each reply costs a little.</div></div>`;

// ------------------------------------------------------------------ tutor persona
async function personaView(main) {
  const p = await api("persona");
  if (!p) return;
  S.persona = p;
  const voice = await api("voice");
  if (!voice || S.view !== "persona") return;
  const edit = can("persona_edit");
  const d = p.draft, ro = edit ? "" : " readonly";
  const rows = (s) => Math.min(14, Math.max(3, String(s || "").split("\n").length + 1));
  const section = ([key, title, fields]) => `<div class="card"><h2>${esc(title)}</h2>${fields.map(([f, label]) => `<label class="f">${esc(label)}</label><textarea data-p="${key}.${f}" rows="${rows(d[key][f])}"${ro}>${esc(d[key][f])}</textarea>`).join("")}</div>`;
  const voiceCard = `<div class="bar"><h1>Tutor Persona</h1></div>
    <div class="card"><div class="bar"><h2>The tutor's voice</h2>${badge(!voice.live ? "draft" : voice.changed ? "changed" : "approved", !voice.live ? "Not published" : voice.changed ? "Changed" : "Published")}<span class="grow"></span>
        ${edit ? `<button class="btn" data-act="save-voice">Save draft</button>` : ""}
        ${can("publish") && !voice.offline ? `<button class="btn gold" data-act="publish-voice">Publish voice</button>` : ""}
        ${can("publish") && voice.live ? `<button class="btn ghost" data-act="undo-part" data-id="persona">Undo last publish</button>` : ""}</div>
      ${liveLine(voice.live, voice.offline, voice.changed)}
      <p class="small">Only how the tutor sounds. Rules about teaching are on Prompt Engineering.${voice.rules_live ? "" : " Learners hear it once the tutor instructions are published there."}</p>
      <textarea id="voice" rows="10"${ro}>${esc(voice.text)}</textarea></div>`;
  main.innerHTML = `${voiceCard}<details${voice.rules_live ? "" : " open"}><summary>The older persona: used only until the tutor instructions are published</summary><div class="bar"><h2>Older persona</h2>${badge(!p.approved ? "draft" : p.changed ? "changed" : "approved", !p.approved ? "Not approved yet" : p.changed ? `Approved v${p.approved}, changed` : `Approved v${p.approved}`)}<span class="grow"></span>
      ${edit ? `<button class="btn" data-act="save-persona">Save draft</button>` : ""}${can("persona_approve") ? `<button class="btn good" data-act="approve-persona">Approve</button>` : ""}</div>
    <div class="split"><div><div class="small muted" style="margin:0 0 8px">Only what changes how the tutor teaches and talks goes here. Empty boxes add nothing to the prompt.</div>${p.sections.map(section).join("")}</div>
      <div>${can("persona_edit", "prompts_edit") ? chatBox("sim", S.sim, "sim-send", "Try a conversation") : ""}
        <div class="card"><h2>What the AI is told</h2><pre>${esc(p.text || "Fill in the persona and save.")}</pre></div><div id="extra"></div>${versions("persona", "tutor", p.versions)}</div></div></details>`;
}
function personaValues() {
  const data = {};
  $$("[data-p]").forEach((e) => { const [k, f] = e.dataset.p.split("."); (data[k] ||= {})[f] = e.value; });
  return data;
}

// ------------------------------------------------------------------ lesson visuals: pictures, one-page infographic and plain words for each objective
const FILTERS = [["pic", "Pictures"], ["info", "Infographic"], ["words", "What it is about"]];
async function picturesView(main) {
  const subjects = Object.keys(S.boot.subjects).filter((k) => S.boot.objectives.some((o) => o.subject === k));
  if (!subjects.includes(S.picsubject)) S.picsubject = subjects[0] || "MATH";
  const d = await api("pictures", { lo: S.piclo });
  if (!d) return;
  S.pf = S.pf || {};
  const has = { pic: (o) => !!d.counts[o.lo_code], info: (o) => d.with_infograph.includes(o.lo_code), words: (o) => d.written.includes(o.lo_code) };
  const all = S.boot.objectives.filter((o) => o.subject === S.picsubject);
  const los = all.filter((o) => FILTERS.every(([k]) => !S.pf[k] || (S.pf[k] === "has") === has[k](o)));
  const chapters = {};
  los.forEach((o) => (chapters[o.chapter] ||= []).push(o));
  const total = (list) => list.reduce((n, o) => n + (d.counts[o.lo_code] || 0), 0);
  const mark = (on, text) => `<span class="small ${on ? "" : "muted"}" title="${esc(text)}">${text === "Infographic" ? "Info" : "Words"} ${on ? "●" : "○"}</span>`;
  const list = Object.entries(chapters).map(([key, items]) => branch(`v:${key}`, key.split(":").slice(1).join(":"), `${items.map((o) => `<button class="lo${S.piclo === o.lo_code ? " on" : ""}" data-act="pic-lo" data-id="${esc(o.lo_code)}" title="${esc(o.lo_text)}"><b>${esc(o.lo_code)}</b>
      <span class="badge" title="Pictures">${d.counts[o.lo_code] || 0}</span> ${mark(has.info(o), "Infographic")}${mark(has.words(o), "What it is about")}
      <div class="small muted">${esc(o.lo_text.slice(0, 70))}</div></button>`).join("")}`,
    { count: `${total(items)} picture(s)`, open: items.some((o) => o.lo_code === S.piclo) || Object.keys(chapters).length === 1 })).join("");
  const filters = FILTERS.map(([k, name]) => `<label class="small">${name} <select data-pf="${k}">${opt("", "All", S.pf[k])}${opt("has", "Has", S.pf[k])}${opt("none", "Missing", S.pf[k])}</select></label>`).join(" ");
  main.innerHTML = `<div class="bar"><h1>Lesson visuals</h1><span class="muted small">For each learning objective: as many pictures as you like (the learner sees one at random), one one-page infographic for the quick-reference help, and a few plain words. They go out when you publish.</span></div>
    <div class="bar" id="pic-tabs">${subjects.map((k) => `<button class="btn${k === S.picsubject ? " gold" : ""}" data-act="pic-subject" data-id="${esc(k)}">${esc(subjectName(k))}</button>`).join("")}</div>
    <div class="bar">${filters} <span class="small muted">● done, ○ missing: infographic, words. Number: pictures. Showing ${los.length} of ${all.length}.</span></div>
    <div class="side"><div class="card sticky">${list || `<div class="muted">${all.length ? "Nothing matches these filters." : "No syllabus yet."}</div>`}</div><div id="pic-panel"></div></div>`;
  const lo = all.find((o) => o.lo_code === S.piclo);
  if (!lo) { $("#pic-panel").innerHTML = `<div class="card empty">Choose a learning objective. You will get briefs to paste into an image AI.</div>`; return; }
  const [b, inf] = await Promise.all([api("picture_prompt", { lo: lo.lo_code, angle: S.angle }), api("infograph_prompt", { lo: lo.lo_code })]);
  if (!b || !inf || !$("#pic-panel")) return;
  S.angle = b.angle;
  const up = can("upload");
  $("#pic-panel").innerHTML = `<div class="card"><h2>${esc(lo.lo_code)}</h2><div class="small">${esc(lo.lo_text)}</div></div>
    <div class="card"><h2>Pictures (${d.pictures.length})</h2>
    ${up ? `<div class="bar"><span class="small muted">Way in ${b.angle + 1} of ${b.angles}: <b>${esc(b.way)}</b>. Each way gives a different picture of the same objective.</span><span class="grow"></span>
        <button class="btn" data-act="pic-angle">Another way in</button><button class="btn gold" data-act="pic-copy">Copy brief</button></div>
      <pre class="small" style="max-height:200px;overflow:auto">${esc(b.text)}</pre>
      <div class="bar"><input id="alt" placeholder="What the picture shows (optional)" style="flex:1">
        <button class="btn gold" data-act="paste-picture">Paste picture</button><button class="btn" data-act="add-pictures">Choose files</button></div>` : ""}
    <div class="pics">${d.pictures.map((p) => `<figure><img src="${p.image}" alt="${esc(p.alt)}"><figcaption class="small">${esc(p.alt)} ${up ? `<button class="btn small bad" data-act="remove-picture" data-id="${esc(p.id)}">Remove</button>` : ""}</figcaption></figure>`).join("") || `<div class="muted">No pictures yet.</div>`}</div></div>
    <div class="card"><h2>One-page infographic ${d.infograph ? "(done)" : "(missing)"}</h2>
      <div class="small muted">A quick-reference sheet built only from the textbook content matched to this objective. Learners open it from the lesson's help tools, and can switch it off in Settings.</div>
      ${inf.text ? `<div class="small" style="margin-top:6px">Built from ${inf.count} textbook item${inf.count === 1 ? "" : "s"}: ${esc(inf.sources.slice(0, 4).join("; "))}${inf.sources.length > 4 ? "…" : ""}</div>` :
        `<div class="notice" style="margin-top:6px;padding:10px;border:1px solid #c33;border-radius:8px"><b>No infographic brief yet.</b> ${esc(inf.reason)}</div>`}
      ${up && inf.text ? `<pre class="small" style="max-height:200px;overflow:auto">${esc(inf.text)}</pre><div class="bar"><button class="btn gold" data-act="info-copy">Copy brief</button>
        <button class="btn gold" data-act="info-paste">Paste infographic</button><button class="btn" data-act="info-add">Choose file</button></div>` : ""}
      ${d.infograph ? `<div class="bar" style="margin-top:8px"><img src="${d.infograph.image}" alt="Infographic" style="max-width:260px;border-radius:8px">${up ? `<button class="btn small bad" data-act="info-remove">Remove</button>` : ""}</div>` : ""}</div>
    <div class="card"><h2>What it is about, in plain words ${d.about ? "(done)" : "(missing)"}</h2>
      <div class="small muted">Shown beside the picture on the learner's topic card: 2 or 3 short sentences a 13-year-old understands. They are about the whole objective, shared by all its pictures, so they come from their own brief.</div>
      <textarea id="about" rows="3" style="width:100%;margin-top:6px" ${up ? "" : "readonly"} maxlength="600" placeholder="Say in plain words what this objective is about.">${esc(d.about)}</textarea>
      ${up ? `<div class="bar" style="margin-top:6px"><button class="btn" data-act="words-copy">Copy brief for the words</button><button class="btn gold" data-act="save-about">Save words</button></div>` : ""}</div>`;
}

// ------------------------------------------------------------------ AI cost and accounts
async function moneyView(main) {
  main.innerHTML = `<div class="empty">Asking the server…</div>`;
  const u = await api("usage", { month: S.month });
  if (S.view !== "money") return;
  if (!u) { main.innerHTML = `<div class="card empty">The AI cost could not be fetched.</div>`; return; }
  const month = new Date((u.from + 43200) * 1000).toLocaleDateString("en-IN", { month: "long", year: "numeric" });
  main.innerHTML = `<div class="bar"><h1>AI cost${u.everyone ? "" : " (yours)"}</h1><button class="btn small" data-act="month" data-id="-1">‹</button><b>${esc(month)}</b>
      <button class="btn small" data-act="month" data-id="1">›</button><span class="grow"></span>${can("accounting") ? `<button class="btn gold" data-act="excel">Download accounts (Excel)</button>` : ""}</div>
    <div class="stats"><div class="stat"><b>${rs(u.month.cost_inr)}</b><span class="small muted">This month shown · AI calls: ${u.month.calls}</span></div>
      <div class="stat"><b>${rs(u.total.cost_inr)}</b><span class="small muted">All time</span></div>
      <div class="stat"><b>${rs(u.spent_inr)} / ${rs(u.cap_inr)}</b><span class="small muted">Used of this month's limit</span></div></div>
    <div class="card">${u.rows.length ? `<table><tr><th>When</th><th>Who</th><th>File</th><th>Task</th><th>Model</th><th class="num">Pages</th><th class="num">Tokens</th><th class="num">Cost</th></tr>
      ${u.rows.map((r) => `<tr><td class="small">${new Date(r.at * 1000).toLocaleString("en-IN", { dateStyle: "short", timeStyle: "short" })}</td><td class="small">${esc(r.email)}</td><td class="small">${esc(r.file)}</td><td class="small">${esc(r.task)}</td>
        <td class="small">${esc(r.model)}</td><td class="num">${r.pages || ""}</td><td class="num">${((r.tokens_in || 0) + (r.tokens_out || 0)).toLocaleString("en-IN")}</td><td class="num">${rs(r.cost_inr)}</td></tr>`).join("")}</table>` : `<div class="empty">No AI used this month.</div>`}</div>
    <p class="small muted">The cost is what the AI provider reported, with no margin added.</p>`;
}

// ------------------------------------------------------------------ settings
async function settingsView(main) {
  const me = S.boot.me, test = S.boot.maths_test;
  main.innerHTML = `<div class="bar"><h1>Settings</h1></div>
    <div class="card"><h2>This computer</h2><div>Signed in as <b>${esc(me.owner ? "Owner (admin key)" : me.email)}</b></div>
      <div class="small muted">${S.boot.drive ? `Shared work is kept in the Google Drive of ${esc(S.boot.drive_email || "the owner")}, in the folder “CamJr Studio”.` : `Shared folder: ${esc(S.boot.folder || "not chosen")}`}</div>
      <div class="bar" style="margin:8px 0 0">${S.boot.drive ? `<button class="btn" data-act="sync">Sync now</button>` : `<button class="btn" data-act="choose-folder">Change folder</button>`}
      ${me.owner ? `<button class="btn${S.boot.drive ? "" : " gold"}" data-act="connect-drive">${S.boot.drive ? "Connect again" : "Connect my Google Drive"}</button>` : ""}${me.owner ? "" : `<button class="btn" data-act="sign-out">Sign out</button>`}
      ${can("upload") && S.boot.folder_ok && (me.owner || !S.boot.drive) ? `<button class="btn" data-act="bring-in">Bring in my old library</button>` : ""}<span class="grow"></span>
      <button class="btn ghost" data-act="app-settings">App settings (admin key, folder, updates)</button>
      ${me.owner ? `<button class="btn ghost" data-act="old-studio">Old command center</button>` : ""}</div></div>
    ${S.boot.folder_ok ? `<div class="card"><h2>Maths test</h2><p class="small">Studio draws a sheet with known powers, fractions, roots and signs, asks the model that reads Maths to copy it, and compares every line. You do not have to check anything.</p>
      <div>Result: ${test.model !== undefined ? badge(test.passed ? "approved" : "failed", `${test.passed ? "Passed" : "Not passed"} · ${test.model || "default model"}`) : badge("draft", "Not run yet")} ${test.note ? `<span class="small flag">${esc(test.note)}</span>` : ""}</div>
      ${can("process") || can("settings") ? `<div class="bar" style="margin:8px 0 0"><button class="btn gold" data-act="maths-run">Run the test</button></div>` : ""}</div>` : ""}
    <div id="admin"></div>`;
  if (!can("manage_users", "settings")) return;
  const [users, conf] = await Promise.all([can("manage_users") ? api("users") : null, can("settings") ? api("conf") : null]);
  if (S.view !== "settings" || !$("#admin")) return;
  S.users = users || []; S.conf = conf;
  const roles = Object.keys(conf?.roles || { administrator: 1, subject_expert: 1, prompt_engineer: 1 });
  const roleName = (r) => r.replaceAll("_", " ");
  const models = conf ? Object.entries(conf.models) : [];
  $("#admin").innerHTML = `${users ? `<div class="card"><h2>People</h2><table><tr><th>Email</th><th>Name</th><th>Roles</th><th></th></tr>
      ${users.map((u) => `<tr><td>${esc(u.email)}</td><td>${esc(u.name)}</td><td>${u.active ? esc(u.roles.map(roleName).join(", ")) : `<span class="flag">Removed</span>`}</td>
        <td>${u.active ? `<button class="btn small" data-act="invite-again" data-id="${esc(u.email)}">Invite message</button> <button class="btn small bad" data-act="remove-user" data-id="${esc(u.email)}">Remove</button>` : ""}</td></tr>`).join("") || `<tr><td colspan="4" class="muted">Only you so far.</td></tr>`}</table>
      <div class="bar" style="margin:10px 0 0"><input id="u-email" placeholder="Google email" size="28"><input id="u-name" placeholder="Name" size="16">
        ${roles.map((r) => `<label class="small"><input type="checkbox" data-role="${r}"> ${esc(roleName(r))}</label>`).join("")}<button class="btn gold" data-act="add-user">Invite</button></div>
      <p class="small muted">${S.boot.drive ? "Type their Google email, tick a role and press Invite, then send them the message. There is nothing to share in Drive. To change someone's role, press Invite again with the new ticks."
        : me.owner ? "Connect your Google Drive first (above), so that the people you invite only have to sign in." : "The owner has not connected the shared Drive yet."}</p></div>` : ""}
    ${conf ? `<div class="card"><h2>AI</h2><label class="f">Most Studio may spend on AI in a month (₹)</label><input id="cap" value="${esc(conf.cap_inr)}" size="8">
      <label class="f">Models. One per line: job = model. Jobs: default, extract, mapping, generate, prompt_test, simulate, exam_style, notes, notes_check; add /MATH, /SCI or /ENG for one subject. A choice made on Updates wins over this.</label>
      <textarea id="models" rows="4">${esc(models.map(([k, v]) => `${k} = ${v}`).join("\n"))}</textarea>
      <div class="bar" style="margin-top:8px"><button class="btn gold" data-act="save-ai">Save</button></div></div>
    <div class="card"><h2>What each role may do</h2><table><tr><th></th>${roles.map((r) => `<th>${esc(roleName(r))}</th>`).join("")}</tr>
      ${conf.permissions.map((p) => `<tr><td class="small">${esc(roleName(p))}</td>${roles.map((r) => `<td><input type="checkbox" data-perm="${r}|${p}"${conf.roles[r].includes(p) ? " checked" : ""}${r === "administrator" ? " disabled" : ""} aria-label="${r} ${p}"></td>`).join("")}</tr>`).join("")}</table>
      <div class="bar" style="margin-top:8px"><button class="btn gold" data-act="save-roles">Save roles</button></div></div>` : ""}`;
}

async function showInvite(email, name) {
  const msg = await api("invite", { email, name });
  if (!msg) return;
  S.invite = msg;
  modal(`<h2>Send this to ${esc(msg.email)}</h2><textarea id="invite-text" rows="12" style="width:100%">${esc(msg.body)}</textarea>
    <div class="bar" style="margin-top:8px"><button class="btn gold" data-act="invite-copy">Copy message</button><button class="btn" data-act="invite-gmail">Open in Gmail</button><span class="grow"></span><button class="btn ghost" data-act="close">Close</button></div>`);
}

const VIEWS = { updates: updatesView, qp: libraryView, textbook: libraryView, workbook: libraryView, review: reviewView, prompts: promptsView,
  persona: personaView, pictures: picturesView, money: moneyView, settings: settingsView };

// ------------------------------------------------------------------ actions
const done = async (promise, message) => { const r = await promise; if (r !== null) { if (message) toast(message); S.dirty = false; await render(); } return r; };
const job = async (action, args) => { const r = await api(action, args); if (r && r !== true) showJob(r); return r; };
const ownValues = () => Object.fromEntries($$("[data-own]").map((e) => [e.dataset.own, e.value]));
async function savePrompt(full) {
  const text = full !== undefined ? full : $("#full") ? $("#full").value : undefined;
  return api("save_prompt", { lo_code: S.lo, mode: S.mode, own: $("[data-own]") ? ownValues() : null, full: text ?? null });
}
async function chat(key, action, args, input) {
  const history = S[key], text = val(input);
  if (!text || S.sending) return;
  S.sending = true;
  history.push({ role: "user", content: text });
  $("#" + input).value = "";
  $("#" + input).closest(".card").querySelector(".chat").insertAdjacentHTML("beforeend", `<div class="me">${esc(text)}</div><div class="muted">…</div>`);
  const r = await api(action, { ...args, history });
  S.sending = false;
  if (r) history.push({ role: "assistant", content: r.text }); else history.pop();
  const box = $("#" + input)?.closest(".card").querySelector(".chat");
  if (box) box.innerHTML = history.map((m) => `<div class="${m.role === "user" ? "me" : ""}">${esc(m.content)}</div>`).join("");
}

const ACT = {
  go: async (el) => {
    const extra = el.dataset.view === "prompts" ? { shared: null } : {};
    if (S.legacy) { S.legacy = null; await raw("studio_home", {}); const boot = await api("boot"); if (boot) S.boot = boot; }
    go(el.dataset.view, extra);
  },
  none: () => {},
  close: closeModal,
  yes: () => { closeModal(); S.then && S.then(); },
  "hide-job": () => $("#job").classList.add("hidden"),
  "sign-in": () => job("sign_in"),
  "sign-out": async () => { await api("sign_out"); start(); },
  "choose-folder": async () => { if (await api("choose_folder")) start(); },
  open: (el) => { Object.assign(S, { rid: el.dataset.id, page: 1, role: "", item: null }); $("#main").scrollTop = 0; render(); },
  back: () => go(S.view),
  "upload-papers": async () => {
    const pairs = await api("pick_papers");
    if (!pairs || !pairs.length) return;
    S.pool = [...new Set(pairs.flatMap((p) => [p.qp, p.ms, p.insert]).filter(Boolean))];
    S.papers = pairs.map((p) => ({ qp: p.qp, ms: p.ms, insert: p.insert || "", origin: p.guess.year ? "official" : "school", subject: p.guess.subject || S.subject || "MATH", year: p.guess.year || "",
      session: p.guess.session || "", paper: p.guess.paper || "", variant: p.guess.variant || "", chapter: "",
      title: p.guess.year ? "" : (p.qp || p.ms || p.insert).split(/[\\/]/).pop().replace(/\.pdf$/i, "") }));
    papersDialog();
  },
  "add-papers": async () => {
    readPapers();
    S.papers = S.papers.filter((p) => p.qp || p.ms || p.insert);
    if (!S.papers.length) { closeModal(); return; }
    const r = await api("add_papers", { papers: S.papers });
    if (!r) return;
    if (r.problems.length) { S.papers = S.papers.filter((p) => r.problems.some((x) => x.startsWith((p.qp || p.ms || p.insert).split(/[\\/]/).pop() + ":"))); papersDialog(); toast(r.problems.join(" ")); }
    else { closeModal(); toast(`${r.added.length} uploaded${r.joined ? `, ${r.joined} joined to a paper already in the library` : ""}.`); }
    render();
  },
  "upload-chapter": async () => { const f = await api("pick_pdf"); if (f && f !== true) chapterDialog(f); },
  "add-chapter": async (el) => {
    S.book = val("c-book");
    const r = await api("add_chapter", { path: el.dataset.path, kind: S.view, subject: val("c-subject"), book: S.book, chapter_no: val("c-no"), chapter_name: val("c-name"), chapter: val("c-chapter") });
    if (r) { closeModal(); render(); }
  },
  "read-selected": () => {
    if (!S.sel.size) { toast("Tick the files to read first."); return; }
    ask("Read with AI?", `${S.sel.size} file(s) will be read. This uses AI and costs money (see AI cost). What a person has already corrected is never overwritten.`, "Read", () => job("process", { rids: [...S.sel] }));
  },
  read: () => ask("Read with AI?", "This uses AI and costs money. What a person has already corrected is never overwritten.", "Read", () => job("process", { rids: [S.rid] })),
  match: () => job("match", { rid: S.rid }),
  generate: () => job("generate", { rid: S.rid, count: 8 }),
  "add-ms": () => done(api("add_ms", { rid: S.rid })),
  "add-qp": () => done(api("add_qp", { rid: S.rid })),
  "add-insert": () => done(api("add_insert", { rid: S.rid })),
  join: async () => {
    const list = await api("join_candidates", { rid: S.rid });
    if (!list) return;
    const need = S.res.has_qp ? "mark scheme" : "question paper";
    modal(`<h2>Join with its ${need}</h2>${list.length ? `<p class="small muted">These files are in the library on their own, with only a ${need}. Choose the one that belongs to “${esc(S.res.title)}”. The best guess is first.</p>
      ${list.map((c, i) => `<label class="card" style="display:block"><input type="radio" name="join-other" value="${esc(c.id)}"${i === 0 ? " checked" : ""}> <b>${esc(c.title)}</b><div class="small muted">${esc(c.name)}${c.pages ? ` · ${c.pages} pages` : ""}</div></label>`).join("")}
      <p class="small muted">Both halves become one paper. The other record is hidden, nothing is deleted, and you read the paper again afterwards.</p>`
      : `<p>No other file is waiting for its ${S.res.has_qp ? "question paper" : "mark scheme"} in this subject. Use “${S.res.has_qp ? "Add mark scheme" : "Add question paper"}” to choose a file.</p>`}
      <div class="bar"><span class="grow"></span><button class="btn ghost" data-act="close">Cancel</button>${list.length ? `<button class="btn gold" data-act="join-do">Join</button>` : ""}</div>`);
  },
  "join-do": async () => {
    const pick = $("input[name=join-other]:checked");
    if (!pick) return;
    closeModal();
    done(api("join_papers", { rid: S.rid, other: pick.value }), "Joined. Read the paper again so both halves are read together.");
  },
  details: detailsDialog,
  "save-details": async () => {
    const changes = Object.fromEntries($$("#modal [data-d]").map((e) => [e.dataset.d, e.value]));
    const r = await api("edit_details", { rid: S.rid, changes });
    if (!r) return;
    closeModal();
    toast(r.subject_changed ? "Saved. Now press “Match to syllabus” (if it has been read)." : "Saved.");
    render();
  },
  remove: () => ask("Remove this file?", "The file is deleted for good, from Studio and from the shared folder.", "Remove", async () => { if (await api("remove", { rid: S.rid })) go(S.view); }),
  assign: () => done(api("assign", { rid: S.rid, email: val("assign") }), "Saved."),
  "approve-doc": () => done(api("approve_document", { rid: S.rid }), "Approved."),
  "set-total": () => done(api("set_total", { rid: S.rid, total: val("total") })),
  dismiss: (el) => done(api("dismiss_check", { rid: S.rid, code: el.dataset.id })),
  role: (el) => { S.role = el.dataset.id; S.page = 1; $$("[data-act=role]").forEach((b) => b.classList.toggle("on", b === el)); showPage(); },
  prev: () => { if (S.page > 1) { S.page -= 1; showPage(); } },
  next: () => { if (S.page < (S.res.files[S.role]?.pages || 1)) { S.page += 1; showPage(); } },
  see: (el) => { S.role = S.res.type === "qp" ? "qp" : "chapter"; S.page = Number(el.dataset.page); showPage(); },
  "see-ms": (el) => { S.role = "ms"; S.page = Number(el.dataset.page); showPage(); },
  toggle: (el) => { const id = el.closest("[data-item]").dataset.item; S.item = S.item === id ? null : id; render(); },
  save: (el, card) => { const v = itemValues(card); done(api("save_item", { iid: card.dataset.item, changes: v, note: v.note }), "Saved, not approved."); },
  "save-approve": (el, card) => { const v = itemValues(card); done(api("save_item", { iid: card.dataset.item, changes: v, approve: true, note: v.note })); },
  doubt: (el, card) => done(api("item_status", { iid: card.dataset.item, status: "doubt", note: itemValues(card).note })),
  reject: (el, card) => done(api("item_status", { iid: card.dataset.item, status: "rejected", note: itemValues(card).note })),
  history: async (el, card) => {
    const h = await api("item_history", { iid: card.dataset.item });
    if (h) modal(`<h2>History</h2>${h.map((e) => `<div class="small" style="margin-bottom:6px"><b>${day(e.at)} ${esc(e.by)}</b> ${esc(e.action)} ${esc(e.note)}${e.data.text ? `<pre>${esc(e.data.text)}</pre>` : ""}</div>`).join("")}<div class="bar"><span class="grow"></span><button class="btn" data-act="close">Close</button></div>`);
  },
  "map-ok": (el, card) => done(api("map", { iid: card.dataset.item, action: "approve" })),
  "map-reject": (el, card) => done(api("map", { iid: card.dataset.item, action: "reject" })),
  "map-change": (el, card) => mapDialog(card.dataset.item),
  "map-set": async (el) => {
    const outcomes = $$("#modal input[type=checkbox]:checked").map((e) => e.value);
    if (await api("map", { iid: el.dataset.id, action: "set", outcomes, reason: val("map-why") })) { closeModal(); render(); }
  },
  status: (el) => { S.filters.status = S.filters.status === el.dataset.id ? "" : el.dataset.id; render(); },
  settle: (el) => done(api("settle", { kind: el.dataset.kind, rid: el.dataset.id, field: el.dataset.field, change: el.dataset.change })),
  "open-prompt": (el) => { const o = S.boot.objectives.find((x) => x.lo_code === el.dataset.id); go("prompts", { lo: el.dataset.id, mode: el.dataset.mode, psubject: o?.subject, shared: null }); },
  lo: (el) => { if (S.lo !== el.dataset.id) S.cmpSaid = undefined; S.lo = el.dataset.id; S.shared = null; S.chat = []; S.dirty = false; render(); },
  mode: (el) => { S.mode = el.dataset.id; S.chat = []; S.dirty = false; promptPanel(); },
  "save-prompt": () => done(savePrompt(), "Draft saved."),
  "approve-prompt": async () => {
    if (can("prompts_edit") && S.dirty && (await savePrompt()) === null) return;
    const r = await api("approve_prompts", { targets: [[S.lo, S.mode]] });
    if (r) { toast(r.problems.join(" ") || "Approved. It reaches learners when you publish."); S.dirty = false; render(); }
  },
  "approve-chapter": (el) => {
    const targets = S.pdata.objectives.filter((o) => o.chapter === el.dataset.id).flatMap((o) => S.pdata.modes.map((m) => [o.lo_code, m.id]));
    ask("Approve every prompt of this chapter?", `${targets.length} prompts (each objective in each mode) are approved as they are now.`, "Approve", async () => {
      const r = await api("approve_prompts", { targets });
      if (r) { toast(`${r.approved} approved. ${r.problems.join(" ")}`); render(); }
    });
  },
  "edit-full": () => done(savePrompt(S.prompt.assembled)),
  unfull: () => ask("Go back to parts?", "Your hand-edited text is dropped from the draft. Approved versions stay.", "Go back", () => done(api("save_prompt", { lo_code: S.lo, mode: S.mode, full: "" }))),
  exact: async () => {
    if (S.dirty && (await savePrompt()) === null) return;
    S.dirty = false;
    const text = await api("exact_prompt", { lo_code: S.lo, mode: S.mode });
    if (text) modal(`<h2>The older prompt</h2><p class="small muted">With a made-up new learner. The learner's own record and the chat are added in a real lesson.</p><pre>${esc(text)}</pre><div class="bar" style="margin-top:10px"><span class="grow"></span><button class="btn" data-act="close">Close</button></div>`);
  },
  test: async () => { if (S.dirty && (await savePrompt()) === null) return; S.dirty = false; $("#extra").innerHTML = chatBox("pt", S.chat, "test-send", "Test this draft"); $("#pt").focus(); },
  "test-send": () => chat("chat", "test_prompt", { lo_code: S.lo, mode: S.mode }, "pt"),
  ways: async () => { if (S.dirty && (await savePrompt()) === null) return; S.dirty = false; await showCompare(); },
  "ways-run": () => {
    S.cmpSaid = val("cmp-said"); S.cmpModel = $("#cmp-model").value;
    return job("compare_ways", { lo_code: S.lo, mode: S.mode, messages: S.cmpSaid.split("\n").filter((l) => l.trim()), model: S.cmpModel });
  },
  "sim-send": () => chat("sim", "simulate", {}, "sim"),
  tutor: () => { S.lo = null; S.shared = null; S.dirty = false; render(); },
  "save-instructions": () => done(saveInstructions(), "Draft saved. Learners get it when you press Publish tutor instructions."),
  "publish-instructions": async () => { if ((await saveInstructions()) !== null) await publishInstructions(false); },
  "save-voice": () => done(api("save_voice", { text: $("#voice").value }), "Draft saved."),
  "publish-voice": async () => {
    if (can("persona_edit") && (await api("save_voice", { text: $("#voice").value })) === null) return;
    S.dirty = false;
    done(api("publish_voice"), "Voice published.");
  },
  "undo-part": (el) => ask("Undo the last publish?", el.dataset.id === "rules"
    ? "The server goes back to the tutor instructions published before. If there were none, lessons go back to the way they were."
    : "The server goes back to the voice published before.", "Undo", () => done(api("undo_part", { part: el.dataset.id }), "Undone.")),
  "publish-notes": () => ask("Publish lesson notes?", "Learners get the changed notes, levels and your additions for these topics. Nothing else is published.", "Publish", () => job("publish_notes")),
  "save-topic": () => done(api("save_topic", { lo_code: S.lo, top: $("#t-top").value, add: $("#t-add").value }), "Saved in Studio. Publish lesson notes on Updates to send it."),
  "preview-new": async () => {
    const lo = S.lo;
    const text = await api("preview_instructions", { lo_code: lo });
    if (text) modal(`<h2>What learners will get for ${esc(lo)}</h2><p class="small muted">Your wording as it is now, published or not, for a made-up new learner. The learner's own record and the chat are added in a real lesson.</p><pre>${esc(text)}</pre><div class="bar" style="margin-top:10px"><span class="grow"></span><button class="btn" data-act="close">Close</button></div>`);
  },
  "clear-chat": (el) => { S.chat.length = 0; S.sim.length = 0; el.closest(".card").querySelector(".chat").innerHTML = ""; },
  shared: () => { S.shared = "general||"; S.dirty = false; sharedPanel(); },
  "shared-close": () => { S.shared = null; S.dirty = false; render(); },
  "shared-open": (el) => { S.shared = el.dataset.id; S.dirty = false; sharedPanel(); },
  "save-shared": async () => { const [t, s, m] = [val("s-type"), val("s-subject"), val("s-mode")]; S.shared = `${t}|${s}|${m}`; done(api("save_shared", { type: t, subject: s, mode: m, text: $("#s-text").value }), "Draft saved."); },
  "approve-shared": (el) => done(api("approve_shared", { id: el.dataset.id }), "Approved. It applies to every objective that uses it, from the next publish."),
  seed: () => done(api("seed_shared"), "Drafts made. Read each one, then approve."),
  modes: modesDialog,
  "save-modes": async () => {
    const modes = $$("#modal tr[data-modeid]").map((tr) => ({ id: tr.dataset.modeid, name: $("input", tr).value.trim(), material: $("[data-material]", tr).checked,
      session_types: $$("[data-t]:checked", tr).map((e) => e.dataset.t) })).filter((m) => m.name);
    if (await api("save_modes", { modes })) { closeModal(); render(); }
  },
  compare: async (el) => {
    const text = await api("compare", { kind: el.dataset.kind, rid: el.dataset.id, a: Number(el.dataset.n), b: 0 });
    if (text !== null) modal(`<h2>Version ${esc(el.dataset.n)} against the draft</h2><pre>${esc(typeof text === "string" && text ? text : "No difference.")}</pre><div class="bar" style="margin-top:10px"><span class="grow"></span><button class="btn" data-act="close">Close</button></div>`);
  },
  restore: (el) => ask("Restore this version?", "It becomes your draft. Approve it to make it live.", "Restore", () => done(api("restore", { kind: el.dataset.kind, rid: el.dataset.id, n: Number(el.dataset.n) }))),
  "save-persona": () => done(api("save_persona", { data: personaValues() }), "Draft saved."),
  "approve-persona": async () => {
    if (can("persona_edit") && S.dirty && (await api("save_persona", { data: personaValues() })) === null) return;
    done(api("approve_persona"), "Approved. It reaches learners when you publish.");
  },
  "pic-subject": (el) => { S.picsubject = el.dataset.id; S.piclo = ""; S.angle = 0; render(); },
  "pic-lo": (el) => { S.piclo = el.dataset.id; S.angle = 0; render(); },
  "info-copy": async () => { if (await api("copy_infograph_prompt", { lo: S.piclo })) toast("Copied. Paste it into your image AI, then come back and press Paste infographic."); },
  "info-paste": () => done(api("paste_infograph", { lo: S.piclo })),
  "info-add": () => done(api("add_infograph", { lo: S.piclo })),
  "info-remove": () => done(api("remove_infograph", { lo: S.piclo })),
  "pic-angle": () => { S.angle = (S.angle || 0) + 1; render(); },
  "save-about": () => done(api("save_about", { lo: S.piclo, text: val("about") })),
  "pic-copy": async () => { if (await api("copy_picture_prompt", { lo: S.piclo, angle: S.angle })) toast("Copied. Paste it into your image AI, then come back and press Paste picture."); },
  "add-pictures": () => done(api("add_pictures", { lo: S.piclo, alt: val("alt") })),
  "paste-picture": () => done(api("paste_picture", { lo: S.piclo, alt: val("alt") })),
  "remove-picture": (el) => done(api("remove_picture", { pid: el.dataset.id })),
  month: (el) => { S.month = Math.min(0, S.month + Number(el.dataset.id)); render(); },
  excel: () => job("accounting_excel"),
  "add-user": async () => {
    const email = val("u-email"), name = val("u-name");
    if (!(await api("save_user", { email, name, roles: $$("[data-role]:checked").map((e) => e.dataset.role) }))) return;
    await render();
    showInvite(email, name);
  },
  "invite-again": (el) => showInvite(el.dataset.id, (S.users.find((u) => u.email === el.dataset.id) || {}).name || ""),
  "invite-copy": async () => { if (await api("copy", { text: $("#invite-text").value })) toast("Copied. Paste it into WhatsApp or email."); },
  "invite-gmail": () => api("gmail", { email: S.invite.email, subject: S.invite.subject, body: $("#invite-text").value }),
  "connect-drive": () => job("connect_drive"),
  sync: () => api("sync"),
  restart: () => start(),
  "remove-user": (el) => ask("Remove this person?", `${el.dataset.id} can no longer use AI or publish. ${S.boot.drive ? "Files already on their computer stay there." : "Also stop sharing the Drive folder with them."}`, "Remove", () => done(api("save_user", { email: el.dataset.id, roles: [], active: false }))),
  "save-ai": () => {
    const models = Object.fromEntries($("#models").value.split("\n").map((l) => l.split("=").map((x) => x.trim())).filter((x) => x.length === 2 && x[0] && x[1]));
    done(api("save_conf", { changes: { cap_inr: Number(val("cap")), models } }), "Saved.");
  },
  "save-roles": () => {
    const roles = {};
    $$("[data-perm]").forEach((e) => { const [r, p] = e.dataset.perm.split("|"); roles[r] ||= []; if (e.checked) roles[r].push(p); });
    done(api("save_conf", { changes: { roles } }), "Saved.");
  },
  "bring-in": () => ask("Bring in your old library?", "The original PDFs on this computer are copied into the shared folder. Nothing is read or charged until you press Read.", "Bring in", () => job("bring_in")),
  "maths-run": () => job("run_maths_test"),
  "run-updates": () => {
    const rids = [...S.upd.files], los = [...S.upd.los];
    ask("Run the AI?", `${rids.length} file(s) to read, ${los.length} set(s) of notes to write.\nAbout ${rs(Math.max(1, Math.round(S.estimate?.total || 0)))} (an estimate).\nLearners get nothing until you publish.`, "Run",
      () => { S.upd = { files: new Set(), los: new Set() }; job("run_updates", { rids, los }); });
  },
  "see-notes": async (el) => {
    const n = await api("notes", { lo_code: el.dataset.id });
    if (n) modal(`<h2>${esc(el.dataset.id)} ${esc(loText(el.dataset.id))}</h2>${notesCard({ ...n, versions: [] })}<div class="bar"><span class="grow"></span><button class="btn" data-act="close">Close</button></div>`);
  },
  "restore-notes": (el) => ask("Restore these notes?", "They replace the current notes. Learners get them when you next publish.", "Restore", () => done(api("restore_notes", { lo_code: S.lo, n: Number(el.dataset.n) }))),
  "use-suggested": async () => {
    const jobs = Object.fromEntries(S.udata.ai.jobs.map((j) => [j.key, { model: j.suggested, thinking: j.thinking }]));
    if (await api("save_ai_choice", { jobs })) render();
  },
  "app-settings": () => { S.legacy = "settings"; raw("open_legacy", { page: "settings", card: "content" }); },
  "old-studio": () => { window.location.href = "studio.html"; },
  publish: async () => {
    toast("Checking what would be published…");
    if (S.boot.drive && !(await api("sync_wait"))) return;
    const s = await api("publish_summary");
    if (!s) return;
    ask("Publish to learners?", `Objectives: ${s.objectives}\nWith new material from Studio: ${s.studio_content} (the rest keep what they have today)\nWith an approved Studio prompt: ${s.studio_prompts}\nWith lesson notes: ${s.notes}\nPictures: ${s.pictures}\n\nThe new set goes live only when all of it has arrived.`, "Publish", () => job("publish"));
  },
};

document.addEventListener("click", (e) => {
  if (e.target.matches("input[data-sel], input[data-all], input[data-top]")) { ticksChanged(e.target); return; }
  const el = e.target.closest("[data-act]");
  if (el && ACT[el.dataset.act]) ACT[el.dataset.act](el, el.closest("[data-item]"));
});
// which branches are open is remembered while Studio is running
document.addEventListener("toggle", (e) => {
  const path = e.target.dataset?.node;
  if (path) { S.open[e.target.open ? "add" : "delete"](path); S.open[e.target.open ? "delete" : "add"]("!" + path); }
}, true);
document.addEventListener("change", async (e) => {
  if (e.target.id === "u-all") { S.showAll = e.target.checked; render(); return; }
  if (e.target.id === "u-style") {
    if ((await api("save_lesson_style", { style: e.target.value })) !== null) toast("Saved. Learners get it when you next press Publish.");
    render(); return;
  }
  if (e.target.dataset.job) {
    const jobs = Object.fromEntries(S.udata.ai.jobs.map((j) => [j.key, { model: j.model, thinking: j.thinking }]));
    jobs[e.target.dataset.job][e.target.dataset.what] = e.target.value;
    if (await api("save_ai_choice", { jobs })) render();
    return;
  }
  if (e.target.dataset.slot) { slotChange(e.target); return; }
  if (e.target.dataset.pf) { (S.pf ||= {})[e.target.dataset.pf] = e.target.value; render(); return; }
  const id = e.target.id;
  if (id === "f-subject") { S.subject = e.target.value; render(); }
  else if (id === "p-subject") { S.psubject = e.target.value; S.lo = null; render(); }
  else if (["r-subject", "r-type", "r-assigned", "r-since"].includes(id)) { S.filters[id.slice(2)] = e.target.value; render(); }
  else if (["s-type", "s-subject", "s-mode"].includes(id)) { S.shared = `${val("s-type")}|${val("s-subject")}|${val("s-mode")}`; S.dirty = false; sharedPanel(); }
});
document.addEventListener("input", (e) => {
  if (e.target.matches("[data-f], [data-own], [data-p], [data-r], #voice, #t-add, #t-top, #r-check, #full, #s-text") && !e.target.closest("#modal")) S.dirty = true;
  if (e.target.id === "lo-find") { const q = e.target.value.toLowerCase(); $$("[data-find]").forEach((l) => l.classList.toggle("hidden", !l.dataset.find.includes(q))); }
});
document.addEventListener("keydown", (e) => {
  if (e.key === "Enter" && e.target.dataset.enter) ACT[e.target.dataset.enter](e.target);
  if (e.key === "Escape") closeModal();
});

function boot() {
  // qt.webChannelTransport is provided by the app; the tests provide window.fakeBridge instead.
  if (window.fakeBridge) { bridge = window.fakeBridge; bridge.event.connect(onEvent); start(); return; }
  new QWebChannel(qt.webChannelTransport, (channel) => {
    bridge = channel.objects.bridge;
    bridge.event.connect(onEvent);
    start();
    raw("ready", {});
  });
}
boot();
