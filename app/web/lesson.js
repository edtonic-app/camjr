/* The lesson conversation: the app calls Lesson.set(...). The tutor's newest reply is typed out; a short verdict
   ("That's right.") followed by "---" shows first, fades, and the next part is typed. A click shows everything.
   The typing does not follow Windows' "animation effects" switch (often off on school laptops): it is how the lesson
   was asked to work. High contrast mode shows replies at once. */
"use strict";
const Lesson = (() => {
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const inline = (s) => esc(s).replace(/`([^`]+)`/g, "<code>$1</code>").replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*\w])\*([^*\s][^*]*)\*(?![*\w])/g, "$1<em>$2</em>");
  // the little formatting tutors use: headings, lists, bold, rules. Everything is escaped first.
  function format(text) {
    const out = []; let list = null, para = [];
    const flush = () => {
      if (para.length) out.push(`<p>${para.join("<br>")}</p>`);
      if (list) out.push(`<${list.tag}${list.start > 1 ? ` start="${list.start}"` : ""}>${list.items.join("")}</${list.tag}>`);
      para = []; list = null;
    };
    for (const line of String(text).split("\n")) {
      let m;
      if (!line.trim()) flush();
      else if (/^\s*-{3,}\s*$/.test(line)) { flush(); out.push("<hr>"); }
      else if ((m = line.match(/^\s*#{1,6}\s+(.*)/))) { flush(); out.push(`<h4>${inline(m[1])}</h4>`); }
      else if ((m = line.match(/^\s*(?:([*-])|(\d+)[.)])\s+(.*)/))) {
        const tag = m[1] ? "ul" : "ol";
        if (para.length || (list && list.tag !== tag)) flush();
        list = list || { tag, items: [], start: Number(m[2] || 1) };
        list.items.push(`<li>${inline(m[3])}</li>`);
      } else { if (list) flush(); para.push(inline(line)); }
    }
    flush();
    return out.join("");
  }
  // "verdict --- next part" (only a short verdict is allowed to fade away)
  function split(text) {
    const m = String(text).match(/^([\s\S]*?)\n\s*-{3,}\s*\n([\s\S]*)$/);
    return m && m[1].trim() && m[1].trim().length <= 220 && m[2].trim() ? [m[1].trim(), m[2].trim()] : [null, String(text)];
  }
  let run = 0, finish = null;
  const bottom = () => window.scrollTo(0, document.body.scrollHeight);
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  async function type(el, html, mine) {
    el.innerHTML = html;
    const nodes = [], walk = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    while (walk.nextNode()) nodes.push([walk.currentNode, walk.currentNode.data]);
    nodes.forEach(([n]) => { n.data = ""; });
    const items = [...el.querySelectorAll("li, hr")]; items.forEach((i) => { i.style.visibility = "hidden"; });
    for (const [n, full] of nodes) {
      const li = n.parentElement.closest("li"); if (li) li.style.visibility = "";
      for (let i = 0; i < full.length; i += 3) {
        if (mine !== run) return;
        n.data = full.slice(0, i + 3); bottom(); await wait(16);
      }
    }
    items.forEach((i) => { i.style.visibility = ""; });
  }
  async function perform(said, text) {
    const mine = ++run;
    finish = () => { run++; said.innerHTML = format(text); finish = null; bottom(); };
    const [verdict, rest] = split(text);
    if (verdict) {
      const v = document.createElement("div"); v.className = "verdict"; said.appendChild(v);
      await type(v, format(verdict), mine); if (mine !== run) return;
      await wait(1400); if (mine !== run) return;
      v.classList.add("gone"); await wait(650); if (mine !== run) return;
      v.remove();
    }
    const body = document.createElement("div"); said.appendChild(body);
    await type(body, format(rest), mine);
    if (mine === run) { finish = null; bottom(); }
  }
  /* data: {theme, messages: [{role, content}], pending: str|null, waiting: bool, animate: bool} */
  function set(data) {
    run++; finish = null;
    document.body.className = "lesson " + (data.theme === "hc" ? "t-hc" : data.theme === "light" ? "t-light" : "t-dark");
    const chat = document.getElementById("chat"); chat.innerHTML = "";
    const msgs = data.messages.slice();
    if (data.pending) msgs.push({ role: "user", content: data.pending });
    const lastTutor = msgs.map((m) => m.role).lastIndexOf("assistant");
    let newest = null;
    msgs.forEach((m, i) => {
      const d = document.createElement("div");
      if (m.role === "user") { d.className = "msg you"; d.textContent = m.content; }
      else {
        d.className = "msg tutor" + (i < lastTutor ? " old" : "");
        d.innerHTML = `<span class="who" aria-label="Tutor">CJ</span><div class="said"></div>`;
        if (i === lastTutor && data.animate && data.theme !== "hc") newest = [d.lastChild, m.content];
        else d.lastChild.innerHTML = format(m.content);
      }
      if (i < lastTutor && m.role === "user") d.classList.add("old");
      chat.appendChild(d);
    });
    if (data.waiting) chat.insertAdjacentHTML("beforeend", `<div class="msg tutor"><span class="who">CJ</span><span class="dots" role="status" aria-label="Your tutor is thinking"><i></i><i></i><i></i></span></div>`);
    if (!chat.children.length) chat.innerHTML = `<p class="empty-note">Your lesson starts here.</p>`;
    bottom();
    if (newest) perform(newest[0], newest[1]);
  }
  document.addEventListener("click", () => { if (finish && !String(window.getSelection())) finish(); });
  return { set, format, split };
})();
