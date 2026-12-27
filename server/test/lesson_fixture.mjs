// Test-only data: tutor instructions (NOT the real wording) and topics in the shape the Studio publishes.
import { BEFORE } from '../src/before.js';

export const RULES = { safety: `SAFETY-WORDS ${'stay safe. '.repeat(30)}`, teaching: 'TEACHING-WORDS', levels: 'LEVEL-WORDS', english: 'ENGLISH-WORDS',
  additions_head: 'OWNER-WINS', check_wrong_text: 'CHECK-FIRST', check_wrong: false, one_new: 'NEW-LINE', one_hint: 'HINT-LINE',
  one_dunno: 'DUNNO-LINE', one_wrong: 'WRONG-LINE', one_stuck: 'STUCK-LINE', power_up: 'POWER-WORDS', report: 'REPORT-WORDS', marks: 'MARKS-WORDS',
  ...Object.fromEntries(Object.entries(BEFORE).filter(([k]) => k !== 'marks')) };

export const lesson = (code, over = {}) => ({
  lo_code: code, subject: 'MATH', lo_text: `Objective text for ${code}`, plain_language: 'In plain words',
  topic_name: 'Number', before: ['M1.0 Earlier thing'], after: ['M3.0 Later thing'],
  prerequisites: [{ lo_code: 'M0.1', lo_text: 'Add whole numbers' }],
  ...over,
});
