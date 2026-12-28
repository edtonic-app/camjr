import test from 'node:test';
import assert from 'node:assert/strict';
import { fillPaper } from '../src/papers.js';
import { partProblem } from '../src/instructions.js';
import { RULES } from './lesson_fixture.mjs';

test('a practice paper request is filled from the published wording, and only from it', () => {
  const words = { safety: 'SAFE', marker: 'Mark {subject}. {extra} {items} {"json": 1} {unknown}', remark_note: 'NOTE {reason}' };
  const got = fillPaper(words, { use: 'marker', values: { subject: 'Maths', items: ['a {subject}', 'b'], extra: { use: 'remark_note', values: { reason: 'R' } } } });
  assert.equal(got.length, 1);                                // the task's own system text is added by the server
  assert.equal(got[0].content, 'Mark Maths. NOTE R a {subject}\nb {"json": 1} {unknown}');
  assert.equal(fillPaper(words, { use: '__proto__', values: {} }), null);
  assert.equal(fillPaper(words, { use: 'solver', values: {} }), null);
});

test('a publish that loses what the app reads is refused', () => {
  assert.equal(partProblem('rules', RULES), '');
  for (const [k, gone] of [['layout', '<state>'], ['power_tag', '<powerup'], ['report_format', '{result}'], ['report_fix', '<session_report>']]) {
    assert.match(partProblem('rules', { ...RULES, [k]: RULES[k].split(gone).join('') }), /which the app needs/);
  }
  assert.match(partProblem('rules', { ...RULES, example_eng: '{' }), /not valid JSON/);
  assert.match(partProblem('rules', { ...RULES, example_math: RULES.example_math.replace('"student_answer"', '"answer"') }), /student_answer/);
});
