import test from 'node:test';
import assert from 'node:assert/strict';
import * as p from '../src/pieces.js';
import { lessonBrief, cleanRequest } from '../src/brief.js';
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
