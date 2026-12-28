/* The app's Python brain, running in a background worker so the screens never freeze while it thinks or waits
   for the server. Messages in:  {id, method, args}.  Messages out:  {id, reply} and {event, name, payload}. */
import { loadPyodide } from "./pyodide/pyodide.mjs";

const BASE = "/app/";
let py = null, shell = null, saveTimer = null, childName = "";
const DEMO = new URL(self.location.href).searchParams.get("demo") === "1";

function note(text) { postMessage({ note: text }); }

function scheduleSave() {
  clearTimeout(saveTimer);
  saveTimer = setTimeout(() => { try { py.FS.syncfs(false, () => {}); } catch (e) { /* browser storage not available */ } }, 800);
}

// A practice paper is written and marked between messages, and each piece holds the worker for many seconds, so a
// timed save may never get its turn. Its steps are therefore saved at once, one save after another.
let saving = Promise.resolve(), pumping = false;
function saveNow() {
  saving = saving.then(() => new Promise((ok) => { try { py.FS.syncfs(false, () => ok()); } catch (e) { ok(); } }));
  return saving;
}

// Background work, one piece at a time. Only ever one of these loops: with one per message, a tap (Hand in) waited
// behind as many pieces as there had been messages.
async function pump() {
  if (pumping || !shell) return;
  pumping = true;
  try {
    let more = true;
    while (more) {
      more = shell.run_one();
      await saveNow();
      await new Promise((r) => setTimeout(r, 0));     // anything she pressed meanwhile is answered here
      more = more || shell.has_more();
    }
  } catch (e) { console.error(e); }
  pumping = false;
}

async function init() {
  note("Starting CamJr…");
  py = await loadPyodide({ indexURL: BASE + "pyodide/" });
  note("Loading the learning brain…");
  const zip = await (await fetch(BASE + "brain.zip")).arrayBuffer();
  py.unpackArchive(zip, "zip", { extractDir: "/" });
  py.FS.mkdirTree("/data");
  // The child's records and settings stay in this browser's storage between visits.
  try {
    py.FS.mount(py.FS.filesystems.IDBFS, {}, "/data");
    await new Promise((ok, bad) => py.FS.syncfs(true, (e) => (e ? bad(e) : ok())));
  } catch (e) { console.warn("Browser storage is not available; this visit will not be kept.", e); }
  if (!DEMO) await keepOnlyThisChildsData();
  py.runPython("import sys; sys.path[:0] = ['/', '/hb']");
  const headless = py.pyimport("headless");
  if (!DEMO) await restoreFromServer(headless);
  note("Opening your lessons…");
  shell = headless.start("/data", DEMO, self.location.origin, childName);
  shell.set_push(py.pyimport("pyodide.ffi").create_proxy((name, payload) => {
    const send = () => postMessage({ event: true, name, payload });
    // Going to the lesson page ends this worker, so the new lesson is written to the browser's storage first.
    if (name === "navigate" && !DEMO) py.FS.syncfs(false, send); else send();
    if (name === "data" || name === "shell") { scheduleSave(); scheduleUpload(15000); }
  }));
  if (!DEMO) { await installContent(); scheduleUpload(5000); }
}

// ---- the child's records follow the child. The working copy is in this browser; a copy is kept on the server
// (only while the server's records switch is on, which stays off until the consent notice is approved).
let uploadTimer = null, syncOff = false, lastSent = "";
const WEB = { credentials: "same-origin", headers: { "X-CamJr-Web": "1", "content-type": "application/json" } };
function readNumber(file) { try { return py.FS.analyzePath(file).exists ? Number(new TextDecoder().decode(py.FS.readFile(file))) || 0 : 0; } catch (e) { return 0; } }

async function restoreFromServer(headless) {
  try {
    const info = await fetch("/v1/records/snapshot/info", WEB);
    if (info.status === 403) { syncOff = true; return; }
    const meta = info.ok ? await info.json() : null;
    if (!meta || !meta.exists || meta.updated_at <= readNumber("/data/sync_at")) return;
    note("Getting your progress…");
    const r = await fetch("/v1/records/snapshot", WEB);
    if (!r.ok) return;
    const got = await r.json();
    if (headless.restore_snapshot("/data", got.data)) { py.FS.writeFile("/data/sync_at", String(got.updated_at)); lastSent = got.data; scheduleSave(); }
  } catch (e) { console.warn("Your saved progress could not be fetched.", e); }
}

function scheduleUpload(ms) {
  if (syncOff || DEMO) return;
  clearTimeout(uploadTimer);
  uploadTimer = setTimeout(upload, ms);
}

async function upload() {
  if (syncOff || !shell) return;
  try {
    const out = JSON.parse(shell.call("snapshot_export", "{}"));
    if (!out.ok || out.data === lastSent) return;
    const r = await fetch("/v1/records/snapshot", { ...WEB, method: "PUT", body: JSON.stringify({ data: out.data }) });
    if (r.status === 403) { syncOff = true; return; }
    if (!r.ok) return;
    lastSent = out.data;
    py.FS.writeFile("/data/sync_at", String((await r.json()).updated_at));
    scheduleSave();
  } catch (e) { console.warn("Your progress could not be saved to the server just now.", e); }
}

// One browser, one child at a time: data kept here for another child is cleared before this child's is used.
async function keepOnlyThisChildsData() {
  const r = await fetch("/v1/web/hello", { credentials: "same-origin", headers: { "X-CamJr-Web": "1" } });
  const d = r.ok ? await r.json() : null;
  if (!d || d.state !== "linked") { const e = new Error("This browser is not signed in."); e.code = "signed_out"; throw e; }
  const file = "/data/owner";
  let kept = "";
  try { kept = py.FS.analyzePath(file).exists ? new TextDecoder().decode(py.FS.readFile(file)) : ""; } catch (e) { kept = ""; }
  if (kept && kept !== d.account) {
    py.runPython("import os, shutil\nfor n in os.listdir('/data'):\n    p = os.path.join('/data', n)\n    shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else os.remove(p)");
  }
  childName = (d.student && d.student.first_name) || "";
  py.FS.writeFile(file, d.account);
  scheduleSave();
}

// The content pack (topics, questions) comes from the server for a signed-in child.
async function installContent() {
  if (py.FS.analyzePath("/data/pack_version").exists) return;
  note("Downloading the lessons (once)…");
  const r = await fetch("/v1/pack", { credentials: "same-origin", headers: { "X-CamJr-Web": "1" } });
  if (r.status === 404) throw new Error("The lessons are not ready on the website yet. Please try again later.");
  if (!r.ok) throw new Error("The lessons could not be downloaded (" + r.status + ").");
  // The server sends the pack as base64 text; check it is the pack that was published, then unpack it.
  const text = await r.text();
  const bin = atob(text);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  const sum = Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256", bytes))).map((b) => b.toString(16).padStart(2, "0")).join("");
  if (sum !== r.headers.get("X-Pack-Sha256")) throw new Error("The lessons were damaged on the way. Please refresh the page.");
  py.unpackArchive(bytes, "zip", { extractDir: "/data/pack" });
  shell.install_pack("/data/pack");
  py.runPython("import shutil; shutil.rmtree('/data/pack', ignore_errors=True)");
  scheduleSave();
}

const ready = init().then(() => postMessage({ ready: true }), (e) => { console.error(e); postMessage({ failed: String((e && e.message) || e), code: e && e.code }); });

onmessage = async (m) => {
  const { id, method, args } = m.data;
  await ready;
  let reply;
  try { reply = shell ? shell.call(method, args || "{}") : JSON.stringify({ ok: false, error: "CamJr did not start." }); }
  catch (e) { reply = JSON.stringify({ ok: false, error: String((e && e.message) || e) }); }
  if (String(method).startsWith("qp_")) { await saveNow(); scheduleUpload(15000); }
  postMessage({ id, reply });
  // background work the call started; other calls (how far is the paper?) are answered in between
  if (shell && shell.has_more()) setTimeout(pump, 0);
};
