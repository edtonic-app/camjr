/* CamJr website, first pages: Sign in, Who is studying?, and a child's page. Plain JavaScript, no libraries.
   Every request carries X-CamJr-Web: 1; the server accepts the sign-in cookies only with it. */
(() => {
  "use strict";
  const view = document.getElementById("view");

  const api = async (path, opts = {}) => {
    const res = await fetch(path, { method: opts.method || "GET", credentials: "same-origin",
      headers: { "x-camjr-web": "1", ...(opts.body ? { "content-type": "application/json" } : {}) },
      body: opts.body ? JSON.stringify(opts.body) : undefined });
    let data = null;
    try { data = await res.json(); } catch (e) { /* not JSON */ }
    return { ok: res.ok, status: res.status, data };
  };

  // Small builder: text always goes in as text, never as markup (a child's name is typed by a person).
  const el = (tag, attrs = {}, ...kids) => {
    const n = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (k === "class") n.className = v; else if (k === "text") n.textContent = v; else if (k.startsWith("on")) n.addEventListener(k.slice(2), v); else n.setAttribute(k, v);
    }
    for (const k of kids.flat()) if (k != null) n.append(k);
    return n;
  };
  let wide = false;                                  // set to true just before show() for a page that uses the full desktop width
  let pollTimer = null;
  const stopPoll = () => { if (pollTimer) { clearInterval(pollTimer); pollTimer = null; } };
  const show = (...nodes) => { stopPoll(); view.classList.toggle("wide", wide); wide = false; view.replaceChildren(...nodes.filter((n) => n != null)); view.setAttribute("aria-busy", "false"); const h = view.querySelector("h1"); if (h) { h.tabIndex = -1; h.focus(); } };
  const rupees = (p) => "₹" + (p / 100).toLocaleString("en-IN", { maximumFractionDigits: 2 });

  const OFFER_NOTE = {
    used: "The welcome credit has already been used for this family.",
    not_upi: "The welcome credit needs the consent payment to be made with UPI.",
    limit: "The welcome credit is not available this month.",
    unchecked: "We could not check the welcome credit just now.",
  };

  // ---- Sign in (a parent, with Google)
  function signedOut() {
    document.title = "Sign in · CamJr";
    show(el("h1", { text: "Sign in" }),
      el("p", { class: "muted", text: "A parent signs in once on each browser. After that, your child can start studying without a password." }),
      el("a", { class: "btn block", href: "/v1/web/parent/begin", text: "Sign in with Google" }),
      el("p", { class: "note small", text: "Google is used only to know who you are. Your child does not need a Google account." }));
  }

  // ---- Who is studying? (the parent picks a child)
  function who(me) {
    document.title = "Who is studying? · CamJr";
    const open = !!me.web_consent_enabled;            // the owner switches adding a child and consent on the website on or off
    const list = el("ul", { class: "kids" });
    const kids = me.students || [];
    for (const s of kids) {
      const ready = s.consent === "active";
      const status = el("p", { class: "muted small status", role: "status", "aria-live": "polite" });
      let control;
      if (ready) control = el("button", { class: "btn", type: "button", text: "Study on this browser", onclick: () => link(s, control, status) });
      else if (open) control = el("button", { class: "btn secondary", type: "button", text: "Give consent", onclick: () => consentStep(s) });
      else control = el("span", { class: "muted small", text: "Consent is needed first" });
      const takeBack = ready ? el("button", { class: "link small takeback", type: "button", text: "Take back consent", onclick: () => withdrawStep(me, s) }) : null;
      list.append(el("li", { class: "kid" }, el("span", { class: "name", text: s.first_name }), control, takeBack, ready ? status : null));
    }
    const closedNote = !open && (!kids.length || kids.some((s) => s.consent !== "active"));
    wide = true;
    show(el("h1", { text: "Who is studying?" }),
      el("p", { class: "muted", text: "Pick the child who will study on this browser. You can remove a browser later from the CamJr app." }),
      kids.length ? list : el("p", { class: "note", text: open ? "No child has been added yet." : "No child has been added yet. Adding a child and giving consent is done in the CamJr app for now." }),
      closedNote && kids.length ? el("p", { class: "note small", text: "Giving consent is done in the CamJr app for now." }) : null,
      open ? el("p", {}, el("button", { class: "btn secondary", type: "button", text: "Add a child", onclick: () => addChild(me) })) : null,
      el("div", { class: "row" }, el("span", { class: "muted small", text: me.parent && me.parent.email ? "Signed in as " + me.parent.email : "" }),
        el("button", { class: "link", type: "button", text: "Sign out", onclick: signOut })));
  }

  // ---- Take back consent (always available, even when giving consent on the website is switched off)
  function withdrawStep(me, student) {
    document.title = "Take back consent · CamJr";
    const msg = el("p", { class: "warn small", role: "alert" });
    const go = el("button", { class: "btn danger block", type: "button", text: "Take back consent for " + student.first_name });
    go.addEventListener("click", async () => {
      go.disabled = true; msg.textContent = "";
      const r = await api("/v1/parent/withdraw", { method: "POST", body: { student: student.account } });
      if (!r.ok) { msg.textContent = "That did not work. Please try again."; go.disabled = false; return; }
      show(el("h1", { text: "Consent taken back" }),
        el("p", { class: "muted", text: student.first_name + "'s profile and browser links have been deleted. Payment and credit records are kept, with a record that consent was given and taken back." }),
        el("p", {}, el("button", { class: "btn secondary", type: "button", text: "Back", onclick: boot })));
    });
    show(el("h1", { text: "Take back consent for " + student.first_name + "?" }),
      el("p", { class: "muted", text: "We will delete " + student.first_name + "'s profile and every browser and computer linked to it. " +
        "We keep payment and credit records, and a record that consent was given and taken back, because the law and our accounts need them." }),
      el("p", { class: "note small", text: "This cannot be undone. To study again you would add the child and give consent again." }),
      msg, go,
      el("p", {}, el("button", { class: "link", type: "button", text: "Keep consent and go back", onclick: boot })));
  }

  // ---- Add a child
  function addChild() {
    document.title = "Add a child · CamJr";
    const year = new Date().getFullYear();
    const name = el("input", { id: "kidName", type: "text", maxlength: "30", required: "", autocomplete: "off" });
    const born = el("select", { id: "kidYear" }, el("option", { value: "", text: "Choose" }),
      ...Array.from({ length: 13 }, (_, i) => el("option", { value: String(year - 8 - i), text: String(year - 8 - i) })));
    const msg = el("p", { class: "warn small", role: "alert" });
    const go = el("button", { class: "btn block", type: "submit", text: "Add child" });
    const form = el("form", { novalidate: "" },
      el("label", { for: "kidName", text: "First name" }), name,
      el("label", { for: "kidYear", text: "Year of birth" }), born, msg, go);
    form.addEventListener("submit", async (ev) => {
      ev.preventDefault();
      msg.textContent = "";
      const first = name.value.trim();
      if (!first) { msg.textContent = "Please enter your child's first name."; name.focus(); return; }
      if (!born.value) { msg.textContent = "Please choose the year your child was born."; born.focus(); return; }
      go.disabled = true;
      const r = await api("/v1/parent/students", { method: "POST", body: { first_name: first, birth_year: Number(born.value) } });
      if (r.status === 401) { signedOut(); return; }
      if (!r.ok) { go.disabled = false; msg.textContent = (r.data && r.data.message) || "That did not work. Please try again."; return; }
      const kids = r.data.students || [];
      consentStep(kids[kids.length - 1]);
    });
    show(el("h1", { text: "Add a child" }),
      el("p", { class: "muted", text: "We keep only a first name and a year of birth. Next you will read and agree to the consent notice." }),
      form,
      el("div", { class: "row" }, el("button", { class: "link", type: "button", text: "Back", onclick: boot })));
  }

  // ---- Consent: read the notice, agree, pay on the payment page, wait until the payment arrives
  async function consentStep(student) {
    document.title = "Consent · CamJr";
    show(el("h1", { text: "Consent for " + student.first_name }), el("p", { class: "muted", text: "One moment." }));
    const n = await api("/v1/consent-notice");
    if (!n.ok || !n.data) { show(el("h1", { text: "Consent for " + student.first_name }), el("p", { class: "warn", text: "The notice could not be loaded. Please try again." }),
      el("button", { class: "btn", type: "button", text: "Try again", onclick: () => consentStep(student) })); return; }
    const notice = n.data, pay = rupees(notice.consent_paise || 0);
    const agree = el("input", { type: "checkbox", id: "agree" });
    const go = el("button", { class: "btn block", type: "button", text: "Agree and pay " + pay, disabled: "" });
    const msg = el("p", { class: "warn small", role: "alert" });
    agree.addEventListener("change", () => { go.disabled = !agree.checked; });
    go.addEventListener("click", async () => {
      go.disabled = true; msg.textContent = "";
      const r = await api("/v1/parent/consent", { method: "POST", body: { student: student.account, agree: true, notice_version: notice.version } });
      if (r.status === 401) { signedOut(); return; }
      if (!r.ok) { go.disabled = !agree.checked; msg.textContent = (r.data && r.data.message) || "That did not work. Please try again."; return; }
      if (r.data.status === "active") { consentDone(student); return; }
      payStep(student, r.data, notice);
    });
    // Desktop layout: the notice on the left, and on the right a panel that stays in view with the tick box and the button.
    const lead = (t) => { const i = t.indexOf(": "); return i > 0 && i <= 45 ? [el("strong", { text: t.slice(0, i + 1) }), " " + t.slice(i + 2)] : [t]; };
    wide = true;
    show(el("div", { class: "consent" },
      el("div", { class: "notice" },
        el("h1", { text: notice.title || "Consent for " + student.first_name }),
        el("p", { class: "muted", text: notice.intro || "" }),
        el("ul", { class: "points" }, (notice.points || []).map((t) => el("li", {}, ...lead(t))))),
      el("aside", { class: "agree-panel", "aria-label": "Give consent" },
        el("h2", { text: "Consent for " + student.first_name }),
        el("label", { class: "check", for: "agree" }, agree, el("span", { text: "I am " + student.first_name + "'s parent or guardian. I have read this notice and I agree." })),
        msg, go,
        el("p", { class: "muted small", text: "You pay " + pay + " by UPI on the next page. It is added to " + student.first_name + "'s credit." }),
        el("button", { class: "link", type: "button", text: "Back", onclick: boot }))));
  }

  function payStep(student, made, notice) {
    document.title = "Pay · CamJr";
    const status = el("p", { class: "muted", role: "status", "aria-live": "polite", text: "Waiting for your payment." });
    const again = el("button", { class: "btn block", type: "button", text: "Get a new payment page", hidden: "", onclick: () => consentStep(student) });
    show(el("h1", { text: "Pay " + rupees(made.amount_paise || notice.consent_paise || 0) + " by UPI" }),
      el("p", { class: "muted", text: "The payment page opens in a new tab. When your payment arrives, this page moves on by itself." }),
      el("a", { class: "btn block", href: made.url, target: "_blank", rel: "noopener noreferrer", text: "Open the payment page" }),
      status, again,
      el("div", { class: "row" }, el("button", { class: "link", type: "button", text: "Back", onclick: boot })));
    const until = Date.now() + 65 * 60 * 1000;
    const check = async () => {
      if (Date.now() > until) { stopPoll(); status.textContent = "This payment page has expired."; again.hidden = false; return; }
      const r = await api("/v1/parent/consent/" + encodeURIComponent(student.account));
      if (r.status === 401) { stopPoll(); signedOut(); return; }
      if (!r.ok || !r.data) return;
      if (r.data.status === "active") { stopPoll(); consentDone(student); return; }
      if (["expired", "cancelled", "failed"].includes(r.data.payment)) { stopPoll(); status.textContent = "This payment page has expired. Nothing was charged."; again.hidden = false; }
    };
    pollTimer = setInterval(check, 4000);
  }

  function consentDone(student) {
    document.title = "Consent given · CamJr";
    const status = el("p", { class: "muted small status", role: "status", "aria-live": "polite" });
    const go = el("button", { class: "btn block", type: "button", text: "Study on this browser", onclick: () => link(student, go, status) });
    show(el("h1", { text: "Consent is given for " + student.first_name }),
      el("p", { class: "muted", text: "Thank you. The payment was added to " + student.first_name + "'s credit." }),
      go, status,
      el("div", { class: "row" }, el("button", { class: "link", type: "button", text: "Back", onclick: boot })));
  }

  async function link(student, btn, status) {
    btn.disabled = true; status.textContent = "One moment.";
    const r = await api("/v1/parent/web-link", { method: "POST", body: { student: student.account } });
    if (r.status === 401) { signedOut(); return; }
    if (!r.ok) { btn.disabled = false; status.textContent = (r.data && r.data.message) || "That did not work. Please try again."; return; }
    // The parent is done: end the parent session so this browser opens on the child's page from now on.
    try { await api("/v1/web/parent/sign-out", { method: "POST" }); } catch (e) { /* the child's link is already made */ }
    childPage(r.data, true);
  }

  async function signOut() {
    await api("/v1/web/parent/sign-out", { method: "POST" });
    boot();
  }

  // ---- A child's page. The lessons themselves are not on the website yet.
  const SUBJECT_NAMES = { MATH: "Mathematics", ENG: "English", SCI: "Science" };

  // The child's home: topics to study on the left, credit and top-up on the right.
  function childPage(h, justLinked) {
    const name = (h.student && h.student.first_name) || "";
    document.title = name + " · CamJr";
    const offer = h.offer;
    const balance = el("strong", { text: rupees(h.balance_paise || 0) });
    const topics = el("div", { class: "topics" }, el("p", { class: "muted", text: "Loading the topics..." }));
    const money = el("aside", { class: "credit-panel", "aria-label": "Credit" },
      el("h2", { text: "Credit" }),
      el("p", { class: "big" }, balance),
      offer && offer.paise ? el("p", { class: "note small", text: "Welcome credit of " + rupees(offer.paise) + " has been added." }) : null,
      offer && offer.refused && OFFER_NOTE[offer.refused] ? el("p", { class: "note small", text: OFFER_NOTE[offer.refused] }) : null);
    wide = true;
    show(el("h1", { text: justLinked ? name + " can study on this browser now" : "Hello, " + name }),
      el("div", { class: "home" },
        el("section", { class: "study", "aria-label": "Topics" }, el("h2", { text: "Pick a topic" }), topics),
        money),
      el("div", { class: "row" },
        el("button", { class: "link", type: "button", text: "A parent: sign in to change this", onclick: () => { location.href = "/v1/web/parent/begin"; } }),
        el("button", { class: "link", type: "button", text: "Sign out of this browser", onclick: childSignOut })));
    loadTopics(topics);
    loadCredit(money, balance);
  }

  async function loadTopics(box) {
    const r = await api("/v1/menu");
    if (!r.ok || !r.data || !r.data.menu) {
      box.replaceChildren(el("p", { class: "note", text: r.status === 404 ? "The topics have not been published yet." : "The topics could not be loaded. Please refresh the page." }));
      return;
    }
    const subjects = (r.data.menu.subjects || []).filter((s) => SUBJECT_NAMES[s.subject_code]);
    const parts = subjects.map((s, i) => el("details", { class: "subject", ...(i === 0 ? { open: "" } : {}) },
      el("summary", { text: SUBJECT_NAMES[s.subject_code] }),
      ...(s.topics || []).map((t) => el("div", { class: "topic" },
        el("h3", { text: t.topic_name || t.topic_code || "Topic" }),
        el("ul", { class: "objectives" }, ...(t.objectives || []).map((o) => el("li", {},
          el("span", { text: o.lo_text }),
          el("a", { class: "btn small", href: "/study/?" + new URLSearchParams({ subject: s.subject_code, lo: o.lo_code, title: SUBJECT_NAMES[s.subject_code] + " · " + (t.topic_name || "") }).toString(), text: "Start" }))))))));
    box.replaceChildren(...(parts.length ? parts : [el("p", { class: "note", text: "There are no topics yet." })]));
  }

  // Top up: the amounts the server offers, a payment page in a new tab, and a check until it is paid.
  async function loadCredit(panel, balance) {
    const me = await api("/v1/me");
    const info = me.ok && me.data && me.data.topup;
    if (me.ok && me.data && typeof me.data.balance_paise === "number") balance.textContent = rupees(me.data.balance_paise);
    if (!info || !info.enabled) { panel.append(el("p", { class: "muted small", text: "Adding credit is not switched on yet." })); return; }
    const msg = el("p", { class: "muted small", role: "status" });
    const buttons = (info.amounts_paise || []).map((p) => el("button", { class: "btn secondary", type: "button", text: "Add " + rupees(p), onclick: () => topUp(p, msg, balance) }));
    panel.append(el("div", { class: "amounts" }, ...buttons), msg);
  }

  async function topUp(paise, msg, balance) {
    msg.textContent = "Opening the payment page...";
    const r = await api("/v1/topup", { method: "POST", body: { amount_paise: paise } });
    if (!r.ok || !r.data || !r.data.url) { msg.textContent = (r.data && r.data.message) || "That did not work. Please try again."; return; }
    const link = el("a", { href: r.data.url, target: "_blank", rel: "noopener noreferrer", text: "Open the payment page" });
    msg.replaceChildren("Pay " + rupees(paise) + " on the payment page, then come back here. ", link);
    const until = Date.now() + 60 * 60 * 1000;
    const check = async () => {
      if (!document.body.contains(msg) || Date.now() > until) return;
      const s = await api("/v1/topup/" + encodeURIComponent(r.data.id));
      if (s.ok && s.data && s.data.status === "paid") { balance.textContent = rupees(s.data.balance_paise); msg.textContent = "Paid. Your credit is now " + rupees(s.data.balance_paise) + "."; return; }
      setTimeout(check, 4000);
    };
    setTimeout(check, 4000);
  }

  async function childSignOut() {
    await api("/v1/web/sign-out", { method: "POST" });
    boot();
  }

  // ---- Start: a parent who just signed in, else a child's browser, else the sign-in page
  async function boot() {
    view.setAttribute("aria-busy", "true");
    try {
      const me = await api("/v1/parent/me");
      if (me.ok) { who(me.data); return; }
      const hello = await api("/v1/web/hello");
      if (hello.ok && hello.data && hello.data.state === "linked") { childPage(hello.data, false); return; }
      signedOut();
    } catch (e) {
      show(el("h1", { text: "CamJr cannot be reached" }), el("p", { class: "muted", text: "Please check your internet and try again." }),
        el("button", { class: "btn", type: "button", text: "Try again", onclick: boot }));
    }
  }
  boot();
})();
