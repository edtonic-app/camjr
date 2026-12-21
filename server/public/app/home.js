/* Home (0.64.0): Today's pick. Worked out here from the topic list the app already has: the topic that most needs
   a look first. (0.64.3: the calendar of school tests was taken out.) */
const Home = (() => {
  const e = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const NAMES = { MATH: "Maths", ENG: "English", SCI: "Science" };
  let rows = [], strands = [], pickAt = 0;
  const RANK = { again: 0, working: 2, begun: 3, new: 4 };      // lower is looked at first; the rest come last


  async function load() {
    const m = await api("curriculum_map");
    rows = m ? m.rows : [];
    strands = m ? m.strands : [];
  }

  // ------------------------------------------------------------------ Today's pick
  function candidates(o) {
    let pool = rows.filter((r) => r.state !== "strong");
    const rank = (r) => (r.state in RANK ? RANK[r.state] : 5);
    const topics = pool.slice().sort((a, b) => rank(a) - rank(b) || a.lo_id - b.lo_id).slice(0, 6);
    const why = (r) => (r.state === "again" ? "It is time to check this again." : r.state === "new" ? "You have not tried this yet." : "A topic that needs another look.");
    const list = topics.map((r) => ({ kind: r.state === "again" ? "Check again" : "Study", title: r.title, why: why(r), start: { subject: r.subject_code, lo_id: r.lo_id, session_type: r.state === "again" ? "retrieval" : "tutoring" } }));
    if (o && o.mistakes) list.splice(Math.min(1, list.length), 0, { kind: "Power Up", title: "Crack a mistake", why: "A mix-up to crack next.", nav: "practice" });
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

  document.addEventListener("click", (ev) => {
    const t = ev.target.closest("[data-home=swap]");
    if (!t || S.active !== "today") return;
    pickAt++;
    if (S.today) put(renderToday(S.today, S.over));
  });

  return { load, pickHtml };
})();
