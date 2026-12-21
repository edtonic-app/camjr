/* Subject helps beside the notebook (0.29.0): literary terms for English, reference and key words for Science, a graph
   plotter, things to move for some maths topics, and the learner's level on the topic. */
"use strict";
const Subjects = (() => {
  const $ = (id) => document.getElementById(id);
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
  const NS = "http://www.w3.org/2000/svg";
  const sv = (parent, tag, attrs, text) => { const e = document.createElementNS(NS, tag); Object.entries(attrs || {}).forEach(([k, v]) => e.setAttribute(k, v)); if (text !== undefined) e.textContent = text; if (parent) parent.appendChild(e); return e; };

  /* name, what it is, an example written for CamJr, effect on the reader, how to write about it */
  const TERMS = [
    ["Metaphor", "Saying one thing is another.", "The classroom was a zoo.", "The reader pictures noise and disorder at once, without being told.", "The metaphor 'zoo' suggests… which makes the reader feel…"],
    ["Simile", "Comparing two things with 'like' or 'as'.", "Her voice was like warm tea.", "The reader borrows a feeling they already know, here comfort.", "By comparing… to…, the writer makes us imagine…"],
    ["Personification", "Giving human actions or feelings to something that is not human.", "The old gate complained as I pushed it.", "The object feels alive, which can make a place friendly or threatening.", "Personifying the… makes it seem…"],
    ["Alliteration", "Nearby words starting with the same sound.", "Six slim snakes slid south.", "The repeated sound draws attention and sets a mood; 's' can sound sly.", "The repeated '…' sound creates a … effect."],
    ["Onomatopoeia", "A word that sounds like what it means.", "The pan hissed and spat.", "The reader seems to hear the moment.", "The word '…' lets the reader hear…"],
    ["Hyperbole", "Deliberate exaggeration.", "I have told you a million times.", "It shows how strongly someone feels, sometimes with humour.", "The exaggeration shows that the speaker feels…"],
    ["Imagery", "Language that makes the reader see, hear, smell, taste or touch.", "Cold rain needled my cheeks.", "The reader experiences the scene rather than just learning about it.", "The imagery of… appeals to our sense of…"],
    ["Pathetic fallacy", "Weather or nature reflecting a mood.", "The sky sulked all morning.", "The reader senses the mood before anyone states it.", "The weather mirrors…, preparing the reader for…"],
    ["Symbolism", "An object standing for an idea.", "He kept the cracked watch he never wound.", "The reader looks for a deeper meaning, perhaps time that stopped.", "The… could symbolise…, suggesting…"],
    ["Repetition", "Using a word or phrase again on purpose.", "We waited. We waited and waited.", "It adds weight and can make time or feeling stretch.", "Repeating '…' emphasises…"],
    ["Rule of three", "Grouping three ideas.", "It was quick, cheap and wrong.", "It sounds complete and memorable.", "The list of three builds…"],
    ["Rhetorical question", "A question asked for effect, not for an answer.", "Who would not want clean water?", "It pulls the reader in and nudges them to agree.", "The question leads the reader to think…"],
    ["Direct address", "Speaking to the reader as 'you'.", "You have walked past it a hundred times.", "The reader feels involved or responsible.", "Addressing the reader as 'you' makes them…"],
    ["Emotive language", "Words chosen to stir feeling.", "The abandoned puppy shivered.", "It steers the reader's sympathy or anger.", "The word '…' evokes…"],
    ["Juxtaposition", "Placing contrasting things side by side.", "A silver car idled beside the broken shacks.", "The contrast sharpens both and invites a judgement.", "Placing… beside… highlights…"],
    ["Oxymoron", "Two opposite words together.", "A deafening silence.", "The surprise makes the reader stop and feel the tension.", "The contradiction in '…' shows…"],
    ["Irony", "The meaning or outcome is the opposite of what is said or expected.", "The fire station burned down.", "It can amuse, or expose that something is wrong.", "It is ironic that… which suggests…"],
    ["Foreshadowing", "A hint of what will happen later.", "'Don't worry,' he said, as the rope creaked.", "It builds tension and keeps the reader watching.", "This detail hints that…"],
    ["Tone", "The writer's attitude, shown by word choice.", "Oh, wonderful. Another test.", "It tells the reader how to take the words.", "The … tone is created by…"],
    ["Mood", "The feeling a text creates in the reader.", "Only one lamp flickered on the empty street.", "The reader begins to feel uneasy before anything happens.", "The writer creates a … mood through…"],
    ["Narrative voice", "Who is telling the story: first person 'I', or third person 'he, she, they'.", "I never meant to open the box.", "First person feels close and personal, but we only know what 'I' knows.", "Using the first person makes the reader…"],
    ["Short sentence", "A very brief sentence among longer ones.", "Then the lights went out.", "It stops the reader and gives a moment impact.", "The short sentence creates…"],
    ["Sibilance", "Repeated 's' sounds.", "The sea sighed softly.", "It can soothe, or hiss with menace.", "The sibilance sounds…"],
    ["Anaphora", "Beginning several sentences or lines the same way.", "No bell. No voices. No footsteps.", "The pattern builds force, here emptiness.", "Starting each with '…' builds…"],
  ];
  const SYMBOLS = ("H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge As Se Br Kr Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba " +
    "La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re Os Ir Pt Au Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U Np Pu Am Cm Bk Cf Es Fm Md No Lr Rf Db Sg Bh Hs Mt Ds Rg Cn Nh Fl Mc Lv Ts Og").split(" ");
  const NAMES = ("Hydrogen Helium Lithium Beryllium Boron Carbon Nitrogen Oxygen Fluorine Neon Sodium Magnesium Aluminium Silicon Phosphorus Sulfur Chlorine Argon Potassium Calcium Scandium Titanium Vanadium Chromium Manganese Iron Cobalt Nickel Copper Zinc Gallium Germanium Arsenic Selenium Bromine Krypton Rubidium Strontium Yttrium Zirconium Niobium Molybdenum Technetium Ruthenium Rhodium Palladium Silver Cadmium Indium Tin Antimony Tellurium Iodine Xenon Caesium Barium " +
    "Lanthanum Cerium Praseodymium Neodymium Promethium Samarium Europium Gadolinium Terbium Dysprosium Holmium Erbium Thulium Ytterbium Lutetium Hafnium Tantalum Tungsten Rhenium Osmium Iridium Platinum Gold Mercury Thallium Lead Bismuth Polonium Astatine Radon Francium Radium Actinium Thorium Protactinium Uranium Neptunium Plutonium Americium Curium Berkelium Californium Einsteinium Fermium Mendelevium Nobelium Lawrencium Rutherfordium Dubnium Seaborgium Bohrium Hassium Meitnerium Darmstadtium Roentgenium Copernicium Nihonium Flerovium Moscovium Livermorium Tennessine Oganesson").split(" ");
  function place(z) {                              // [row, column] in the usual table
    if (z === 1) return [1, 1]; if (z === 2) return [1, 18];
    if (z <= 10) return [2, z <= 4 ? z - 2 : z + 8]; if (z <= 18) return [3, z <= 12 ? z - 10 : z];
    if (z <= 36) return [4, z - 18]; if (z <= 54) return [5, z - 36];
    if (z >= 57 && z <= 71) return [8, z - 54]; if (z >= 89 && z <= 103) return [9, z - 86];
    if (z <= 86) return [6, z <= 56 ? z - 54 : z - 68];
    return [7, z <= 88 ? z - 86 : z - 100];
  }

  let hooks = { insert() {} }, open = "", subject = "", topic = "";

  function search(body, items, draw) {
    const input = el("input", "d-search"); input.type = "search"; input.placeholder = "Search"; input.setAttribute("aria-label", "Search");
    const list = el("div", "d-list");
    const show = () => { list.textContent = ""; const q = input.value.trim().toLowerCase(); items.filter((i) => i.join(" ").toLowerCase().includes(q)).forEach((i) => list.appendChild(draw(i))); if (!list.children.length) list.appendChild(el("p", "d-note", "Nothing found.")); };
    input.addEventListener("input", show);
    body.append(input, list); show();
  }
  function terms(body) {
    search(body, TERMS, ([name, what, example, effect, frame]) => {
      const d = el("details", "term"); d.appendChild(el("summary", "", name));
      [["What it is", what], ["How it is used", `“${example}”`], ["Effect on the reader", effect], ["Writing about it", frame]].forEach(([h, t]) => { d.append(el("h4", "", h), el("p", "", t)); });
      d.appendChild(el("p", "d-note", "Now you: find one in your reading, highlight it, and say what it makes you feel."));
      const use = el("button", "d-btn", "Start my answer with this"); use.addEventListener("click", () => hooks.insert(frame.replace(/ ?…/g, " ___").trim()));
      d.appendChild(use); return d;
    });
  }
  /* a word list that looks in the word first, then in the meaning */
  function words(area) {
    const input = el("input", "d-search"); input.type = "search"; input.placeholder = "Search any science word"; input.setAttribute("aria-label", "Search science words");
    const list = el("div", "d-list");
    const entry = ([w, m, t]) => { const d = el("div", "word"); d.append(el("strong", "", w), el("p", "", m), el("small", "", t)); return d; };
    function draw() {
      list.textContent = "";
      const q = input.value.trim().toLowerCase();
      if (!q) {                                  // nothing typed: this lesson's kind of words by topic, folded away
        [...new Set(Science.WORDS.map((w) => w[2]))].forEach((name) => {
          const d = el("details", "term"); d.appendChild(el("summary", "", name));
          Science.WORDS.filter((w) => w[2] === name).sort((x, y) => x[0].localeCompare(y[0])).forEach((w) => d.appendChild(entry(w)));
          list.appendChild(d);
        });
        return;
      }
      const rank = (w) => { const n = w[0].toLowerCase(); return n === q ? 0 : n.startsWith(q) ? 1 : n.includes(q) ? 2 : w[1].toLowerCase().includes(q) ? 3 : 9; };
      Science.WORDS.map((w) => [rank(w), w]).filter(([r]) => r < 9).sort((x, y) => x[0] - y[0] || x[1][0].localeCompare(y[1][0])).slice(0, 40).forEach(([, w]) => list.appendChild(entry(w)));
      const ask = el("button", "d-btn", `Ask the tutor what “${input.value.trim()}” means`);
      ask.addEventListener("click", () => hooks.insert(`What does "${input.value.trim()}" mean?`));
      if (!list.children.length) list.appendChild(el("p", "d-note", "Not in this list yet."));
      list.appendChild(ask);
    }
    input.addEventListener("input", draw);
    area.append(input, list); draw();
  }
  function formulae(area) {
    let last = "";
    Science.FORMULAE.forEach(([group, say, symbols, example]) => {
      if (group !== last) { area.appendChild(el("h4", "", group)); last = group; }
      const d = el("div", "word"); d.append(el("strong", "", say));
      if (symbols) d.appendChild(el("p", "formula", symbols));
      d.appendChild(el("small", "", example)); area.appendChild(d);
    });
    area.appendChild(el("h4", "", "Quantities and units"));
    Science.UNITS.forEach(([name, symbol, unit]) => { const d = el("div", "unit"); d.append(el("span", "", `${name} (${symbol})`), el("b", "", unit)); area.appendChild(d); });
  }
  function science(body) {
    const tabs = el("div", "d-tabs"), area = el("div", "d-area");
    const views = {
      "Key words": () => words(area),
      "Units and formulae": () => formulae(area),
      "Periodic table": () => {
        const grid = el("div", "ptable"), info = el("div", "element"); info.setAttribute("aria-live", "polite");
        info.appendChild(el("p", "d-note", "Tap an element to see what it is like and what it is used for."));
        SYMBOLS.forEach((s, i) => {
          const z = i + 1, [r, c] = place(z), b = el("button", "", s);
          b.style.gridRow = r; b.style.gridColumn = c; b.title = NAMES[i];
          b.addEventListener("click", () => {
            const inner = z >= 57 && z <= 71 || z >= 89 && z <= 103;
            info.textContent = "";
            info.appendChild(el("h3", "", `${NAMES[i]} (${s})`));
            info.appendChild(el("p", "d-note", `Atomic number ${z}${inner ? "" : ` · group ${c}, period ${r}`}`));
            Science.about(z, inner ? 0 : c).forEach(([h, t]) => info.append(el("h4", "", h), el("p", "", t)));
            info.scrollIntoView({ block: "nearest" });
          });
          grid.appendChild(b);
        });
        area.append(grid, info);
      },
    };
    Object.keys(views).forEach((name, i) => {
      const b = el("button", "", name); b.setAttribute("aria-pressed", String(!i));
      b.addEventListener("click", () => { [...tabs.children].forEach((x) => x.setAttribute("aria-pressed", String(x === b))); area.textContent = ""; views[name](); });
      tabs.appendChild(b);
    });
    body.append(tabs, area); views["Key words"]();
  }

  /* ---------------------------------------------------------------- graphs */
  // y = something in x: the calculator's own arithmetic, with x put in as a number
  function value(rule, x) {
    const src = rule.replace(/^\s*y\s*=/i, "").replace(/(\d)\s*x/gi, "$1*x").replace(/\)\s*x/gi, ")*x").replace(/x\s*\(/gi, "x*(").replace(/x/gi, `(0${x < 0 ? "-" : "+"}${Math.abs(x).toFixed(6)})`);
    return Tools.evaluate(src);
  }
  function graph(body) {
    const rule = el("input", "d-search"); rule.value = "y = 2x + 1"; rule.setAttribute("aria-label", "Equation");
    const data = el("textarea", "d-data"); data.placeholder = "Points from a results table, one pair per line: 1, 3"; data.setAttribute("aria-label", "Points");
    const pic = sv(null, "svg", { class: "plot", viewBox: "0 0 300 300" }), note = el("p", "d-note", "");
    let span = 10;
    function draw() {
      pic.textContent = "";
      const pts = data.value.split("\n").map((l) => l.split(/[,\s]+/).filter(Boolean).map(Number)).filter((p) => p.length === 2 && p.every(Number.isFinite));
      const most = Math.max(span, ...pts.map((p) => Math.max(Math.abs(p[0]), Math.abs(p[1]))));
      const X = (x) => 150 + x / most * 140, Y = (y) => 150 - y / most * 140, gap = Math.max(1, Math.round(most / 10));
      for (let v = -Math.floor(most / gap) * gap; v <= most; v += gap) {
        sv(pic, "line", { class: "g-grid", x1: X(v), y1: 10, x2: X(v), y2: 290 }); sv(pic, "line", { class: "g-grid", x1: 10, y1: Y(v), x2: 290, y2: Y(v) });
        if (v && (v / gap) % 2 === 0) { sv(pic, "text", { class: "g-num mid", x: X(v), y: 162 }, v); sv(pic, "text", { class: "g-num", x: 154, y: Y(v) + 3 }, v); }
      }
      sv(pic, "line", { class: "g-axis", x1: 10, y1: 150, x2: 290, y2: 150 }); sv(pic, "line", { class: "g-axis", x1: 150, y1: 10, x2: 150, y2: 290 });
      note.textContent = "";
      if (rule.value.trim()) {
        let d = "", pen = false, any = false;
        for (let i = 0; i <= 200; i++) {
          const x = -most + i * most / 100;
          let y = null; try { y = value(rule.value, x); } catch (e) { y = null; }
          if (y === null || Math.abs(y) > most) { pen = false; continue; }
          d += `${pen ? "L" : "M"}${X(x).toFixed(1)} ${Y(y).toFixed(1)}`; pen = any = true;
        }
        if (any) sv(pic, "path", { class: "g-curve", d }); else note.textContent = "Check the equation. Try y = 3x - 2 or y = x² - 4.";
      }
      pts.forEach((p) => sv(pic, "circle", { class: "g-dot", cx: X(p[0]), cy: Y(p[1]), r: 3.5 }));
    }
    const zoom = el("div", "d-tabs");
    [["Zoom in", 0.5], ["Zoom out", 2]].forEach(([t, k]) => { const b = el("button", "", t); b.addEventListener("click", () => { span = Math.max(5, Math.min(160, span * k)); draw(); }); zoom.appendChild(b); });
    rule.addEventListener("input", draw); data.addEventListener("input", draw);
    body.append(rule, pic, zoom, data, note); draw();
  }

  /* ---------------------------------------------------------------- things to move */
  const EXPLORERS = [
    { match: /pythag|right.angled|hypotenuse/i, title: "Pythagoras: drag the sliders", sliders: [["Height", 1, 8, 3], ["Base", 1, 8, 4]], draw(s, [a, b], say) {
      const u = 11, ox = 110, oy = 170;
      sv(s, "rect", { class: "sq one", x: ox - a * u, y: oy - a * u, width: a * u, height: a * u });
      sv(s, "rect", { class: "sq two", x: ox, y: oy, width: b * u, height: b * u });
      sv(s, "polygon", { class: "sq three", points: [[ox, oy - a * u], [ox + b * u, oy], [ox + b * u + a * u, oy - b * u], [ox + a * u, oy - a * u - b * u]].join(" ") });
      sv(s, "polygon", { class: "tri", points: `${ox},${oy} ${ox},${oy - a * u} ${ox + b * u},${oy}` });
      say(`${a}² + ${b}² = ${a * a + b * b}, so the longest side is √${a * a + b * b} = ${+Math.hypot(a, b).toFixed(2)}`);
    } },
    { match: /angle|triangle|polygon/i, title: "Angles in a triangle", sliders: [["First angle", 20, 120, 60], ["Second angle", 20, 120, 70]], draw(s, [a, b], say) {
      const B = Math.min(b, 170 - a), c = 180 - a - B, base = 200, x0 = 40, y0 = 200;
      const t = Math.tan(a * Math.PI / 180), v = Math.tan(B * Math.PI / 180);
      const x = a === 90 ? 0 : B === 90 ? base : base * v / (t + v), y = a === 90 ? base * v : x * t;
      const k = Math.min(1, 170 / y);
      sv(s, "polygon", { class: "tri", points: `${x0},${y0} ${x0 + base * k},${y0} ${x0 + x * k},${y0 - y * k}` });
      say(`${a}° + ${B}° + ${c}° = 180°`);
    } },
    { match: /circle|circumference|radius|diameter/i, title: "Circles: drag the radius", sliders: [["Radius (cm)", 1, 10, 4]], draw(s, [r], say) {
      sv(s, "circle", { class: "tri", cx: 150, cy: 110, r: r * 10 }); sv(s, "line", { class: "g-curve", x1: 150, y1: 110, x2: 150 + r * 10, y2: 110 });
      say(`Circumference 2 × π × ${r} = ${(2 * Math.PI * r).toFixed(1)} cm · Area π × ${r}² = ${(Math.PI * r * r).toFixed(1)} cm²`);
    } },
    { match: /fraction|percent|ratio|proportion/i, title: "Parts of a whole", sliders: [["Parts shaded", 0, 12, 3], ["Parts in all", 1, 12, 4]], draw(s, [n, d], say) {
      const top = Math.min(n, d);
      for (let i = 0; i < d; i++) sv(s, "rect", { class: i < top ? "sq one" : "tri", x: 20 + i * 260 / d, y: 80, width: 260 / d - 2, height: 60 });
      say(`${top}/${d} = ${+(top / d).toFixed(3)} = ${+(100 * top / d).toFixed(1)}%`);
    } },
  ];
  const explorer = () => (subject === "MATH" ? EXPLORERS.find((x) => x.match.test(topic)) : null);
  function explore(body) {
    const x = explorer(); if (!x) return;
    const pic = sv(null, "svg", { class: "plot", viewBox: "0 0 300 260" }), note = el("p", "d-sum", "");
    const inputs = x.sliders.map(([label, min, max, start]) => {
      const row = el("label", "d-slide", label), i = el("input"); i.type = "range"; i.min = min; i.max = max; i.value = start;
      i.setAttribute("aria-label", label); i.addEventListener("input", draw); row.appendChild(i); body.appendChild(row); return i;
    });
    function draw() { pic.textContent = ""; x.draw(pic, inputs.map((i) => Number(i.value)), (t) => { note.textContent = t; }); }
    body.append(pic, note); draw();
  }

  let quickUrl = "", quickOn = false, zoom = 100;
  function zoomTo(n) {
    zoom = Math.min(300, Math.max(100, n));
    const img = $("drawerBody").querySelector(".d-quick");
    if (img) img.style.width = zoom + "%";
  }
  function quick(body) {
    const img = el("img", "d-quick"); img.src = quickUrl; img.alt = "A one-page summary of this topic";
    img.addEventListener("click", () => zoomTo(zoom === 100 ? 180 : 100));   // a tap zooms in to read the small print
    body.append(img); zoomTo(100);
  }

  /* the panel's place and size (0.41.0), remembered on this computer */
  const panel = { float: false, w: 0, x: 0, y: 0, fw: 420, fh: 520 };
  let full = false;
  try { Object.assign(panel, JSON.parse(localStorage.getItem("camjr.panel") || "{}")); } catch (e) { /* first time */ }
  const keep = () => { try { localStorage.setItem("camjr.panel", JSON.stringify(panel)); } catch (e) { /* not kept */ } };
  const between = (n, low, high) => Math.max(low, Math.min(n, Math.max(low, high)));
  function seat() {
    const d = $("drawer"), shell = $("shell");
    d.classList.toggle("float", !!open && panel.float && !full); d.classList.toggle("full", !!open && full);
    d.style.left = d.style.top = d.style.right = d.style.bottom = d.style.width = d.style.height = "";
    shell.style.paddingRight = "";
    $("dFull").setAttribute("aria-pressed", String(full));
    const name = panel.float ? "Put it back beside your work" : "Float it (or drag the title)";
    $("dFloat").title = name; $("dFloat").setAttribute("aria-label", name); $("dFloat").setAttribute("aria-pressed", String(panel.float));
    if (!open) return;
    const top = $("scroll").parentElement.offsetTop + 4, room = shell.clientWidth;   // under the tools, which stay in reach
    if (full) { Object.assign(d.style, { left: "8px", right: "8px", top: top + "px", width: "auto" }); return; }
    if (panel.float) {
      const w = between(panel.fw, 280, innerWidth - 16), h = between(panel.fh, 220, innerHeight - 16);
      Object.assign(d.style, { width: w + "px", height: h + "px", left: between(panel.x, 8, innerWidth - w - 8) + "px",
        top: between(panel.y, 8, innerHeight - h - 8) + "px", right: "auto", bottom: "auto" });
      return;
    }
    const usual = open === "quick" ? 440 : open === "science" ? 520 : 340, beside = room >= 740;
    // as it opens it leaves the work plenty of room; dragged by hand it may take more
    const w = panel.w ? between(panel.w, 280, beside ? room - 300 : room - 16) : between(usual, 280, beside ? room - 420 : room - 16);
    d.style.top = top + "px"; d.style.width = w + "px";
    if (beside) shell.style.paddingRight = w + 16 + "px";                // the work moves over; nothing is hidden
  }
  function drag(handle, start) {
    handle.addEventListener("pointerdown", (e) => {
      if (e.button || e.target.closest("button") || full) return;
      const move = start(e, $("drawer").getBoundingClientRect());
      if (!move) return;
      e.preventDefault(); handle.setPointerCapture(e.pointerId);
      const to = (ev) => { move(ev.clientX - e.clientX, ev.clientY - e.clientY); seat(); };
      const done = () => { handle.removeEventListener("pointermove", to); handle.removeEventListener("pointerup", done); handle.removeEventListener("pointercancel", done); keep(); };
      handle.addEventListener("pointermove", to); handle.addEventListener("pointerup", done); handle.addEventListener("pointercancel", done);
    });
  }
  function panelSetUp() {
    const floatFrom = (r) => Object.assign(panel, { float: true, x: r.left, y: r.top, fw: r.width, fh: r.height });
    drag($("drawerTop"), (e, r) => {
      let from = null;
      return (dx, dy) => {
        if (!panel.float) { if (Math.abs(dx) + Math.abs(dy) < 8) return; floatFrom(r); }
        from = from || { x: panel.x, y: panel.y };
        panel.x = from.x + dx; panel.y = from.y + dy;
      };
    });
    drag($("dEdge"), (e, r) => (dx) => { panel.w = r.width - dx; });
    drag($("dCorner"), (e, r) => (dx, dy) => { panel.fw = r.width + dx; panel.fh = r.height + dy; panel.x = r.left; panel.y = r.top; });
    $("dFloat").addEventListener("click", () => {
      const r = $("drawer").getBoundingClientRect();
      full = false;
      if (panel.float) panel.float = false;
      else floatFrom({ left: r.left - 40, top: r.top + 20, width: Math.max(360, r.width), height: Math.min(560, r.height) });
      keep(); seat();
    });
    $("dFull").addEventListener("click", () => { full = !full; seat(); });
    $("dIn").addEventListener("click", () => zoomTo(zoom + 40));
    $("dOut").addEventListener("click", () => zoomTo(zoom - 40));
    new ResizeObserver(() => requestAnimationFrame(() => { if (open) seat(); })).observe($("shell"));
  }
  const DRAWERS = { quick: ["Quick reference", quick], terms: ["Literary terms", terms], science: ["Science reference", science], graph: ["Graph plotter", graph], explore: ["Move it and see", explore] };
  function show(name) {
    open = open === name ? "" : name;
    const d = $("drawer"), body = $("drawerBody");
    d.hidden = !open; body.textContent = ""; full = false;
    document.querySelectorAll("[data-drawer]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.drawer === open)));
    $("dIn").hidden = $("dOut").hidden = open !== "quick";
    if (!open) { seat(); return; }
    const [title, draw] = DRAWERS[open];
    $("drawerTitle").textContent = open === "explore" ? explorer().title : title;
    draw(body);
    seat();
  }

  /* ---------------------------------------------------------------- the level on this topic: 5 dots (0.31.0) */
  // the highest step shown without help; the last two kinds of thinking share the fifth dot
  const LEVEL = { remember: 1, understand: 2, apply: 3, analyse: 4, evaluate: 5, create: 5 };
  const level = (steps) => Object.keys(steps || {}).reduce((n, k) => (steps[k].shown ? Math.max(n, LEVEL[k] || 0) : n), 0);
  function dots(box, steps) {
    box.hidden = !steps;
    if (!steps) return;
    const n = level(steps);
    box.textContent = "";
    box.appendChild(el("span", "", "Level"));
    for (let i = 1; i <= 5; i++) box.appendChild(el("i", i <= n ? "on" : ""));
    box.setAttribute("aria-label", `Level ${n} of 5 on this topic`);
    box.title = n ? `Level ${n} of 5 on this topic` : "No level on this topic yet";
  }

  /* which tools are on show: the app sends the list chosen in Settings */
  function tools(d) {
    const draws = subject === "MATH" || subject === "SCI";
    const have = new Set(d.tools || ["pen", "high", "type", "erase", "table", "keys", "explore"].concat(
      draws ? ["move", "ruler", "compass", "protractor", "line", "arrow", "point", "angle", "tri", "rtri", "rect", "polygon", "circle", "paper", "exam", "graph"] : [],
      subject === "ENG" ? ["terms"] : [], subject === "SCI" ? ["science"] : [], d.maths ? ["calc"] : [], ["quick"]));
    quickOn = !!d.quick;
    document.querySelectorAll("[data-tool]").forEach((b) => { b.hidden = !have.has(b.dataset.tool); });
    let drawing = false;
    document.querySelectorAll("[data-geo]").forEach((b) => { b.hidden = !have.has(b.dataset.geo); drawing = drawing || have.has(b.dataset.geo); });
    $("papers").hidden = !have.has("paper"); $("exam").hidden = !have.has("exam");
    $("addTable").hidden = !have.has("table");
    document.querySelectorAll("[data-drawer]").forEach((b) => { const k = b.dataset.drawer; b.hidden = !have.has(k) || (k === "explore" && !explorer()) || (k === "quick" && !(quickOn && quickUrl)); });
    // one rail holds every tool (0.32.4). With nothing to write or draw with, Undo, Redo, Convert and Clear have
    // nothing to do either; the helps stay. 0.38.0: what is not used every lesson sits behind More tools.
    const writes = [...document.querySelectorAll("[data-tool], [data-geo], #addTable")].some((b) => !b.hidden);
    ["convert", "undo", "redo", "clear"].forEach((id) => { $(id).hidden = !writes; });
    const extras = [...$("moreTools").children].some((b) => !b.hidden);
    $("moreBtn").hidden = !extras;
    if (!extras) { $("moreTools").hidden = true; $("moreBtn").setAttribute("aria-expanded", "false"); }
    $("geoTools").hidden = !(writes || extras);
    if (!drawing) Geometry.release();
    if (open === "quick" && !(quickOn && quickUrl)) show("quick");
    $("symbolsBtn").hidden = !have.has("keys");
    if (!have.has("keys")) $("symbols").hidden = true;
    $("calcBtn").hidden = !have.has("calc");
    if (!have.has("calc")) $("calc").hidden = true;
  }
  function set(d) {
    const nextSubject = d.subject || "", nextTopic = d.title || "";
    if (nextSubject !== subject || nextTopic !== topic) { if (open) show(open); }
    subject = nextSubject; topic = nextTopic;
    tools(d);
    dots($("level"), d.levels || null);
  }
  function init(h) {
    hooks = h;
    document.querySelectorAll("[data-drawer]").forEach((b) => b.addEventListener("click", () => show(b.dataset.drawer)));
    $("drawerClose").addEventListener("click", () => show(open));
    panelSetUp();
  }
  function setQuick(url) { quickUrl = url || ""; document.querySelectorAll('[data-drawer="quick"]').forEach((b) => { b.hidden = !(quickOn && quickUrl); }); }
  return { init, set, setQuick, level, value, place, TERMS, SYMBOLS, NAMES };
})();
