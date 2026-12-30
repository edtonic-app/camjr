/* The lesson page on the website (the real app/web/lesson.js, unchanged) stands on this file instead of the Windows app's
   Python side (app/ui/lesson_view.py, lesson_ui.py, app/premium/lesson.py).

   lesson.js talks to its host in two directions, and this file answers both:
     page -> host  host.post(JSON)   ready, send, end, later, next_part, lesson, ending, theme, marks, ink, voice, speak, hush
     host -> page  Lesson.set / controls / ending / loading / restore / hush, and the host signals started/done/silent/read

   Signed in by the browser's own cookie (the child's browser link); every request carries X-CamJr-Web: 1.
   The app's brain (on /app/) prepares the lesson (records, plan, level, earlier chat) and leaves it in sessionStorage.
   This page keeps the chat in localStorage after every reply; /app/ saves it into the child's records when it opens.
   NOT here yet: handwriting reading, the quick-reference picture. */
"use strict";
(() => {
  const home = () => { location.href = "/app/"; };
  let brief = null;
  try { brief = JSON.parse(sessionStorage.getItem("camjr_lesson")); } catch (e) { /* none */ }
  const asked = new URLSearchParams(location.search).get("lo");
  if (!brief || !brief.body || (asked && asked !== brief.lo)) { home(); return; }     // lessons start from the app
  const cfg = { subject: brief.subject, level: brief.body.level, tier: "", title: brief.title };
  const api = (path, options) => fetch(path, { credentials: "same-origin", ...options,
    headers: { "X-CamJr-Web": "1", ...(options && options.body ? { "Content-Type": "application/json" } : {}) } });
  async function who() {
    try {
      const r = await api("/v1/web/hello");
      const d = await r.json();
      if (d.state === "linked" && Array.isArray(d.levels) && d.levels.length) {
        const l = d.levels.find((x) => x.id === cfg.level) || d.levels[0];
        cfg.level = l.id; cfg.tier = l.name || "";
        return true;
      }
    } catch (e) { /* the note below says it */ }
    return false;
  }
  const START = "Hello, I am ready to start.", END = "END SESSION", SCREEN = "notebook3";
  const TOOLS = { MATH: ["pen", "high", "type", "erase", "table", "move", "ruler", "compass", "protractor", "line", "arrow", "point", "angle", "tri", "rtri", "rect", "polygon", "circle", "paper", "exam", "graph", "explore", "calc", "keys"],
                  SCI: ["pen", "high", "type", "erase", "table", "graph", "explore", "science", "calc", "keys"],
                  ENG: ["pen", "high", "type", "erase", "table", "explore", "terms", "keys"] };

  const st = { messages: brief.chat || [], busy: false, theme: "light", marks: brief.marks || {}, voiceOn: false, ready: false, fresh: true, note: "" };
  function keep() {
    if (!st.messages.length) return;
    try {
      localStorage.setItem("camjr_saved_" + brief.body.session_ref, JSON.stringify({ ref: brief.body.session_ref,
        chat: st.messages, marks: st.marks, level: cfg.level, owner: brief.owner }));
      sessionStorage.setItem("camjr_lesson", JSON.stringify({ ...brief, chat: st.messages, marks: st.marks }));
    } catch (e) { st.note = "This browser cannot keep your lesson. Free some space, then open it again."; }
  }
  window.lessonState = st;                                            // for the test

  // ---- the host object lesson.js expects (what Qt's web channel gives it)
  const slots = { started: [], done: [], silent: [], read: [] };
  const signal = (name) => ({ connect: (f) => slots[name].push(f) });
  const host = { started: signal("started"), done: signal("done"), silent: signal("silent"), read: signal("read"),
    post(json) { let m; try { m = JSON.parse(json); } catch (e) { return; } if (m && typeof m === "object") setTimeout(() => handle(m), 0); } };
  window.qt = { webChannelTransport: {} };
  window.QWebChannel = function (_t, cb) { cb({ objects: { lesson: host } }); };

  // ---- what the page is told (the same keys lesson_view.show_chat / _push give Lesson.set)
  const shown = () => st.messages.filter((m, i) => !(i === 0 && m.role === "user" && m.content === START));
  function data(pending, waiting) {
    const msgs = st.messages.concat(pending ? [{ role: "user", content: pending }] : []);
    return { ...Notebook.screen(msgs), title: cfg.title, tier: cfg.tier, maths: cfg.subject === "MATH",
      subject: cfg.subject, levels: null, power: !!brief.body.power_up, plan: null, tools: TOOLS[cfg.subject] || TOOLS.MATH, pictures: true, quick: false,
      waiting: !!waiting, speak: st.voiceOn, canType: !waiting && !!st.ready, canEnd: !waiting && st.messages.length > 2,
      voice: "speechSynthesis" in window, voiceOn: st.voiceOn, voiceNote: st.note, theme: st.theme };
  }
  function render(pending, waiting) {
    const extra = st.fresh ? { marks: st.marks, fresh_lesson: true } : {};
    st.fresh = false;
    Lesson.set({ ...data(pending, waiting), ...extra });
  }

  // ---- one message: the body the server expects (app/premium/lesson.py: lesson_body + prepare)
  function body(sent, text) {
    const b = { ...brief.body, level: cfg.level, messages: sent, screen: SCREEN };
    const tries = Notebook.triesAfter(st.messages, text);
    if (tries >= 2) b.stuck = tries;
    return b;
  }
  async function ask(text, picture) {
    if (st.busy) return;
    text = (text || "").trim();
    if (!text) return;
    st.busy = true; st.note = "";
    render(text === START ? null : text, true);
    let content = text;
    if (picture) content = [{ type: "text", text: text + "\n(The learner's drawings and writing are attached as a picture.)" }, { type: "image_url", image_url: { url: picture } }];
    const sent = st.messages.concat([{ role: "user", content }]);
    try {
      const r = await api("/v1/lesson", { method: "POST", body: JSON.stringify(body(sent, text)) });
      const d = await r.json().catch(() => ({}));
      if (r.status === 401 || d.error === "needs_sign_in") throw new Error("This browser is not signed in. Go back to the home page and sign in.");
      if (!r.ok) throw new Error(d.message || `The server answered ${r.status}.`);
      if (!String(d.reply || "").trim()) throw new Error("The tutor sent an empty reply (nothing was lost). Please send your message again.");
      st.messages.push({ role: "user", content: text }, { role: "assistant", content: String(d.reply) });
      st.ready = true;
      st.busy = false;
      keep();
      render(null, false);
    } catch (e) {
      st.busy = false; st.ready = true; st.note = String(e.message || e);
      render(null, false);
      if (text !== START) Lesson.restore(text);
    }
  }

  // ---- voice: the browser's own speech (the browser's own voice; a server voice may come later)
  function speak(m) {
    const id = Number(m.id) || 0;
    if (!st.voiceOn || !("speechSynthesis" in window)) { slots.silent.forEach((f) => f(id)); return; }
    const u = new SpeechSynthesisUtterance(String(m.text || "").slice(0, 600));
    u.onstart = () => slots.started.forEach((f) => f(id, Math.max(1200, String(m.text).split(/\s+/).length * 380)));
    u.onend = () => slots.done.forEach((f) => f(id));
    u.onerror = () => slots.silent.forEach((f) => f(id));
    speechSynthesis.speak(u);
  }

  // ---- what the learner did
  function handle(m) {
    switch (m.type) {
      case "ready": who().then((ok) => { if (!ok) { st.note = "This browser is not signed in. Go back to the home page."; st.ready = false; render(null, false); return; } st.ready = true; if (st.messages.length) { render(null, false); return; } render(null, true); ask(START); }); break;
      case "send": if (typeof m.text === "string") ask(m.text.slice(0, 4000), typeof m.picture === "string" ? m.picture : ""); break;
      case "theme": st.theme = m.theme === "dark" ? "dark" : "light"; Lesson.controls({ theme: st.theme }); break;
      case "marks": st.marks = m.marks || {}; keep(); break;
      case "voice": st.voiceOn = !!m.on && "speechSynthesis" in window; Lesson.controls({ voiceOn: st.voiceOn, voice: "speechSynthesis" in window }); break;
      case "speak": speak(m); break;
      case "hush": if ("speechSynthesis" in window) speechSynthesis.cancel(); break;
      case "ink": slots.read.forEach((f) => f("", "Reading handwriting is not on the website yet.")); break;
      case "lesson":                                                  // Power Up: /app/ opens the whole lesson
        if (brief.lo_id) sessionStorage.setItem("camjr_go", JSON.stringify({ subject: cfg.subject, lo_id: brief.lo_id, session_type: "tutoring" }));
        home(); break;
      case "end": case "later": case "next_part": case "ending": home(); break;
    }
  }
})();
