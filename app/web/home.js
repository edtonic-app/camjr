/* Home (0.64.0): Today's pick and the calendar of the learner's own school tests.
   The tests are kept on this computer (app/core/school_tests.py). The pick is worked out here from the topic list the
   app already has: the topic that most needs a look first, inside the test's units when a test is coming. */
const Home = (() => {
  const e = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const NAMES = { MATH: "Maths", ENG: "English", SCI: "Science" };
  const REMIND = [["before", "Day before"], ["morning", "Morning of"], ["both", "Both"], ["none", "None"]];
  const joinNames = (codes) => { const n = codes.map((c) => NAMES[c]); return n.length < 2 ? n.join("") : n.slice(0, -1).join(", ") + " and " + n[n.length - 1]; };
  const WEEK = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
  const RANK = { again: 0, working: 2, begun: 3, new: 4 };      // lower is looked at first; the rest come last
  const MAXT = 6;
  let tests = [], rows = [], strands = [], pickAt = 0;
  let view = null, sel = null, draft = null;                    // month on show, the day chosen, the test being typed

  const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const today = () => { const d = new Date(); d.setHours(0, 0, 0, 0); return d; };
  const fromIso = (s) => { const [y, m, d] = s.split("-").map(Number); return new Date(y, m - 1, d); };
  const daysTo = (s) => Math.round((fromIso(s) - today()) / 86400000);
  const pretty = (s) => fromIso(s).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" });
  const repaint = () => { if (S.active === "today" && S.today) put(renderToday(S.today, S.over)); };

  async function load() {
    const [t, m] = await Promise.all([api("school_tests"), api("curriculum_map")]);
    tests = Array.isArray(t) ? t : [];
    rows = m ? m.rows : [];
    strands = m ? m.strands : [];
    if (!view) { const n = today(); view = { y: n.getFullYear(), m: n.getMonth() }; }
  }
  const save = async (items) => { const got = await api("save_school_tests", { items }); if (got) tests = got; };

  // ------------------------------------------------------------------ Today's pick
  function candidates(o) {
    const soon = tests[0] || null;
    let pool = rows.filter((r) => r.state !== "strong");
    if (soon) pool = pool.filter((r) => soon.subjects.includes(r.subject_code) && (!(soon.units[r.subject_code] || []).length || soon.units[r.subject_code].includes(r.strand)));
    const rank = (r) => (r.state in RANK ? RANK[r.state] : 5);
    const topics = pool.slice().sort((a, b) => rank(a) - rank(b) || a.lo_id - b.lo_id).slice(0, 6);
    const why = (r) => (soon ? `For your ${NAMES[r.subject_code]} test. ` : "") + (r.state === "again" ? "It is time to check this again." : r.state === "new" ? "You have not tried this yet." : "A topic that needs another look.");
    const list = topics.map((r) => ({ kind: r.state === "again" ? "Check again" : "Study", title: r.title, why: why(r), start: { subject: r.subject_code, lo_id: r.lo_id, session_type: r.state === "again" ? "retrieval" : "tutoring" } }));
    if (o && o.mistakes) list.splice(Math.min(1, list.length), 0, { kind: "Power Up", title: "Crack a mistake", why: (soon ? `For your ${joinNames(soon.subjects)} test. ` : "") + "A mix-up to crack next.", nav: "practice" });
    return list;
  }
  function pickHtml(o) {
    const list = candidates(o);
    if (!list.length) return "";
    const c = list[pickAt % list.length];
    const go = c.nav ? `<button class="btn lg" data-nav="${c.nav}">Open Power Up</button>` : `<button class="btn lg" data-start="${esc(JSON.stringify(c.start))}">Start</button>`;
    return `<article class="card gap-bottom hm-pick"><div class="eyebrow">Today's pick</div>
      <div class="hm-pick-row"><div class="grow"><span class="chip hm-kind">${e(c.kind)}</span><h2>${e(c.title)}</h2><p>${e(c.why)}</p></div>
      <div class="hm-pick-go">${go}${list.length > 1 ? `<button class="link-btn" data-home="swap">Swap</button>` : ""}</div></div></article>`;
  }

  // ------------------------------------------------------------------ reminders
  function reminderHtml() {
    const out = [];
    for (const t of tests) {
      const n = daysTo(t.date), name = joinNames(t.subjects);
      if (n === 1 && (t.remind === "before" || t.remind === "both")) out.push(`Reminder: your ${name} test is tomorrow.`);
      if (n === 0 && (t.remind === "morning" || t.remind === "both")) out.push(`Your ${name} test is today.`);
    }
    return out.map((m) => `<div class="card notice gap-bottom" role="status"><b>${e(m)}</b></div>`).join("");
  }

  // ------------------------------------------------------------------ calendar
  const unitLine = (t) => t.subjects.map((c) => { const u = t.units[c] || []; return (t.subjects.length > 1 ? NAMES[c] + ": " : "") + (u.length ? u.join(", ") : "units not chosen"); }).join(" · ");
  const unitsOf = (code) => strands.filter((s) => s.subject_code === code).map((s) => s.name);
  const testOn = (day) => tests.find((t) => t.date === day);
  function gridHtml() {
    const first = new Date(view.y, view.m, 1), lead = (first.getDay() + 6) % 7, n = new Date(view.y, view.m + 1, 0).getDate();
    const now = today(), cells = [];
    for (let i = 0; i < lead; i++) cells.push(`<span class="cal-gap"></span>`);
    for (let d = 1; d <= n; d++) {
      const day = iso(new Date(view.y, view.m, d)), past = fromIso(day) < now, has = testOn(day);
      cells.push(`<button type="button" class="cal-day${sel === day ? " on" : ""}${has ? " has" : ""}${day === iso(now) ? " today" : ""}" data-home="day" data-v="${day}" ${past ? "disabled" : ""}` +
        ` aria-label="${e(fromIso(day).toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long" }))}${has ? ", has a test" : ""}"><span>${d}</span><i>${has ? "●" : ""}</i></button>`);
    }
    return cells.join("");
  }
  const chip = (act, v, label, on) => `<button type="button" class="qp-pick" data-home="${act}" data-v="${e(v)}" aria-pressed="${on}">${e(label)}</button>`;
  function panelHtml() {
    if (sel && draft) {
      const mine = !!testOn(sel), full = !mine && tests.length >= MAXT, none = !draft.subjects.length;
      const unitBlocks = draft.subjects.map((c) => { const got = draft.units[c] || [];
        return `<div class="widget-label">${e(NAMES[c])} units</div><div class="cal-chips">${unitsOf(c).map((u) => chip("unit", c + "|" + u, u, got.includes(u))).join("")}${chip("unit", c + "|", "Not sure", !got.length)}</div>`; }).join("");
      return `<div class="cal-panel"><strong>${e(pretty(sel))}${mine ? " · your test" : " · add a test"}</strong>
        <div class="widget-label">Subjects · pick one or more</div><div class="cal-chips">${Object.entries(NAMES).map(([c, n]) => chip("subject", c, n, draft.subjects.includes(c))).join("")}</div>
        ${unitBlocks}
        <div class="widget-label">Remind me</div><div class="cal-chips">${REMIND.map(([v, l]) => chip("remind", v, l, draft.remind === v)).join("")}</div>
        ${full ? `<p class="subtle">You can add up to ${MAXT} tests. Remove one first.</p>` : none ? `<p class="subtle">Pick at least one subject.</p>` : ""}
        <div class="cal-row"><button class="btn" data-home="save" ${full || none ? "disabled" : ""}>Save</button><button class="link-btn" data-home="cancel">Cancel</button>${mine ? `<button class="link-btn" data-home="remove">Remove</button>` : ""}</div></div>`;
    }
    return `<div class="cal-panel"><div class="widget-label">Coming up</div>${tests.length ? tests.map((t) => `<button type="button" class="cal-up" data-home="open" data-v="${t.date}"><b>${e(pretty(t.date))} · ${e(joinNames(t.subjects))} test</b>` +
      `<span class="subtle">${e(unitLine(t))}</span></button>`).join("") : `<p class="subtle">No tests yet. Tap a day to add one.</p>`}</div>`;
  }
  function calendarHtml() {
    if (!view) return "";
    const title = new Date(view.y, view.m, 1).toLocaleDateString("en-GB", { month: "long", year: "numeric" });
    return `<aside class="card cal" aria-label="Calendar"><div class="cal-head"><button type="button" class="cal-nav" data-home="prev" aria-label="Previous month">‹</button><h2>${e(title)}</h2>` +
      `<button type="button" class="cal-nav" data-home="next" aria-label="Next month">›</button></div>` +
      `<div class="cal-week">${WEEK.map((w) => `<span>${w}</span>`).join("")}</div><div class="cal-grid">${gridHtml()}</div>` +
      `<p class="subtle cal-note">A dot is a test. Tap a day to add one.</p>${panelHtml()}</aside>`;
  }

  // ------------------------------------------------------------------ clicks
  document.addEventListener("click", async (ev) => {
    const t = ev.target.closest("[data-home]");
    if (!t || S.active !== "today") return;
    const act = t.dataset.home, v = t.dataset.v;
    if (act === "swap") pickAt++;
    else if (act === "prev" || act === "next") { const d = new Date(view.y, view.m + (act === "next" ? 1 : -1), 1); view = { y: d.getFullYear(), m: d.getMonth() }; }
    else if (act === "day" || act === "open") {
      const mine = testOn(v);
      if (act === "open") { const d = fromIso(v); view = { y: d.getFullYear(), m: d.getMonth() }; }
      sel = v; draft = mine ? JSON.parse(JSON.stringify(mine)) : { date: v, subjects: ["MATH"], units: { MATH: [] }, remind: "before" };
    } else if (act === "subject") {
      const on = draft.subjects.includes(v), subjects = Object.keys(NAMES).filter((c) => (c === v ? !on : draft.subjects.includes(c)));
      const units = {}; subjects.forEach((c) => { units[c] = draft.units[c] || []; });
      draft = { ...draft, subjects, units };
    }
    else if (act === "unit") {
      const i = v.indexOf("|"), c = v.slice(0, i), u = v.slice(i + 1), got = draft.units[c] || [];
      draft = { ...draft, units: { ...draft.units, [c]: !u ? [] : got.includes(u) ? got.filter((x) => x !== u) : got.concat([u]) } };
    }
    else if (act === "remind") draft = { ...draft, remind: v };
    else if (act === "cancel") { sel = null; draft = null; }
    else if (act === "save") { await save(tests.filter((x) => x.date !== draft.date).concat([draft])); sel = null; draft = null; pickAt = 0; }
    else if (act === "remove") { await save(tests.filter((x) => x.date !== sel)); sel = null; draft = null; pickAt = 0; }
    repaint();
  });

  return { load, pickHtml, reminderHtml, calendarHtml };
})();
