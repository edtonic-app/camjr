// Shared pieces and task pages (owner, 29 Dec 2026). A rule used by two or more tasks is a "piece", ticked only for
// the tasks whose result it changes; every task has its own page. Studio owns all the wording. Until everything a task
// needs is published, that task is built as before.

/** In the plan's order (1-34). The first 13 are built by this server; the rest by Studio. */
export const TASKS = ['lesson', 'powerup', 'report', 'writer', 'passage', 'reading', 'task', 'solver', 'judge', 'marker',
  'essay', 'filer', 'game', 'copy_paper', 'copy_scheme', 'copy_chapter', 'copy_insert', 'draft_questions', 'match_items',
  'examiner_report', 'exam_style', 'lesson_notes', 'check_notes', 'mind_map', 'picture_words', 'quick_ref',
  'check_sheet', 'tag_questions', 'hunter_answers', 'hunter_marker', 'villain_traps', 'villain_cards', 'villain_games',
  'maths_test'];
const n = (...list) => list.map((i) => TASKS[i - 1]);
const span = (a, b) => Array.from({ length: b - a + 1 }, (_, i) => a + i);
const CHAT = n(1, 2);

/** The order here is the order in the joined prompt, so tasks that share pieces start the same way. */
export const PIECES = {
  age: { tasks: n(1, 2, 4, 5, 6, 7, 8, 10, 11, 12, 13, 18, 22, 23, 24, 25, 26, 27, 29, 31, 32, 33) },
  csafe: { tasks: CHAT, locked: CHAT },
  safe: { tasks: n(1, 2, 4, 5, 6, 7, 10, 11, 13, 18, 22, 24, 25, 26, 27, 29, 32) },
  british: { tasks: n(...span(1, 7), ...span(10, 13), 18, 21, 22, 24, 25, 26, 29, 31, 32) },
  maths_write: { tasks: n(1, 2, 4, 8, 10, 13, 18, 22, 24, 29, 32) },
  science: { tasks: n(1, 2, 4, 8, 10, 13, 18, 22, 24, 29, 32) },
  maths_copy: { tasks: n(14, 15, 16, 17, 34) },
  copying: { tasks: n(14, 15, 16, 17) },
  json: { tasks: n(...span(4, 20), 23, 24, ...span(27, 34)) },
  original: { tasks: n(4, 5, 6, 7, 18) },
  check: { tasks: n(1, 2, 4, 6, 13, 18, 22, 23, 29, 32) },
  exam: { tasks: n(4, 6, 7, 18) },
  marking: { tasks: n(10, 11), locked: n(10, 11) },
  data: { tasks: n(1, 2, 3, ...span(10, 12), ...span(14, 24), ...span(26, 33)) },
  source: { tasks: n(24, 26) },
  voice: { tasks: CHAT },
  reply: { tasks: CHAT, locked: CHAT },
  marks: { tasks: CHAT, locked: CHAT },
  miss: { tasks: CHAT },
  screen: { tasks: CHAT, locked: CHAT },
  notes: { tasks: CHAT },
  buttons: { tasks: CHAT },
  english: { tasks: CHAT },
};
PIECES.data.locked = PIECES.data.tasks;

export const PIECE_PARTS = Object.keys(PIECES).map((k) => `piece_${k}`);
export const PAGE_PARTS = TASKS.map((k) => `page_${k}`);

/** The boxes each publish holds. */
const BUTTONS = ['one_new', 'one_hint', 'one_dunno', 'one_wrong', 'one_stuck'];
const PAGE_BOXES = { lesson: ['text', 'finish_line', 'additions_head'],
  powerup: ['text', 'power_used', 'power_back', 'power_cracked'],
  ...Object.fromEntries(['writer', 'passage', 'reading', 'task', 'solver', 'judge', 'marker', 'essay', 'filer'].map((k) => [k, ['who', 'job']])),
  game: ['who'] };
const boxesOf = (part) => (part === 'piece_buttons' ? BUTTONS
  : part.startsWith('piece_') ? ['text'] : PAGE_BOXES[part.slice(5)] || ['text']);

// what the app reads from a reply or a report
const MUST = {
  'piece_screen.text': ['<say>', '</say>', '<notebook action=', '</notebook>', '<state>', '<heard>', '<learned', '[passage]', '[/passage]'],
  'page_powerup.text': ['<powerup', 'phase=', 'found=', '<heard>'],
  'page_report.text': ['<session_report>', '</session_report>', '{purpose}', '{result}'],
};
const MAX_BOX = 30000;

export const isPart = (part) => PIECE_PARTS.includes(part) || PAGE_PARTS.includes(part);

export function problem(part, body) {
  if (!body || typeof body !== 'object') return 'There is nothing to publish.';
  for (const k of boxesOf(part)) {
    if (typeof body[k] !== 'string' || !body[k].trim()) return `Missing: "${k}".`;
    if (body[k].length > MAX_BOX) return `Too long: "${k}".`;
    const gone = (MUST[`${part}.${k}`] || []).find((x) => !body[k].includes(x));
    if (gone) return `Not published: this has lost ${gone}, which the app needs.`;
  }
  if (!part.startsWith('piece_')) return '';
  if (!Array.isArray(body.tasks) || body.tasks.some((t) => !TASKS.includes(t))) return 'The list of tasks is not right.';
  const lost = (PIECES[part.slice(6)].locked || []).find((t) => !body.tasks.includes(t));
  return lost ? `This piece cannot be taken off the task "${lost}".` : '';
}

export function clean(part, body) {
  const out = Object.fromEntries(boxesOf(part).map((k) => [k, body[k].trim()]));
  if (part.startsWith('piece_')) out.tasks = TASKS.filter((t) => body.tasks.includes(t));
  return out;
}

/** The live body of every published piece and page. */
export async function live(db) {
  try {
    const rows = await db.prepare(`SELECT p.part, p.body FROM instruction_part p
      JOIN (SELECT part, MAX(version) AS v FROM instruction_part GROUP BY part) m ON m.part = p.part AND m.v = p.version
      WHERE p.part LIKE 'piece~_%' ESCAPE '~' OR p.part LIKE 'page~_%' ESCAPE '~'`).all();
    return Object.fromEntries(rows.results.map((r) => [r.part, JSON.parse(r.body)]));
  } catch (e) {
    if (/no such table/i.test(String(e && e.message))) return {};
    throw e;
  }
}

const ticks = (have, id) => (have[`piece_${id}`] ? have[`piece_${id}`].tasks : PIECES[id].tasks);

/** {page, pieces: {id: body}} for a task, or null while anything it needs is unpublished. */
export function assemble(have, task) {
  const page = have[`page_${task}`];
  if (!page) return null;
  const ids = Object.keys(PIECES).filter((id) => ticks(have, id).includes(task));
  if (ids.some((id) => !have[`piece_${id}`])) return null;
  return { page, pieces: Object.fromEntries(ids.map((id) => [id, have[`piece_${id}`]])) };
}

/** The pieces' own words, in order, leaving out the ones named. */
export const words = (set, leave = []) => Object.entries(set.pieces)
  .filter(([id]) => id !== 'buttons' && !leave.includes(id)).map(([, b]) => b.text);

/** Each subject's rules go only to that subject. */
export const notFor = (subject) => [...(subject === 'ENG' ? ['maths_write'] : ['english']), ...(subject === 'SCI' ? [] : ['science'])];

// ------------------------------------------------------------------ the repeat block
const plain = (line) => line.toLowerCase().replace(/[^a-z0-9<>{}²³√×÷≤π ]+/g, ' ').trim().split(/\s+/).filter(Boolean);
const MIN_WORDS = 7;          // shorter lines are headings and shapes
const NEAR = 0.85;

function alike(a, b) {
  const one = new Set(a);
  const two = new Set(b);
  const both = [...one].filter((w) => two.has(w)).length;
  return both / (one.size + two.size - both) >= NEAR;
}

const linesOf = (part, body) => boxesOf(part).flatMap((k) => String(body[k] || '').split('\n')
  .map((line) => ({ part, line: line.trim(), words: plain(line) })).filter((x) => x.words.length >= MIN_WORDS));

const title = (part) => `${part.startsWith('piece_') ? 'piece' : 'page'} "${part.slice(part.indexOf('_') + 1)}"`;

/** A plain-words problem when a line about to be published is already said elsewhere to the same task. */
export function repeatProblem(have, part, body) {
  const after = { ...have, [part]: body };
  const mine = linesOf(part, body);
  const tasks = part.startsWith('page_') ? [part.slice(5)] : body.tasks;
  for (const task of tasks) {
    const others = [`page_${task}`, ...Object.keys(PIECES).filter((id) => ticks(after, id).includes(task)).map((id) => `piece_${id}`)]
      .filter((p) => p !== part && after[p]).flatMap((p) => linesOf(p, after[p]));
    for (const a of mine) {
      const b = others.find((x) => alike(a.words, x.words));
      if (b) return `Not published: "${a.line.slice(0, 120)}" is also said in the ${title(b.part)}. Keep it in one place.`;
    }
  }
  return '';
}
