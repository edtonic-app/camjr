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
  const show = (...nodes) => { view.replaceChildren(...nodes.filter((n) => n != null)); view.setAttribute("aria-busy", "false"); const h = view.querySelector("h1"); if (h) { h.tabIndex = -1; h.focus(); } };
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
    const list = el("ul", { class: "kids" });
    const kids = me.students || [];
    for (const s of kids) {
      const ready = s.consent === "active";
      const status = el("p", { class: "muted small status", role: "status", "aria-live": "polite" });
      const btn = ready
        ? el("button", { class: "btn", type: "button", text: "Study on this browser", onclick: () => link(s, btn, status) })
        : el("span", { class: "muted small", text: "Consent is needed first" });
      list.append(el("li", { class: "kid" }, el("span", { class: "name", text: s.first_name }), btn));
      if (!ready) continue;
      list.lastChild.append(status);
    }
    show(el("h1", { text: "Who is studying?" }),
      el("p", { class: "muted", text: "Pick the child who will study on this browser. You can remove a browser later from the CamJr app." }),
      kids.length ? list : el("p", { class: "note", text: "No child has been added yet. Adding a child and giving consent is done in the CamJr app for now." }),
      kids.some((s) => s.consent !== "active") && kids.length
        ? el("p", { class: "note small", text: "Giving consent is done in the CamJr app for now." }) : null,
      el("div", { class: "row" }, el("span", { class: "muted small", text: me.parent && me.parent.email ? "Signed in as " + me.parent.email : "" }),
        el("button", { class: "link", type: "button", text: "Sign out", onclick: signOut })));
  }

  async function link(student, btn, status) {
    btn.disabled = true; status.textContent = "One moment.";
    const r = await api("/v1/parent/web-link", { method: "POST", body: { student: student.account } });
    if (r.status === 401) { signedOut(); return; }
    if (!r.ok) { btn.disabled = false; status.textContent = (r.data && r.data.message) || "That did not work. Please try again."; return; }
    childPage(r.data, true);
  }

  async function signOut() {
    await api("/v1/web/parent/sign-out", { method: "POST" });
    boot();
  }

  // ---- A child's page. The lessons themselves are not on the website yet.
  function childPage(h, justLinked) {
    const name = (h.student && h.student.first_name) || "";
    document.title = name + " · CamJr";
    const offer = h.offer;
    show(el("h1", { text: justLinked ? name + " can study on this browser now" : "Hello, " + name }),
      el("p", { class: "muted", text: "Credit: " + rupees(h.balance_paise || 0) + "." }),
      offer && offer.paise ? el("p", { class: "note", text: "Welcome credit of " + rupees(offer.paise) + " has been added." }) : null,
      offer && offer.refused && OFFER_NOTE[offer.refused] ? el("p", { class: "note small", text: OFFER_NOTE[offer.refused] }) : null,
      el("p", { class: "note", text: "The lessons are not on the website yet. They are coming next." }),
      el("div", { class: "row" }, el("button", { class: "link", type: "button", text: "A parent: sign in to change this", onclick: () => { location.href = "/v1/web/parent/begin"; } })));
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
