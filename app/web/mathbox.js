/* The answer box (0.29.0): text that wraps and grows, with real maths parts - stacked fractions, powers, roots - that
   the learner fills in. It sends plain text, so the tutor reads exactly what was typed. */
"use strict";
const MathBox = (() => {
  const SHAPES = { frac: ["a", "b"], mixed: ["c", "a", "b"], pow: ["a", "b"], sub: ["a", "b"], sqrt: ["a"], root: ["n", "a"], bar: ["a"], br: ["a"], abs: ["a"], vec: ["a", "b"] };
  const LABEL = { frac: ["Top number", "Bottom number"], mixed: ["Whole number", "Top number", "Bottom number"], pow: ["Base", "Power"], sub: ["Base", "Small number below"], sqrt: ["Inside the root"], root: ["Which root", "Inside the root"], bar: ["Under the bar"], br: ["Inside the brackets"], abs: ["Inside"], vec: ["Top", "Bottom"] };
  const TABS = [
    ["Fractions & powers", [["a⁄b", "frac"], ["Mixed 1½", "mixed"], ["xⁿ", "pow"], ["xₙ", "sub"], ["√", "sqrt"], ["ⁿ√", "root"], ["( )", "br"], ["|x|", "abs"], ["Recurring", "bar"], ["Column vector", "vec"], "²", "³", "^", "π", "%", ":", "×10"]],
    ["Signs", ["+", "−", "×", "÷", "=", "≠", "≈", "<", ">", "≤", "≥", "±", "°", "→"]],
    ["Geometry", ["∠", "△", "⊥", "∥", "≅", "∼", "°", "θ", "π", "cm", "m", "cm²", "cm³"]],
    ["Algebra & sets", ["x", "y", "a", "b", "n", "∴", "∈", "∉", "∪", "∩", "⊂", "∅", "∝", "∞", "⇒"]],
  ];
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
  let box = null, saved = null, off = false, tab = 0, panel = null;

  const clean = (s) => s.replace(/​/g, "").replace(/ /g, " ");
  const wrap = (s) => (/^[\p{L}\p{N}.]*$/u.test(s) ? s : `(${s})`);
  function words(node) {
    const k = node.dataset.k, f = {};
    node.querySelectorAll(".mf").forEach((x) => { f[x.dataset.f] = clean(x.textContent).trim(); });
    if (!Object.values(f).some(Boolean)) return "";
    Object.keys(f).forEach((key) => { f[key] = f[key] || "?"; });
    if (k === "frac") return `${wrap(f.a)}/${wrap(f.b)}`;
    if (k === "mixed") return `${f.c} ${wrap(f.a)}/${wrap(f.b)}`;
    if (k === "pow") return wrap(f.a) + (f.b === "2" ? "²" : f.b === "3" ? "³" : "^" + wrap(f.b));
    if (k === "sub") return `${wrap(f.a)}_${wrap(f.b)}`;
    if (k === "sqrt") return `√(${f.a})`;
    if (k === "root") return `root[${f.n}](${f.a})`;
    if (k === "bar") return `${f.a} (recurring)`;
    if (k === "br") return `(${f.a})`;
    if (k === "abs") return `|${f.a}|`;
    return `column vector (${f.a}, ${f.b})`;
  }
  function read(node) {
    let out = "";
    node.childNodes.forEach((n) => {
      if (n.nodeType === 3) out += clean(n.nodeValue);
      else if (n.classList && n.classList.contains("mx")) {
        const w = words(n);
        if (w) out += (out && !/[\s(]$/.test(out) && /^[\d(√]/.test(w) && /[\p{L}\p{N})]$/u.test(out) ? " " : "") + w;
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
  function template(kind) {
    if (off) return;
    let r = range();
    // a maths part goes between words, never inside another maths box
    const host = (r.startContainer.nodeType === 3 ? r.startContainer.parentElement : r.startContainer).closest(".mx");
    if (host) { r = document.createRange(); r.setStartAfter(host); r.collapse(true); saved = r; }
    const part = el("span", "mx mx-" + kind);
    part.contentEditable = "false"; part.dataset.k = kind;
    SHAPES[kind].forEach((name, i) => {
      const f = el("span", "mf mf-" + name);
      f.contentEditable = "true"; f.dataset.f = name; f.setAttribute("aria-label", LABEL[kind][i]); f.setAttribute("role", "textbox");
      part.appendChild(f);
    });
    put(part);
    const after = document.createTextNode("​");
    part.after(after);
    caret(part.querySelector(".mf"));
    part.querySelector(".mf").focus();
    changed();
  }
  function step(field, back) {
    const part = field.closest(".mx"), all = [...part.querySelectorAll(".mf")], i = all.indexOf(field) + (back ? -1 : 1);
    if (all[i]) { all[i].focus(); caret(all[i]); return; }
    box.focus();
    const r = document.createRange(), s = getSelection();
    if (back) r.setStartBefore(part); else if (part.nextSibling && part.nextSibling.nodeType === 3) r.setStart(part.nextSibling, Math.min(1, part.nextSibling.length)); else r.setStartAfter(part);
    r.collapse(true); s.removeAllRanges(); s.addRange(r); saved = r.cloneRange();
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
      const field = e.target.closest && e.target.closest(".mf");
      if (field && e.key === "Tab") { e.preventDefault(); step(field, e.shiftKey); return; }
      if (e.key === "Enter" && e.shiftKey) { e.preventDefault(); if (!field) { insert("\n"); if (!box.textContent.endsWith("\n​")) { const r = range(), z = document.createTextNode("​"); r.insertNode(z); r.setStart(z, 0); r.collapse(true); getSelection().removeAllRanges(); getSelection().addRange(r); saved = r.cloneRange(); } } }
      if (field && e.key === "Backspace" && !clean(field.textContent) && field === field.closest(".mx").querySelector(".mf")) {
        const part = field.closest(".mx");
        if (![...part.querySelectorAll(".mf")].some((f) => clean(f.textContent))) { e.preventDefault(); box.focus(); const r = document.createRange(); r.setStartBefore(part); r.collapse(true); part.remove(); getSelection().removeAllRanges(); getSelection().addRange(r); saved = r.cloneRange(); changed(); }
      }
    });
    keys();
  }
  return { init, insert, template };
})();
