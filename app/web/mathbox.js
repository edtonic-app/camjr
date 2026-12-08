/* The answer box (0.29.0): text that wraps and grows, with real maths parts - stacked fractions, powers, roots - that
   the learner fills in. It sends plain text, so the tutor reads exactly what was typed. */
"use strict";
const MathBox = (() => {
  const SHAPES = { frac: ["a", "b"], mixed: ["c", "a", "b"], pow: ["a", "b"], sub: ["a", "b"], sqrt: ["a"], root: ["n", "a"], br: ["a"], sq: ["a"], cur: ["a"], abs: ["a"] };
  const LABEL = { frac: ["Top number", "Bottom number"], mixed: ["Whole number", "Top number", "Bottom number"], pow: ["Base", "Power"], sub: ["Base", "Small number below"], sqrt: ["Inside the root"], root: ["Which root", "Inside the root"], br: ["Inside the brackets"], sq: ["Inside the square brackets"], cur: ["Inside the curly brackets"], abs: ["Inside"] };
  const PAIRS = { br: ["(", ")"], sq: ["[", "]"], cur: ["{", "}"], abs: ["|", "|"] };
  const OPEN = { "(": "br", "[": "sq", "{": "cur" };
  // only what a computer keyboard cannot type easily
  const TABS = [
    ["Fractions & powers", [["a⁄b", "frac"], ["Mixed 1½", "mixed"], ["xⁿ", "pow"], ["xₙ", "sub"], ["√", "sqrt"], ["ⁿ√", "root"], ["( )", "br"], ["[ ]", "sq"], ["{ }", "cur"], ["|x|", "abs"], "²", "³", "π"]],
    ["Signs", ["×", "÷", "≠", "≈", "≤", "≥", "±", "°", "→"]],
    ["Geometry", ["∠", "△", "⊥", "∥", "≅", "∼", "°", "θ", "π"]],
    ["Algebra & sets", ["∴", "∈", "∉", "∪", "∩", "⊂", "∅", "∝", "∞", "⇒"]],
  ];
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
  let box = null, saved = null, off = false, tab = 0, panel = null;

  const clean = (s) => s.replace(/​/g, "").replace(/ /g, " ");
  const bracketed = (s) => /^\(.*\)$|^\[.*\]$|^\{.*\}$/.test(s);
  const wrap = (s) => (/^[\p{L}\p{N}.²³]*$/u.test(s) || bracketed(s) ? s : `(${s})`);
  const fields = (part) => [...part.querySelectorAll(":scope > .mf")];
  const blank = (part) => !fields(part).some((f) => clean(f.textContent) || f.querySelector(".mx"));
  function words(node) {
    const k = node.dataset.k, f = {};
    fields(node).forEach((x) => { f[x.dataset.f] = read(x).trim(); });
    if (blank(node)) return "";
    Object.keys(f).forEach((key) => { f[key] = f[key] || "?"; });
    if (k === "frac") return `${wrap(f.a)}/${wrap(f.b)}`;
    if (k === "mixed") return `${f.c} ${wrap(f.a)}/${wrap(f.b)}`;
    if (k === "pow") { const base = /^[\p{L}\p{N}.]*$/u.test(f.a) || bracketed(f.a) ? f.a : `(${f.a})`; return base + (f.b === "2" ? "²" : f.b === "3" ? "³" : "^" + wrap(f.b)); }
    if (k === "sub") return `${wrap(f.a)}_${wrap(f.b)}`;
    if (k === "sqrt") return `√(${f.a})`;
    if (k === "root") return `root[${f.n}](${f.a})`;
    return PAIRS[k][0] + f.a + PAIRS[k][1];
  }
  function read(node) {
    let out = "";
    node.childNodes.forEach((n) => {
      if (n.nodeType === 3) out += clean(n.nodeValue);
      else if (n.classList && n.classList.contains("mx")) {
        const w = words(n);
        if (w) out += (out && !/[\s(\[{]$/.test(out) && /^[\d√]/.test(w) && /[\p{L}\p{N})]$/u.test(out) ? " " : "") + w;
      } else if (n.nodeName === "BR") out += "\n";
      else { if (out && !out.endsWith("\n")) out += "\n"; out += read(n); }
    });
    return out;
  }

  function inside(node) { return node && (node === box || box.contains(node)); }
  function keep() { const s = getSelection(); if (s.rangeCount && inside(s.anchorNode)) saved = s.getRangeAt(0).cloneRange(); }
  function caret(node, atEnd = true) {
    const r = document.createRange(), s = getSelection();
    r.selectNodeContents(node); r.collapse(!atEnd);
    s.removeAllRanges(); s.addRange(r); saved = r.cloneRange();
  }
  function range() {
    // the live caret first: the browser reports a moved caret a moment late, and typing can be quicker than that
    const now = getSelection();
    if (now.rangeCount && inside(now.anchorNode)) return now.getRangeAt(0).cloneRange();
    if (saved && inside(saved.startContainer) && saved.startContainer.isConnected) return saved;
    const r = document.createRange(); r.selectNodeContents(box); r.collapse(false); return r;
  }
  function put(node) {
    const r = range(), s = getSelection();
    box.focus();
    r.deleteContents(); r.insertNode(node); r.setStartAfter(node); r.collapse(true);
    s.removeAllRanges(); s.addRange(r); saved = r.cloneRange();
  }
  function changed() { box.classList.toggle("empty", !read(box) && !box.querySelector(".mx")); box.dispatchEvent(new Event("input", { bubbles: true })); }
  function insert(text) {
    if (off) return;
    put(document.createTextNode(text));
    changed();
  }
  function build(kind) {
    const part = el("span", "mx mx-" + kind);
    part.contentEditable = "false"; part.dataset.k = kind;
    SHAPES[kind].forEach((name, i) => {
      const f = el("span", "mf mf-" + name);
      f.contentEditable = off ? "false" : "true"; f.dataset.f = name; f.setAttribute("aria-label", LABEL[kind][i]); f.setAttribute("role", "textbox");
      part.appendChild(f);
    });
    return part;
  }
  // what a power or small number belongs to: the part, number or letter just before the caret
  function before() {
    const r = range();
    if (!r.collapsed) return null;
    const part = neighbour(r, true);
    if (part) return () => { part.remove(); return part; };
    const node = r.startContainer;
    if (node.nodeType !== 3) return null;
    const found = /(\d+(\.\d+)?|\p{L})$/u.exec(node.nodeValue.slice(0, r.startOffset));
    if (!found) return null;
    return () => {
      const cut = document.createRange(), s = getSelection();
      cut.setStart(node, found.index); cut.setEnd(node, r.startOffset); cut.deleteContents();
      s.removeAllRanges(); s.addRange(cut); saved = cut.cloneRange();
      return document.createTextNode(found[0]);
    };
  }
  function template(kind) {
    if (off) return;
    const take = kind === "pow" || kind === "sub" ? before() : null, base = take && take();
    const part = build(kind);
    put(part);                                   // inside another part too: a fraction in brackets, a power on a fraction
    if (base) part.querySelector(".mf-a").appendChild(base);
    if (!part.nextSibling || part.nextSibling.nodeType !== 3 || !part.nextSibling.nodeValue) part.after(document.createTextNode("\u200b"));
    const first = fields(part)[base ? 1 : 0];
    first.focus(); caret(first);
    changed();
  }
  const host = (node) => (node.nodeType === 3 ? node.parentElement : node).closest(".mf") || box;
  function place(container, offset) {
    const owner = container === box ? box : host(container);
    owner.focus();
    const r = document.createRange(), s = getSelection();
    r.setStart(container, offset); r.collapse(true);
    s.removeAllRanges(); s.addRange(r); saved = r.cloneRange();
  }
  const outside = (part, before) => { const p = part.parentNode, i = [...p.childNodes].indexOf(part); place(p, before ? i : i + 1); };
  function step(field, back) {
    const part = field.closest(".mx"), all = fields(part), i = all.indexOf(field) + (back ? -1 : 1);
    if (all[i]) { all[i].focus(); caret(all[i], true); return; }
    outside(part, back);
  }
  function remove(part) {
    const p = part.parentNode, i = [...p.childNodes].indexOf(part);
    part.remove(); place(p, i); changed();
  }
  // is there anything typed between the start (or end) of this field and the caret?
  function atEdge(field, r, back) {
    const side = document.createRange();
    side.selectNodeContents(field);
    if (back) side.setEnd(r.startContainer, r.startOffset); else side.setStart(r.endContainer, r.endOffset);
    const bit = side.cloneContents();
    return !clean(bit.textContent) && !bit.querySelector(".mx, br");
  }
  // the maths part touching the caret on one side, skipping the invisible spacers
  function neighbour(r, back) {
    let node = r.startContainer, at = r.startOffset;
    if (node.nodeType === 3) {
      const rest = back ? node.nodeValue.slice(0, at) : node.nodeValue.slice(at);
      if (clean(rest)) return null;
      node = back ? node.previousSibling : node.nextSibling;
    } else node = node.childNodes[back ? at - 1 : at];
    while (node && node.nodeType === 3 && !clean(node.nodeValue)) node = back ? node.previousSibling : node.nextSibling;
    return node && node.classList && node.classList.contains("mx") ? node : null;
  }
  function rub(e) {
    const back = e.key === "Backspace", s = getSelection();
    if (!s.rangeCount || !inside(s.anchorNode)) return;
    const r = s.getRangeAt(0);
    if (!r.collapsed) { e.preventDefault(); r.deleteContents(); saved = r.cloneRange(); changed(); return; }
    const part = neighbour(r, back);
    if (part) {                                  // next to a part: step into it, or take it away when it is empty
      e.preventDefault();
      if (blank(part)) { remove(part); return; }
      const all = fields(part), f = all[back ? all.length - 1 : 0];
      f.focus(); caret(f, back);
      return;
    }
    const field = host(r.startContainer);
    if (field === box || !atEdge(field, r, back)) return;      // ordinary letters: the browser does it
    e.preventDefault();
    const owner = field.closest(".mx"), all = fields(owner), i = all.indexOf(field) + (back ? -1 : 1);
    if (blank(owner)) remove(owner);
    else if (all[i]) { all[i].focus(); caret(all[i], back); }
    else outside(owner, back);
  }

  function keys() {
    panel.textContent = "";
    const tabs = el("div", "kb-tabs");
    TABS.forEach(([name], i) => {
      const b = el("button", "", name); b.type = "button"; b.setAttribute("aria-pressed", String(i === tab));
      b.addEventListener("click", () => { tab = i; keys(); });
      tabs.appendChild(b);
    });
    const row = el("div", "kb-keys");
    TABS[tab][1].forEach((k) => {
      const b = el("button", "", Array.isArray(k) ? k[0] : k); b.type = "button";
      if (Array.isArray(k)) b.dataset.shape = k[1];
      b.addEventListener("click", () => (Array.isArray(k) ? template(k[1]) : insert(k)));
      row.appendChild(b);
    });
    panel.append(tabs, row);
    panel.querySelectorAll("button").forEach((b) => b.addEventListener("mousedown", (e) => e.preventDefault()));
  }

  function init(element, keyboard) {
    box = element; panel = keyboard;
    box.classList.add("empty");
    Object.defineProperty(box, "value", {
      get: () => read(box),
      set: (v) => { box.textContent = String(v || ""); saved = null; box.classList.toggle("empty", !v); if (v && document.activeElement === box) caret(box); },
    });
    Object.defineProperty(box, "disabled", {
      get: () => off,
      set: (v) => { off = !!v; box.contentEditable = off ? "false" : "true"; box.setAttribute("aria-disabled", String(off)); },
    });
    document.addEventListener("selectionchange", keep);
    box.addEventListener("input", () => box.classList.toggle("empty", !read(box) && !box.querySelector(".mx")));
    box.addEventListener("paste", (e) => { e.preventDefault(); insert(e.clipboardData.getData("text/plain").slice(0, 3000)); });
    box.addEventListener("keydown", (e) => {
      if (off) return;
      const at = getSelection(), field = at.rangeCount && inside(at.anchorNode) && host(at.anchorNode) !== box ? host(at.anchorNode) : null;
      if (field && e.key === "Tab") { e.preventDefault(); step(field, e.shiftKey); return; }
      if (e.key === "Enter" && e.shiftKey && field) e.preventDefault();      // a maths box holds one line; elsewhere the browser makes the new line
      if (e.key === "Backspace" || e.key === "Delete") { rub(e); return; }
      if (e.ctrlKey || e.metaKey || e.altKey && !e.getModifierState("AltGraph")) return;
      // while the maths keys are open, a typed bracket grows round whatever goes inside it
      if (OPEN[e.key] && !panel.hidden) { e.preventDefault(); template(OPEN[e.key]); return; }
      if (field && (e.key === ")" || e.key === "]" || e.key === "}")) {
        const part = field.closest(".mx");
        if (PAIRS[part.dataset.k] && PAIRS[part.dataset.k][1] === e.key && atEdge(field, at.getRangeAt(0), false)) { e.preventDefault(); outside(part, false); }
      }
    });
    keys();
  }
  return { init, insert, template };
})();
