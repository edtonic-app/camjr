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
  note("Opening your lessons…");
  shell = headless.start("/data", DEMO, self.location.origin, childName);
  shell.set_push(py.pyimport("pyodide.ffi").create_proxy((name, payload) => {
    postMessage({ event: true, name, payload });
    if (name === "data" || name === "shell") scheduleSave();
  }));
  if (!DEMO) await installContent();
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
  postMessage({ id, reply });
  try { if (shell) shell.run_deferred(); } catch (e) { console.error(e); }      // background work the call started
};
