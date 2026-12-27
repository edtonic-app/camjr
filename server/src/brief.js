// The lesson instructions (14 Dec 2026): the server stitches together what Studio published, and nothing else.
//
// Studio owns the wording (tutor instructions, voice, each topic's notes) and the topic list. The code here holds only
// the order of the parts, the screen layout the app reads, and the report's data format (format.js).

import { SUBJECT_NAMES, SESSION_TYPES, ENGLISH_SPEC_DEFAULT, PURPOSE_GUIDE, WORKFLOW_ID, REPORT_EXAMPLE, withMarks } from './format.js';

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

function englishLines(spec) {
  return Object.entries(spec).map(([k, v]) => {
    const name = k.replace(/_/g, ' ');
    return `${name.charAt(0).toUpperCase()}${name.slice(1)}: ${v || 'none specified'}`;
  });
}

function powerUpFacts(p) {
  return [
    ...(p.used.length ? ['Already asked in earlier sessions on this mistake. Ask none of these again, nor one with only small changes:', ...p.used.map((q) => `- ${q}`)] : []),
    `The mistake: ${p.description}`,
    ...(p.passage ? ['What was on the learner\'s screen then (the text and the question):', p.passage] : []),
    ...(p.question ? [`The question where it showed: ${p.question}`] : []),
    ...(p.answer ? [`What the learner wrote then: ${p.answer}`] : []),
    `Kind so far: ${KINDS[p.kind]}. Stage: ${p.stage}.`,
    ...(p.cameBack ? ['It was cracked before and has popped up again, so call this one more round.'] : []),
    ...(p.stage === 'cracked' ? ['This mistake is now cracked. Ask no more check or proof questions: close warmly, answer what the learner asks, and write the report when asked.'] : []),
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
// A lesson has no finish line: the learner decides when to stop (22 Dec 2026: the tutor stopped asking once the top level was reached).
const TOP_NOT_THE_END = 'This is the highest level of question to set, not a finish line. When they reach it, stay at that level, with a fresh question only when one will move them forward (new situations, mixed with earlier ideas of this topic). Never wrap up, summarise the lesson or suggest stopping unless they ask to stop.';
export const NOTE_HEAD = '[CamJr to the tutor. The learner did not write this and cannot see it.]';

export const ONE_LAYOUT = [
  'HOW YOUR REPLY IS LAID OUT. What you SAY is read aloud and then gone. The NOTEBOOK stays on screen, is never read aloud, and holds what the learner studies: the question, working, a passage, a drawing. Call it "the screen" to the learner.',
  'Every reply, except the session report, is only these parts:',
  '<say>Your words to the learner.</say>',
  'Every reply has spoken words inside <say>, never empty, even when you are only changing the screen. Nothing you want them to hear goes outside <say>. No data, working or formula only in <say>.',
  '<notebook action="new">one item per line</notebook>',
  '<state>open</state>',
  '<heard>right</heard>',
  'notebook action: new = a clean page; next = a new question, keeping a reading passage; add = write below; keep = no change (leave it empty).',
  'Notebook lines: "# " short heading; "? " the question (one at a time); "1. " a worked step; "= " a result; "| a | b |" a table row; "( ) " a choice to click. A passage goes between [passage] and [/passage]. A simple <svg viewBox="..."> drawing with light strokes is allowed.',
  'Plain characters for maths (x², √, ×, ÷, ≤, π), never LaTeX or markdown, never asterisks. Write powers with raised figures (4⁻¹, 3⁵), never with ^.',
  'A reply does not need a question. When you have just shown them something, answered their question or are finding out what is wrong, you may stop there and let them respond. A question they still have to do stays on the page (keep, or add below it). A lesson has no end of its own.',
  'state: open = it is their turn; solved = just got it right; shown = you wrote the full solution; finished = only when they ask to stop, or a Power Up mistake is cracked.',
  'heard: right = their last message answers the question on screen correctly or is a correct step; wrong = it tries but has a mistake; other = anything else.',
  'Only when their own answer shows they have just learned something, add <learned how="got">one sentence under 15 words</learned> (how="shown" if you had to show them).',
  'You see their drawing or working only when a picture is attached.',
].join('\n');

const ONE_POWER_TAG = 'End EVERY reply except the session report with <powerup phase="check|train|proof" found="misconception|method|calculation|reading|writing|none"/>. It is part of the layout; never mention it in say. phase is the kind of question now on the screen. Give found only once, in the reply where you decide after the check ("none" means they got it right and show no mistake). On a proof answer always write <heard>right</heard> or <heard>wrong</heard>: right only when the whole answer is correct, and then set state finished.';

const tagged = (tag, lines) => `<${tag}>\n${lines.join('\n')}\n</${tag}>`;

/** The report example the tutor ends with; the app's own checker reads it afterwards. */
function reportExample(req) {
  let e = JSON.parse(JSON.stringify(REPORT_EXAMPLE[req.subject]).split('{{LO}}').join(req.codes[0]));
  if (req.reportVersion < 2) e = withMarks(e, req.subject);
  e.workflow = WORKFLOW_ID;
  e.session_ref = req.sessionRef;
  e.subject = req.subject;
  e.session_type = req.sessionType;
  e.objectives_addressed = req.codes;
  e.activities = [];
  for (const x of e.errors_observed || []) x.kind = 'misconception|method|calculation|reading|writing|unsure';
  return e;
}

/** The report as the app's checker reads it: fixed values and the example. The advice on filling it in is Studio's. */
function reportFormat(req) {
  return [
    'DATA FORMAT (fixed; the app reads it).',
    'Output the JSON report inside <session_report></session_report> tags, nothing else inside the tags.',
    `Item purpose: ${PURPOSE_GUIDE[req.sessionType] || PURPOSE_GUIDE.tutoring}`,
    'support_level is one of independent, nudge, scaffold, worked_step, worked_solution. Values separated by \'|\' in the example are the allowed options - choose one.',
    'Every question is your own: origin "ai_generated", question_key null, question_text exactly as you asked it, tutor_mark_scheme with the points you marked against, modelled_on []. Label stretch questions with "stretch": true.',
    ...(req.reportVersion < 2 ? [] : ['"result" is how the answer measures against what a full answer needs: complete (all there), part (some of it) or not_yet. A right answer without working is complete unless the question asked to show or explain. Give no marks or scores anywhere.']),
    'When unsure of a marking set "uncertain": true with a reason.',
    'errors_observed "kind" is misconception (a wrong idea), method (a method step), calculation, reading (a misread question), writing or unsure.',
    '"summary" also has "student_well" and "student_next", written to the learner as "you": these two are shown to the learner. "strengths" and "gaps" are notes for the adult.',
    'Leave "activities" as an empty list.',
    `Report schema example:\n${JSON.stringify(reportExample(req), null, 2)}`,
  ];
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

  // 1 safety, 2 teaching rules, 3 persona, 4 screen layout and English rules
  const same = [r.safety, tagged('teaching', [r.teaching, ...(r.check_wrong ? [r.check_wrong_text] : [])]),
    ...(persona ? [tagged('persona', [persona])] : []), ONE_LAYOUT,
    ...(english ? [tagged('english', [r.english])] : [])].filter(Boolean).join('\n\n');

  // 5 the topic. In Power Up the levels are left out.
  const topic = [tagged('topic', [`Subject: Cambridge Lower Secondary Stage 9 ${SUBJECT_NAMES[req.subject]}`,
    ...objectiveLines(objs, req)])];
  if (!req.powerUp) topic.push(tagged('levels', [r.levels]));
  for (const o of objs) {
    const t = (parts.topics || {})[o.lo_code] || {};
    if (!req.powerUp) topic.push(`Highest level for ${o.lo_code}: ${LEVELS.includes(t.top) ? t.top : DEFAULT_TOP}. ${TOP_NOT_THE_END}`);
    const notes = String(t.notes || '').trim();
    if (notes) topic.push(notes);
    if (String(t.add || '').trim()) topic.push(tagged('owner_additions', [r.additions_head, String(t.add).trim()]));
  }

  // 6 this child, and the Power Up mistake. No session reference: it is in the report format.
  const prereq = prereqLines(objs, req);
  const child = [tagged('student', [`Session type: ${SESSION_TYPES[req.sessionType]}`,
    ...(prereq.length ? ['Needed before this:', ...prereq] : []),
    ...evidenceLines(req),
    ...(english ? englishLines(req.spec) : [])])];
  if (req.powerUp) child.push(tagged('power_up', [r.power_up, ONE_POWER_TAG, ...powerUpFacts(req.powerUp)]));

  // 8 after the chat: the report instructions, or the line for the button just pressed
  let note = '';
  if (turn.reporting) {
    note = tagged('report', ['Write the session report now.', r.report, ...reportFormat(req)]);
  } else {
    const line = { new: r.one_new, hint: r.one_hint, dunno: r.one_dunno, wrong: r.one_wrong }[turn.pressed];
    note = line || (turn.stuck ? r.one_stuck : '');
  }
  return { blocks: [same, topic.join('\n\n'), child.join('\n\n')], note: note ? `${NOTE_HEAD}\n${note}` : '' };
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
