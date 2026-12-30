// The lesson instructions (14 Dec 2026): the server stitches together what Studio published, and nothing else.
//
// Studio owns the wording (tutor instructions, voice, each topic's notes) and the topic list. The code here holds only
// the order of the parts and when each is added.

import { SUBJECT_NAMES, SESSION_TYPES, ENGLISH_SPEC_DEFAULT, WORKFLOW_ID, withMarks } from './format.js';
import { BEFORE } from './before.js';
import * as shared from './pieces.js';

export const MAX_OBJECTIVES = 3;
const SUBJECTS = ['MATH', 'ENG', 'SCI'];

const str = (v, n = 400) => (typeof v === 'string' ? v.replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, '').slice(0, n) : '');
const num = (v) => (typeof v === 'number' && Number.isFinite(v) ? v : null);

export class BriefError extends Error {
  constructor(code, message) { super(message); this.code = code; }
}

// ------------------------------------------------------------------ what the app may send
/** Cleans what the learner's computer sent. It cannot name content; it can only choose among published lessons. */
export function cleanRequest(body) {
  const subject = body.subject;
  if (!SUBJECTS.includes(subject)) throw new BriefError('bad_subject', 'Say which subject this is (MATH, ENG or SCI).');
  const codes = Array.isArray(body.lo_codes) ? body.lo_codes.map((c) => str(c, 40)).filter(Boolean) : [];
  if (codes.length < 1 || codes.length > MAX_OBJECTIVES) throw new BriefError('bad_lesson', `Choose 1 to ${MAX_OBJECTIVES} objectives.`);
  const sessionType = Object.keys(SESSION_TYPES).includes(body.session_type) ? body.session_type : 'tutoring';
  const spec = {};
  const base = ENGLISH_SPEC_DEFAULT;
  const given = body.english_spec && typeof body.english_spec === 'object' ? body.english_spec : {};
  for (const k of Object.keys(base)) spec[k] = given[k] === undefined ? base[k] : str(given[k], 300);
  const snap = body.snapshot && typeof body.snapshot === 'object' ? body.snapshot : {};
  const evidence = {};
  for (const c of codes) {
    const e = (snap.evidence && snap.evidence[c]) || {};
    const bloom = {};
    if (e.bloom && typeof e.bloom === 'object') for (const [k, v] of Object.entries(e.bloom).slice(0, 6)) bloom[str(k, 20)] = str(String(v), 20);
    evidence[c] = { status: str(e.status, 40) || 'not_started', score: num(e.score), attempts: num(e.attempts) || 0,
      support: str(e.support, 40), bloom };
  }
  const prereqStatus = {};
  if (snap.prereq_status && typeof snap.prereq_status === 'object') {
    for (const [k, v] of Object.entries(snap.prereq_status).slice(0, 40)) prereqStatus[str(k, 40)] = str(v, 40) || 'unknown';
  }
  const openErrors = (Array.isArray(snap.open_errors) ? snap.open_errors : []).slice(0, 5).map((e) => ({
    lo_code: str(e && e.lo_code, 40), diagnosis_status: str(e && e.diagnosis_status, 40),
    recurrence_count: num(e && e.recurrence_count) || 1, description: str(e && e.description, 400) })).filter((e) => codes.includes(e.lo_code));
  const lastSession = {};
  for (const c of codes) {
    const l = (snap.last_session && snap.last_session[c]) || {};
    if (l.gaps || l.next_step) lastSession[c] = { gaps: str(l.gaps, 500), next_step: str(l.next_step, 500) };
  }
  return { subject, codes, sessionType, spec, sessionRef: str(body.session_ref, 60) || 'session',
    evidence, prereqStatus, openErrors, lastSession, approachChange: !!snap.approach_change,
    powerUp: powerUpOf(body.power_up), reportVersion: body.report_version === 2 ? 2 : 1 };
}

const KINDS = { misconception: 'a mix-up (a wrong idea)', method: 'a method step', calculation: 'a calculation slip',
  reading: 'the question read differently', writing: 'a writing slip (capitals, punctuation or sentences)', unsure: 'not checked yet' };
const STAGES = ['spotted', 'checked', 'training', 'nearly', 'cracked'];

/** 0.42.0: a Power Up session is on one mistake. */
function powerUpOf(value) {
  if (!value || typeof value !== 'object' || !value.description) return null;
  return { kind: KINDS[value.kind] ? value.kind : 'unsure', stage: STAGES.includes(value.stage) ? value.stage : 'spotted',
    description: str(value.description, 600), question: str(value.question, 600), answer: str(value.answer, 600),
    passage: str(value.passage, 3000),
    used: (Array.isArray(value.used) ? value.used : []).slice(-10).map((q) => str(q, 200)).filter(Boolean),
    cameBack: !!value.came_back };
}

// ------------------------------------------------------------------ sections
function objectiveLines(objs, req) {
  return objs.map((o) => {
    let line = `${o.lo_code}: ${o.lo_text}`;
    if (o.plain_language) line += `\n  In plain words: ${o.plain_language}`;
    if (o.topic_name) line += `\n  Strand: ${o.topic_name}`;
    if ((o.before || []).length) line += `\n  Comes after: ${o.before.join('; ')}`;
    if ((o.after || []).length) line += `\n  Leads to: ${o.after.join('; ')}`;
    return line;
  });
}

function evidenceLines(req) {
  const out = [];
  for (const [code, ev] of Object.entries(req.evidence)) {
    const bits = [`${code}: status ${ev.status.replace(/_/g, ' ')}`];
    if (ev.attempts) bits.push(`${ev.attempts} accepted items`);
    if (ev.support) bits.push(`support usually needed: ${ev.support}`);
    const b = Object.entries(ev.bloom);
    if (b.length) bits.push(`by level: ${b.map(([k, v]) => `${k} ${v}`).join(', ')}`);
    out.push(bits.join('; '));
  }
  for (const e of req.openErrors) {
    out.push(`Open difficulty on ${e.lo_code} (${e.diagnosis_status}, seen ${e.recurrence_count}x): ${e.description}`);
  }
  for (const [code, l] of Object.entries(req.lastSession)) {
    if (l.gaps) out.push(`Last session on ${code} - gaps: ${l.gaps}`);
    if (l.next_step) out.push(`Last session on ${code} - agreed next step: ${l.next_step}`);
  }
  return out.length ? out : ['No accepted evidence yet for these objectives.'];
}

/** When the objective doesn't call for one kind of text, the lesson gets one of these at random (owner, 30 Dec 2026). */
export const TEXT_KINDS = ['a story or story extract', 'a magazine article', 'a news report', 'an autobiography extract', 'a diary entry',
  'a letter', 'a speech', 'a review', 'travel writing', 'a play scene', 'a biography extract', 'a blog post'];

/** By chance from lesson to lesson, but the same for every message of one lesson. */
export function textKind(sessionRef) {
  let h = 2166136261;
  for (const c of String(sessionRef)) h = Math.imul(h ^ c.codePointAt(0), 16777619);
  h = Math.imul(h ^ (h >>> 15), 2246822507);
  h = Math.imul(h ^ (h >>> 13), 3266489909);
  return TEXT_KINDS[((h ^ (h >>> 16)) >>> 0) % TEXT_KINDS.length];
}

/** Nobody chose a kind of text: the objective decides it, or else chance. A choice made in Studio or for the lesson wins. */
function suited(spec, sessionRef) {
  const d = ENGLISH_SPEC_DEFAULT;
  if (spec.text_type !== d.text_type || spec.purpose !== d.purpose) return spec;
  return { ...spec,
    text_type: `the kind the objective calls for (a poem for poetry, a story for stories, an argument for persuasive writing). If it calls for no one kind: ${textKind(sessionRef)}`,
    purpose: 'whatever suits that kind of text',
    length: spec.length === d.length ? `${d.length}; a poem can be shorter` : spec.length };
}

function englishLines(spec) {
  return Object.entries(spec).map(([k, v]) => {
    const name = k.replace(/_/g, ' ');
    return `${name.charAt(0).toUpperCase()}${name.slice(1)}: ${v || 'none specified'}`;
  });
}

function powerUpFacts(p, say) {
  return [
    ...(p.used.length ? [say('power_used'), ...p.used.map((q) => `- ${q}`)] : []),
    `The mistake: ${p.description}`,
    ...(p.passage ? ['What was on the learner\'s screen then (the text and the question):', p.passage] : []),
    ...(p.question ? [`The question where it showed: ${p.question}`] : []),
    ...(p.answer ? [`What the learner wrote then: ${p.answer}`] : []),
    `Kind so far: ${KINDS[p.kind]}. Stage: ${p.stage}.`,
    ...(p.cameBack ? [say('power_back')] : []),
    ...(p.stage === 'cracked' ? [say('power_cracked')] : []),
  ];
}

function prereqLines(objs, req) {
  const out = [];
  const seen = new Set();
  for (const o of objs) {
    for (const p of o.prerequisites || []) {
      if (seen.has(p.lo_code)) continue;
      seen.add(p.lo_code);
      out.push(`${p.lo_code}: ${p.lo_text} (student status: ${String(req.prereqStatus[p.lo_code] || 'unknown').replace(/_/g, ' ')})`);
    }
  }
  return out;
}

// ------------------------------------------------------------------ one path (14 Dec 2026)
export const LEVELS = ['Remember', 'Understand', 'Apply', 'Analyse', 'Evaluate', 'Create'];
export const DEFAULT_TOP = 'Analyse';
export const NOTE_HEAD = '[CamJr to the tutor. The learner did not write this and cannot see it.]';

const tagged = (tag, lines) => `<${tag}>\n${lines.join('\n')}\n</${tag}>`;

/** A published box, or what the code used to say while an older Studio's publish has no such box. */
const said = (r, k) => (typeof r[k] === 'string' ? r[k] : BEFORE[k]);

/** "name: text" lines, as published, as a lookup. */
const table = (text) => Object.fromEntries(String(text).split('\n').map((l) => l.match(/^\s*([a-z_]+)\s*:\s*(.*?)\s*$/))
  .filter(Boolean).map((m) => [m[1], m[2]]));

/** The report example the tutor ends with; the app's own checker reads it afterwards. */
function reportExample(req, r) {
  let e = JSON.parse(said(r, `example_${req.subject.toLowerCase()}`).split('{{LO}}').join(req.codes[0]));
  if (req.reportVersion < 2) e = withMarks(e, req.subject);
  e.workflow = WORKFLOW_ID;
  e.session_ref = req.sessionRef;
  e.subject = req.subject;
  e.session_type = req.sessionType;
  e.objectives_addressed = req.codes;
  e.activities = [];
  // An example published by an older Studio lacks the learner's two lines and shows a made-up length: 45 minutes.
  e.duration_minutes = null;
  e.summary = {
    ...e.summary,
    student_well: '<one or two kind sentences to the learner: what went well>',
    student_next: '<one or two kind sentences to the learner: what to practise next>',
  };
  for (const x of e.errors_observed || []) x.kind = 'misconception|method|calculation|reading|writing|unsure';
  return e;
}

/** The report as the app's checker reads it: the published format and the example. */
function reportFormat(req, r) {
  const purpose = table(said(r, 'purpose'));
  const format = said(r, 'report_format').split('\n').flatMap((line) => {
    if (line.trim() === '{result}') return req.reportVersion < 2 ? [] : [said(r, 'report_result')];
    return [line.split('{purpose}').join(purpose[req.sessionType] || purpose.tutoring || '')];
  });
  return [...format, `Report schema example:\n${JSON.stringify(reportExample(req, r), null, 2)}`];
}

/**
 * parts: { rules, persona, topics: {lo_code: {notes, top, add}} } as published. turn: { pressed, stuck, reporting }.
 * Returns { blocks: [same for a subject, same for a topic, one child], note } - note goes on the learner's last message.
 */
export function lessonBrief(lessons, req, parts, turn = {}) {
  const objs = req.codes.map((c) => lessons[c]);
  if (objs.some((o) => !o)) throw new BriefError('lesson_missing', 'This lesson is not on the server yet. Ask the person who runs CamJr to publish it.');
  if (objs.some((o) => o.subject !== req.subject)) throw new BriefError('bad_lesson', 'The objectives are not all in this subject.');
  const r = parts.rules;
  const persona = String((parts.persona || {}).text || '').trim();
  const english = req.subject === 'ENG';
  // Exactly one of three prompts (owner, 29 Dec 2026). "uses_general" is set by a Studio that has the General page.
  const kind = turn.reporting ? 'report' : req.powerUp ? 'powerup' : 'lesson';
  const general = r.uses_general ? String(parts.general || '') : '';
  const own = (k) => String(r[k] || '').trim();
  const reportAlone = kind === 'report' && !!own('report_who');   // the report writer is not also told how to teach
  // a Power Up lesson has its own copy of every box; one an older Studio never sent falls back to the lesson's
  const box = (k) => (kind === 'powerup' && typeof r[`power_${k}`] === 'string' ? r[`power_${k}`] : said(r, k));
  const voice = kind === 'powerup' && typeof r.power_persona === 'string' ? r.power_persona.trim() : persona;
  // shared pieces and this task's page, once all of them are published; until then the boxes below
  const set = shared.assemble(parts.pieces || {}, kind);
  const purpose = table(said(r, 'purpose'));
  const filled = (text) => text.split('{purpose}').join(purpose[req.sessionType] || purpose.tutoring || '')
    .split('{result}').join(req.reportVersion < 2 ? '' : said(r, 'report_result'));

  // 1 safety, 2 teaching rules, 3 persona, 4 screen layout and English rules
  const same = set ? [...shared.words(set, shared.notFor(req.subject)),
    filled(set.page.text).split('{objective}').join(objs.map((o) => o.lo_text || o.lo_code).join('; '))].join('\n\n')
    : (reportAlone ? [general, r.report_who] : [general, box('safety'),
    tagged('teaching', [box('teaching'), ...(r.check_wrong && !(kind === 'powerup' && typeof r.power_teaching === 'string') ? [r.check_wrong_text] : [])]),
    ...(voice ? [tagged('persona', [voice])] : []), box('marks'), box('layout'),
    ...(english ? [tagged('english', [box('english')])] : [])]).filter(Boolean).join('\n\n');

  // 5 the topic. In Power Up the levels are left out.
  const topic = [tagged('topic', [`Subject: Cambridge Lower Secondary Stage 9 ${SUBJECT_NAMES[req.subject]}`,
    ...objectiveLines(objs, req)])];
  if (!req.powerUp && !reportAlone && !set) topic.push(tagged('levels', [r.levels]));
  for (const o of objs) {
    const t = (parts.topics || {})[o.lo_code] || {};
    if (!req.powerUp && !reportAlone) topic.push(`Highest level for ${o.lo_code}: ${LEVELS.includes(t.top) ? t.top : DEFAULT_TOP}. ${set ? set.page.finish_line : said(r, 'finish_line')}`);
    if (reportAlone || (set && kind === 'report')) continue;                  // lesson notes are for teaching
    const notes = String(t.notes || '').trim();
    if (notes) topic.push(notes);
    if (String(t.add || '').trim()) topic.push(tagged('owner_additions', [set && set.page.additions_head ? set.page.additions_head : r.additions_head, String(t.add).trim()]));
  }

  // 6 this child, and the Power Up mistake. No session reference: it is in the report format.
  const prereq = prereqLines(objs, req);
  // the English text settings: the learner's own where they changed one, otherwise what Studio published
  const textSettings = table(said(r, 'english_text'));
  const spec = Object.fromEntries(Object.entries(req.spec).map(([k, v]) => [k, v === ENGLISH_SPEC_DEFAULT[k] && k in textSettings ? textSettings[k] : v]));
  const child = [tagged('student', [`Session type: ${table(said(r, 'session_types'))[req.sessionType] || req.sessionType}`,
    ...(prereq.length ? ['Needed before this:', ...prereq] : []),
    ...evidenceLines(req),
    ...(english ? englishLines(suited(spec, req.sessionRef)) : [])])];
  if (req.powerUp) child.push(tagged('power_up', [...(reportAlone || set ? [] : [r.power_up, said(r, 'power_tag')]),
    ...powerUpFacts(req.powerUp, (k) => (set && set.page[k] ? set.page[k] : said(r, k)))]));

  // 8 after the chat: the report instructions, or the line for the button just pressed
  let note = '';
  if (turn.reporting) {
    note = tagged('report', ['Write the session report now.', ...(set
      ? [`Report schema example:\n${JSON.stringify(reportExample(req, r), null, 2)}`] : [r.report, ...reportFormat(req, r)])]);
  } else {
    const b = (set && set.pieces.buttons) || r;
    const line = { new: b.one_new, hint: b.one_hint, dunno: b.one_dunno, wrong: b.one_wrong }[turn.pressed];
    // Power Up on its own page has no hints: the learner answers, or goes to the lesson
    note = set && req.powerUp ? (turn.pressed === 'wrong' ? line : '') : line || (turn.stuck ? b.one_stuck : '');
  }
  return { kind, blocks: [same, topic.join('\n\n'), child.join('\n\n')], note: note ? `${NOTE_HEAD}\n${note}` : '',
    fix: said(r, 'report_fix') };
}

// ------------------------------------------------------------------ the topic list
const TOPIC_FIELDS = ['lo_code', 'subject', 'lo_text', 'plain_language', 'topic_name', 'before', 'after', 'prerequisites'];

/** Returns a plain-words problem with one objective of the topic list, or null. */
export function lessonProblem(o) {
  if (!o || typeof o !== 'object') return 'An objective is not an object.';
  if (typeof o.lo_code !== 'string' || !o.lo_code) return 'An objective has no code.';
  if (!SUBJECTS.includes(o.subject)) return `${o.lo_code}: unknown subject.`;
  if (typeof o.lo_text !== 'string' || !o.lo_text) return `${o.lo_code}: no wording.`;
  for (const k of ['prerequisites', 'before', 'after']) {
    if (o[k] !== undefined && !Array.isArray(o[k])) return `${o.lo_code}: "${k}" must be a list.`;
  }
  return null;
}

/** Only the topic itself is stored: no question, book or mark-scheme text goes to the server with the topic list. */
export function topicOnly(o) {
  return Object.fromEntries(TOPIC_FIELDS.filter((k) => o[k] !== undefined).map((k) => [k, o[k]]));
}
