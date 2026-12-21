// The server's copy of the mastery rules must give exactly the answers the Python app gives.
// test/fixtures/scoring_cases.json is written by tests/gen_scoring_fixtures.py (random evidence + the Python answer).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { evaluate, prepare, bloomBreakdown, whole, questionId } from '../src/rules/scoring.js';

const fixture = JSON.parse(readFileSync(new URL('./fixtures/scoring_cases.json', import.meta.url), 'utf8'));
const FIELDS = ['status', 'mastery_stage', 'overall_score_pct', 'latest_score_pct', 'provisional_at', 'confirmed_at', 'ever_confirmed',
  'retention_status', 'retention_interval_days', 'next_review_at', 'consecutive_low', 'conflict_flag', 'pending_review_count',
  'status_reason', 'evidence_count', 'last_evidence_at'];

test(`the JavaScript rules match the Python rules on ${fixture.cases.length} random cases, field by field`, () => {
  const wrong = [];
  fixture.cases.forEach((c, i) => {
    const rows = c.rows.map(prepare);
    const got = evaluate(rows, c.activity, c.now, fixture.day_offset);
    for (const f of FIELDS) {
      const a = got[f], b = c.expected[f];
      const same = typeof a === 'number' && typeof b === 'number' ? Math.abs(a - b) < 1e-9 : a === b;
      if (!same) wrong.push(`case ${i} ${f}: js=${JSON.stringify(a)} python=${JSON.stringify(b)}`);
    }
    const bl = bloomBreakdown(rows);
    for (const k of Object.keys(c.bloom)) {
      const a = bl[k], b = c.bloom[k];
      if (!(a === b || (a !== null && b !== null && Math.abs(a - b) < 1e-9))) wrong.push(`case ${i} bloom ${k}: js=${a} python=${b}`);
    }
  });
  assert.deepEqual(wrong.slice(0, 10), []);
});

test('the random cases reach every outcome, so the comparison above means something', () => {
  const seen = new Set();
  for (const c of fixture.cases) { const e = c.expected; seen.add(e.status); seen.add('m:' + e.mastery_stage); seen.add('r:' + e.retention_status); if (e.conflict_flag) seen.add('conflict'); }
  for (const k of ['not_started', 'introduced', 'practising', 'demonstrated_understanding', 'needs_review', 'm:provisional', 'm:confirmed',
    'r:scheduled', 'r:due', 'r:retained', 'r:declined', 'conflict']) assert.ok(seen.has(k), k);
});

test('halves round to the even number, as in Python', () => {
  assert.equal(whole(62.5), '62');
  assert.equal(whole(63.5), '64');
  assert.equal(whole(79.4), '79');
  assert.equal(whole(80), '80');
});

test('the same question is recognised across spelling of spaces, case and punctuation, and the key wins', () => {
  assert.equal(questionId({ question_text: 'What is 3 + 4?' }), questionId({ question_text: 'what is 3 4' }));
  assert.equal(questionId({ question_text: 'Find  X!' }), questionId({ question_text: 'find x' }));
  assert.notEqual(questionId({ question_text: 'find x' }), questionId({ question_text: 'find y' }));
  assert.equal(questionId({ question_key: 'K1', question_text: 'a' }), questionId({ question_key: 'K1', question_text: 'b' }));
  assert.equal(questionId({ question_text: 'Définir la vitesse' }), questionId({ question_text: 'définir la « vitesse »' }));
});

// A plain story, written by hand: not from the Python run.
const E = (over) => prepare({ evidence_id: 1, session_id: 1, purpose: 'assessment', review_status: 'accepted', support_level: 'independent',
  item_authoritative: 1, uncertain: 0, unfamiliar_context: 0, accepted_marks_awarded: 4, accepted_marks_available: 5, question_key: 'a', session_date: 1_800_000_000, ...over });
const D = 86400;
test('a hand-made story: first assessment 80%, a second on a later day with new questions and an unfamiliar one confirms mastery', () => {
  const t0 = 1_800_000_000;
  const rows = [E({}), E({ evidence_id: 2, session_id: 2, session_date: t0 + 2 * D, question_key: 'b', unfamiliar_context: 1 })];
  const r = evaluate(rows, 2, t0 + 3 * D);
  assert.equal(r.status, 'demonstrated_understanding');
  assert.equal(r.mastery_stage, 'confirmed');
  assert.equal(r.retention_status, 'scheduled');
  assert.equal(r.retention_interval_days, 7);
  assert.equal(r.next_review_at, t0 + 2 * D + 7 * D);
  assert.equal(evaluate(rows, 2, t0 + 20 * D).retention_status, 'due');
  // the same question again, or the same day, or no unfamiliar item: stays provisional
  assert.equal(evaluate([E({}), E({ evidence_id: 2, session_id: 2, session_date: t0 + 2 * D, unfamiliar_context: 1 })], 2, t0).mastery_stage, 'provisional');
  assert.equal(evaluate([E({}), E({ evidence_id: 2, session_id: 2, session_date: t0 + 60, question_key: 'b', unfamiliar_context: 1 })], 2, t0).mastery_stage, 'provisional');
  assert.equal(evaluate([E({}), E({ evidence_id: 2, session_id: 2, session_date: t0 + 2 * D, question_key: 'b' })], 2, t0).mastery_stage, 'provisional');
  // a failed retention check keeps the confirmation on record but sends the topic back for review
  const failed = [...rows, E({ evidence_id: 3, session_id: 3, purpose: 'retrieval', session_date: t0 + 10 * D, question_key: 'c', accepted_marks_awarded: 1 })];
  const f = evaluate(failed, 3, t0 + 11 * D);
  assert.equal(f.status, 'needs_review');
  assert.equal(f.retention_status, 'declined');
  assert.equal(f.ever_confirmed, 1);
});
test('hinted help and answers waiting for review never count towards a score', () => {
  assert.equal(evaluate([E({ support_level: 'hinted' })], 0, 0).latest_score_pct, null);
  const p = evaluate([E({ review_status: 'pending_review' })], 0, 0);
  assert.equal(p.status, 'introduced');
  assert.equal(p.pending_review_count, 1);
  assert.equal(evaluate([], 0, 0).status, 'not_started');
});
