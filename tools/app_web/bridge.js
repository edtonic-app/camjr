window.CAMJR_WEB = true;
/* The website's stand-in for Qt's web channel, so the app's own screens (app.js and the rest) run unchanged.
   The app's Python brain runs in a background worker (brain-worker.js). bridge.call(method, json, callback) goes
   to it; its events come back through bridge.event.connect(handler). Credits and top-up are answered from the
   server with the browser's own sign-in, here on the page. */
"use strict";
(function () {
  const BASE = "/app/";
  const listeners = [];
  const waiting = new Map();
  let worker = null, ready = null, nextId = 1;
  const DEMO = new URLSearchParams(location.search).get("demo") === "1";

  function emit(name, payload) { listeners.forEach((fn) => { try { fn(name, payload || ""); } catch (e) { console.error(e); } }); }
  function note(text) { const n = document.getElementById("boot-note"); if (n) n.textContent = text; }

  async function server(path, opts) {
    const o = Object.assign({ credentials: "same-origin" }, opts || {});
    o.headers = Object.assign({ "X-CamJr-Web": "1" }, o.headers || {});
    if (o.body && typeof o.body !== "string") { o.body = JSON.stringify(o.body); o.headers["Content-Type"] = "application/json"; }
    const r = await fetch(path, o);
    let data = null; try { data = await r.json(); } catch (e) { /* no body */ }
    return { ok: r.ok, status: r.status, data };
  }

  function toWorker(method, args) {
    return new Promise((resolve) => { const id = nextId++; waiting.set(id, resolve); worker.postMessage({ id, method, args }); });
  }

  function start() {
    worker = new Worker(BASE + "brain-worker.js" + (DEMO ? "?demo=1" : ""), { type: "module" });
    ready = new Promise((ok, bad) => {
      worker.onmessage = (m) => {
        const d = m.data;
        if (d.note) note(d.note);
        else if (d.ready) ok();
        else if (d.failed) { const e = new Error(d.failed); e.code = d.code; bad(e); }
        else if (d.event) { if (d.name === "navigate") goTo(d.payload ? JSON.parse(d.payload) : {}); else emit(d.name, d.payload); }
        else if (d.id && waiting.has(d.id)) { waiting.get(d.id)(d.reply); waiting.delete(d.id); }
      };
      worker.onerror = (e) => bad(new Error(e.message || "The learning brain stopped."));
    });
    return ready;
  }

  function goTo(p) {
    if (p.lesson) {
      const q = new URLSearchParams({ subject: p.lesson.subject, lo: p.lesson.lo, title: p.lesson.title });
      location.href = "/study/?" + q.toString();
    } else if (p.url) { window.open(p.url, "_blank", "noopener"); }
  }

  // ---------------------------------------------------------------- calls answered by the server
  const topupInfo = (me) => {
    const t = me.topup || {};
    return { amounts: (t.amounts_paise || []).map(Number), min: Number(t.min_paise || 0), max: Number(t.max_paise || 0), enabled: !!t.enabled };
  };
  let lastTopup = null;
  const FROM_SERVER = {
    async wallet() {
      const r = await server("/v1/me");
      if (!r.ok) return { state: "error", message: "Credits could not be read just now." };
      const m = r.data, t = topupInfo(m);
      const out = { state: "ok", balance_paise: m.balance_paise, blocked: !!m.blocked, topup: t.enabled && !m.blocked,
        amounts: t.amounts, min: t.min, max: t.max, recent: m.recent || [], topups: m.topups || [], rules: m.progress };
      const named = JSON.parse(await toWorker("wallet_in", JSON.stringify({ out })));
      return named.ok ? named.data : out;
    },
    async topup_info() {
      const r = await server("/v1/me");
      const t = topupInfo(r.data || {});
      if (!r.ok || !t.enabled || r.data.blocked) throw new Error("Topping up isn't available for this account right now.");
      return { account: String(r.data.account), balance_paise: r.data.balance_paise, amounts: t.amounts, min_paise: t.min, max_paise: t.max };
    },
    async topup_start(a) {
      const r = await server("/v1/topup", { method: "POST", body: { amount_paise: Number(a.amount_paise) } });
      if (!r.ok) throw new Error((r.data && r.data.message) || "The payment code could not be made.");
      lastTopup = r.data;
      let qr = "";
      try {
        const q = JSON.parse(await toWorker("qr", JSON.stringify({ text: r.data.upi || r.data.url || "" })));
        if (q.ok) qr = q.data;
      } catch (e) { /* the payment page link still works */ }
      return { id: String(r.data.id), amount_paise: Number(r.data.amount_paise || a.amount_paise), upi: !!r.data.upi, url: !!r.data.url, qr, seconds: 3600 };
    },
    async topup_check(a) {
      const r = await server("/v1/topup/" + encodeURIComponent(a.topup_id));
      if (!r.ok) return { status: "created", error: (r.data && r.data.message) || "" };
      return r.data;
    },
    async topup_open_page() { if (lastTopup && lastTopup.url) window.open(lastTopup.url, "_blank", "noopener"); return true; },
  };

  // ---------------------------------------------------------------- the bridge the screens talk to
  const bridge = {
    event: { connect(fn) { listeners.push(fn); } },
    call(method, args, cb) {
      (async () => {
        let reply;
        try {
          await ready;
          if (FROM_SERVER[method]) reply = JSON.stringify({ ok: true, data: await FROM_SERVER[method](args ? JSON.parse(args) : {}) });
          else reply = await toWorker(method, args || "{}");
        } catch (e) { reply = JSON.stringify({ ok: false, error: String((e && e.message) || e) }); }
        cb(reply);
      })();
    },
  };

  // Two website-only controls the Windows app has no use for: a parent signs in again, and a child's browser signs out.
  function accountBar() {
    if (DEMO) return;
    const bar = document.createElement("div");
    bar.id = "web-account";
    bar.setAttribute("style", "position:fixed;right:12px;bottom:8px;z-index:20;display:flex;gap:14px;font:500 12px Inter,system-ui,sans-serif;opacity:.75");
    const link = (text, fn) => {
      const b = document.createElement("button");
      b.type = "button"; b.textContent = text;
      b.setAttribute("style", "background:none;border:0;padding:2px;color:inherit;text-decoration:underline;cursor:pointer;font:inherit");
      b.onclick = fn; return b;
    };
    bar.append(link("A parent: sign in", () => { location.href = "/v1/web/parent/begin"; }),
      link("Sign out of this browser", async () => { await server("/v1/web/sign-out", { method: "POST" }); location.replace("/"); }));
    document.body.appendChild(bar);
  }

  window.qt = { webChannelTransport: {} };
  window.QWebChannel = function (transport, done) {
    start().then(() => { done({ objects: { bridge } }); document.getElementById("boot")?.remove(); accountBar(); })
      .catch((e) => {
        if (e && e.code === "signed_out") { location.replace("/"); return; }
        console.error(e); note("CamJr could not start: " + ((e && e.message) || e));
      });
  };
})();
