// What Studio publishes, part by part (14 Dec 2026): tutor instructions ("rules"), the tutor's voice ("persona"),
// lesson visuals ("pictures") and each topic's lesson notes. Each has its own Publish and Undo and does not touch the
// topic list or each other. A lesson needs the tutor instructions.

import { LEVELS } from './brief.js';
import { TASK_WHO, TASK_GENERAL } from './tasks.js';
import { REPORT_EXAMPLE } from './format.js';
import * as pieces from './pieces.js';

// 0.61.0: Mark Hunter's answers, one part per subject so no single row gets too big
export const MARKHUNTER_PARTS = ['markhunter_math', 'markhunter_eng', 'markhunter_sci'];
export const PARTS = ['general', 'rules', 'persona', 'pictures', 'villains', 'blueprints', 'papers', ...MARKHUNTER_PARTS,
  ...pieces.PIECE_PARTS, ...pieces.PAGE_PARTS];
export const RULE_FIELDS = ['safety', 'teaching', 'levels', 'english', 'additions_head', 'check_wrong_text',
  'one_new', 'one_hint', 'one_dunno', 'one_wrong', 'one_stuck', 'power_up', 'report',
  'marks', 'layout', 'finish_line', 'power_tag', 'power_used', 'power_back', 'power_cracked', 'session_types', 'english_text',
  'purpose', 'report_format', 'report_result', 'example_math', 'example_eng', 'example_sci', 'report_fix'];
// practice papers (27 Dec 2026): the server fills these in; the app says only which one and with what
export const PAPER_FIELDS = ['writer', 'spec_line', 'trap_line', 'calc_rule', 'avoid', 'passage', 'idea_line', 'shape_1', 'shape_2',
  'reading', 'task', 'solver', 'judge', 'marker', 'essay', 'remark_note', 'filer'];
// each task's own system text: who it is, how it behaves, its safety (28 Dec 2026)
export const WHO_FIELDS = Object.keys(TASK_WHO).map((k) => `${k}_who`);
// 29 Dec 2026: Power Up lessons and lesson reports have their own text. An older Studio does not send these.
export const OWN_FIELDS = ['power_safety', 'power_teaching', 'power_marks', 'power_layout', 'power_english', 'power_persona',
  'report_who'];
const FIELD_NAMES = { power_safety: 'the Power Up safety rules', power_teaching: 'the Power Up teaching rules',
  power_marks: 'the Power Up marks rule', power_layout: 'the Power Up screen layout', power_english: 'the Power Up English rules',
  power_persona: 'the Power Up voice', report_who: 'the report writer', safety: 'the safety rules', teaching: 'the teaching rules', levels: 'the levels', english: 'the English rules',
  additions_head: 'the heading for your topic additions', check_wrong_text: 'the check-before-wrong sentence',
  one_new: 'the New question line', one_hint: 'the Hint line', one_dunno: 'the I don\'t know line',
  one_wrong: 'the Something is wrong line', one_stuck: 'the stuck line', power_up: 'the Power Up rules', report: 'the report instructions',
  marks: 'the marks and working rule', layout: 'the screen layout', finish_line: 'the highest level sentence', power_tag: 'the Power Up tag',
  power_used: 'the Power Up line about earlier questions', power_back: 'the Power Up line for a mistake that came back',
  power_cracked: 'the Power Up line for a cracked mistake', session_types: 'the session types', english_text: 'the English text settings',
  purpose: 'the item purposes', report_format: 'the report format', report_result: 'the result sentence',
  example_math: 'the Mathematics report example', example_eng: 'the English report example', example_sci: 'the Science report example',
  report_fix: 'the report correction line' };
// what the app reads from a reply or a report: a publish without one of these would break lessons
const MUST_HOLD = {
  layout: ['<say>', '</say>', '<notebook action=', '</notebook>', '<state>', '<heard>', '<learned', '[passage]', '[/passage]'],
  power_layout: ['<say>', '</say>', '<notebook action=', '</notebook>', '<state>', '<heard>', '<learned', '[passage]', '[/passage]'],
  power_tag: ['<powerup', 'phase=', 'found=', '<heard>'],
  report_format: ['<session_report>', '</session_report>', '{purpose}', '{result}'],
  report_fix: ['<session_report>', '</session_report>'],
};

function exampleProblem(subject, text) {
  let e;
  try { e = JSON.parse(text.split('{{LO}}').join('X')); } catch { return 'is not valid JSON'; }
  const want = REPORT_EXAMPLE[subject];
  for (const k of Object.keys(want)) if (!e || !(k in e)) return `has lost "${k}"`;
  const item = Array.isArray(e.items) && e.items[0];
  for (const k of Object.keys(want.items[0])) if (!item || !(k in item)) return `has lost "${k}" in items`;
  return '';
}

/** Practice paper wording about to be published. */
function papersProblem(body) {
  for (const k of PAPER_FIELDS) {
    if (typeof body[k] !== 'string' || !body[k].trim()) return `Missing: practice paper box "${k}".`;
    if (body[k].length > MAX_FIELD) return `Too long: practice paper box "${k}".`;
  }
  for (const k of WHO_FIELDS) {
    if (body[k] === undefined) continue;                  // an older Studio: the server's own text is used
    if (typeof body[k] !== 'string' || body[k].trim().length < 40) return `Too short to publish: practice paper box "${k}".`;
    if (body[k].length > MAX_FIELD) return `Too long: practice paper box "${k}".`;
  }
  return '';
}
const MAX_FIELD = 12000;
const KEEP = 10;                       // earlier publishes kept, so one can be undone

/** Returns a plain-words problem with a part about to be published, or ''. */
export function partProblem(part, body) {
  if (!body || typeof body !== 'object') return 'There is nothing to publish.';
  if (part === 'persona') {
    if (typeof body.text !== 'string' || !body.text.trim()) return 'The tutor\'s voice is empty.';
    return body.text.length > MAX_FIELD ? 'The tutor\'s voice is too long.' : '';
  }
  if (part === 'pictures') {
    return typeof body.chapters === 'object' && typeof body.topics === 'object' && body.chapters && body.topics
      && JSON.stringify(body).length <= 500000 ? '' : 'The list of pictures is not right.';
  }
  if (part === 'blueprints') {
    const ok = Array.isArray(body.blueprints) && JSON.stringify(body).length <= 400000
      && body.blueprints.every((b) => b && typeof b.key === 'string' && typeof b.grid === 'object' && b.grid);
    return ok ? '' : 'The blueprints are not right.';
  }
  if (MARKHUNTER_PARTS.includes(part)) {
    const ok = body.topics && typeof body.topics === 'object' && !Array.isArray(body.topics)
      && JSON.stringify(body).length <= 1500000
      && Object.values(body.topics).every((b) => b && Array.isArray(b.questions));
    return ok ? '' : 'The Mark Hunter answers are not right, or there are too many for one subject.';
  }
  if (part === 'villains') {
    const ok = Array.isArray(body.villains) && JSON.stringify(body).length <= 900000
      && body.villains.every((v) => v && typeof v.id === 'string' && typeof v.name === 'string' && v.art && typeof v.art === 'object');
    return ok ? '' : 'The list of villains is not right.';
  }
  if (part === 'papers') return papersProblem(body);
  if (pieces.isPart(part)) return pieces.problem(part, body);
  if (part === 'general') {
    if (typeof body.general !== 'string' || body.general.trim().length < 200) return 'The General text is too short to publish.';
    return body.general.length > MAX_FIELD ? 'The General text is too long.' : '';
  }
  if (part !== 'rules') return 'Unknown part.';
  for (const k of RULE_FIELDS) {
    if (typeof body[k] !== 'string' || !body[k].trim()) return `Missing: ${FIELD_NAMES[k]}.`;
    if (body[k].length > MAX_FIELD) return `Too long: ${FIELD_NAMES[k]}.`;
  }
  for (const k of OWN_FIELDS) {
    if (body[k] !== undefined && (typeof body[k] !== 'string' || (k !== 'power_persona' && !body[k].trim()))) return `Missing: ${FIELD_NAMES[k]}.`;
    if (body[k] !== undefined && body[k].length > MAX_FIELD) return `Too long: ${FIELD_NAMES[k]}.`;
  }
  // the one rule the server insists on: safety wording cannot be emptied down to a few words
  if (body.power_safety !== undefined && body.power_safety.trim().length < 200) return 'The Power Up safety rules are too short to publish.';
  if (body.safety.trim().length < 200) return 'The safety rules are too short to publish.';
  for (const [k, needed] of Object.entries(MUST_HOLD)) {
    if (OWN_FIELDS.includes(k) && body[k] === undefined) continue;
    const gone = needed.find((x) => !body[k].includes(x));
    if (gone) return `Not published: ${FIELD_NAMES[k]} has lost ${gone}, which the app needs.`;
  }
  for (const subject of ['MATH', 'ENG', 'SCI']) {
    const why = exampleProblem(subject, body[`example_${subject.toLowerCase()}`]);
    if (why) return `Not published: ${FIELD_NAMES[`example_${subject.toLowerCase()}`]} ${why}.`;
  }
  return '';
}

const cleanPart = (part, body) => (pieces.isPart(part) ? pieces.clean(part, body)
  : part === 'papers'
  ? Object.fromEntries([...PAPER_FIELDS, ...WHO_FIELDS.filter((k) => body[k] !== undefined)].map((k) => [k, body[k].trim()]))
  : part === 'general' ? { general: body.general.trim() }
  : part === 'pictures' || part === 'villains' || part === 'blueprints' || MARKHUNTER_PARTS.includes(part) ? body : part === 'persona' ? { text: body.text.trim() }
  : { ...Object.fromEntries([...RULE_FIELDS, ...OWN_FIELDS.filter((k) => body[k] !== undefined)].map((k) => [k, body[k].trim()])),
    check_wrong: !!body.check_wrong, uses_general: !!body.uses_general });

export function topicProblem(t) {
  if (!t || typeof t !== 'object' || !/^[A-Za-z0-9.-]{3,20}$/.test(String(t.lo_code || ''))) return 'A topic has no proper code.';
  for (const k of ['notes', 'add', 'top', 'mark']) if (t[k] !== undefined && typeof t[k] !== 'string') return `${t.lo_code}: "${k}" must be text.`;
  if ((t.notes || '').length > 30000) return `${t.lo_code}: the lesson notes are too long.`;
  if ((t.add || '').length > 4000) return `${t.lo_code}: your additions are too long.`;
  if (t.top && !LEVELS.includes(t.top)) return `${t.lo_code}: unknown level.`;
  return '';
}

/** The latest published body of a part, or null. A database made before these tables has nothing published. */
export async function latest(db, part) {
  try {
    const row = await db.prepare('SELECT version, published_at, body FROM instruction_part WHERE part = ? ORDER BY version DESC LIMIT 1')
      .bind(part).first();
    return row ? { version: row.version, published_at: row.published_at, body: JSON.parse(row.body) } : null;
  } catch (e) {
    if (/no such table/i.test(String(e && e.message))) return null;
    throw e;
  }
}

/** The General text every AI call starts with: Studio's, or the built-in one until it is published. */
export async function general(db) {
  const have = db ? await latest(db, 'general') : null;
  return have ? have.body.general : TASK_GENERAL;
}

/** What a lesson on these topics is stitched from, or null while "rules" has not been published. */
export async function publishedParts(db, codes) {
  const rules = await latest(db, 'rules');
  if (!rules) return null;
  const persona = await latest(db, 'persona');
  const topics = {};
  for (const c of codes) {
    const row = await db.prepare('SELECT body FROM topic_notes WHERE lo_code = ?').bind(c).first();
    if (row) topics[c] = JSON.parse(row.body);
  }
  return { rules: rules.body, persona: persona ? persona.body : null, topics, general: await general(db), pieces: await pieces.live(db) };
}

export const kept = async (db, part) => (await db.prepare('SELECT COUNT(*) AS n FROM instruction_part WHERE part = ?').bind(part).first()).n;

/** Every new prompt in one go (30 Dec 2026). One batch: all of it is stored, or none. A marker remembers what was sent. */
const TOGETHER = 'prompts_all';

/** A plain-words problem with a set of pieces and pages about to be published together, or ''. */
export async function togetherProblem(db, parts) {
  const ids = parts && typeof parts === 'object' && !Array.isArray(parts) ? Object.keys(parts) : [];
  if (!ids.length) return 'There is nothing to publish.';
  const other = ids.find((id) => !pieces.isPart(id));
  if (other) return `Unknown page "${other.slice(0, 40)}".`;
  for (const id of ids) {
    const why = pieces.problem(id, parts[id]);
    if (why) return `${id.replace('_', ' ')}: ${why}`;
  }
  const after = { ...(await pieces.live(db)), ...parts };
  for (const id of ids) {
    const why = pieces.repeatProblem(after, id, parts[id]);
    if (why) return why;
  }
  return '';
}

export async function publishTogether(db, parts, t) {
  const rows = await db.prepare('SELECT part, MAX(version) AS v FROM instruction_part GROUP BY part').all();
  const last = Object.fromEntries(rows.results.map((r) => [r.part, r.v]));
  const sent = {};
  const stmts = [];
  const add = (part, body) => {
    const version = (last[part] || 0) + 1;
    stmts.push(db.prepare('INSERT INTO instruction_part (part, version, body, published_at) VALUES (?, ?, ?, ?)')
      .bind(part, version, JSON.stringify(body), t));
    stmts.push(db.prepare('DELETE FROM instruction_part WHERE part = ? AND version <= ?').bind(part, version - KEEP));
    return version;
  };
  for (const [part, body] of Object.entries(parts)) sent[part] = add(part, pieces.clean(part, body));
  add(TOGETHER, { sent });
  await db.batch(stmts);
  return Object.keys(sent).length;
}

/** Back to how it was before the last "publish all": those pages, and anything published on them since, go. */
export async function undoTogether(db) {
  const have = await latest(db, TOGETHER);
  if (!have) return null;
  const sent = Object.entries(have.body.sent);
  await db.batch([
    ...sent.map(([part, version]) => db.prepare('DELETE FROM instruction_part WHERE part = ? AND version >= ?').bind(part, version)),
    db.prepare('DELETE FROM instruction_part WHERE part = ? AND version = ?').bind(TOGETHER, have.version),
  ]);
  return sent.length;
}

export async function status(db) {
  const out = {};
  const together = await latest(db, TOGETHER);
  out.prompts_all = together ? { published_at: together.published_at, count: Object.keys(together.body.sent).length } : null;
  for (const part of PARTS.filter((x) => !pieces.isPart(x))) {
    const have = await latest(db, part);
    out[part] = have ? { ...have, kept: await kept(db, part) } : null;
  }
  // shared pieces and task pages: one query for all of them (a Worker may only make so many)
  const shared = await db.prepare(`SELECT part, version, published_at, body,
      (SELECT COUNT(*) FROM instruction_part k WHERE k.part = p.part) AS kept FROM instruction_part p
    WHERE version = (SELECT MAX(version) FROM instruction_part m WHERE m.part = p.part)`).all();
  for (const row of shared.results.filter((r) => pieces.isPart(r.part))) {
    out[row.part] = { version: row.version, published_at: row.published_at, body: JSON.parse(row.body), kept: row.kept };
  }
  const rows = await db.prepare('SELECT lo_code, mark, published_at FROM topic_notes').all();
  out.topics = Object.fromEntries(rows.results.map((r) => [r.lo_code, { mark: r.mark, published_at: r.published_at }]));
  out.topics_undo = !!(await db.prepare('SELECT 1 AS x FROM topic_history LIMIT 1').first());
  const held = await db.prepare('SELECT id FROM picture_file').all();
  out.picture_files = held.results.map((r) => r.id);
  return out;
}

export async function publishPart(db, part, body, t) {
  const clean = cleanPart(part, body);
  const version = (await db.prepare('SELECT COALESCE(MAX(version), 0) AS v FROM instruction_part WHERE part = ?').bind(part).first()).v + 1;
  await db.batch([
    db.prepare('INSERT INTO instruction_part (part, version, body, published_at) VALUES (?, ?, ?, ?)')
      .bind(part, version, JSON.stringify(clean), t),
    db.prepare('DELETE FROM instruction_part WHERE part = ? AND version <= ?').bind(part, version - KEEP),
  ]);
  if (part === 'pictures' || part === 'villains') await dropUnused(db);
  return version;
}

export async function storePicture(db, id, data) {
  await db.prepare('INSERT OR REPLACE INTO picture_file (id, data) VALUES (?, ?)').bind(id, data).run();
}

export async function picture(db, id) {
  const row = await db.prepare('SELECT data FROM picture_file WHERE id = ?').bind(id).first();
  return row ? row.data : null;
}

/** Image files that no kept publish of the pictures mentions are removed. */
async function dropUnused(db) {
  const rows = await db.prepare("SELECT body FROM instruction_part WHERE part IN ('pictures', 'villains')").all();
  const used = new Set();
  for (const r of rows.results) {
    const index = JSON.parse(r.body);
    for (const list of Object.values(index.chapters || {})) for (const p of list) used.add(p.id);
    for (const id of Object.values(index.infographs || {})) used.add(id);
    for (const v of index.villains || []) for (const id of Object.values(v.art || {})) used.add(id);
  }
  const held = await db.prepare('SELECT id FROM picture_file').all();
  const gone = held.results.map((r) => r.id).filter((id) => !used.has(id));
  if (gone.length) await db.batch(gone.map((id) => db.prepare('DELETE FROM picture_file WHERE id = ?').bind(id)));
}

/** Takes back the latest publish of a part. With none left, "rules" going away puts lessons back as they were before. */
export async function undoPart(db, part) {
  const have = await latest(db, part);
  if (!have) return null;
  await db.prepare('DELETE FROM instruction_part WHERE part = ? AND version = ?').bind(part, have.version).run();
  const now = await latest(db, part);
  return { removed: have.version, live: now ? now.version : 0 };
}

export const nextBatch = async (db) => (await db.prepare('SELECT COALESCE(MAX(batch), 0) AS v FROM topic_history').first()).v + 1;

/** A topic sent empty is kept as empty. What was there before is remembered, so the whole publish can be undone. */
export async function publishTopics(db, batch, topics, t) {
  const stmts = [];
  for (const x of topics) {
    stmts.push(db.prepare(`INSERT OR IGNORE INTO topic_history (batch, lo_code, body, mark, published_at)
        VALUES (?1, ?2, (SELECT body FROM topic_notes WHERE lo_code = ?2), (SELECT mark FROM topic_notes WHERE lo_code = ?2),
                (SELECT published_at FROM topic_notes WHERE lo_code = ?2))`).bind(batch, x.lo_code));
    stmts.push(db.prepare('INSERT OR REPLACE INTO topic_notes (lo_code, body, mark, published_at) VALUES (?, ?, ?, ?)')
      .bind(x.lo_code, JSON.stringify({ notes: x.notes || '', top: x.top || '', add: x.add || '' }), String(x.mark || '').slice(0, 64), t));
  }
  stmts.push(db.prepare('DELETE FROM topic_history WHERE batch <= ?').bind(batch - KEEP));
  await db.batch(stmts);
  return topics.length;
}

/** Puts every topic of the latest notes publish back as it was. Returns how many, or null when there is none. */
export async function undoTopics(db) {
  const top = (await db.prepare('SELECT COALESCE(MAX(batch), 0) AS v FROM topic_history').first()).v;
  if (!top) return null;
  const rows = (await db.prepare('SELECT lo_code, body, mark, published_at FROM topic_history WHERE batch = ?').bind(top).all()).results;
  const stmts = rows.map((r) => (r.body === null
    ? db.prepare('DELETE FROM topic_notes WHERE lo_code = ?').bind(r.lo_code)
    : db.prepare('INSERT OR REPLACE INTO topic_notes (lo_code, body, mark, published_at) VALUES (?, ?, ?, ?)')
      .bind(r.lo_code, r.body, r.mark, r.published_at)));
  stmts.push(db.prepare('DELETE FROM topic_history WHERE batch = ?').bind(top));
  await db.batch(stmts);
  return rows.length;
}
