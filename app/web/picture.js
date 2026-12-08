/* The notebook as a picture for the tutor (0.30.0): the question as it is on screen, with the paper, drawings, writing
   and tables of the current question only, so there is no doubt which work answers which question. */
"use strict";
const Picture = (() => {
  const $ = (id) => document.getElementById(id);
  const LIMIT = 900000;                            // characters; the app and the server refuse anything much bigger

  function words(g, root, origin) {
    const walk = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    for (let node = walk.nextNode(); node; node = walk.nextNode()) {
      const parent = node.parentElement;
      if (!parent || parent.closest(".mt-bar, button.mt-move")) continue;
      const css = getComputedStyle(parent);
      g.font = `${css.fontStyle} ${css.fontWeight} ${css.fontSize} ${css.fontFamily}`;
      g.fillStyle = css.color;
      const re = /\S+/g;
      for (let m = re.exec(node.nodeValue); m; m = re.exec(node.nodeValue)) {
        const range = document.createRange();
        range.setStart(node, m.index); range.setEnd(node, m.index + m[0].length);
        const r = range.getClientRects()[0];
        if (r) g.fillText(m[0], r.left - origin.left, r.top - origin.top + r.height / 2);
      }
    }
  }
  function draw() {
    const sheet = $("sheet"), origin = sheet.getBoundingClientRect(), ink = $("ink");
    const marks = Tools.list();
    // no taller than the work needs
    let low = $("board").offsetHeight + 20;
    marks.forEach((m) => {
      if (m.points) low = Math.max(low, ...m.points.map((p) => p[1] + 30));
      else if (m.tool === "type") low = Math.max(low, m.y + 40);
      else if (m.tool === "table") low = Math.max(low, m.y + m.cells.length * 34 + 60);
      else if (m.tool === "paper" && m.kind === "axes") low = Math.max(low, m.oy + 6 * 38);
    });
    const w = sheet.clientWidth, h = Math.min(Math.ceil(low), sheet.clientHeight, 2200);
    const scale = Math.min(1, 1000 / w);
    const c = document.createElement("canvas"); c.width = Math.round(w * scale); c.height = Math.round(h * scale);
    const g = c.getContext("2d");
    g.scale(scale, scale);
    g.fillStyle = getComputedStyle($("shell")).backgroundColor;
    if (g.fillStyle === "#000000" || /rgba\(0, 0, 0, 0\)/.test(getComputedStyle($("shell")).backgroundColor)) g.fillStyle = document.body.classList.contains("light") ? "#ffffff" : "#121a2b";
    g.fillRect(0, 0, w, h);
    const grid = $("grid");
    g.drawImage(grid, 0, 0, grid.clientWidth, grid.clientHeight);
    g.textBaseline = "middle";
    $("board").querySelectorAll("img").forEach((img) => {
      const r = img.getBoundingClientRect();
      if (img.complete && r.width) g.drawImage(img, r.left - origin.left, r.top - origin.top, r.width, r.height);
    });
    sheet.querySelectorAll("#board th, #board td, .mytable th, .mytable td").forEach((cell) => {
      const r = cell.getBoundingClientRect();
      g.strokeStyle = getComputedStyle(document.body).getPropertyValue("--line2").trim(); g.lineWidth = 1;
      g.strokeRect(r.left - origin.left, r.top - origin.top, r.width, r.height);
    });
    words(g, $("board"), origin);
    g.drawImage(ink, 0, 0, ink.clientWidth, ink.clientHeight);
    // the learner's tables cover what is under them, as they do on screen
    g.fillStyle = document.body.classList.contains("light") ? "#ffffff" : "#0b1120";
    sheet.querySelectorAll(".mytable table").forEach((t) => { const r = t.getBoundingClientRect(); g.fillRect(r.left - origin.left, r.top - origin.top, r.width, r.height); });
    sheet.querySelectorAll(".mytable th, .mytable td").forEach((cell) => { const r = cell.getBoundingClientRect(); g.strokeStyle = getComputedStyle(document.body).getPropertyValue("--line2").trim(); g.strokeRect(r.left - origin.left, r.top - origin.top, r.width, r.height); });
    words(g, $("notes"), origin);
    return c;
  }
  function make() {
    try {
      const c = draw();
      let out = c.toDataURL("image/png");
      if (out.length > LIMIT) out = c.toDataURL("image/jpeg", 0.85);
      return out.length > LIMIT ? "" : out;
    } catch (e) { return ""; }
  }
  // tables are also sent as text, which every tutor level can read
  function tables() {
    const out = [];
    const rows = (list) => list.map((r) => r.map((c) => c.trim() || "-").join(" | ")).join("\n");
    $("board").querySelectorAll("table").forEach((t) => {
      if (![...t.querySelectorAll("td[data-fill]")].some((td) => td.textContent.trim())) return;
      out.push("My filled table:\n" + rows([...t.rows].map((r) => [...r.cells].map((c) => c.textContent))));
    });
    Tools.list().filter((m) => m.tool === "table" && m.cells.some((r) => r.some((c) => c.trim()))).forEach((m) => out.push("My table:\n" + rows(m.cells)));
    // not the same table twice in a row
    const text = out.join("\n\n").slice(0, 1500);
    if (text === last) return "";
    last = text;
    return text;
  }
  let last = "";
  return { make, tables, reset() { last = ""; } };
})();
