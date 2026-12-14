// The instruction parts Studio publishes on their own (14 Dec 2026): tutor instructions ("rules"), the tutor's voice
// ("persona") and each topic's lesson notes. Each has its own Publish and does not touch the lessons or each other.
// Until "rules" is published, lessons are built as before.

import { LEVELS } from './brief.js';

export const PARTS = ['rules', 'persona'];
export const RULE_FIELDS = ['safety', 'teaching', 'levels', 'english', 'additions_head', 'check_wrong_text',
  'one_new', 'one_hint', 'one_dunno', 'one_wrong', 'one_stuck', 'power_up', 'report'];
const FIELD_NAMES = { safety: 'the safety rules', teaching: 'the teaching rules', levels: 'the levels', english: 'the English rules',
  additions_head: 'the heading for your topic additions', check_wrong_text: 'the check-before-wrong sentence',
  one_new: 'the New question line', one_hint: 'the Hint line', one_dunno: 'the I don\'t know line',
  one_wrong: 'the Something is wrong line', one_stuck: 'the stuck line', power_up: 'the Power Up rules', report: 'the report instructions' };
const MAX_FIELD = 12000;
const KEEP = 10;                       // earlier publishes kept, so one can be undone

/** Returns a plain-words problem with a part about to be published, or ''. */
export function partProblem(part, body) {
  if (!body || typeof body !== 'object') return 'There is nothing to publish.';
  if (part === 'persona') {
    if (typeof body.text !== 'string' || !body.text.trim()) return 'The tutor\'s voice is empty.';
    return body.text.length > MAX_FIELD ? 'The tutor\'s voice is too long.' : '';
  }
  if (part !== 'rules') return 'Unknown part.';
  for (const k of RULE_FIELDS) {
    if (typeof body[k] !== 'string' || !body[k].trim()) return `Missing: ${FIELD_NAMES[k]}.`;
    if (body[k].length > MAX_FIELD) return `Too long: ${FIELD_NAMES[k]}.`;
  }
  // the one rule the server insists on: safety wording cannot be emptied down to a few words
  if (body.safety.trim().length < 200) return 'The safety rules are too short to publish.';
  return '';
}

const cleanPart = (part, body) => (part === 'persona' ? { text: body.text.trim() }
  : { ...Object.fromEntries(RULE_FIELDS.map((k) => [k, body[k].trim()])), check_wrong: !!body.check_wrong });

export function topicProblem(t) {
  if (!t || typeof t !== 'object' || !/^[A-Za-z0-9.-]{3,20}$/.test(String(t.lo_code || ''))) return 'A topic has no proper code.';
  for (const k of ['notes', 'add', 'top', 'mark']) if (t[k] !== undefined && typeof t[k] !== 'string') return `${t.lo_code}: "${k}" must be text.`;
  if ((t.notes || '').length > 30000) return `${t.lo_code}: the lesson notes are too long.`;
  if ((t.add || '').length > 4000) return `${t.lo_code}: your additions are too long.`;
  if (t.top && !LEVELS.includes(t.top)) return `${t.lo_code}: unknown level.`;
  return '';
}

/** The latest published body of a part, or null. A database made before these tables has nothing published. */
async function latest(db, part) {
  try {
    const row = await db.prepare('SELECT version, published_at, body FROM instruction_part WHERE part = ? ORDER BY version DESC LIMIT 1')
      .bind(part).first();
    return row ? { version: row.version, published_at: row.published_at, body: JSON.parse(row.body) } : null;
  } catch (e) {
    if (/no such table/i.test(String(e && e.message))) return null;
    throw e;
  }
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
  return { rules: rules.body, persona: persona ? persona.body : null, topics };
}

export async function status(db) {
  const out = {};
  for (const part of PARTS) {
    const have = await latest(db, part);
    const n = have ? (await db.prepare('SELECT COUNT(*) AS n FROM instruction_part WHERE part = ?').bind(part).first()).n : 0;
    out[part] = have ? { ...have, kept: n } : null;
  }
  const rows = await db.prepare('SELECT lo_code, mark, published_at FROM topic_notes').all();
  out.topics = Object.fromEntries(rows.results.map((r) => [r.lo_code, { mark: r.mark, published_at: r.published_at }]));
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
  return version;
}

/** Takes back the latest publish of a part. With none left, "rules" going away puts lessons back as they were before. */
export async function undoPart(db, part) {
  const have = await latest(db, part);
  if (!have) return null;
  await db.prepare('DELETE FROM instruction_part WHERE part = ? AND version = ?').bind(part, have.version).run();
  const now = await latest(db, part);
  return { removed: have.version, live: now ? now.version : 0 };
}

export async function publishTopics(db, topics, t) {
  // A topic sent empty is kept as empty: notes deleted in Studio must not come back from an older lessons publish.
  const stmts = topics.map((x) => (db.prepare('INSERT OR REPLACE INTO topic_notes (lo_code, body, mark, published_at) VALUES (?, ?, ?, ?)')
      .bind(x.lo_code, JSON.stringify({ notes: x.notes || '', top: x.top || '', add: x.add || '' }), String(x.mark || '').slice(0, 64), t)));
  if (stmts.length) await db.batch(stmts);
  return stmts.length;
}
