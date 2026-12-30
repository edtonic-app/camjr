/* A JavaScript copy of app/premium/notebook.py (reads a tutor reply into what the lesson screen shows).
   Same rules, same names. Pure functions, no screens. Checked against the Python version in tests/study_web_parity.py. */
"use strict";
const Notebook = (() => {
  const REPORT = /<session_report>.*?(<\/session_report>|$)/gis;
  const SAY = /<say>(.*?)(?:<\/say>|(?=<notebook)|(?=<state>)|$)/is;
  const SAY_G = new RegExp(SAY.source, "gis");
  const BOARD = /<notebook([^>]*)>(.*?)(?:<\/notebook>|(?=<state>)|(?=<say>)|$)/is;
  const BOARD_G = new RegExp(BOARD.source, "gis");
  const STATE = /<state>\s*(\w+)\s*(?:<\/state>)?/i;
  const STATE_G = new RegExp(STATE.source, "gi");
  const SVG = /<svg\b.*?<\/svg>/gis;
  const LEARNED_G = /<learned([^>]*)>(.*?)(?:<\/learned>|(?=<)|$)/gis;
  const HEARD = /<heard>\s*(\w*)\s*(?:<\/heard>)?/i;
  const HEARD_G = new RegExp(HEARD.source, "gi");
  const POWERUP = /<\/?powerup\b[^>]*>/gi;
  const CONTROL = /<\/?\s*[|｜]+\s*DSML\s*[|｜]+[^<>\n]*>?|<｜[^<>\n]{0,60}｜>/gi;
  const SAME_WORDS = 0.6;
  const ACTIONS = ["new", "next", "add", "keep"];
  const STATES = ["open", "solved", "shown", "finished"];
  const HEARD_WORDS = ["attempt", "other", "right", "wrong"];
  const TALK = /^(now\b|let'?s\b|let us\b|next,|great\b|well done\b|good (job|work)\b|okay\b|ok,|alright\b|first, let)/i;
  const MARKS_SRC = "\\s*\\[\\s*\\d+\\s*marks?\\s*\\]";
  const MARKS_G = new RegExp(MARKS_SRC, "gi");
  const MARKS_END = new RegExp(MARKS_SRC + "$", "i");
  const PAGE_LINE = /^(#|\?|\d+[.)]\s|=|\||\( ?\)|\[|<)/;
  const LOOSE_SPEECH_WORDS = 90;

  const HINT = "Give me a hint.", DUNNO = "I don't know this.", WRONG = "Something is wrong with this question.";
  const COMMANDS = ["END SESSION", "Next, please.", "Give me a different question.", HINT, DUNNO, WRONG];

  const plain = (s) => {
    s = s.replace(/(?<!\w)\*\*(?!\s)([^*]+?)\*\*(?!\w)/g, "$1");
    s = s.replace(/(?<![\w*])\*(?=["'\u201cA-Za-z])([^*\n]+?)(?<!\s)\*(?![\w*])/g, "$1");
    return s.replace(/`/g, "").trim();
  };

  function blocks(text) {
    const drawings = [];
    const out = [];
    let passage = null;
    const keep = (m) => { drawings.push(m); return `\n\u0000${drawings.length - 1}\n`; };
    for (const raw of (text || "").replace(SVG, keep).split("\n")) {
      const line = raw.trim();
      if (passage !== null) {
        if (line.toLowerCase().startsWith("[/passage")) { out.push({ type: "passage", lines: passage }); passage = null; }
        else if (line) passage.push(plain(line.replace(/^\d{1,3}\s*[|:.)]?\s+/, "")));
        continue;
      }
      if (!line || line.startsWith("```") || /^-{3,}$/.test(line)) continue;
      if (line.toLowerCase().startsWith("[passage")) passage = [];
      else if (line.startsWith("\u0000")) out.push({ type: "diagram", svg: drawings[parseInt(line.slice(1), 10)] });
      else if (/^(\*\*)?exam tip\s*:/i.test(line)) { const s = plain(line); out.push({ type: "tip", text: plain(s.slice(s.indexOf(":") + 1)) }); }
      else if (line.startsWith("#")) out.push({ type: "title", text: plain(line.replace(/^#+/, "")) });
      else if (line.startsWith("?")) out.push({ type: "question", text: plain(line.slice(1)) });
      else if (line.startsWith("=")) out.push({ type: "result", text: plain(line.slice(1)) });
      else if (line.startsWith("|") && line.endsWith("|") && (line.split("|").length - 1) >= 3) {
        const cells = line.replace(/^\|+|\|+$/g, "").split("|").map(plain);
        if (cells.every((c) => /^:?-{2,}:?$/.test(c || ""))) continue;
        const last = out[out.length - 1];
        if (last && last.type === "table") last.rows.push(cells); else out.push({ type: "table", rows: [cells] });
      } else if (line.startsWith("( )")) {
        const last = out[out.length - 1];
        if (last && last.type === "choices") last.options.push(plain(line.slice(3))); else out.push({ type: "choices", options: [plain(line.slice(3))] });
      } else if (/^\d{1,2}[.)]\s+/.test(line)) out.push({ type: "step", text: plain(line) });
      else out.push({ type: "text", text: plain(line) });
    }
    if (passage && passage.length) out.push({ type: "passage", lines: passage });
    return out;
  }

  const plainWords = (text) => (text || "")
    .replace(/\b(in|on|into|at) (?:the|your|our|this) notebook\b/gi, (m, g) => (g[0] === g[0].toUpperCase() ? "On" : "on") + " the screen")
    .replace(/\b(?:the|your|our|this) notebook\b/gi, (m) => (m[0] === m[0].toUpperCase() ? "The" : "the") + " screen");

  function tidy(p, cue) {
    let found = p.blocks.filter((b) => !(b.type === "title" && /^activity\s*\d/i.test(b.text)));
    const lead = [];
    while (found.length > 1) {
      const i = found.findIndex((b) => b.type !== "title");
      if (i < 0 || i === found.length - 1 || found[i].type !== "text" || !TALK.test(found[i].text) || found[i].text.endsWith("?")) break;
      lead.push(found.splice(i, 1)[0].text);
    }
    if (!found.some((b) => b.type === "question")) {
      for (let k = found.length - 1; k >= 0; k--) {
        const b = found[k];
        if (b.type === "text" && (b.text.endsWith("?") || MARKS_END.test(b.text))) { b.type = "question"; break; }
      }
    }
    let say = plainWords([p.say.replace(MARKS_G, "").trim(), ...lead].join(" ").trim());
    return { ...p, say, blocks: found };
  }

  const wordsOf = (s) => s.toLowerCase().match(/[\p{L}\p{N}]+/gu) || [];
  function repeats(line, spoken) {
    const words = wordsOf(line), said = new Set(wordsOf(spoken));
    return words.length >= 8 && words.filter((w) => said.has(w)).length >= SAME_WORDS * words.length;
  }
  const isRow = (x) => { const l = x.trim(); return l.length > 2 && l.startsWith("|") && l.endsWith("|") && l.split("|").length - 1 >= 3; };
  function numberSteps(found) {
    let last = null;
    for (const b of found) {
      if (b.type !== "step") { last = null; continue; }
      const m = /^(\d{1,2})([.)]\s+)([\s\S]*)$/.exec(b.text);
      if (!m) continue;
      const n = last === null ? parseInt(m[1], 10) : last + 1;
      b.text = `${n}${m[2]}${m[3]}`; last = n;
    }
    return found;
  }

  function untaggedSpeech(rest) {
    if (rest.toLowerCase().includes("<svg") || rest.toLowerCase().includes("[passage]")) return ["", rest];
    const lines = rest.split("\n").map((l) => l.trim()).filter(Boolean);
    const talk = lines.filter((l) => !PAGE_LINE.test(l));
    const words = talk.reduce((n, l) => n + l.split(/\s+/).filter(Boolean).length, 0);
    if (!talk.length || words > LOOSE_SPEECH_WORDS) return ["", rest];
    return [plain(talk.join(" ")), lines.filter((l) => PAGE_LINE.test(l)).join("\n")];
  }

  function read(content) {
    let text = (content || "").replace(REPORT, "").replace(POWERUP, "").replace(CONTROL, "").trim();
    const h = HEARD.exec(text);
    const heard = h && HEARD_WORDS.includes(h[1].toLowerCase()) ? h[1].toLowerCase() : null;
    text = text.replace(HEARD_G, "").trim();
    const say = SAY.exec(text), board = BOARD.exec(text), st = STATE.exec(text);
    const stateWord = st && STATES.includes(st[1].toLowerCase()) ? st[1].toLowerCase() : null;
    if (say || board) {
      let action = "keep";
      if (board) {
        const m = /action\s*=\s*["']?(\w+)/.exec(board[1]);
        action = m && ACTIONS.includes(m[1].toLowerCase()) ? m[1].toLowerCase() : "next";
      }
      let rest = text.replace(SAY_G, "").replace(BOARD_G, "").replace(STATE_G, "").trim();
      let spoken = say ? say[1] : "", rows = [];
      if (spoken.split("\n").some(isRow)) {                // a table cannot be said: it belongs on the page
        rows = spoken.split("\n").filter(isRow);
        spoken = spoken.split("\n").filter((x) => !isRow(x)).join("\n");
      }
      spoken = plain(spoken);
      if (!spoken) [spoken, rest] = untaggedSpeech(rest);
      // some replies repeat the spoken words outside the tags: that copy must not land on the page
      const bare = (s) => s.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "");
      const heardAlready = bare(spoken);
      rest = rest.split("\n").filter((l) => PAGE_LINE.test(l.trim()) || (!repeats(l, spoken) && (bare(l).length < 20 || !heardAlready.includes(bare(l))))).join("\n");
      const extra = blocks(rest);
      let found = board ? blocks(board[2]) : [];
      while (found.length && found[found.length - 1].type === "text" && repeats(found[found.length - 1].text, spoken)) found.pop();
      if (rows.length && !found.concat(extra).some((b) => b.type === "table")) found = blocks(rows.join("\n")).concat(found);
      if (extra.length && action === "keep") action = "add";
      if (found.length && action === "keep" && rows.length) action = "add";
      return { say: spoken, action, blocks: numberSteps(found.concat(extra)), state: stateWord, heard };
    }
    const m = /^([\s\S]*?)\n\s*-{3,}\s*\n([\s\S]*)$/.exec(text);
    if (m && m[1].trim().length > 0 && m[1].trim().length <= 220 && m[2].trim()) {
      return { say: plain(m[1]), action: "next", blocks: blocks(m[2]), state: stateWord, heard };
    }
    const found = blocks(text);
    return { say: "", action: found.length ? "next" : "keep", blocks: found, state: stateWord, heard };
  }

  function learned(content) {
    const out = [];
    for (const m of (content || "").replace(REPORT, "").matchAll(LEARNED_G)) {
      const text = plain(m[2].split(/\s+/).filter(Boolean).join(" ")).slice(0, 160);
      if (text) out.push({ how: m[1].toLowerCase().includes("shown") ? "shown" : "got", text });
    }
    return out;
  }

  const parse = (content, cue = true) => tidy(read((content || "").replace(LEARNED_G, "")), cue);
  const isAnswer = (text) => !!(text && text.trim()) && !COMMANDS.includes(text) && !text.startsWith("I'm stuck with ") && !text.startsWith("<correction_request");

  function screen(messages) {
    let board = [], say = "", state = "open", finished = false, fresh = 0, turns = 0, page = 0;
    let asked = "", earlier = [], answered = false, tries = 0;
    const wins = new Map();
    for (const m of messages) {
      if (m.role !== "assistant") {
        const text = m.content || "";
        answered = board.length > 0 && isAnswer(text);
        if (answered) { board = board.concat([{ type: "answer", text }]); tries++; }
        continue;
      }
      const p = parse(m.content || "");
      let last = board[board.length - 1];
      if (answered && p.heard === "other" && last && last.type === "answer") {
        board = board.slice(0, -1).concat([{ type: "said", text: last.text }]); answered = false;
      }
      last = board[board.length - 1];
      if (answered && last && last.type === "answer") {
        const verdict = (p.heard === "right" || p.state === "solved") ? true : p.heard === "wrong" ? false : null;
        if (verdict !== null) board = board.slice(0, -1).concat([{ ...last, right: verdict }]);
      }
      let noted = learned(m.content || "");
      if (!p.say && !p.blocks.length && !p.state) continue;
      turns++;
      say = p.say;
      const answering = asked;
      for (const b of p.blocks) if (b.type === "question") asked = b.text;
      if (!answered) noted = [];
      else if (!noted.length && (p.state === "solved" || p.state === "shown") && p.state !== state && answering)
        noted = [{ how: p.state === "solved" ? "got" : "shown", text: answering.slice(0, 160) }];
      answered = false;
      for (const w of noted) { const key = w.text.toLowerCase(); if (!wins.has(key) || w.how === "got") wins.set(key, w); }
      fresh = board.length;
      if (p.blocks.length && p.action !== "keep") {
        if (p.action === "new" || p.action === "next") {
          if (board.length) {
            const q = [...board].reverse().find((b) => b.type === "question");
            const t = board.find((b) => b.text);
            const label = (q && q.text) || (t && t.text) || "Page";
            earlier.push({ page, label: label.slice(0, 90), blocks: board });
          }
          page++;
        }
        if (p.action === "new") board = [];
        else if (p.action === "next") {
          let kept = board.filter((b) => b.type === "passage");
          if (p.blocks.some((b) => b.type === "passage")) kept = [];
          board = kept;
        }
        fresh = board.length;
        board = board.concat(p.blocks);
      }
      state = p.state || "open";
      finished = finished || state === "finished";
      if ((p.action !== "keep" && p.blocks.some((b) => b.type === "question")) || ["solved", "shown", "finished"].includes(state)) tries = 0;
    }
    return { say, board, state, finished, fresh, turns, page, learned: [...wins.values()], earlier, tries };
  }

  const triesAfter = (messages, text) => isAnswer(text) ? screen(messages.concat([{ role: "user", content: text }])).tries : 0;

  return { parse, screen, learned, triesAfter, isAnswer, WRONG };
})();
if (typeof module !== "undefined") module.exports = Notebook;
