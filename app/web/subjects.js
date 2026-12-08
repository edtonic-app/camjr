/* Subject helps beside the notebook (0.29.0): literary terms for English, reference and key words for Science, a graph
   plotter, things to move for some maths topics, and where the learner stands on the six thinking steps. */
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
  const WORDS = [
    ["Variable", "Something that can change. You change the independent one, measure the dependent one and keep control ones the same."],
    ["Fair test", "Only one variable is changed, so it is clear what caused the result."], ["Hypothesis", "An idea you can test, with a reason."],
    ["Anomaly", "A result that does not fit the pattern."], ["Cell", "The smallest unit of a living thing."], ["Diffusion", "Particles spreading from a higher to a lower concentration."],
    ["Respiration", "Releasing energy from glucose in cells. It is not the same as breathing."], ["Photosynthesis", "Plants make glucose from carbon dioxide and water using light, and give out oxygen."],
    ["Element", "A substance made of one kind of atom."], ["Compound", "Two or more elements chemically joined."], ["Mixture", "Substances together but not chemically joined."],
    ["Force", "A push or pull, measured in newtons (N)."], ["Density", "Mass in each unit of volume."], ["Pressure", "Force on each unit of area."],
    ["Current", "The flow of charge, measured in amperes (A)."], ["Voltage", "The energy given to each unit of charge, measured in volts (V)."],
  ];
  const UNITS = [["speed = distance ÷ time", "m/s"], ["density = mass ÷ volume", "g/cm³ or kg/m³"], ["pressure = force ÷ area", "N/m² (Pa)"], ["moment = force × distance from pivot", "N m"],
    ["length", "metre (m)"], ["mass", "kilogram (kg)"], ["time", "second (s)"], ["force, weight", "newton (N)"], ["energy", "joule (J)"], ["current", "ampere (A)"], ["voltage", "volt (V)"], ["resistance", "ohm (Ω)"], ["temperature", "degree Celsius (°C)"], ["volume", "cm³, m³, litre (l)"]];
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

  let hooks = { insert() {} }, open = "", subject = "", topic = "", levels = null, step = null;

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
  function science(body) {
    const tabs = el("div", "d-tabs"), area = el("div", "d-area");
    const views = {
      "Key words": () => search(area, WORDS, ([w, m]) => { const d = el("div", "word"); d.append(el("strong", "", w), el("p", "", m)); return d; }),
      "Units and formulae": () => UNITS.forEach(([a, b]) => { const d = el("div", "unit"); d.append(el("span", "", a), el("b", "", b)); area.appendChild(d); }),
      "Periodic table": () => {
        const grid = el("div", "ptable"), info = el("p", "d-note", "Tap an element.");
        SYMBOLS.forEach((s, i) => {
          const z = i + 1, [r, c] = place(z), b = el("button", "", s);
          b.style.gridRow = r; b.style.gridColumn = c; b.title = NAMES[i];
          b.addEventListener("click", () => { info.textContent = `${NAMES[i]} (${s}) · atomic number ${z}${z >= 57 && z <= 71 || z >= 89 && z <= 103 ? "" : ` · group ${c}, period ${r}`}`; });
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

  const DRAWERS = { terms: ["Literary terms", terms], science: ["Science reference", science], graph: ["Graph plotter", graph], explore: ["Move it and see", explore] };
  function show(name) {
    open = open === name ? "" : name;
    const d = $("drawer"), body = $("drawerBody");
    d.hidden = !open; body.textContent = "";
    document.querySelectorAll("[data-drawer]").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.drawer === open)));
    if (!open) return;
    const [title, draw] = DRAWERS[open];
    $("drawerTitle").textContent = open === "explore" ? explorer().title : title;
    d.style.top = $("scroll").parentElement.offsetTop + 4 + "px";   // under the tools, which stay in reach
    draw(body);
  }

  /* ---------------------------------------------------------------- where you are */
  const STEPS = [["remember", "Remember", "Recall the facts and words."], ["understand", "Understand", "Explain it in your own words."], ["apply", "Apply", "Use it on a new problem."],
    ["analyse", "Analyse", "Break a problem into parts and see how they connect."], ["evaluate", "Evaluate", "Judge a method or an answer and say why."], ["create", "Create", "Make something new with it."]];
  function ladder() {
    const row = $("steps");
    row.hidden = !levels;
    if (!levels) return;
    row.textContent = "";
    row.appendChild(el("span", "s-head", "Where you are"));
    STEPS.forEach(([key, name]) => {
      const v = levels[key], b = el("button", v ? (v.shown ? "got" : "tried") : "", name);
      b.setAttribute("aria-pressed", String(step === key));
      b.addEventListener("click", () => { step = step === key ? null : key; ladder(); });
      row.appendChild(b);
    });
    const chosen = STEPS.find((s) => s[0] === step);
    const v = chosen && levels[chosen[0]];
    row.appendChild(el("span", "s-note", chosen ? `${chosen[2]} ${v ? (v.shown ? "You have shown this on your own before." : "You have tried this.") : "Nothing recorded yet."}` : "Tap a step to see what it asks of you."));
  }

  function set(d) {
    const nextSubject = d.subject || "", nextTopic = d.title || "";
    if (nextSubject !== subject || nextTopic !== topic) { if (open) show(open); step = null; }
    subject = nextSubject; topic = nextTopic; levels = d.levels || null;
    const draws = subject === "MATH" || subject === "SCI";
    $("geoTools").hidden = !draws;
    if (!draws) Geometry.release();
    const want = { terms: subject === "ENG", science: subject === "SCI", graph: draws, explore: !!explorer() };
    document.querySelectorAll("[data-drawer]").forEach((b) => { b.hidden = !want[b.dataset.drawer]; });
    ladder();
  }
  function init(h) {
    hooks = h;
    document.querySelectorAll("[data-drawer]").forEach((b) => b.addEventListener("click", () => show(b.dataset.drawer)));
    $("drawerClose").addEventListener("click", () => show(open));
  }
  return { init, set, value, place, TERMS, SYMBOLS, NAMES };
})();
