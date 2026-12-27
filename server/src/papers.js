// Practice papers (27 Dec 2026): the learner's app names a published instruction and gives the values that go in it.
// The wording is Studio's. A value is text, a list of values (one per line), or {use, values}: another published box.
import { PAPER_FIELDS } from './instructions.js';

const MAX = 60000;

function fill(wording, name, values, depth) {
  if (depth > 3 || !PAPER_FIELDS.includes(name) || typeof wording[name] !== 'string') return null;
  const given = values && typeof values === 'object' ? values : {};
  const text = (v) => {
    if (typeof v === 'string' || typeof v === 'number') return String(v);
    if (Array.isArray(v)) return v.map(text).join('\n');
    if (v && typeof v === 'object' && v.join) return v.join.map(text).join('');
    return v && typeof v === 'object' ? fill(wording, v.use, v.values, depth + 1) || '' : '';
  };
  return wording[name].replace(/\{([a-z_0-9]+)\}/g, (whole, key) => (Object.hasOwn(given, key) ? text(given[key]) : whole));
}

/** The messages to send, or null to use the app's own (an unknown or oversized request). */
export function fillPaper(wording, paper, messages) {
  const said = fill(wording, paper && paper.use, paper && paper.values, 0);
  if (!said || said.length > MAX || !wording.safety) return null;
  return [{ role: 'system', content: wording.safety }, { role: 'user', content: said }];
}
