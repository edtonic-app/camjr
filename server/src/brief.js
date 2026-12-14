// The lesson brief (0.18.0): the server builds the tutor's instructions for one lesson, so the app on a learner's
// computer never holds the teaching rules or the question and mark-scheme content (owner, 6 Dec 2026).
//
// Everything here is ASSEMBLY. The wording (rules, teaching methods, plans, section titles, the report example) is
// the "charter", a JSON file the owner keeps in the Drive master folder and publishes from CamJr Studio. The lesson
// content (objectives, example questions, mark schemes, scope) is the export the Studio publishes. This file never
// contains either, so the public repository holds neither.
//
// It follows app/core/prompts.py build_prompt (template prompt-templates/2), claude style (tags).

export const MAX_OBJECTIVES = 3;
const MAX_EXAMPLES = 6;
const MAX_EXAMPLES_REASSESS = 8;
const MAX_SCOPE = 6;
const SUBJECTS = ['MATH', 'ENG', 'SCI'];
const STATUS_STRONG = ['demonstrated_understanding', 'secure', 'mastered', 'confirmed'];
const STATUS_MIDDLE = ['practising', 'developing', 'needs_review'];

const str = (v, n = 400) => (typeof v === 'string' ? v.replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, '').slice(0, n) : '');
const num = (v) => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const clone = (o) => JSON.parse(JSON.stringify(o));

export class BriefError extends Error {
  constructor(code, message) { super(message); this.code = code; }
}

// ------------------------------------------------------------------ what the app may send
/** Cleans what the learner's computer sent. It cannot name content; it can only choose among published lessons. */
export function cleanRequest(body, charter) {
  const subject = body.subject;
  if (!SUBJECTS.includes(subject)) throw new BriefError('bad_subject', 'Say which subject this is (MATH, ENG or SCI).');
  const codes = Array.isArray(body.lo_codes) ? body.lo_codes.map((c) => str(c, 40)).filter(Boolean) : [];
  if (codes.length < 1 || codes.length > MAX_OBJECTIVES) throw new BriefError('bad_lesson', `Choose 1 to ${MAX_OBJECTIVES} objectives.`);
  const types = Object.keys(charter.session_types || {});
  const sessionType = types.includes(body.session_type) ? body.session_type : 'tutoring';
  const plan = Array.isArray(body.plan)
    ? body.plan.slice(0, 20).map((a) => ({ id: str(a && a.id, 12), skip: !!(a && a.skip), minutes: minutesOf(a && a.minutes) }))
      .filter((a) => a.id) : [];
  const spec = {};
  const base = charter.english_spec_default || {};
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
  return { subject, codes, sessionType, mode: str(body.mode, 40), plan, spec, sessionRef: str(body.session_ref, 60) || 'session',
    evidence, prereqStatus, openErrors, lastSession, approachChange: !!snap.approach_change,
    powerUp: powerUpOf(body.power_up) };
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
function minutesOf(value) {
  const n = Math.round(Number(value));
  return Number.isFinite(n) && n >= 1 ? Math.min(n, 90) : null;
}

function planFor(charter, subject, sessionType, chosen) {
  const plans = (charter.plans || {})[subject] || {};
  const base = plans[sessionType] || ((charter.plans || {}).common || {})[sessionType] || plans.tutoring || [];
  // 0.28.0: the learner's session plan (Settings) also sets the minutes and the order. Wording stays the charter's.
  const choice = new Map(chosen.map((a, i) => [a.id, { ...a, at: i }]));
  return base.map((a, i) => {
    const c = choice.get(a.id);
    return { row: { ...a, minutes: (c && c.minutes) || a.minutes, skip: !!(c && c.skip) }, at: c ? c.at : i };
  }).sort((x, y) => x.at - y.at).map((x) => x.row);
}

function rulesFor(charter, subject, approachChange) {
  const r = charter.rules || {};
  const out = [...(r.common || []), ...(r[subject] || [])];
  if (subject === 'MATH' || subject === 'SCI') if (r.pictures) out.push(r.pictures);
  if (approachChange && r.approach_change) out.unshift(r.approach_change);
  return out;
}

function approachLines(charter, evidence) {
  let start = (charter.rung_start || {}).novice || '1 remember / 2 understand';
  for (const ev of Object.values(evidence)) {
    if (STATUS_STRONG.includes(ev.status)) start = (charter.rung_start || {}).strong || start;
    else if (STATUS_MIDDLE.includes(ev.status)) start = (charter.rung_start || {}).middle || start;
  }
  return [charter.methods_head, ...charter.teaching_methods.map((m) => `- ${m}`), '', charter.bloom_head,
    ...charter.bloom_ladder.map((m) => `- ${m}`), `- ${String(charter.start_line).replace('{start}', start)}`];
}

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
    if (ev.score !== null) bits.push(`latest accepted score ${ev.score.toFixed(0)}%`);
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

function exampleBlock(q) {
  const status = q.checked ? 'checked' : 'not yet checked - use with care';
  const label = `${q.question_label || ''}${q.subpart_label || ''}`;
  const lines = [`[example ${q.item_key}] (${status}${label ? `; question ${label}` : ''}`
    + `${q.max_marks ? `; ${q.max_marks} marks` : ''}${q.bloom_level ? `; Bloom ${q.bloom_level}` : ''})`, q.body_text || ''];
  for (const a of q.assets || []) {
    const what = a.kind || 'figure';
    lines.push(`Figure (${what}): ${a.description || ''}${a.content ? `\n${a.content}` : ''}`);
  }
  const rows = (q.mark_schemes || []).map((m) => String(m || '').trim()).filter(Boolean);
  if (rows.length) lines.push(`Its mark scheme (shows how marks are earned and lost):\n${rows.join('\n')}`);
  else if (q.answer_text) lines.push(`Its answer: ${q.answer_text}`);
  return lines.join('\n');
}

function excerptBlock(e) {
  const status = e.checked ? '' : ' (unverified extraction)';
  return `[excerpt${status}]\n${String(e.body_text || '').trim()}`;
}

function scopeLines(charter, scope) {
  if (!scope.length) return [charter.scope_head, charter.scope_none];
  const out = [charter.scope_head];
  for (const e of scope) {
    const kind = String(e.source_type || '').replace(/_/g, ' ');
    out.push(`[${kind || 'book'}]\n${String(e.body_text || '').trim()}`);
  }
  return out;
}

function englishLines(spec) {
  return Object.entries(spec).map(([k, v]) => {
    const name = k.replace(/_/g, ' ');
    return `${name.charAt(0).toUpperCase()}${name.slice(1)}: ${v || 'none specified'}`;
  });
}

const KIND_NOTE = 'In errors_observed give each mistake a "kind": misconception (a wrong idea), method (the right idea, '
  + 'with a wrong or missing step), calculation (an arithmetic or copying slip), reading (answered something other than '
  + 'what was asked), writing (in English, grammar, capitals, punctuation or spelling; in Maths or Science only when '
  + 'a sentence is so unclear that the meaning is lost) or unsure. Never call a calculation slip a misconception.';

// 0.42.0: learning leads, not the clock. Minutes in a plan are no longer passed on.
const NO_TIME_LIMIT = 'There is no time limit. Never hurry, cut short or close the lesson because of time, and ignore any '
  + 'minutes written elsewhere in these instructions. Move on when the learner is ready. A lesson can be left and carried '
  + 'on another day.';
const AIM_ANALYSE = 'Aim to take the learner to Analyse on this objective wherever the topic allows it (compare, find '
  + 'the mistake in worked answers, explain why). Offer Evaluate or Create if they are doing well, never force it. Set '
  + 'state finished only when that goal is reached or the learner asks to stop.';

const POWER_UP = [
  'This is NOT an ordinary lesson. It is a Power Up session on ONE mistake this learner has made. Where anything above about the plan, activities, order or levels disagrees, this part wins. Keep the same screen format.',
  'The learner cannot see the earlier lesson. When you ask about their earlier answer, first write out again, in full, the text and question it was about (given below). If an answer only makes sense with a text that is not given below, do not ask about that answer: go straight to a fresh question.',
  'CHECK (stage spotted): first ask the learner to say how they got their answer (when it is shown below), then give one fresh question that would show the same mistake and let them solve it their own way. No teaching, hint or correction until they have answered. Then tell them kindly what kind of mistake it is.',
  'TRAIN (stages checked and training): show why their way goes wrong using their own answer, give them something they can work out that shows it failing, then have them explain the right idea in their own words. For a calculation slip, teach a way to check the answer. For a question read differently, have them pick out the words that say what to do. For a writing slip, have them find and put right the same slip in a new sentence.',
  'PROOF (stage nearly, or when training is done): one new question they have not seen, with no help of any kind. For a mix-up it must be at Analyse: show someone else\'s working with the same mistake and ask what that person thought and why it is wrong. At stage nearly go straight to the proof and do not teach first.',
  'When the proof answer is right, tell them, set state finished. When it is wrong, go back to TRAIN, then give a different proof question.',
  'Be warm and positive: a mistake is something to crack. Say "mix-up", not "misconception". Never mention marks or scores.',
  'End EVERY reply with <powerup phase="check|train|proof" found="misconception|method|calculation|reading|writing|none"/>. phase is the kind of question now on the screen. Give found only once, in the reply where you decide after the check ("none" means they got it right and show no mistake); otherwise leave found out. On a proof answer always write <heard>right</heard> or <heard>wrong</heard>: right only when the whole answer is correct, and then set state finished; a correct first part stays state open.',
];

// 0.44.2: said after the published lines, so it holds whatever they say
const NEW_QUESTIONS = 'NEW QUESTIONS ONLY, and this outranks the lines above. The mistake and the old answer below tell you what goes wrong; they are not material to teach from again. Never ask the learner to redo, explain or judge that old question, and never reuse its numbers, names or claim. Every question uses different numbers and a different setting that would catch the same mistake. Where the lines above say to use their answer, use the answer they give in this session. The one exception: at stage spotted, when no earlier questions are listed, you may ask once, in your first message, how they got the old answer.';

function powerUpBlock(charter, p) {
  const lines = Array.isArray(charter.power_up) && charter.power_up.length ? charter.power_up : POWER_UP;
  return ['<power_up>', ...lines, NEW_QUESTIONS,
    ...(p.used.length ? ['Already asked in earlier sessions on this mistake. Ask none of these again, nor one with only small changes:', ...p.used.map((q) => `- ${q}`)] : []),
    `The mistake: ${p.description}`,
    ...(p.passage ? ['What was on the learner\'s screen then (the text and the question):', p.passage] : []),
    ...(p.question ? [`The question where it showed: ${p.question}`] : []),
    ...(p.answer ? [`What the learner wrote then: ${p.answer}`] : []),
    `Kind so far: ${KINDS[p.kind]}. Stage: ${p.stage}.`,
    ...(p.cameBack ? ['It was cracked before and has popped up again, so call this one more round.'] : []),
    ...(p.stage === 'cracked' ? ['This mistake is now cracked. Ask no more check or proof questions: close warmly, answer what the learner asks, and write the report when asked.'] : []),
    '</power_up>'].join('\n');
}

/** The report example the tutor ends with; the app's own checker reads it afterwards. */
function reportExample(charter, req, plan) {
  const ex = (((charter.report || {}).example || {})[req.subject]);
  if (!ex) throw new BriefError('lesson_not_ready', 'The lesson wording is not complete on the server yet.');
  const lo = req.codes[0];
  const e = JSON.parse(JSON.stringify(ex).split('{{LO}}').join(lo));
  e.workflow = charter.report.workflow_id;
  e.session_ref = req.sessionRef;
  e.subject = req.subject;
  e.session_type = req.sessionType;
  e.objectives_addressed = req.codes;
  e.activities = plan.map((a) => ({ activity_id: a.id, status: charter.report.activity_status, note: null }));
  for (const x of e.errors_observed || []) x.kind = 'misconception|method|calculation|reading|writing|unsure';
  return e;
}

function reportLines(charter, req, plan) {
  const rep = charter.report;
  return [
    ...rep.common,
    `Item purpose: ${(rep.purpose_guide || {})[req.sessionType] || (rep.purpose_guide || {}).tutoring || ''}`,
    ...rep.after_common,
    KIND_NOTE,
    `Report schema example:\n${JSON.stringify(reportExample(charter, req, plan), null, 2)}`,
  ];
}

const tagLines = (k, lines) => (k === 'rules' || k === 'reminder' ? lines.map((l) => `- ${l}`) : lines);

function format(charter, sections) {
  const keys = (charter.order || []).filter((k) => sections[k] && sections[k].length);
  const parts = [charter.intro];
  for (const k of keys) {
    const tag = k === 'context' ? 'session_context' : k;
    parts.push(`<${tag}>\n${tagLines(k, sections[k]).join('\n')}\n</${tag}>`);
  }
  return parts.join('\n\n');
}

// ------------------------------------------------------------------ approved lesson prompts
const hasLessonPrompts = (charter, objs) => Array.isArray(charter.lesson_rules) && charter.lesson_rules.length > 0
  && objs.every((o) => typeof o.lesson_prompt === 'string' && o.lesson_prompt.trim());

function promptBrief(charter, objs, req, { prereq, planLines, plan }) {
  const rules = [...charter.lesson_rules];
  if (req.approachChange && (charter.rules || {}).approach_change) rules.unshift(charter.rules.approach_change);
  const block = (tag, lines) => `<${tag}>\n${lines.join('\n')}\n</${tag}>`;
  const parts = [block('rules', rules.map((r) => `- ${r}`))];
  for (const o of objs) {
    const head = [`${o.lo_code}: ${o.lo_text}`];
    if ((o.before || []).length) head.push(`Comes after: ${o.before.join('; ')}`);
    if ((o.after || []).length) head.push(`Leads to: ${o.after.join('; ')}`);
    parts.push(block('objective', [...head, '', o.lesson_prompt.trim()]));
  }
  parts.push(block('student', [`Session reference: ${req.sessionRef}`,
    `Subject: Cambridge Lower Secondary Stage 9 ${charter.subject_names[req.subject]}`,
    `Session type: ${charter.session_types[req.sessionType]}`,
    ...(prereq.length ? ['Needed before this:', ...prereq] : []),
    ...evidenceLines(req),
    ...(req.subject === 'ENG' ? englishLines(req.spec) : [])]));
  parts.push(block('plan', planLines));
  // The app's own checker reads this report. There are no example questions here, so none can be named.
  parts.push(block('report', [...reportLines(charter, req, plan),
    'There are no example questions in this lesson: leave modelled_on empty. Mark an item you are unsure of as uncertain.']));
  return parts.join('\n\n');
}

// ------------------------------------------------------------------ prompts approved in Studio (10 Dec 2026)
// An objective may carry o.studio = { default, modes: { id: { session_types, parts: [{ref} | {text}] } } }.
// A "ref" is a shared part (persona, general rules ...) stored once for all objectives; a "text" is this objective's own.
// The server only joins them in the order given: what Studio shows as the assembled prompt is what is sent.
function modeFor(o, req) {
  const modes = (o.studio && o.studio.modes) || {};
  if (req.mode && modes[req.mode]) return modes[req.mode];
  const bySession = Object.values(modes).find((m) => (m.session_types || []).includes(req.sessionType));
  return bySession || modes[o.studio && o.studio.default] || null;
}

function studioBrief(charter, objs, chosen, shared, req, { prereq, planLines, plan }) {
  const parts = [];
  const seen = new Set();
  chosen.forEach((mode) => {
    for (const p of mode.parts) {
      const text = p.ref ? shared && shared.parts && shared.parts[p.ref] : p.text;
      if (typeof text !== 'string') throw new BriefError('lesson_missing', 'This lesson is only partly on the server. Ask the person who runs CamJr to publish again.');
      if (p.ref && seen.has(p.ref)) continue;       // a shared part is said once, however many objectives
      if (p.ref) seen.add(p.ref);
      if (text.trim()) parts.push(text.trim());
    }
  });
  const block = (tag, lines) => `<${tag}>\n${lines.join('\n')}\n</${tag}>`;
  if (req.approachChange && (charter.rules || {}).approach_change) parts.push(charter.rules.approach_change);
  parts.push(block('student', [`Session reference: ${req.sessionRef}`,
    `Subject: Cambridge Lower Secondary Stage 9 ${charter.subject_names[req.subject]}`,
    `Session type: ${charter.session_types[req.sessionType]}`,
    `Objectives: ${objs.map((o) => `${o.lo_code}: ${o.lo_text}`).join(' | ')}`,
    ...(prereq.length ? ['Needed before this:', ...prereq] : []),
    ...evidenceLines(req),
    ...(req.subject === 'ENG' ? englishLines(req.spec) : [])]));
  parts.push(block('plan', planLines));
  parts.push(block('report', [...reportLines(charter, req, plan),
    'There are no example questions in this lesson: leave modelled_on empty. Mark an item you are unsure of as uncertain.']));
  return parts.join('\n\n');
}

// ------------------------------------------------------------------ lean lessons (13 Dec 2026)
// Switched on by Studio (charter.lesson_style = 'lean'). No fixed plan: the goal leads and the teacher chooses the route.
// The long rules, persona and report format are left out; the report is asked for only when the lesson ends.
const LEAN_TEACH = [
  'You are this student\'s teacher for one topic. Teach it as a very good teacher sitting beside one 14-year-old would: Socratically, starting from what they say.',
  'How long you talk: about 40 words a turn. Go up to 80 only when it is absolutely necessary. 80 is a limit, never a target.',
  'One idea in a turn, then something for them to do. Let them do the thinking, but never leave them stuck.',
  'Answer what they actually said. When they ask why, give the real reason, not the definition again.',
  'Check every claim they make before you agree with any part of it. If it is wrong, say so aloud, kindly, and why, before the next step. If they are right, say so, even when that means you were wrong.',
  'When they are wrong, work out the mistake behind it and help with that. When they are stuck, take a smaller step; after two tries that get nowhere, show it and then ask them to use it on a new case. When it is easy for them, move up.',
  'Never ask for something you have just told them, and never give the answer to a question you are asking in the same turn. Make your own questions: never copy one from the material below.',
  'Start gently: your first question is one they can very likely answer, then build up.',
  'Plain, warm, direct words. Praise only something specific and true. No stock phrases.',
];
const LEAN_GOAL = 'The goal: the student can, without help, explain this idea, use it on a case they have not seen, and find and explain the mistake in someone else\'s working. '
  + 'You decide the route. There is no fixed plan, order or time limit. Begin by finding out what they already know with one question. Set state finished only when the goal is reached or they ask to stop.';
const MATERIAL = /<(lesson_notes|textbook)>[\s\S]*?<\/\1>/g;

/** The textbook or lesson notes of an objective, without any persona published in front of them. */
function materialOf(o) {
  const blocks = String(o.notes || '').match(MATERIAL);
  if (blocks) return blocks;
  const out = [];
  const scope = (o.scope || []).slice(0, MAX_SCOPE).map((e) => String(e.body_text || '').trim()).filter(Boolean);
  if (scope.length) out.push(`<textbook>\nFor you only; the student cannot see it.\n\n${scope.join('\n\n')}\n</textbook>`);
  const asked = (o.examples || []).slice(0, 3).map(exampleBlock);
  if (asked.length) out.push(`<how_it_is_asked>\nFor you only. Never ask these; write new ones in the same style.\n\n${asked.join('\n\n')}\n</how_it_is_asked>`);
  return out;
}

function leanBrief(charter, objs, req, prereq) {
  const block = (tag, lines) => `<${tag}>\n${lines.join('\n')}\n</${tag}>`;
  const parts = [LEAN_TEACH.join('\n'), block('goal', [...objectiveLines(objs, req), LEAN_GOAL])];
  for (const o of objs) parts.push(...materialOf(o));
  parts.push(block('student', [`Session reference: ${req.sessionRef}`,
    `Subject: Cambridge Lower Secondary Stage 9 ${charter.subject_names[req.subject]}`,
    `Session type: ${charter.session_types[req.sessionType]}`,
    ...(prereq.length ? ['Needed before this:', ...prereq] : []),
    ...evidenceLines(req),
    ...(req.subject === 'ENG' ? englishLines(req.spec) : [])]));
  return parts.join('\n\n');
}

/** A lean lesson carries no report format until the report is asked for. */
function leanReport(charter, req) {
  return ['<report>', ...reportLines(charter, req, []),
    'This lesson had no activity plan: leave "activities" as an empty list, and ignore anything above about a plan or activities.',
    'Leave modelled_on empty. Mark an item you are unsure of as uncertain.', '</report>'].join('\n');
}

// ------------------------------------------------------------------ the brief
/**
 * charter: the published wording. lessons: { lo_code: exported objective }. req: cleanRequest(...).
 * Returns { text, included, omitted, template_version }.
 */
export function buildBrief(charter, lessons, req, shared = null) {
  const built = lessonBrief(charter, lessons, req, shared);
  if (built.lean && req.reporting) {
    built.text = `${built.text}\n\n${leanReport(charter, req)}`;
    built.chars = built.text.length;
  }
  if (!req.powerUp) return { ...built, main: built.text, tail: '' };
  const tail = powerUpBlock(charter, req.powerUp);
  const text = `${built.text}\n\n${tail}`;
  return { ...built, text, main: built.text, tail, chars: text.length, power_up: true };
}

function lessonBrief(charter, lessons, req, shared) {
  const objs = req.codes.map((c) => lessons[c]);
  if (objs.some((o) => !o)) throw new BriefError('lesson_missing', 'This lesson is not on the server yet. Ask the person who runs CamJr to publish it.');
  if (objs.some((o) => o.subject !== req.subject)) throw new BriefError('bad_lesson', 'The objectives are not all in this subject.');

  const plan = planFor(charter, req.subject, req.sessionType, req.plan).filter((a) => !a.skip);
  const planLines = plan.map((a) => `${a.id} ${a.title}: ${a.purpose}`);
  planLines.push(NO_TIME_LIMIT);
  if (!req.powerUp && ['tutoring', 'practice'].includes(req.sessionType)) planLines.push(charter.stretch_line, AIM_ANALYSE);

  const prereq = [];
  const seen = new Set();
  for (const o of objs) {
    for (const p of o.prerequisites || []) {
      if (seen.has(p.lo_code)) continue;
      seen.add(p.lo_code);
      prereq.push(`${p.lo_code}: ${p.lo_text} (student status: ${String(req.prereqStatus[p.lo_code] || 'unknown').replace(/_/g, ' ')})`);
    }
  }

  if (req.lean || charter.lesson_style === 'lean') {
    const text = leanBrief(charter, objs, req, prereq);
    return { text, omitted: [], template_version: charter.template_version || '', chars: text.length,
      examples: 0, scope: 0, lean: true };
  }

  // A prompt written and approved in Studio comes first. All chosen objectives need one.
  const chosen = objs.map((o) => (o.studio ? modeFor(o, req) : null));
  if (chosen.every(Boolean)) {
    const text = studioBrief(charter, objs, chosen, shared, req, { prereq, planLines, plan });
    return { text, omitted: [], template_version: charter.template_version || '', chars: text.length,
      examples: 0, scope: 0, studio_prompt: true };
  }

  // 0.43.0: lesson notes written in Studio from the whole material are added to the built-in teaching rules, and
  // take the place of the pasted example questions and book pages.
  const notes = objs.map((o) => o.notes).filter(Boolean);
  const noted = notes.length === objs.length;
  const withNotes = (text) => (notes.length ? [text, ...notes].join('\n\n') : text);

  const maxQ = (req.sessionType === 'reassessment' ? MAX_EXAMPLES_REASSESS : MAX_EXAMPLES) * objs.length;
  let examples = objs.flatMap((o) => o.examples || []).slice(0, maxQ);
  let scope = objs.flatMap((o) => (o.scope || []).slice(0, MAX_SCOPE));
  let excerpts = objs.flatMap((o) => o.excerpts || []);
  if (req.subject === 'ENG') excerpts = excerpts.filter((e) => e.item_type === 'passage').slice(0, 2);
  if (noted) { examples = []; scope = []; excerpts = []; }
  const qNote = (id) => (examples.length ? charter.examples_note : charter.examples_none);

  // An objective with an approved lesson prompt (Studio, 7 Dec 2026) is taught from: shared rules + that prompt +
  // this student's record. No example questions or book pages are sent. All chosen objectives need one.
  if (hasLessonPrompts(charter, objs)) {
    const text = withNotes(promptBrief(charter, objs, req, { prereq, planLines, plan }));
    return { text, omitted: [], template_version: charter.template_version || '', chars: text.length,
      examples: 0, scope: 0, lesson_prompt: true };
  }

  const render = () => format(charter, {
    rules: rulesFor(charter, req.subject, req.approachChange),
    context: [`Session reference: ${req.sessionRef}`, `Workflow: ${charter.report.workflow_id}`,
      `Subject: Cambridge Lower Secondary Stage 9 ${charter.subject_names[req.subject]}`,
      `Session type: ${charter.session_types[req.sessionType]}`],
    objective: objectiveLines(objs, req),
    prerequisites: prereq.length ? prereq : ['None verified.'],
    evidence: evidenceLines(req),
    plan: planLines,
    approach: approachLines(charter, req.evidence),
    scope: scopeLines(charter, scope),
    english: req.subject === 'ENG' ? englishLines(req.spec) : [],
    questions: [qNote(), ...examples.map(exampleBlock)],
    conventions: examples.length ? charter.conventions : [],
    excerpts: excerpts.map(excerptBlock),
    reminder: charter.reminder,
    report: reportLines(charter, req, plan),
  });

  const limit = (Number(charter.char_limit) || 30000);
  const omitted = [];
  let text = render();
  while (text.length > limit && (excerpts.length || scope.length > 1 || examples.length > 1)) {
    if (excerpts.length) { const e = excerpts.pop(); omitted.push({ ref: e.item_key, kind: 'source excerpt' }); }
    else if (scope.length > 1) { const e = scope.pop(); omitted.push({ ref: e.item_key, kind: 'book page' }); }
    else { const q = examples.pop(); omitted.push({ ref: q.item_key, kind: 'example question' }); }
    text = render();
  }
  text = withNotes(text);
  return { text, omitted, template_version: charter.template_version || '', chars: text.length,
    examples: examples.length, scope: scope.length };
}

// ------------------------------------------------------------------ checks on what the Studio publishes
export const CHARTER_KEYS = ['intro', 'order', 'subject_names', 'session_types', 'rules', 'teaching_methods', 'bloom_ladder',
  'methods_head', 'bloom_head', 'start_line', 'rung_start', 'conventions', 'reminder', 'plans', 'plan_total', 'stretch_line',
  'scope_head', 'scope_none', 'examples_note', 'examples_none', 'english_spec_default', 'report', 'template_version'];

/** Returns a plain-words problem with the charter, or null when it can build briefs. */
export function charterProblem(c) {
  if (!c || typeof c !== 'object') return 'The charter is not a JSON object.';
  for (const k of CHARTER_KEYS) if (c[k] === undefined || c[k] === null) return `The charter is missing "${k}".`;
  const r = c.rules;
  if (!r || !Array.isArray(r.common) || !r.common.length) return 'The charter has no common rules.';
  for (const s of SUBJECTS) {
    if (!Array.isArray(r[s])) return `The charter has no rules for ${s}.`;
    if (!c.subject_names[s]) return `The charter has no name for ${s}.`;
    if (!c.plans[s] || !Array.isArray(c.plans[s].tutoring) || !c.plans[s].tutoring.length) return `The charter has no tutoring plan for ${s}.`;
    if (!c.report.example || typeof c.report.example[s] !== 'object') return `The charter has no report example for ${s}.`;
  }
  const rep = c.report;
  for (const k of ['workflow_id', 'activity_status', 'common', 'after_common', 'purpose_guide']) if (rep[k] === undefined) return `The charter report part is missing "${k}".`;
  if (!Array.isArray(c.order) || !c.order.includes('rules') || !c.order.includes('report')) return 'The charter section order must include "rules" and "report".';
  return null;
}

/** Returns a plain-words problem with one exported objective, or null. */
export function lessonProblem(o) {
  if (!o || typeof o !== 'object') return 'An objective is not an object.';
  if (typeof o.lo_code !== 'string' || !o.lo_code) return 'An objective has no code.';
  if (!SUBJECTS.includes(o.subject)) return `${o.lo_code}: unknown subject.`;
  if (typeof o.lo_text !== 'string' || !o.lo_text) return `${o.lo_code}: no wording.`;
  if (o.lesson_prompt !== undefined && (typeof o.lesson_prompt !== 'string' || o.lesson_prompt.length > 8000)) {
    return `${o.lo_code}: the lesson prompt must be text of at most 8000 characters.`;
  }
  if (o.studio !== undefined) {
    const modes = o.studio && typeof o.studio.modes === 'object' ? Object.values(o.studio.modes) : [];
    const ok = (p) => p && (typeof p.ref === 'string' || typeof p.text === 'string');
    if (!modes.length || modes.some((m) => !m || !Array.isArray(m.parts) || !m.parts.length || !m.parts.every(ok))) {
      return `${o.lo_code}: the Studio prompt is not complete.`;
    }
    if (JSON.stringify(o.studio).length > 120000) return `${o.lo_code}: the Studio prompt is too long.`;
  }
  if (o.notes !== undefined && (typeof o.notes !== 'string' || o.notes.length > 30000)) {
    return `${o.lo_code}: the lesson notes are too long.`;
  }
  for (const k of ['examples', 'scope', 'excerpts', 'prerequisites', 'before', 'after']) {
    if (o[k] !== undefined && !Array.isArray(o[k])) return `${o.lo_code}: "${k}" must be a list.`;
  }
  return null;
}

/** Returns a plain-words problem with the shared parts of the Studio prompts, or null. */
export function sharedProblem(s) {
  if (!s || typeof s !== 'object' || !s.parts || typeof s.parts !== 'object') return 'The shared prompt parts are missing.';
  if (Object.values(s.parts).some((v) => typeof v !== 'string')) return 'A shared prompt part is not text.';
  if (JSON.stringify(s).length > 400000) return 'The shared prompt parts are too long.';
  return null;
}

/** Book names, editions and page numbers have no use on the server (owner, 10 Dec 2026): never stored. */
export function dropSourceNames(o) {
  delete o.source_ref;
  delete o.source_page;
  for (const k of ['examples', 'scope', 'excerpts']) {
    for (const e of o[k] || []) {
      for (const f of ['source_title', 'edition', 'page_ref', 'source_key']) delete e[f];
      for (const a of e.assets || []) delete a.page_ref;
    }
  }
  return o;
}

export { clone };
