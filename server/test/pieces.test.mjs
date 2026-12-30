import test from 'node:test';
import assert from 'node:assert/strict';
import * as p from '../src/pieces.js';
import { lessonBrief, cleanRequest, textKind, TEXT_KINDS } from '../src/brief.js';
import { RULES, lesson } from './lesson_fixture.mjs';

const SCREEN = '<say></say> <notebook action="new"></notebook> <state> <heard> <learned> [passage] [/passage]';
/** Everything Studio would publish for a task, each with words of its own. */
function publish(task) {
  const have = {};
  for (const [id, piece] of Object.entries(p.PIECES)) {
    if (!piece.tasks.includes(task)) continue;
    have[`piece_${id}`] = id === 'buttons' ? { one_new: 'NEW', one_hint: 'HINT', one_dunno: 'DUNNO', one_wrong: 'WRONG', one_stuck: 'STUCK', tasks: piece.tasks }
      : { text: id === 'screen' ? SCREEN : `PIECE-${id}`, tasks: piece.tasks };
  }
  have[`page_${task}`] = { text: `PAGE-${task} <powerup phase= found= <heard> <session_report></session_report> {purpose} {result}`,
    who: `WHO-${task}`, job: 'JOB', finish_line: 'FINISH', additions_head: 'ADD', power_used: 'USED', power_back: 'BACK', power_cracked: 'CRACKED' };
  return have;
}

test('pieces: nothing changes until everything a task needs is published', () => {
  const have = publish('lesson');
  assert.ok(p.assemble(have, 'lesson'));
  assert.equal(p.assemble(have, 'powerup'), null);
  delete have.piece_english;
  assert.equal(p.assemble(have, 'lesson'), null);
});

test('pieces: a lesson is built from its ticked pieces and its page', () => {
  const o = lesson('9Ni.01', 'MATH');
  const o2 = o.lo_code ? o : Object.values(o)[0];
  const req = cleanRequest({ subject: 'MATH', lo_codes: [o2.lo_code] });
  const base = { rules: RULES, persona: null, general: '', topics: {} };
  const before = lessonBrief({ [o2.lo_code]: o2 }, req, base);
  assert.deepEqual(lessonBrief({ [o2.lo_code]: o2 }, req, { ...base, pieces: {} }), before);
  const got = lessonBrief({ [o2.lo_code]: o2 }, req, { ...base, pieces: publish('lesson') }, { pressed: 'hint' });
  assert.match(got.blocks[0], /^PIECE-age\n\nPIECE-csafe\n\nPIECE-safe/);
  assert.match(got.blocks[0], /PAGE-lesson/);
  assert.doesNotMatch(got.blocks[0], /PIECE-english|PIECE-json|HINT/);
  assert.match(got.blocks[1], /FINISH/);
  assert.match(got.note, /HINT/);
});

test('pieces: locked ticks and lost screen tags are refused', () => {
  assert.match(p.problem('piece_csafe', { text: 'x', tasks: ['lesson'] }), /cannot be taken off/);
  assert.match(p.problem('piece_screen', { text: 'no tags', tasks: ['lesson', 'powerup'] }), /lost <say>/);
  assert.equal(p.problem('page_writer', { who: 'w', job: 'j' }), '');
});

test('pieces: the same line said twice to one task is refused', () => {
  const line = 'Keep everything suitable for this age and never produce violent content.';
  const have = { piece_safe: { text: line, tasks: p.PIECES.safe.tasks } };
  assert.match(p.repeatProblem(have, 'page_lesson', { text: `- ${line}` }), /also said in the piece "safe"/);
  assert.equal(p.repeatProblem(have, 'page_copy_paper', { text: line }), '');      // that task does not get the piece
});

test("report: the example has the learner's two lines and no made-up length, whatever Studio published", () => {
  for (const subject of ['MATH', 'ENG', 'SCI']) {
    const o2 = lesson('9Ni.01', { subject });
    const old = JSON.stringify({ duration_minutes: 45, errors_observed: [], items: [{ lo_code: '{{LO}}' }],
      summary: { practised: '', strengths: '', gaps: '', next_step: '' } });
    const rules = { ...RULES, [`example_${subject.toLowerCase()}`]: old };
    const req = cleanRequest({ subject, lo_codes: [o2.lo_code] });
    const { note } = lessonBrief({ [o2.lo_code]: o2 }, req, { rules, persona: null, general: '', topics: {} }, { reporting: true });
    assert.match(note, /"student_well": "</);
    assert.match(note, /"student_next": "</);
    assert.match(note, /"duration_minutes": null/);
  }
});

test('power up: no hints on its own page - the learner answers, or goes to the lesson', () => {
  const o = lesson('9Ni.01');
  const req = cleanRequest({ subject: 'MATH', lo_codes: [o.lo_code],
    power_up: { kind: 'method', stage: 'spotted', description: 'Adds the powers', question: 'q', answer: 'a', used: [] } });
  assert.ok(req.powerUp);
  const all = { rules: RULES, persona: null, general: '', topics: {}, pieces: publish('powerup') };
  const note = (turn) => lessonBrief({ [o.lo_code]: o }, req, all, turn).note;
  assert.equal(note({ pressed: 'hint' }), '');
  assert.equal(note({ pressed: 'dunno' }), '');
  assert.equal(note({ stuck: 3 }), '');
  assert.match(note({ pressed: 'wrong' }), /WRONG/);
});

test('english: the objective decides the kind of text, or else chance; a choice someone made wins', () => {
  const o = lesson('9Rv.01', { subject: 'ENG' });
  const child = (more, rules = RULES) => lessonBrief({ [o.lo_code]: o }, cleanRequest({ subject: 'ENG', lo_codes: [o.lo_code], ...more }),
    { rules, persona: null, general: '', topics: {} }).blocks[2];
  const one = child({ session_ref: 'S-1' });
  assert.match(one, /Text type: the kind the objective calls for/);
  assert.ok(one.includes(`no one kind: ${textKind('S-1')}`));
  assert.doesNotMatch(one, /non-fiction article|to inform and persuade/);
  assert.equal(child({ session_ref: 'S-1' }), one);                       // the same all through a lesson
  assert.match(child({ english_spec: { text_type: 'a letter' } }), /Text type: a letter/);
  const count = {};
  for (let i = 0; i < 1200; i += 1) { const k = textKind(`S9-20261230-${i}`); count[k] = (count[k] || 0) + 1; }
  assert.equal(Object.keys(count).length, TEXT_KINDS.length);
  assert.ok(Math.min(...Object.values(count)) > 50 && Math.max(...Object.values(count)) < 170);
});
