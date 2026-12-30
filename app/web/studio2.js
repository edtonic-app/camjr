/* CamJr Studio, the six-tab screens (10 Dec 2026). Plain JavaScript; everything comes from the app through window.bridge. */
"use strict";

const S = { view: "overview", boot: null, subject: "", rid: null, item: null, page: 1, role: "", dirty: false, filters: {},
  open: new Set(), upd: { files: new Set(), los: new Set() }, showAll: false, lo: null, chat: [], chapter: "", piclo: "", picsubject: "", angle: 0, month: 0, sel: new Set(), tickets: {}, n: 0 };
let bridge = null;

const SLOW = new Set(["markhunter", "blueprints", "villains", "exam_reports", "add_exam_report", "overview", "gaps", "counts", "quickref_plan", "boot", "usage", "users", "save_user", "conf", "save_conf", "try_lesson",
  "page", "sync_wait", "updates",
  "instructions", "voice", "notes_status", "publish_instructions", "publish_voice", "prompts", "prompt_today", "save_prompt", "publish_prompt", "publish_prompts", "undo_prompts", "forget_prompts", "papers", "save_papers", "publish_papers", "publish_notes", "undo_part", "preview_instructions", "undo_notes", "visuals_status", "publish_visuals", "villains_status", "publish_villains"]);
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
async function api(action, args = {}, quiet = false) {
  let o;
  if (SLOW.has(action)) {
    const ticket = String(++S.n);
    const waiting = new Promise((resolve) => { S.tickets[ticket] = resolve; });
    const started = await raw("studio2_slow", { ticket, action, args });
    o = started.ok ? await waiting : started;
  } else o = await raw("studio2", { action, args });
  if (!o.ok) { if (!quiet) toast(o.error); return null; }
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
  $$("#tabs button[data-view]").forEach((b) => b.classList.toggle("on", b.dataset.view === S.view));
  promptMenu();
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
  counts();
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
  if (S.view === "pictures") sheetBar();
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
    ${maths}<div class="card" id="notes-publish"><span class="muted small">Looking at what is on the server…</span></div><div id="run-report">${runReport(run)}</div>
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
      ${can("publish") && !d.offline ? `<button class="btn gold" data-act="publish-notes"${d.waiting ? "" : " disabled"}>Publish lesson notes${d.waiting ? ` (${d.waiting})` : ""}</button>` : ""}
      ${can("publish") && d.can_undo ? `<button class="btn ghost" data-act="undo-notes">Undo last publish</button>` : ""}</div>
    <div class="small muted">${d.offline ? esc(d.offline) : !d.rules_live ? "Lessons start once the tutor instructions are published (Prompt Engineering)." : d.waiting ? "Changed since the last publish." : "The server is up to date."}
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
  const n = (f) => rows.filter(f).length;
  const tiles = [["Files", rows.length, ""], ["Approved", n((r) => r.status === "approved"), "var(--emerald)"], ["To check", n((r) => r.status === "review_required"), "var(--gold)"],
    ...(type === "qp" ? [["Without mark scheme", n((r) => !r.has_ms), "#FF9E7A"]] : []), ["Failed", n((r) => r.status === "failed"), "var(--coral)"]]
    .map(([label, v, colour]) => `<div class="stat"><b style="color:${colour || "var(--t1)"}">${v}</b><span class="small muted">${label}</span></div>`).join("");
  const tree = Object.entries(groupBy(rows, (r) => r.subject)).map(([s, list]) => `<div class="s-${s}">${branch(`${type}:${s}`, subjectName(s),
    Object.entries(groupBy(list, second)).sort((a, b) => b[0].localeCompare(a[0], undefined, { numeric: true }) * (type === "qp" ? 1 : -1))
      .map(([g, l]) => branch(`${type}:${s}:${g}`, g, (type === "qp" ? l : [...l].sort((a, b) => String(a.chapter_no).localeCompare(String(b.chapter_no), undefined, { numeric: true }))).map(line).join(""),
        { check: true, count: `${l.length}` })).join(""), { check: true, count: `${list.length}`, open: true }).replace('<details class="node"', `<details class="node s-${s}"`)}</div>`).join("");
  main.innerHTML = `<div class="bar"><h1>${HEAD[type]}</h1>${subjectSelect("f-subject", S.subject, true)}<span class="grow"></span>
    ${can("process") && rows.length ? `<button class="btn" data-act="read-selected">Read selected with AI</button>` : ""}${upload}</div>
    ${rows.length ? `<div class="stats">${tiles}</div>` : ""}<div class="card files">${rows.length ? `<div class="bar"><label><input type="checkbox" data-top> Select all</label></div>${tree}`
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
    <div class="card"><h2>Syllabus matches to check (${d.matches})</h2>${table(d.matches_to_check)}</div>`;
}

// ------------------------------------------------------------------ prompt engineering
// One page for each AI task, listed under Prompt Engineering in the side menu (owner, 29 Dec 2026). The AI gets the
// General text, then that task's own page. Nothing else is shared.
const PROMPT_MENU = [["", [["general", "General (every task)"]]],
  ["Lessons", [["lesson", "Lesson"], ["powerup", "Power Up lesson"], ["report", "Lesson report"], ["topics", "Lesson topics"]]],
  ["Practice papers", [["writer", "Maths & Science"], ["passage", "English reading text"], ["reading", "English questions"],
    ["task", "English writing task"], ["solver", "Checker"], ["judge", "Judge"], ["marker", "Marker"], ["essay", "Writing marker"]]],
  ["Games", [["filer", "Mistake filer"], ["game", "Mistake game writer"]]]];
// 29 Dec 2026: shared pieces and task pages, one tab each. The pages above stay until every task has moved over.
// 29 Dec 2026 (owner): a short sub menu, with tabs across the top. "Old pages" are what learners get until the new
// ones are published.
const OLD_PAGES = PROMPT_MENU.flatMap(([, rows]) => rows).filter(([id]) => id !== "topics");
const PIECE_TABS = [["piece_age", "Age and level"], ["piece_csafe", "Child safety"], ["piece_safe", "Safe content"], ["piece_british", "British English"], ["piece_maths_copy", "Maths when copying"], ["piece_copying", "Copying pages"], ["piece_json", "Reply format"], ["piece_original", "Original work"], ["piece_check", "Check your own answers"], ["piece_exam", "Exam questions"], ["piece_marking", "Marking"], ["piece_data", "The child's words are not orders"], ["piece_source", "Material sets the boundaries"], ["piece_voice", "Tutor's voice"], ["piece_reply", "How to reply"], ["piece_marks", "Marks and working"], ["piece_miss", "When they miss"], ["piece_screen", "Screen layout"], ["piece_notes", "Using the notes"], ["piece_buttons", "Button replies"]];
const SUBJECT_TABS = [["piece_maths_write", "Maths"], ["piece_english", "English"], ["piece_science", "Science"]];
const GROUPS = [["Publish all", [["all", "Publish all new prompts"]]],
  ["Shared pieces", PIECE_TABS],
  ["Subject rules", SUBJECT_TABS],
  ["Lessons", [["page_lesson", "Lesson"], ["page_powerup", "Power Up lesson"], ["page_report", "Lesson report"]]],
  ["Practice papers", [["page_writer", "Maths & Science"], ["page_passage", "English reading text"], ["page_reading", "English questions"],
    ["page_task", "English writing task"], ["page_solver", "Checker"], ["page_judge", "Judge"], ["page_marker", "Marker"], ["page_essay", "Writing marker"]]],
  ["Games", [["page_filer", "Mistake filer"], ["page_game", "Mistake game writer"]]],
  ["Lesson topics", [["topics", "Lesson topics"]]],
  ["Old pages (in use now)", OLD_PAGES]];
const PROMPT_PAGES = Object.fromEntries(GROUPS.flatMap(([, rows]) => rows));
const groupOf = (id) => GROUPS.find(([, rows]) => rows.some(([x]) => x === id)) || GROUPS[0];
const promptTabs = () => { const rows = groupOf(S.pp)[1]; return rows.length < 2 ? "" : `<div id="ptabs" class="bar" style="flex-wrap:wrap">${rows.map(([id, name]) =>
  `<button class="btn small${S.pp === id ? " gold" : " ghost"}" data-act="psub" data-id="${id}">${esc(name)}</button>`).join("")}</div>`; };
const LESSON_PAGES = ["lesson", "powerup", "report"];
function promptMenu() {
  const box = $("#psub");
  box.hidden = S.view !== "prompts";
  box.innerHTML = GROUPS.map(([name, rows]) => `<button data-act="psub" data-id="${rows[0][0]}"${groupOf(S.pp)[0] === name ? ' class="on"' : ""}>${esc(name)}</button>`).join("");
}
async function promptsView(main) {
  S.pp = S.lo ? "topics" : S.pp || "piece_age";
  promptMenu();
  const topics = S.pp === "topics";
  main.innerHTML = `<div class="bar"><h1>${esc(PROMPT_PAGES[S.pp])}</h1><span class="grow"></span>${topics ? subjectSelect("p-subject", S.psubject = S.psubject || "MATH", false) : ""}</div>
    ${promptTabs()}<div id="prompt"></div>`;
  if (topics) await topicsPage();
  else if (S.pp === "all") await allPanel();
  else if (/^(piece|page)_/.test(S.pp)) await partPanel(S.pp);
  else if (S.pp === "general") await generalPanel();
  else if (LESSON_PAGES.includes(S.pp)) await instructionsPanel(S.pp);
  else await papersPanel(S.pp);
}
async function topicsPage() {
  const objectives = S.boot.objectives.filter((o) => o.subject === S.psubject);
  if (S.lo && !objectives.some((o) => o.lo_code === S.lo)) S.lo = null;
  const list = Object.entries(groupBy(objectives, (o) => o.chapter)).map(([key, los]) => branch(`p:${key}`, key.split(":").slice(1).join(":") || key,
    los.map((o) => `<button class="lo${S.lo === o.lo_code ? " on" : ""}" data-act="lo" data-id="${esc(o.lo_code)}" title="${esc(o.lo_text)}"><b>${esc(o.lo_code)}</b>
      <div class="small muted">${esc(o.lo_text.slice(0, 70))}</div></button>`).join(""), { count: `${los.length}`, open: los.some((o) => o.lo_code === S.lo) })).join("");
  $("#prompt").outerHTML = `<div class="side"><div class="card sticky">${list || `<div class="muted">No syllabus yet. Open Studio on the computer that holds your library.</div>`}</div><div id="prompt"></div></div>`;
  if (S.lo) await topicPanel();
  else $("#prompt").innerHTML = `<div class="card"><p>Pick an objective on the left to set its highest level and additions, and to see exactly what the AI receives for a lesson, a Power Up lesson and a report.</p></div>`;
}
const when = (seconds) => day(seconds * 1000);
const liveLine = (live, offline, changed) => offline ? `<div class="flag">${esc(offline)}</div>`
  : `<div class="small muted">${live ? `On the server: version ${live.version}, published ${when(live.published_at)}.` : "Never published."} ${changed && live ? "Your wording here is different." : ""}</div>`;
const stateBadge = (d) => badge(!d.live ? "draft" : d.changed ? "changed" : "approved", !d.live ? "Not published" : d.changed ? "Changed" : "Published");
const partBar = (d, { save, publish, label, part, undo }) => `<div class="bar">${stateBadge(d)}<span class="grow"></span>
    ${can("prompts_edit") ? `<button class="btn" data-act="${save}">Save draft</button>` : ""}
    ${can("publish") && !d.offline ? `<button class="btn gold" data-act="${publish}">${label}</button>` : ""}
    ${can("publish") && d.live?.kept > undo ? `<button class="btn ghost" data-act="undo-part" data-id="${part}">Undo last publish</button>` : ""}</div>`;
const boxHead = (d, key, label) => `<div class="bar"><label class="f">${esc(label)}</label><span class="grow"></span>${d.offline ? "" : badge(d.differs.includes(key) ? "changed" : "approved", d.differs.includes(key) ? "Changed" : "Published")}</div>`;
async function generalPanel() {
  const d = await api("general");
  if (!d || !$("#prompt") || S.pp !== "general") return;
  $("#prompt").innerHTML = `<div class="card">${partBar(d, { save: "save-general", publish: "publish-general", label: "Publish General", part: "general", undo: 0 })}
      ${liveLine(d.live, d.offline, d.changed)}
      <p class="small">The only text every AI task shares. It comes first, then the task's own page. Put here only what is true for all of them.</p>
      <textarea data-g rows="10"${can("prompts_edit") ? "" : " readonly"}>${esc(d.text)}</textarea></div>`;
}
// 30 Dec 2026 (owner): every new prompt published together, and one undo for all of them
async function allPanel() {
  const d = await api("prompts");
  if (!d || !$("#prompt") || S.pp !== "all") return;
  S.prompts = d;
  const send = d.parts.filter((p) => d.to_publish.includes(p.id));
  const waiting = d.server_tasks.filter((t) => d.waiting[t].length);
  const rows = (head, list) => list.length ? `<h2>${head}</h2><div class="bar" style="flex-wrap:wrap">${list.map((p) => `<button class="btn small ghost" data-act="psub" data-id="${p.id}">${esc(p.name)}${p.live ? " (changed)" : ""}</button>`).join("")}</div>` : "";
  $("#prompt").innerHTML = `<div class="card"><div class="bar">${badge(send.length ? (d.all ? "changed" : "draft") : "approved", send.length ? `${send.length} to publish` : "All published")}<span class="grow"></span>
      ${can("publish") && !d.offline ? `<button class="btn gold" data-act="publish-prompts"${send.length ? "" : " disabled"}>Publish all new prompts${send.length ? ` (${send.length})` : ""}</button>` : ""}
      ${can("publish") && !d.offline && d.all ? `<button class="btn ghost" data-act="undo-prompts">Undo last publish of all</button>` : ""}</div>
      ${d.offline ? `<div class="flag">${esc(d.offline)}</div>` : `<div class="small muted">${d.all ? `Last published together on ${when(d.all.published_at)}: ${d.all.count} pages.` : "Never published together."}</div>`}
      <p>${d.offline ? "" : waiting.length ? `<b>${waiting.length} of ${d.server_tasks.length} jobs still use the old prompts:</b> ${waiting.map((t) => esc(d.tasks[t])).join(", ")}.` : `<b>All ${d.server_tasks.length} jobs use the new prompts.</b>`}</p></div>
    ${d.own.length ? `<div class="card"><div class="flag">You saved your own wording on: ${d.parts.filter((p) => d.own.includes(p.id)).map((p) => esc(p.name)).join(", ")}. That is what will be published, not Studio's latest wording.</div>
      ${can("prompts_edit") ? `<button class="btn" data-act="forget-prompts" style="margin-top:8px">Use Studio's latest wording instead</button>` : ""}</div>` : ""}
    ${send.length ? `<div class="card">${rows("Shared pieces to publish", send.filter((p) => p.id.startsWith("piece_")))}${rows("Task pages to publish", send.filter((p) => p.id.startsWith("page_")))}
      <div class="small muted" style="margin-top:8px">Press one to read it first.</div></div>` : ""}`;
}
// one tab for one shared piece or one task page
async function partPanel(id) {
  const d = await api("prompts");
  if (!d || !$("#prompt") || S.pp !== id) return;
  S.prompts = d;
  const part = d.parts.find((p) => p.id === id);
  const piece = id.startsWith("piece_");
  const task = piece ? "" : id.slice(5);
  const ro = can("prompts_edit") ? "" : " readonly";
  const boxes = Object.entries(part.draft).filter(([k]) => k !== "tasks").map(([k, v]) => `<div class="card"><label class="f">${esc(d.labels[k])}</label>
    <textarea data-part="${k}" rows="${Math.min(24, Math.max(2, String(v).split("\n").length + 2))}"${ro}>${esc(v)}</textarea></div>`).join("");
  const ticks = piece ? `<div class="card"><h2>Used by</h2><div class="small muted">Untick a task and it no longer gets this piece. Locked ones are safety rules or something the app needs.</div>
    ${Object.entries(d.tasks).map(([t, name]) => `<label style="display:block"><input type="checkbox" data-tick="${t}"${part.draft.tasks.includes(t) ? " checked" : ""}${part.locked.includes(t) || !can("prompts_edit") ? " disabled" : ""}> ${esc(name)}${part.locked.includes(t) ? " (locked)" : ""}${d.server_tasks.includes(t) ? "" : ' <span class="small muted">(Studio task, not moved yet)</span>'}</label>`).join("")}</div>` : "";
  const state = piece ? "" : d.waiting[task].length ? `<div class="flag">Not in use yet. This task works as before until these are published: ${d.waiting[task].map(esc).join(", ")}.</div>`
    : `<div class="small muted">In use: this task gets its shared pieces and this page.</div>`;
  const shown = piece ? "" : `<div class="card"><h2>What the AI receives</h2><div id="joined"></div></div>
    <details class="card"><summary>Today's wording for this task, to compare</summary><pre id="today"></pre></details>`;
  $("#prompt").innerHTML = `<div class="card">${partBar(part, { save: "save-part", publish: "publish-part", label: "Publish this page", part: id, undo: 0 })}
      ${liveLine(part.live, d.offline, part.changed)}${state}</div>${boxes}${ticks}${shown}`;
  if (piece) return;
  const show = () => {
    const mine = d.parts.filter((p) => p.id.startsWith("piece_") && p.draft.tasks?.includes(task) || (p.id === "piece_buttons" && p.draft.tasks.includes(task)));
    const now = Object.fromEntries($$("[data-part]").map((e) => [e.dataset.part, e.value]));
    $("#joined").innerHTML = [...mine.filter((p) => p.id !== "piece_buttons").map((p) => [p.name, p.draft.text]),
      ["This page", Object.values(now).join("\n\n")],
      ...mine.filter((p) => p.id === "piece_buttons").map((p) => [`${p.name} (only the one that applies)`, Object.entries(p.draft).filter(([k]) => k !== "tasks").map(([k, v]) => `${d.labels[k]}: ${v}`).join("\n")])]
      .map(([head, text]) => `<div class="small muted">${esc(head)}</div><pre>${esc(text)}</pre>`).join("");
  };
  $("#prompt").oninput = show;
  show();
  const before = await api("prompt_today", { task });
  if (before !== null && $("#today") && S.pp === id) $("#today").textContent = before;
}
async function savePart() {
  if (!can("prompts_edit")) return true;
  const data = Object.fromEntries($$("[data-part]").map((e) => [e.dataset.part, e.value]));
  if ($$("[data-tick]").length) data.tasks = $$("[data-tick]").filter((e) => e.checked).map((e) => e.dataset.tick);
  const ok = await api("save_prompt", { part: S.pp, data });
  if (ok !== null) S.dirty = false;
  return ok;
}
const LESSON_NOTE = {
  lesson: "A lesson gets: General, these boxes, the topic and the learner. The tutor's voice is on Tutor Persona.",
  powerup: "A Power Up lesson gets: General, these boxes, the topic, the learner and the mistake. It takes no rules from the Lesson page.",
  report: "The report gets: General, these boxes, the objective and the learner. It is not told how to teach.",
};
async function instructionsPanel(page) {
  const d = await api("instructions");
  if (!d || !$("#prompt") || S.pp !== page) return;
  S.instructions = d;
  const ro = can("prompts_edit") ? "" : " readonly";
  $("#prompt").innerHTML = `<div class="card">${partBar(d, { save: "save-instructions", publish: "publish-instructions", label: "Publish all lesson instructions", part: "rules", undo: 1 })}
      ${liveLine(d.live, d.offline, d.changed)}
      <p class="small">${LESSON_NOTE[page]}</p>
      <div class="small muted">To read exactly what the AI receives, open Lesson topics, pick an objective and press “Show what learners will get”.</div></div>
    ${Object.keys(d.page).filter((k) => d.page[k] === page).map((k) => d.fields.find((f) => f[0] === k)).map(([key, label, rows]) => `<div class="card">${boxHead(d, key, label)}<textarea data-r="${key}" rows="${rows}"${ro}>${esc(d.draft[key])}</textarea>
      ${key === "check_wrong_text" ? `<label><input type="checkbox" id="r-check"${d.draft.check_wrong ? " checked" : ""}${can("prompts_edit") ? "" : " disabled"}> Check again before ever telling a learner they are wrong</label>` : ""}</div>`).join("")}`;
}
async function papersPanel(task) {
  const d = await api("papers");
  if (!d || !$("#prompt") || S.pp !== task) return;
  const ro = can("prompts_edit") ? "" : " readonly";
  const boxes = d.fields.filter(([key]) => d.page[key] === task);
  $("#prompt").innerHTML = `<div class="card">${partBar(d, { save: "save-papers", publish: "publish-papers", label: "Publish all paper and game tasks", part: "papers", undo: 0 })}
      ${liveLine(d.live, d.offline, d.changed)}
      <p class="small">The AI receives General, then “who it is”, then the job. Words in {braces} are filled in for each request: keep them.</p></div>
    ${boxes.map(([key, label, rows]) => `<div class="card">${boxHead(d, key, label)}<textarea data-q="${key}" rows="${rows}"${ro}>${esc(d.draft[key])}</textarea></div>`).join("")}
    <div class="card"><h2>What the AI receives</h2><div class="small muted">Its instructions</div><pre id="sent-system"></pre><div class="small muted">Its job</div><pre id="sent-job"></pre></div>`;
  const job = boxes.find(([key]) => key === task);      // the other boxes are lines added into the job
  const show = () => {
    $("#sent-system").textContent = `${d.general}\n\n${$(`[data-q="${task}_who"]`).value}`;
    $("#sent-job").textContent = job ? $(`[data-q="${task}"]`).value : "Sent by the app with each request.";
  };
  $("#prompt").oninput = show;
  show();
}
async function savePapers() {
  if (!can("prompts_edit")) return true;
  const ok = await api("save_papers", { data: Object.fromEntries($$("[data-q]").map((e) => [e.dataset.q, e.value])) });
  if (ok !== null) S.dirty = false;
  return ok;
}
const instructionValues = () => ({ ...Object.fromEntries($$("[data-r]").map((e) => [e.dataset.r, e.value])), ...($("#r-check") ? { check_wrong: $("#r-check").checked } : {}) });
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
    ${can("prompts_edit") ? `<button class="btn" data-act="save-topic">Save</button><button class="btn" data-act="preview-new">Show what learners will get</button><button class="btn" data-act="try">Try it</button>` : ""}</div>
  <label class="f">Highest level the learner climbs to</label>
  <select id="t-top"${can("prompts_edit") ? "" : " disabled"}>${opt("", t.ai_top ? `As the AI suggests: ${t.ai_top}` : "Not suggested yet: Analyse", t.top)}${LEVELS.map((l) => opt(l, l, t.top)).join("")}</select>
  <label class="f">Your additions for this topic (they win over the AI's notes, and stay when the notes are written again)</label>
  <textarea id="t-add" rows="4"${can("prompts_edit") ? "" : " readonly"}>${esc(t.add)}</textarea>
  <div class="small muted">Saving keeps it in Studio. Learners get it when you press “Publish lesson notes” on Updates.</div></div>`;
async function topicPanel() {
  const lo = S.lo;
  const [notes, topic] = await Promise.all([api("notes", { lo_code: lo }), api("topic", { lo_code: lo })]);
  if (lo !== S.lo || !$("#prompt")) return;
  $("#prompt").innerHTML = `<div class="card"><b>${esc(lo)}</b> ${esc(loText(lo))}</div>${topic ? topicCard(topic) : ""}<div id="extra"></div>${notes ? notesCard(notes) : ""}`;
}
/** A test chat shows the reply the way the learner's screen would split it: spoken line, then the notebook. */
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
const chatLine = (m) => (m.role === "user" ? `<div class="me">${esc(m.content)}</div>` : `<div>${tutorSaid(m.content)}</div>`);
const chatBox = (id, history, act, title) => `<div class="card"><div class="bar"><h2>${title}</h2><span class="grow"></span><button class="btn small ghost" data-act="clear-chat">Start again</button></div>
  <div class="chat">${history.map(chatLine).join("")}</div>
  <div class="bar" style="margin:8px 0 0"><input id="${id}" class="grow" placeholder="Type as the learner would" style="flex:1" data-enter="${act}"><button class="btn gold" data-act="${act}">Send</button></div>
  <div class="small muted">A test only: nothing live changes. Each reply costs a little.</div></div>`;

// ------------------------------------------------------------------ tutor persona
async function personaView(main) {
  const voice = await api("voice");
  if (!voice || S.view !== "persona") return;
  const edit = can("persona_edit");
  main.innerHTML = `<div class="bar"><h1>Tutor Persona</h1></div>
    <div class="card"><div class="bar"><h2>The tutor's voice</h2>${badge(!voice.live ? "draft" : voice.changed ? "changed" : "approved", !voice.live ? "Not published" : voice.changed ? "Changed" : "Published")}<span class="grow"></span>
        ${edit ? `<button class="btn" data-act="save-voice">Save draft</button>` : ""}
        ${can("publish") && !voice.offline ? `<button class="btn gold" data-act="publish-voice">Publish voice</button>` : ""}
        ${can("publish") && voice.live ? `<button class="btn ghost" data-act="undo-part" data-id="persona">Undo last publish</button>` : ""}</div>
      ${liveLine(voice.live, voice.offline, voice.changed)}
      <p class="small">Only how the tutor sounds. Rules about teaching are on Prompt Engineering.${voice.rules_live ? "" : " Learners hear it once the tutor instructions are published there."}</p>
      <textarea id="voice" rows="10"${edit ? "" : " readonly"}>${esc(voice.text)}</textarea></div>`;
}
/** Lesson visuals have their own Publish and Undo: only images the server does not hold yet are sent. */
async function visualsPublishCard() {
  const d = await api("visuals_status");
  const box = $("#visuals-publish");
  if (!d || !box) return;
  box.innerHTML = `<div class="bar" style="margin:0"><b>Lesson visuals for learners</b><span class="small">${d.pictures} picture(s), ${d.infographs} infographic(s), ${d.about} description(s), ${d.mindmaps} mind map(s) here</span><span class="grow"></span>
      ${can("publish") && !d.offline ? `<button class="btn gold" data-act="publish-visuals"${d.changed ? "" : " disabled"}>Publish lesson visuals</button>` : ""}
      ${can("publish") && d.live ? `<button class="btn ghost" data-act="undo-part" data-id="pictures">Undo last publish</button>` : ""}</div>
    ${liveLine(d.live, d.offline, d.changed)}
    ${d.missing ? `<div class="flag">${d.missing} picture file(s) have not arrived on this computer yet.</div>` : ""}`;
}
/** Optional: Studio makes the quick reference sheets itself. Nothing is ticked, and nothing is sent, until you say. */
async function sheetMaker() {
  if (!can("process") || !can("upload")) return;
  const subject = S.picsubject;
  const d = await api("quickref_plan", { subject });
  const box = $("#sheet-maker");
  if (!d || !box || subject !== S.picsubject) return;
  S.sheets = d;
  const codes = new Set(d.ready.map((r) => r.lo_code));
  S.upd.sheets = new Set([...(S.upd.sheets || [])].filter((x) => codes.has(x)));
  const tree = Object.entries(groupBy(d.ready, (r) => r.chapter)).map(([c, l]) => branch(`sh:${subject}:${c}`, c,
    l.map((r) => `<div class="leaf">${leafBox("sheets", r.lo_code, r.lo_code)}<b>${esc(r.lo_code)}</b><span class="grow small">${esc(r.lo_text)}</span></div>`).join(""),
    { check: true, count: `${l.length}` })).join("");
  const held = d.held.filter((c) => S.boot.objectives.some((o) => o.lo_code === c && o.subject === subject));
  const failed = d.last.failed || [];
  box.innerHTML = `<div class="card">${branch("sh:top", "Make quick reference sheets with AI (optional)",
    `<div class="small muted">Only topics with no sheet are listed, so your own uploads are never overwritten here. You can still upload or paste a sheet on any topic.</div>
    ${d.without ? `<div class="flag">${d.without} topic(s) have no matched textbook explanation or example, so no sheet can be made for them.</div>` : ""}
    ${tree || `<div class="muted">No topic is waiting for a sheet.</div>`}
    <div class="bar" style="margin-top:8px"><label class="small">Image model <select id="sheet-model">${d.models.map(([v, n]) => opt(v, n, S.sheetModel || d.models[0][0])).join("")}</select></label>
      <span class="grow" id="sheet-sum"></span><button class="btn gold" data-act="make-sheets" disabled>Make ticked sheets</button></div>`,
    { count: `${d.ready.length} can be made` })}
    ${held.length ? `<div class="flag">Held for a look: ${held.map((c) => `<button class="link" data-act="pic-lo" data-id="${esc(c)}">${esc(c)}</button>`).join(", ")}</div>` : ""}
    ${d.last.summary ? `<div class="small muted">Last run: ${esc(d.last.summary)}</div>` : ""}
    ${failed.map((f) => `<div class="small muted">${esc(f)}</div>`).join("")}</div>`;
  syncTree();
  sheetBar();
}
function sheetBar() {
  const button = $("[data-act=make-sheets]");
  if (!button) return;
  const n = S.upd.sheets.size, model = val("sheet-model");
  button.disabled = !n;
  $("#sheet-sum").textContent = n ? `${n} sheet(s) · about ${rs(n * S.sheets.cost[model])} (estimate)` : "Nothing ticked.";
}

/** Mind maps for the learner's curriculum map. Made from the lesson notes, only when the button is pressed. */
async function mindmapMaker() {
  if (!can("process") || !can("upload")) return;
  const d = await api("mindmap_plan");
  const box = $("#mindmap-maker");
  if (!d || !box) return;
  S.mindmaps = d;
  const n = d.ready.length, failed = d.last.failed || [];
  box.innerHTML = `<div class="card"><div class="bar" style="margin:0"><b>Mind maps for the curriculum map</b><span class="small">${d.done} of ${d.total} topic(s) have one</span><span class="grow"></span>
      ${n ? `<span class="small">about ${rs(Math.max(1, Math.round(d.cost)))} (estimate)</span><button class="btn gold" data-act="make-mindmaps">Make ${n} mind map${n === 1 ? "" : "s"}</button>` : ""}</div>
    <div class="small muted" style="margin-top:6px">${n ? "Made with AI from each topic's lesson notes. Learners get them when you press Publish lesson visuals." : "Every topic with lesson notes has its mind map."}
      ${d.without_notes ? ` ${d.without_notes} topic(s) need lesson notes first.` : ""}</div>
    ${d.last.summary ? `<div class="small muted">Last run: ${esc(d.last.summary)}</div>` : ""}
    ${failed.map((f) => `<div class="small muted">${esc(f)}</div>`).join("")}</div>`;
}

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
  main.innerHTML = `<div class="bar"><h1>Lesson visuals</h1><span class="muted small">For each learning objective: as many pictures as you like (the learner sees one at random), one one-page infographic for the quick-reference help, and a few plain words. Learners get them when you press Publish lesson visuals.</span></div>
    <div class="card" id="visuals-publish"><span class="muted small">Looking at what is on the server…</span></div>
    <div id="sheet-maker"></div>
    <div id="mindmap-maker"></div>
    <div class="bar" id="pic-tabs">${subjects.map((k) => `<button class="btn${k === S.picsubject ? " gold" : ""}" data-act="pic-subject" data-id="${esc(k)}">${esc(subjectName(k))}</button>`).join("")}</div>
    <div class="bar">${filters} <span class="small muted">● done, ○ missing: infographic, words. Number: pictures. Showing ${los.length} of ${all.length}.</span></div>
    <div class="side"><div class="card sticky">${list || `<div class="muted">${all.length ? "Nothing matches these filters." : "No syllabus yet."}</div>`}</div><div id="pic-panel"></div></div>`;
  visualsPublishCard();
  sheetMaker();
  mindmapMaker();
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
      ${up && inf.text ? `<pre class="small" style="max-height:200px;overflow:auto">${esc(inf.text)}</pre>` : ""}
      ${up ? `<div class="bar" style="margin-top:8px">${inf.text ? `<button class="btn gold" data-act="info-copy">Copy brief</button>` : ""}
        <button class="btn gold" data-act="info-paste">Paste infographic</button><button class="btn" data-act="info-add">Choose file</button></div>` : ""}
      ${up && can("process") && inf.text ? `<div class="bar" style="margin-top:8px"><button class="btn" data-act="make-sheet" data-id="${d.infograph ? "replace" : "new"}">${d.infograph ? "Make a new one with AI" : "Make with AI"}</button><span class="small muted">Optional. Or paste or choose your own above.</span></div>` : ""}
      ${d.held ? `<div class="flag" style="margin-top:8px"><b>A sheet from the AI is held for a look</b>${d.held.problems.map((p) => `<div>${esc(p)}</div>`).join("")}</div>
        <div class="bar"><img src="${d.held.image}" alt="Held sheet" style="max-width:260px;border-radius:8px">${up ? `<button class="btn small good" data-act="keep-held">Use this sheet</button><button class="btn small bad" data-act="drop-held">Discard</button>` : ""}</div>` : ""}
      ${d.infograph ? `<div class="bar" style="margin-top:8px"><img src="${d.infograph.image}" alt="Infographic" style="max-width:260px;border-radius:8px">${up ? `<button class="btn small bad" data-act="info-remove">Remove</button>` : ""}</div>` : ""}</div>
    <div class="card"><h2>Mind map ${d.mindmap.length ? "(done)" : "(missing)"}</h2>
      <div class="small muted">Shown on the learner's curriculum map when they open this topic. Made from the topic's lesson notes.</div>
      ${d.mindmap.map((b) => `<div class="small" style="margin-top:6px"><b>${esc(b.name)}:</b> ${b.leaves.map(esc).join(" · ")}</div>`).join("")}
      ${up && can("process") ? `<div class="bar" style="margin-top:8px"><button class="btn" data-act="make-mindmap">${d.mindmap.length ? "Make it again" : "Make with AI"}</button>${d.mindmap.length ? `<button class="btn small bad" data-act="remove-mindmap">Remove</button>` : ""}</div>` : ""}</div>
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
      <label class="f">Models. One per line: job = model. Jobs: default, extract, mapping, generate, prompt_test, exam_style, notes, notes_check; add /MATH, /SCI or /ENG for one subject. A choice made on Updates wins over this.</label>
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

// ------------------------------------------------------------------ overview and gaps
const NOTE_WORDS = { current: "Notes done", changed: "Material changed", failed: "Rejected by check", new: "Not written yet", empty: "No material" };
const COLOURS = { MATH: "Maths", ENG: "English", SCI: "Science" };
const setCount = (view, n) => { const e = $(`#tabs [data-count="${view}"]`); if (e) e.textContent = n ? Number(n).toLocaleString("en-IN") : ""; };
/** The numbers beside the side menu. */
async function counts() {
  if (!S.boot.me.email || !S.boot.folder_ok) return;
  const c = await api("counts");
  if (c) ["qp", "reports", "textbook", "workbook", "review"].forEach((k) => setCount(k, c[k]));
}
const line = (n, what, where, colour, view, button) => `<button class="line" data-act="go" data-view="${view}"><span class="n" style="color:${colour}">${n}</span>
  <span class="what">${esc(what)}<small>${esc(where)}</small></span><span class="go">${esc(button)}</span></button>`;
async function overviewView(main) {
  if (!main.querySelector(".pipe")) main.innerHTML = `<div class="empty">Counting…</div>`;
  const d = await api("overview");
  if (!d || S.view !== "overview" || S.rid) return;
  S.over = d;
  setCount("updates", d.run.notes + d.run.files);
  const total = d.topics.length, written = d.topics.filter((t) => t.written).length;
  const share = (n, of) => (of ? Math.min(100, Math.round((100 * n) / of)) : 0);
  const stage = (name, value, unit, note, colour, width, view, id = "") => `<button data-act="go" data-view="${view}">
    <span class="meter"><i style="width:${width}%;background:${colour}"></i></span><small>${name}</small>
    <span><b${id ? ` id="${id}"` : ""}>${value}</b> <span class="muted small">${unit}</span></span><span class="note" style="color:${colour}"${id ? ` id="${id}-note"` : ""}>${note}</span></button>`;
  const pipe = stage("Uploaded", d.files, "files", d.not_read ? `${d.not_read} not read yet` : "All read", "#8EA2FF", d.files ? 100 : 0, "qp")
    + stage("Read by AI", d.read, "files", d.to_look ? `${d.to_look} need a look` : "Nothing waiting", "#A593FF", share(d.read, d.files), "review")
    + stage("Matched", d.matched.toLocaleString("en-IN"), "items", d.to_match ? `${d.to_match} matches to check` : "Nothing waiting", "#B47BF2", share(d.matched - d.to_match, d.matched), "review")
    + stage("Notes written", written, `of ${total}`, d.run.notes ? `${d.run.notes} to run` : "Up to date", "#FFD95A", share(written, total), "updates")
    + stage("Published", "…", "topics", "Asking the server", "#43D399", 0, "updates", "o-pub");
  const map = Object.entries(S.boot.subjects).map(([code, name]) => {
    const list = d.topics.filter((t) => t.subject === code);
    if (!list.length) return "";
    return `<div><b class="c-${code}">${esc(name)}</b> <span class="muted small">${list.filter((t) => t.state === "current").length} of ${list.length} done</span>
      <div class="map c-${code}">${list.map((t) => `<button class="${t.state}" data-act="see-notes" data-id="${esc(t.lo_code)}" title="${esc(t.lo_code)}: ${NOTE_WORDS[t.state]}" aria-label="${esc(t.lo_code)}: ${NOTE_WORDS[t.state]}"></button>`).join("")}</div></div>`;
  }).join("");
  const n = d.needs;
  const needs = [[n.clashes, "Clashes: two people changed the same thing", "Review and Approval", "var(--coral)", "review", "Settle"],
    [n.reports, "Learners said something is wrong", "Updates", "#FF9E7A", "updates", "See"],
    [n.rejected, "Notes rejected by check", "Updates", "var(--amber)", "updates", "Retry"],
    [n.held, "Reference sheets held for a look", "Lesson visuals", "var(--amber)", "pictures", "Look"],
    [n.no_ms, "Papers without a mark scheme", "Question Papers", "var(--gold)", "qp", "Add"],
    [n.matches, "Syllabus matches to check", "Review and Approval", "var(--blue)", "review", "Check"]].filter(([count]) => count);
  const have = (name, id, text) => `<div class="line" style="cursor:default;min-height:36px"><span class="what" style="font-weight:400">${name}</span><span class="small muted" id="${id}">${text}</span></div>`;
  main.innerHTML = `<div class="bar"><h1>Overview</h1><span class="muted small">Everything in Studio at a glance</span></div>
    <div class="card"><h2>From upload to learner</h2><div class="pipe">${pipe}</div></div>
    <div class="row"><div class="card wide"><h2>Syllabus map</h2><p class="small muted">One square per learning objective. Click a square to see its notes.</p>
        ${map || `<div class="empty">No syllabus yet. Open Studio on the computer that holds your library.</div>`}
        <div class="legend"><span><i style="background:var(--blue)"></i>Notes done (subject colour)</span><span><i style="background:var(--gold)"></i>Material changed</span>
          <span><i style="background:var(--coral)"></i>Rejected by check</span><span><i style="border:2px solid #3A4461"></i>Not written yet</span></div></div>
      <div class="card"><h2>Needs you</h2>${needs.map((x) => line(...x)).join("") || `<div class="empty">Nothing is waiting for you.</div>`}</div></div>
    <div class="row"><div class="card" id="o-cost"><h2>AI cost this month</h2><div class="muted small">Asking the server…</div></div>
      <div class="card"><h2>What learners have</h2>
        ${have("Lesson notes", "o-notes", "…")}${have("Tutor instructions", "o-rules", "…")}${have("Tutor Persona", "o-voice", "…")}
        ${have("Pictures", "o-pics", `${d.visuals.pictures} of ${total} topics here`)}${have("Infographic", "o-info", `${d.visuals.infographics} of ${total} topics here`)}
        ${have("What it is about", "o-about", `${d.visuals.about} of ${total} topics here`)}${have("Lesson visuals", "o-visuals", "…")}</div>
      <div class="card"><h2>Next run</h2><div class="big">${d.run.notes} notes · ${d.run.files} files</div>
        <p class="muted small">${d.run.notes + d.run.files ? `About ${rs(Math.max(1, Math.round(d.run.cost)))} (estimate). Nothing is sent to the AI until you press Run.` : "Nothing needs running."}</p>
        ${d.run.last ? `<p class="muted small">Last run ${day(d.run.last_at)}: ${esc(d.run.last)}</p>` : ""}
        <button class="btn gold" data-act="go" data-view="updates">Open Updates</button></div></div>`;
  overviewLive();
}
/** What only the server knows, filled in as it answers. */
async function overviewLive() {
  const put = (id, text) => { const e = $("#" + id); if (e) e.textContent = text; };
  const state = (x) => (!x ? "Could not ask" : x.offline ? "Server not reached" : !x.live ? "Not published" : x.changed ? "Changed since publish" : "Published");
  api("notes_status").then((x) => {
    const ok = x && !x.offline;
    put("o-notes", !x ? "Could not ask" : x.offline ? "Server not reached" : x.waiting ? `${x.waiting} waiting to publish` : "Up to date");
    put("o-pub", ok ? x.published : "?"); put("o-pub-note", !ok ? "Server not reached" : x.waiting ? `${x.waiting} waiting` : "Up to date");
    const bar = $("#o-pub")?.closest("button").querySelector(".meter i");
    if (bar && ok) bar.style.width = `${Math.min(100, Math.round((100 * x.published) / (S.over.topics.length || 1)))}%`;
  });
  api("instructions").then((x) => put("o-rules", state(x)));
  api("voice").then((x) => put("o-voice", state(x)));
  api("visuals_status").then((x) => put("o-visuals", !x ? "Could not ask" : x.offline ? "Server not reached" : x.changed ? "Changed since publish" : x.live ? "Published" : "Not published"));
  const u = await api("usage", { month: 0 }, true);       // the card says so itself
  const box = $("#o-cost");
  if (!box) return;
  if (!u || !u.month) { box.innerHTML = `<h2>AI cost this month</h2><div class="muted small">The AI cost could not be fetched.</div>`; return; }
  const pct = u.cap_inr ? Math.min(100, Math.round((100 * u.spent_inr) / u.cap_inr)) : 0;
  box.innerHTML = `<h2>AI cost this month</h2><div class="bar" style="gap:20px;margin:0"><div class="ring" style="background:conic-gradient(var(--blue) ${pct}%, #1B2133 0)"><span>${pct}%</span></div>
    <div><div class="big">${rs(u.spent_inr)}</div><div class="muted small">of ${rs(u.cap_inr)} limit · ${u.month.calls} calls</div>
    <button class="btn small" data-act="go" data-view="money">Every call and Excel</button></div></div>`;
}
const PART = { qp: "QP", ms: "MS", insert: "IN" };
async function gapsView(main) {
  main.innerHTML = `<div class="empty">Counting…</div>`;
  const d = await api("gaps");
  if (!d || S.view !== "gaps") return;
  const chip = ([part, held]) => `<span class="chip${held ? " held" : ""}" title="${PART[part]}: ${held ? "in the library" : "missing"}">${PART[part]}${held ? " ✓" : ""}</span>`;
  const heads = d.rows[0].cells.map((c) => `<th><span class="c-${c.subject}">${COLOURS[c.subject]} P${c.paper}</span></th>`).join("");
  const grid = `<table class="cover"><tr><th>Series sat</th>${heads}</tr>${d.rows.map((r) => `<tr><td><b>${esc(r.series)}</b>${r.note ? `<div class="small" style="color:var(--gold)">${esc(r.note)}</div>` : ""}</td>
    ${r.cells.map((c) => `<td>${c.parts.map(chip).join("")}</td>`).join("")}</tr>`).join("")}</table>`;
  const tile = (label, part, colour) => `<div class="stat"><b style="color:${colour}">${d.held[part]} of ${d.total[part]}</b><span class="small muted">${label}</span></div>`;
  const per = (x) => Object.entries(x).filter(([, v]) => v).map(([s, v]) => `${COLOURS[s]} ${v}`).join(", ");
  const sum = (x) => Object.values(x).reduce((a, b) => a + b, 0);
  const none = (x) => Object.entries(x).filter(([, v]) => !v).map(([s]) => COLOURS[s]);
  const thin = [...none(d.textbooks).map((s) => `no ${s} textbook`), ...none(d.workbooks).map((s) => `no ${s} workbook`)];
  const holes = [
    [d.total.qp - d.held.qp + (d.total.ms - d.held.ms), "Exam papers and mark schemes not in the library", `${d.total.qp - d.held.qp} question papers, ${d.total.ms - d.held.ms} mark schemes, ${d.total.insert - d.held.insert} inserts`, "qp", "Upload"],
    [sum(d.unread), "Files not read by AI yet", per(d.unread), "updates", "Run"],
    [d.no_ms, "Papers without a mark scheme", "", "qp", "Add"],
    [d.no_qp, "Mark schemes without a question paper", "", "qp", "Add"],
    [d.unplaced, "Official papers not placed in a series", "Year, session or paper number is missing or unusual. Open the file and press Edit details.", "qp", "Fix"],
    [thin.length, "Practice material is missing", thin.join(", "), "workbook", "Upload"],
    [d.no_notes, "Topics without lesson notes", `of ${d.topics}`, "updates", "Run"],
    [d.no_sheet, "Topics without a quick reference sheet", `of ${d.topics}`, "pictures", "Make or upload"]].filter(([count]) => count);
  main.innerHTML = `<div class="bar"><h1>Gaps</h1><span class="muted small">What is missing and what to plug · Checkpoint Maths 0862, English 0861, Science 0893 · counted from what is uploaded into Studio</span></div>
    <div class="stats"><div class="stat"><b>${d.rows.length}</b><span class="small muted">series sat since 2023</span></div>${tile("question papers in the library", "qp", "var(--t1)")}${tile("mark schemes in the library", "ms", "var(--t1)")}${tile("English inserts in the library", "insert", "var(--t1)")}</div>
    <div class="card"><h2>Exam papers, series by series</h2><p class="small muted"><span class="chip held">QP ✓</span> in the library <span class="chip">QP</span> missing · QP question paper, MS mark scheme, IN insert. Specimen and school papers are not counted.</p>
      <div class="grid-scroll">${grid}</div></div>
    <div class="card"><h2>What to plug</h2>${holes.map(([count, what, detail, view, button], i) => line(count, what, detail, ["var(--coral)", "#FF9E7A", "var(--gold)"][Math.min(i, 2)], view, button)).join("") || `<div class="empty">Nothing is missing.</div>`}
      ${d.rows.length > d.exam_reports.length ? line(d.rows.length - d.exam_reports.length, "Series without an examiner report", d.exam_reports.length ? `Uploaded: ${d.exam_reports.join(", ")}` : "None uploaded", "var(--gold)", "reports", "Upload") : ""}</div>`;
}

// ------------------------------------------------------------------ examiner reports
async function reportsView(main) {
  const list = await api("exam_reports");
  if (!list || S.view !== "reports") return;
  const names = S.boot.subjects;
  const state = (p) => !p.read ? `<span class="chip">Not read</span>` : p.stale ? `<span class="chip">Paper added since: read again</span>` : `<span class="chip held">${p.points} questions kept</span>`;
  const row = (p) => `<tr><td><b>${esc(names[p.subject])} paper ${esc(p.paper)}</b></td><td class="small muted">pages ${esc(p.pages)} · ${p.questions} questions</td>
    <td class="small">${p.has_paper ? "Question paper in library" : `<span class="muted">No question paper: topics matched by AI</span>`}</td><td>${state(p)}</td></tr>`;
  const point = (x) => `<div class="small" style="margin:6px 0"><b>Paper ${esc(x.paper)}, Q${esc(x.q)}</b> ${x.codes.length ? x.codes.map((c) => `<b title="${esc(loText(c))}">${esc(c)}</b>`).join(", ") : `<span class="muted">no topic</span>`}
    <span class="muted">${x.how === "paper" ? "from the paper" : "matched by AI"} · page ${x.page}</span>${x.mistakes.map((m) => `<div>✗ ${esc(m)}</div>`).join("")}${x.full_marks.map((m) => `<div class="muted">✓ ${esc(m)}</div>`).join("")}</div>`;
  const card = (r) => {
    const stale = r.parts.some((p) => p.stale);
    const points = Object.entries(groupBy(r.points, (x) => x.subject)).map(([s, l]) => branch(`xr:${r.id}:${s}`, names[s], l.map(point).join(""), { count: `${l.length}` })).join("");
    const wide = r.parts.filter((p) => p.wide.length).map((p) => `<div class="small" style="margin:6px 0"><b>${esc(names[p.subject])} paper ${esc(p.paper)}</b>${p.wide.map((w) => `<div>• ${esc(w)}</div>`).join("")}</div>`).join("");
    return `<div class="card"><div class="bar"><h2>${esc(r.title)}</h2><span class="muted small">${esc(r.file)}</span><span class="grow"></span>
      ${can("process") ? `<button class="btn${r.unread ? " gold" : ""}" data-act="read-report" data-id="${esc(r.id)}" data-again="${r.unread ? "" : "1"}" data-cost="${r.cost}" data-n="${r.unread || r.parts.length}">${r.unread ? "Read with AI" : "Read again"}</button>` : ""}
      ${can("upload") ? `<button class="btn bad" data-act="remove-report" data-id="${esc(r.id)}">Remove</button>` : ""}</div>
      <table class="cover">${r.parts.map(row).join("")}</table>
      ${r.skipped.length ? `<p class="small muted">Left out: syllabus ${r.skipped.map(esc).join(", ")}.</p>` : ""}
      ${stale ? `<div class="flag small">A question paper was added after this report was read. Read again for sharper points.</div>` : ""}
      ${r.unplaced ? `<div class="flag small">${r.unplaced} point(s) fit no topic and are not used.</div>` : ""}
      ${points}${wide ? branch(`xr:${r.id}:wide`, "Advice on whole papers (goes into exam style)", wide) : ""}</div>`;
  };
  main.innerHTML = `<div class="bar"><h1>Examiner Reports</h1><span class="grow"></span>${can("upload") ? `<button class="btn gold" data-act="upload-report">Upload a report</button>` : ""}</div>
    <p class="muted small">One end of series report for each exam series. Studio takes Mathematics, English and Science from it. What students got wrong goes into the lesson notes of its topic when you run Updates.</p>
    ${list.map(card).join("") || `<div class="card empty">No report yet. Upload the whole PDF as Cambridge gives it.</div>`}`;
}

// ------------------------------------------------------------------ Mark Hunter
async function markhunterView(main) {
  const d = await api("markhunter");
  if (!d || S.view !== "markhunter") return;
  const answer = (a) => `<div style="margin:8px 0 0"><b>${esc(a.who)}</b>${a.lines.map((l) => `<div class="small" style="padding:3px 0"><span class="chip">${esc(l.mark || "Nothing")}</span> ${esc(l.text)} <span class="muted">${esc(l.reason ? l.reason + ". " : "")}${esc(l.why)}</span></div>`).join("")}</div>`;
  const topic = (t) => `<details class="card"><summary><b>${esc(t.code)}</b> ${esc(t.text)} <span class="small muted">· ${esc(t.subject)} · ${t.answers} answers</span></summary>
    ${t.questions.map((q) => `<div style="margin-top:14px;border-top:1px solid #8883;padding-top:10px"><p>${esc(q.text)}</p>${q.points.map((p) => `<div class="small"><b>${esc(p.label)}</b> ${esc(p.text)}</div>`).join("")}${q.answers.map(answer).join("")}</div>`).join("")}
    ${can("approve") ? `<div class="bar" style="margin-top:12px"><span class="grow"></span><button class="btn" data-act="mh-remove" data-id="${esc(t.code)}">Remove this topic</button></div>` : ""}</details>`;
  main.innerHTML = `<div class="bar"><h1>Mark Hunter</h1><span class="grow"></span>
      ${can("process") && d.waiting ? `<button class="btn${d.topics.length ? "" : " gold"}" data-act="mh-make" data-n="${d.next.length}" data-cost="${d.cost}">Make answers for ${d.next.length} topic${d.next.length === 1 ? "" : "s"}</button>` : ""}
      ${can("publish") && !d.offline && d.changed && (d.topics.length || d.live) ? `<button class="btn gold" data-act="mh-publish">Send to students</button>` : ""}</div>
    <p class="muted small">Students' answers for her to mark, written around real questions and their real mark schemes. A second AI marks each one without seeing the key, and only answers where both agree are kept. She gets a topic once she reaches Work it out (Analyse) on it.</p>
    ${d.offline ? `<div class="flag">${esc(d.offline)}</div>` : ""}
    <p class="small muted">${d.topics.length} topic${d.topics.length === 1 ? "" : "s"} ready · ${d.live} with students · ${d.waiting} waiting · ${d.none} with no suitable question yet (no matched 2 to 5 mark question without a figure)</p>
    ${d.topics.map(topic).join("") || `<div class="card empty">Nothing made yet.</div>`}`;
}

// ------------------------------------------------------------------ blueprints for Generate QP
async function blueprintsView(main) {
  const d = await api("blueprints");
  if (!d || S.view !== "blueprints") return;
  S.bp = d;
  const col = (b, l) => Object.values(b.grid).reduce((a, row) => a + row[l], 0);
  const grid = (p, b) => `<div style="overflow-x:auto"><table style="border-collapse:collapse;margin-top:10px"><thead><tr><th></th>${d.levels.map((l) => `<th class="small" style="padding:4px 8px">${esc(l)}</th>`).join("")}<th class="small" style="padding:4px 8px">Marks</th></tr></thead><tbody>${Object.entries(b.grid).map(([s, row]) => `<tr>
      <th class="small" style="text-align:left;padding:4px 8px 4px 0">${esc(s)}</th>${d.levels.map((l) => `<td style="padding:3px 5px">${can("approve")
        ? `<input type="number" min="0" max="50" style="width:64px;text-align:center" value="${row[l]}" data-bp="${esc(p.key)}" data-strand="${esc(s)}" data-level="${esc(l)}" aria-label="${esc(p.name)}, ${esc(s)}, ${esc(l)}">` : row[l]}</td>`).join("")}
      <td style="text-align:center"><b>${d.levels.reduce((a, l) => a + row[l], 0)}</b></td></tr>`).join("")}
    <tr><th class="small" style="text-align:left">Total</th>${d.levels.map((l) => `<td style="text-align:center"><b>${col(b, l)}</b></td>`).join("")}<td style="text-align:center"><b>${d.levels.reduce((a, l) => a + col(b, l), 0)}</b></td></tr></tbody></table></div>`;
  const tested = (t) => !t.tested ? "Fewer than 3 papers, so it could not be tested against a held-back paper. Treat it as a rough shape."
    : t.ok ? `Tested against each paper held back in turn: the furthest any strand was off is ${t.worst} mark${t.worst === 1 ? "" : "s"}.`
    : `One held-back paper was ${t.worst} marks away in one strand. Look at the grid before you send it.`;
  const card = (p) => { const b = p.blueprint; return `<div class="card"><div class="bar" style="margin:0"><h2 style="margin:0">${esc(p.name)}</h2>
      <span class="small muted">${p.found} paper${p.found === 1 ? "" : "s"} found · ${p.paired} with a mark scheme</span>${d.live.includes(p.key) ? `<span class="chip">Students have it</span>` : ""}<span class="grow"></span>
      ${can("process") ? `<button class="btn${b ? "" : " gold"}" data-act="bp-build" data-id="${esc(p.key)}"${p.paired ? "" : " disabled"}>${b ? "Build again" : "Build blueprint"}</button>` : ""}</div>
    ${p.unpaired.length ? `<div class="flag">Not used, because the question paper or its mark scheme is missing: ${p.unpaired.map(esc).join("; ")}</div>` : ""}
    ${b ? `<p class="small muted" style="margin:10px 0 0">From ${b.papers.length} paper${b.papers.length === 1 ? "" : "s"}: ${b.papers.map(esc).join(", ")}. ${esc(tested(b.test))}</p>
      ${(b.problems || []).map((x) => `<div class="flag">${esc(x)}</div>`).join("")}
      ${grid(p, b)}
      <div class="bar" style="margin-top:10px"><label class="small" for="bp-credits-${esc(p.key)}">A student needs this many credits to start</label><input id="bp-credits-${esc(p.key)}" data-bp-credits="${esc(p.key)}" type="number" min="1" style="width:90px" value="${b.credits}"${can("approve") ? "" : " disabled"}>
      <span class="grow"></span>${can("approve") && JSON.stringify(b.grid) !== JSON.stringify(b.from_papers) ? `<button class="btn" data-act="bp-reset" data-id="${esc(p.key)}">Reset to what the papers say</button>` : ""}</div>` : ""}</div>`; };
  main.innerHTML = `<div class="bar"><h1>Blueprints</h1><span class="grow"></span>
      ${can("publish") && !d.offline && d.changed && d.papers.some((p) => p.blueprint) ? `<button class="btn gold" data-act="bp-publish">Send to students</button>` : ""}</div>
    <p class="muted small">The shape of each Checkpoint paper, worked out from your question papers and mark schemes. Generate QP writes new questions to this shape. It is approved as it is made. Change any number and the others adjust to keep 50 marks, then press Send to students.</p>
    ${d.offline ? `<div class="flag">${esc(d.offline)}</div>` : ""}
    ${can("settings") ? `<div class="bar"><label class="small" for="bp-model">AI model for blueprints</label><select id="bp-model">${opt("", "As now (server default)", d.model)}${d.models.map(([k, n]) => opt(k, n, d.model)).join("")}</select></div>` : ""}
    ${d.papers.map(card).join("")}`;
}
document.addEventListener("change", (e) => {
  const t = e.target, after = async (p) => { if ((await p) !== undefined) render(); };
  if (t.matches("[data-bp]")) after(api("save_blueprint_cell", { key: t.dataset.bp, strand: t.dataset.strand, level: t.dataset.level, marks: t.value }));
  else if (t.matches("[data-bp-credits]")) after(api("save_blueprint_credits", { key: t.dataset.bpCredits, credits: t.value }));
  else if (t.id === "bp-model") after(api("save_blueprint_model", { model: t.value }));
});

// ------------------------------------------------------------------ villain cards
const VTABS = [["kept", "Villains"], ["rejected", "Unapproved"]];
async function villainsView(main) {
  const d = await api("villains");
  if (!d || S.view !== "villains") return;
  S.vd = d;
  const tab = S.vtab ||= "kept", subject = S.vsubject ||= "";
  const inSubject = d.villains.filter((v) => !subject || v.subject === subject);
  const list = inSubject.filter((v) => v.status === tab);
  const kept = d.villains.filter((v) => v.status === "kept");
  const total = Object.values(d.mistakes).reduce((a, b) => a + b, 0);
  const unwritten = kept.filter((v) => !v.card.name).length;
  const proof = (v) => branch(`vl:${v.id}`, "See the proof", v.lines.map((x) => `<div class="small" style="margin:6px 0"><b>${esc(x.where)}</b><div>✗ ${esc(x.text)}</div></div>`).join(""),
    { count: `${v.lines.length}` });
  const count = (v) => v.series.length ? `${badge(v.rarity.toLowerCase(), v.rarity)} <span class="small muted">Spotted in ${v.series.length} exam series: ${v.series.map(esc).join(", ")}</span>`
    : `<span class="small muted">Its reports have been removed</span>`;
  const field = (v, k, label, rows) => `<label class="small muted" for="vc-${esc(v.id)}-${k}">${label}</label>${rows
    ? `<textarea id="vc-${esc(v.id)}-${k}" data-vf rows="${rows}" style="width:100%">${esc(v.card[k] || "")}</textarea>`
    : `<input id="vc-${esc(v.id)}-${k}" data-vf style="width:100%" value="${esc(v.card[k] || "")}">`}`;
  const cardForm = (v) => `${field(v, "name", "Villain's name")}${field(v, "lurks", "Lurks in")}${field(v, "note", "Examiner note (the student sees this after beating the villain)", 4)}${field(v, "character", "Character, for the artist (the art prompts are made from this)", 4)}
      ${can("approve") ? `<div class="bar" style="margin-top:8px"><button class="btn" data-act="villain-save" data-id="${esc(v.id)}">Save changes</button></div>` : ""}`;
  const prompts = (v) => `<p class="small muted">Copy the prompt into your image AI. Copy the picture it makes, come back and press Paste picture. For Hurt and Defeated, give the image AI your Taunting picture too, so it stays the same character.</p>
    <div data-art="${esc(v.id)}" style="display:grid;grid-template-columns:repeat(3,1fr);gap:12px">${v.prompts.map((p, i) => { const k = p.label.toLowerCase(), at = `data-id="${esc(v.id)}" data-kind="${k}"`; return `<div>
      <b class="small">${i + 1}. ${esc(p.label)}</b>
      <div data-slot="${k}" class="small muted" style="margin:6px 0;aspect-ratio:5/4;border:1px dashed currentColor;border-radius:10px;display:grid;place-items:center;overflow:hidden">No picture yet</div>
      <div class="bar" style="flex-wrap:wrap;gap:6px;margin:0"><button class="btn small" data-act="villain-copy" data-id="${esc(v.id)}" data-n="${i}">Copy prompt</button>${can("upload") ? `<button class="btn small gold" data-act="villain-paste" ${at}>Paste picture</button><button class="btn small" data-act="villain-file" ${at}>Choose file</button><button class="btn small bad" data-act="villain-art-remove" ${at} hidden>Remove</button>` : ""}</div>
      <details style="margin-top:6px"><summary class="small muted">See the prompt</summary><div class="small" style="white-space:pre-wrap;user-select:text;opacity:.85">${esc(p.text)}</div></details></div>`; }).join("")}</div>`;
  const button = (v) => !can("approve") ? "" : v.status === "kept"
    ? `<button class="btn" data-act="villain-unapprove" data-id="${esc(v.id)}">Unapprove</button>`
    : `<button class="btn gold" data-act="villain-approve" data-id="${esc(v.id)}">Approve</button>`;
  const row = (v) => `<div class="card" data-villain="${esc(v.id)}"><div class="bar">
      <b class="c-${esc(v.subject)}">${esc(subjectName(v.subject))}</b><span class="muted small">${esc(v.topic)}</span>
      ${tab === "kept" && !v.card.name ? `<span class="chip">No card yet</span>` : ""}
      <span class="grow"></span>${tab === "kept" && v.card.name && can("approve") ? `<select data-game="${esc(v.id)}" aria-label="Game">${opt("", "Game: AI decides", v.game)}${(d.games || []).map(([k, n]) => opt(k, n, v.game)).join("")}</select>` : ""}${button(v)}</div>
    <h2 style="margin:8px 0 6px">${esc(v.card.name || v.trap)}</h2>
    ${v.card.name ? `<p class="small" style="margin:0 0 6px">${esc(v.trap)}</p>` : ""}
    <div>${count(v)}</div>${proof(v)}
    ${tab === "kept" && v.card.name ? branch(`vp:${v.id}`, "Pictures", prompts(v), { count: `${v.art.length} of 3` }) + branch(`vc:${v.id}`, "The card", cardForm(v), {}) : ""}</div>`;
  const empty = { kept: d.villains.length ? "No villains here." : "No villains yet. Press “Find traps” and Studio will make them from the mistakes in your examiner reports.", rejected: "Nothing unapproved." };
  main.innerHTML = `<div class="bar"><h1>Villain Cards</h1><span class="muted small">${kept.length} villain${kept.length === 1 ? "" : "s"} · ${kept.length - unwritten} with a card</span><span class="grow"></span>
      ${can("process") && unwritten ? `<button class="btn gold" data-act="villains-write" data-n="${unwritten}">Write cards (${unwritten})</button>` : ""}
      ${can("process") ? `<button class="btn${d.villains.length ? "" : " gold"}" data-act="villains-find">${d.villains.length ? "Find new traps" : "Find traps"}</button>` : ""}</div>
    <p class="muted small">${total ? `${total.toLocaleString("en-IN")} mistakes read from ${d.series.length} report${d.series.length === 1 ? "" : "s"}: ${d.series.map(esc).join(", ")}.` : "No examiner report has been read yet."} Everything is approved as it is made. Unapprove any you don't want. Nothing here reaches students yet.</p>
    ${can("settings") ? `<div class="bar"><label class="small" for="v-model">AI model for traps and cards</label><select id="v-model">${opt("", "As now (server default)", d.model)}${d.models.map(([k, n]) => opt(k, n, d.model)).join("")}</select></div>` : ""}
    <div class="card" id="v-publish"><span class="small muted">Checking what students have…</span></div>
    ${can("upload") && kept.length > unwritten ? batchBox(d) : ""}
    <div class="bar">${VTABS.map(([k, w]) => `<button class="btn${k === tab ? " gold" : " ghost"}" data-act="villain-tab" data-id="${k}">${w} (${inSubject.filter((v) => v.status === k).length})</button>`).join("")}
      <select id="v-subject" aria-label="Subject">${opt("", "All subjects", subject)}${Object.entries(S.boot.subjects).map(([k, n]) => opt(k, n, subject)).join("")}</select></div>
    <details class="card"><summary>Rarity</summary><div class="bar" style="margin-top:8px"><span class="small">Rare from</span><input id="v-rare" type="number" min="2" style="width:70px" value="${d.bands.rare}">
      <span class="small">series, Legendary from</span><input id="v-legendary" type="number" min="3" style="width:70px" value="${d.bands.legendary}"><span class="small">series. Below that, Common.</span>
      ${can("approve") ? `<button class="btn" data-act="villain-bands">Save</button>` : ""}</div></details>
    ${list.map(row).join("") || `<div class="card empty">${empty[tab]}</div>`}`;
  $$("details[open] [data-art]", main).forEach((el) => villainArt(el.dataset.art));
  villainPublish(kept.filter((v) => v.card.name && v.unpicked).length);
}
async function villainPublish(noGame) {
  const s = await api("villains_status"), box = $("#v-publish");
  if (!s || !box) return;
  box.innerHTML = `<div class="bar" style="margin:0"><b>Students</b><span class="small">${s.ready} villain${s.ready === 1 ? "" : "s"} ready (card and pictures)${s.offline ? "" : ` · ${s.live} live now`}</span><span class="grow"></span>
      ${can("process") && noGame ? `<button class="btn" data-act="villain-pick-games">Pick games (${noGame})</button>` : ""}
      ${can("publish") && !s.offline ? `<button class="btn gold" data-act="villain-publish"${s.ready && s.changed ? "" : " disabled"}>Publish to students</button>` : ""}</div>
    ${s.offline ? `<div class="flag">${esc(s.offline)}</div>` : ""}`;
}
function batchBox(d) {
  const sheets = d.batch, all = sheets.length && sheets.every((s) => s.every((r) => r.done));
  return `<div class="card" id="v-batch"><div class="bar" style="margin:0"><h2 style="margin:0">Pictures, 25 villains at a time</h2><span class="grow"></span>
      ${sheets.length ? `<button class="btn${all ? "" : " gold"}" data-act="villain-batch" data-id="">Copy this batch's prompt</button><button class="btn${all ? " gold" : ""}" data-act="villain-batch" data-id="fresh">Start next 25</button>`
      : `<button class="btn gold" data-act="villain-batch" data-id="">Copy batch of 25</button>`}</div>
    <p class="small muted">Paste the prompt into ChatGPT. It makes sheet 1. Copy that picture and press Paste sheet 1. Type “next” in ChatGPT for the next sheet.</p>
    ${sheets.map((s, n) => `<div class="bar" style="margin-top:8px"><button class="btn small${s.every((r) => r.done) ? "" : " gold"}" data-act="villain-sheet" data-id="${n}">Paste sheet ${n + 1}</button><button class="btn small" data-act="villain-sheet-file" data-id="${n}">Choose file</button>
      <span class="small${s.every((r) => r.done) ? "" : " muted"}">${s.every((r) => r.done) ? "✓ " : ""}${s.map((r) => esc(r.name)).join(", ")}</span></div>`).join("")}</div>`;
}
/** Pictures are fetched only for a card that is open: there can be hundreds of villains. */
async function villainArt(id) {
  const art = await api("villain_art", { vid: id });
  const box = $$("[data-art]").find((el) => el.dataset.art === id);
  if (!art || !box) return;
  $$("[data-slot]", box).forEach((slot) => {
    const src = art[slot.dataset.slot], rm = $(`[data-act=villain-art-remove][data-kind=${slot.dataset.slot}]`, box);
    slot.innerHTML = src ? `<img src="${src}" alt="" style="width:100%;height:100%;object-fit:cover">` : "No picture yet";
    if (rm) rm.hidden = !src;
  });
  const count = box.closest("details").querySelector("summary .muted"), v = S.vd.villains.find((x) => x.id === id);
  v.art = Object.keys(art);
  if (count) count.textContent = `${v.art.length} of 3`;
}
document.addEventListener("toggle", (e) => {
  const box = e.target.open && $(":scope > .kids > [data-art]", e.target);
  if (box) villainArt(box.dataset.art);
}, true);
async function villainArtDo(action, el, message) {
  const r = await api(action, { vid: el.dataset.id, kind: el.dataset.kind });
  if (r === null) return;                 // failed (already said why) or no file chosen
  toast(message);
  villainArt(el.dataset.id);
}
async function villainSheet(action, el) {
  const n = await api(action, { sheet: +el.dataset.id });
  if (n === null) return;
  toast(`Cut and saved: pictures for ${n} villain${n === 1 ? "" : "s"}.`);
  await render();
}
function villainCard(id) {
  return Object.fromEntries(["name", "lurks", "note", "character"].map((k) => [k, val(`vc-${id}-${k}`)]));
}
function villainCopy(text) {
  const t = document.createElement("textarea");
  t.value = text; t.style.position = "fixed"; t.style.opacity = "0";
  document.body.appendChild(t); t.select();
  const ok = document.execCommand("copy");
  t.remove();
  toast(ok ? "Copied." : "Could not copy. Select the text and press Ctrl+C.");
}
/** Leaving a half-edited card for another list would lose the typing: say so first. */
function villainSafe(then) {
  if (!S.dirty) return then();
  ask("Leave without saving?", "Your edits to a card are not saved.", "Leave", () => { S.dirty = false; then(); });
}

const VIEWS = { markhunter: markhunterView, blueprints: blueprintsView, villains: villainsView, reports: reportsView, overview: overviewView, gaps: gapsView, updates: updatesView, qp: libraryView, textbook: libraryView, workbook: libraryView, review: reviewView, prompts: promptsView,
  persona: personaView, pictures: picturesView, money: moneyView, settings: settingsView };

// ------------------------------------------------------------------ actions
const done = async (promise, message) => { const r = await promise; if (r !== null) { if (message) toast(message); S.dirty = false; await render(); } return r; };
const job = async (action, args) => { const r = await api(action, args); if (r && r !== true) showJob(r); return r; };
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
  if (box) box.innerHTML = history.map(chatLine).join("");
}

async function saveTopic() {
  if (!can("prompts_edit")) return true;
  const ok = await api("save_topic", { lo_code: S.lo, top: $("#t-top").value, add: $("#t-add").value });
  if (ok !== null) S.dirty = false;
  return ok !== null;
}

const ACT = {
  go: async (el) => {
    if (S.legacy) { S.legacy = null; await raw("studio_home", {}); const boot = await api("boot"); if (boot) S.boot = boot; }
    go(el.dataset.view);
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
  "upload-report": async () => {
    const f = await api("pick_exam_report");
    if (!f || f === true) return;
    modal(`<h2>Examiner report</h2><div class="small muted">${esc(f.name)}</div>
      <div class="grid2"><div><label class="f">Exam series (when the papers were sat)</label><select id="x-series">${opt("", "-", f.series)}${f.choices.map((s) => opt(s, s, f.series)).join("")}</select></div>
      <div><label class="f">Year</label><input id="x-year" value="${esc(f.year)}" size="5"></div></div>
      <p class="small muted">Check these: the cover can show the month the report was printed.</p>
      <div class="bar"><span class="grow"></span><button class="btn ghost" data-act="close">Cancel</button><button class="btn gold" data-act="add-report" data-path="${esc(f.path)}">Upload</button></div>`);
  },
  "add-report": async (el) => {
    const r = await api("add_exam_report", { path: el.dataset.path, series: val("x-series"), year: val("x-year") });
    if (r) { closeModal(); toast(`${r.title}: ${r.parts} papers found.`); render(); }
  },
  "read-report": (el) => ask("Read with AI?", `${el.dataset.n} paper(s) will be read, about ${rs(Number(el.dataset.cost))} (an estimate).`, "Read", () => job("read_exam_report", { rid: el.dataset.id, again: !!el.dataset.again })),
  "remove-report": (el) => ask("Remove this report?", "Its PDF and points are no longer used. Lesson notes already written keep their wording until they are written again.", "Remove", () => done(api("remove_exam_report", { rid: el.dataset.id }), "Removed.")),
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
  lo: (el) => { if (S.dirty) { ask("Leave without saving?", "Your edits on this screen are not saved.", "Leave", () => { S.dirty = false; ACT.lo(el); }); return; } S.lo = el.dataset.id; S.chat = []; render(); },
  try: async () => { if (!(await saveTopic())) return; $("#extra").innerHTML = chatBox("pt", S.chat, "try-send", "Try this topic"); $("#pt").focus(); },
  "try-send": () => chat("chat", "try_lesson", { lo_code: S.lo }, "pt"),
  psub: (el) => {
    const open = () => { S.dirty = false; S.lo = null; S.pp = el.dataset.id; if (S.view === "prompts") { $("#main").scrollTop = 0; render(); } else go("prompts"); };
    if (S.dirty) ask("Leave without saving?", "Your edits on this screen are not saved.", "Leave", open); else open();
  },
  "save-part": () => done(savePart(), "Draft saved. It is used when you press Publish this page."),
  "publish-part": () => ask("Publish this page?", "What you see here is sent to the server. A task changes over only when its page and all its shared pieces are published.", "Publish",
    async () => { if ((await savePart()) !== null) done(api("publish_prompt", { part: S.pp }), "Published."); }),
  "publish-prompts": () => ask("Publish all new prompts?", `${S.prompts.to_publish.length} pages go to the server together. From the learner's next message, lessons, Power Up, reports, practice papers and games use them. You can undo all of it in one go.`, "Publish all",
    () => done(api("publish_prompts"), "All new prompts are published.")),
  "forget-prompts": () => ask("Use Studio's latest wording?", "Your saved wording on these pages is dropped. This cannot be undone. Nothing is published by this.", "Use the latest",
    () => done(api("forget_prompts"), "Studio's latest wording is back.")),
  "undo-prompts": () => ask("Undo the last publish of all prompts?", "Every page in that publish goes back to what was there before, also one you published again since. If there was nothing before, those jobs use the old prompts again.", "Undo all",
    () => done(api("undo_prompts"), "Undone.")),
  "save-general": () => done(api("save_general", { text: $("[data-g]").value }), "Draft saved. The AI gets it when you press Publish General."),
  "publish-general": async () => {
    if (can("prompts_edit") && (await api("save_general", { text: $("[data-g]").value })) === null) return;
    S.dirty = false;
    done(api("publish_general"), "General published.");
  },
  "save-instructions": () => done(saveInstructions(), "Draft saved. Learners get it when you press Publish all lesson instructions."),
  "publish-instructions": async () => { if ((await saveInstructions()) !== null) await publishInstructions(false); },
  "save-papers": () => done(savePapers(), "Draft saved. It is used when you press Publish all paper and game tasks."),
  "publish-papers": async () => {
    if ((await savePapers()) === null) return;
    done(api("publish_papers"), "Practice paper instructions published.");
  },
  "save-voice": () => done(api("save_voice", { text: $("#voice").value }), "Draft saved."),
  "publish-voice": async () => {
    if (can("persona_edit") && (await api("save_voice", { text: $("#voice").value })) === null) return;
    S.dirty = false;
    done(api("publish_voice"), "Voice published.");
  },
  "undo-part": (el) => ask("Undo the last publish?", {
    ...Object.fromEntries((S.prompts?.parts || []).map((p) => [p.id, "The server goes back to what was published here before. If there was nothing, the tasks that use it work as before."])),
    general: "The server goes back to the General text published before. If there was none, it uses the built-in one.",
    rules: "The server goes back to the tutor instructions published before.",
    persona: "The server goes back to the voice published before. If there was none, the tutor has no set voice.",
    papers: "Practice papers go back to the instructions published before. If there were none, they use the app's own.",
    pictures: "The server goes back to the lesson visuals published before. If there were none, learners get no visuals.",
  }[el.dataset.id], "Undo", () => done(api("undo_part", { part: el.dataset.id }), "Undone.")),
  "publish-visuals": () => ask("Publish lesson visuals?", "Learners get the pictures, infographics and descriptions as they are here. Nothing else is published.", "Publish", () => job("publish_visuals")),
  "undo-notes": () => ask("Undo the last notes publish?", "Every topic in that publish goes back to what learners had before.", "Undo", () => done(api("undo_notes"), "Undone.")),
  "publish-notes": () => ask("Publish lesson notes?", "Learners get the changed notes, levels and your additions for these topics. Nothing else is published.", "Publish", () => job("publish_notes")),
  "save-topic": () => done(saveTopic(), "Saved in Studio. Publish lesson notes on Updates to send it."),
  "preview-new": async () => {
    const lo = S.lo;
    if (!(await saveTopic())) return;
    const text = await api("preview_instructions", { lo_code: lo });
    if (text) modal(`<h2>What learners will get for ${esc(lo)}</h2><p class="small muted">Your wording as it is now, published or not, for a made-up new learner. The learner's own record and the chat are added in a real lesson.</p><pre>${esc(text)}</pre><div class="bar" style="margin-top:10px"><span class="grow"></span><button class="btn" data-act="close">Close</button></div>`);
  },
  "mh-make": (el) => ask("Make answers to mark?", `Studio takes the next ${el.dataset.n} topic(s), writes students' answers for up to three real questions each, and checks them. About ₹${el.dataset.cost}. Nothing goes to students until you press Send to students.`, "Make", () => job("make_markhunter")),
  "mh-publish": () => ask("Send to students?", "Students get the Mark Hunter answers as they are here.", "Send", () => job("publish_markhunter")),
  "mh-remove": (el) => ask("Remove this topic?", "Its answers leave Studio, and leave students when you next press Send to students.", "Remove", () => done(api("remove_markhunter", { code: el.dataset.id }), "Removed.")),
  "bp-build": (el) => ask("Build this blueprint?", "Studio reads every paper of this kind that has its mark scheme. Papers never split into questions are split first, so the first time takes longest and uses the most credits. If the result tests well it goes to students by itself.", "Build", () => job("build_blueprint", { key: el.dataset.id })),
  "bp-publish": () => ask("Send to students?", "Generate QP on students' computers will write its papers to these shapes.", "Send", () => job("publish_blueprints")),
  "bp-reset": (el) => done(api("reset_blueprint", { key: el.dataset.id }), "Back to what the papers say."),
  "villain-tab": (el) => villainSafe(() => { S.vtab = el.dataset.id; render(); }),
  "villain-unapprove": (el) => villainSafe(() => done(api("decide_villain", { vid: el.dataset.id, status: "rejected" }), "Unapproved.")),
  "villain-approve": (el) => villainSafe(() => done(api("decide_villain", { vid: el.dataset.id, status: "kept" }), "Approved.")),
  "villain-copy": (el) => villainCopy(S.vd.villains.find((v) => v.id === el.dataset.id).prompts[+el.dataset.n].text),
  "villain-pick-games": () => villainSafe(() => ask("Pick games?", "The AI chooses the game that suits each villain, and the syllabus unit it is sorted under in her collection. It costs very little (a few rupees at most). Games you chose yourself stay.", "Pick", () => job("pick_villain_games"))),
  "villain-publish": () => villainSafe(() => ask("Publish to students?", "Students get every villain that has a card and pictures, in Power Up.", "Publish", () => job("publish_villains"))),
  "villain-batch": (el) => villainSafe(() => done(api("copy_villain_batch", { fresh: !!el.dataset.id }), "Prompt copied. Paste it into ChatGPT.")),
  "villain-sheet": (el) => villainSafe(() => villainSheet("paste_villain_sheet", el)),
  "villain-sheet-file": (el) => villainSafe(() => villainSheet("add_villain_sheet", el)),
  "villain-paste": (el) => villainArtDo("paste_villain_art", el, "Picture saved."),
  "villain-file": (el) => villainArtDo("add_villain_art", el, "Picture saved."),
  "villain-art-remove": (el) => villainArtDo("remove_villain_art", el, "Picture removed."),
  "villain-save": (el) => done(api("save_villain_card", { vid: el.dataset.id, card: villainCard(el.dataset.id) }), "Saved."),
  "villain-bands": () => villainSafe(() => done(api("save_villain_bands", { rare: val("v-rare"), legendary: val("v-legendary") }), "Saved.")),
  "villains-find": () => villainSafe(() => ask("Find traps?", `The AI groups the mistakes from your examiner reports into traps, about ${rs(Math.max(1, Math.round(S.vd.find_cost)))} or less (an estimate).${S.vd.villains.length ? "\nThe villains you already have stay as they are. Only mistakes not already in one are looked at." : ""}`, "Find", () => job("find_villains"))),
  "villains-write": (el) => villainSafe(() => ask("Write cards?", `${el.dataset.n} card(s) will be written and approved, about ${rs(Math.max(1, Math.round(S.vd.write_cost)))} (an estimate).`, "Write", () => job("write_villain_cards"))),
  "clear-chat": (el) => { S.chat.length = 0; el.closest(".card").querySelector(".chat").innerHTML = ""; },
  "pic-subject": (el) => { S.picsubject = el.dataset.id; S.piclo = ""; S.angle = 0; render(); },
  "pic-lo": (el) => { S.piclo = el.dataset.id; S.angle = 0; render(); },
  "info-copy": async () => { if (await api("copy_infograph_prompt", { lo: S.piclo })) toast("Copied. Paste it into your image AI, then come back and press Paste infographic."); },
  "make-mindmaps": () => ask("Make mind maps?", `${S.mindmaps.ready.length} mind map(s), about ${rs(Math.max(1, Math.round(S.mindmaps.cost)))}. Learners get nothing until you publish.`, "Make",
    () => job("make_mindmaps")),
  "make-mindmap": () => job("make_mindmaps", { los: [S.piclo] }),
  "remove-mindmap": () => ask("Remove this mind map?", "Learners keep the old one until you publish lesson visuals again.", "Remove",
    () => done(api("remove_mindmap", { lo: S.piclo }))),
  "make-sheets": () => {
    const los = [...S.upd.sheets], model = val("sheet-model");
    ask("Make quick reference sheets?", `${los.length} sheet(s), about ${rs(los.length * S.sheets.cost[model])}. Doubtful ones are held for you. Learners get nothing until you publish.`, "Make",
      () => { S.upd.sheets = new Set(); job("make_quickrefs", { los, model }); });
  },
  "make-sheet": (el) => {
    const go = () => job("make_quickrefs", { los: [S.piclo], model: S.sheetModel || "" });
    if (el.dataset.id !== "replace") return go();
    ask("Replace this sheet?", "The sheet here now is replaced by a new one from the AI. If the check doubts the new one, the old sheet stays.", "Replace", go);
  },
  "keep-held": () => done(api("accept_held", { lo: S.piclo })),
  "drop-held": () => done(api("discard_held", { lo: S.piclo })),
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
  "restore-notes": (el) => ask("Restore these notes?", "They replace the current notes. Learners get them when you next press Publish lesson notes.", "Restore", () => done(api("restore_notes", { lo_code: S.lo, n: Number(el.dataset.n) }))),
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
    ask("Publish the topic list?", `${s.objectives} objectives: the subjects, topics, their wording and what comes before what.\n\nNothing else is sent. It goes live only when all of it has arrived.`, "Publish", () => job("publish"));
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
  if (e.target.dataset.job) {
    const jobs = Object.fromEntries(S.udata.ai.jobs.map((j) => [j.key, { model: j.model, thinking: j.thinking }]));
    jobs[e.target.dataset.job][e.target.dataset.what] = e.target.value;
    if (await api("save_ai_choice", { jobs })) render();
    return;
  }
  if (e.target.id === "sheet-model") { S.sheetModel = e.target.value; sheetBar(); return; }
  if (e.target.dataset.slot) { slotChange(e.target); return; }
  if (e.target.dataset.pf) { (S.pf ||= {})[e.target.dataset.pf] = e.target.value; render(); return; }
  const id = e.target.id;
  if (e.target.dataset && e.target.dataset.game) {
    const v = S.vd.villains.find((x) => x.id === e.target.dataset.game);
    if (e.target.value) { v.game = e.target.value; api("save_villain_game", { vid: v.id, game: v.game }).then((r) => r !== null && toast("Game saved.")); }
    return;
  }
  if (id === "v-model") { done(api("save_villain_model", { model: e.target.value }), "Saved."); }
  else if (id === "v-subject") { const to = e.target.value; e.target.value = S.vsubject; villainSafe(() => { S.vsubject = to; render(); }); }
  else if (id === "f-subject") { S.subject = e.target.value; render(); }
  else if (id === "p-subject") { S.psubject = e.target.value; S.lo = null; render(); }
  else if (["r-subject", "r-type", "r-assigned", "r-since"].includes(id)) { S.filters[id.slice(2)] = e.target.value; render(); }
});
document.addEventListener("input", (e) => {
  if (e.target.matches("[data-f], [data-r], [data-q], [data-g], [data-vf], #voice, #t-add, #t-top, #r-check") && !e.target.closest("#modal")) S.dirty = true;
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
