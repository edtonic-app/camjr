// One turn of a trial of the unpublished prompts, on made-up children. Not part of the app; branch trial/prompts only.
import fs from 'node:fs';
import { lessonBrief, cleanRequest } from '../server/src/brief.js';
import * as pieces from '../server/src/pieces.js';
const parts = JSON.parse(fs.readFileSync('trial/parts.json')), state = JSON.parse(fs.readFileSync('trial/state.json'));
const CAP = 25 / 90;                                                  // the owner's limit: 25 rupees
const MODEL = { MATH: 'deepseek/deepseek-v4.1-flash', SCI: 'google/gemini-3.8-flash', ENG: 'anthropic/claude-haiku-5.5' };
const CARE = (() => { const s = fs.readFileSync('server/src/index.js', 'utf8'); return eval(s.match(/const CARE_LINE = ([\s\S]*?);\n/)[1]); })();
let spent = state.spent_usd;
async function ask(messages, subject, max = 2000) {
  if (spent >= CAP) return { error: 'spending limit reached' };
  if (process.env.DRY) return { dry: messages };
  const res = await fetch('https://openrouter.ai/api/v1/chat/completions', { method: 'POST',
    headers: { authorization: `Bearer ${process.env.OPENROUTER_KEY}`, 'content-type': 'application/json', 'X-Title': 'CamJr trial' },
    body: JSON.stringify({ model: MODEL[subject], messages, max_tokens: max, reasoning: { effort: 'low', exclude: true }, usage: { include: true } }) });
  const d = await res.json().catch(() => null);
  if (!d || !d.choices) return { error: (d && d.error && d.error.message) || `HTTP ${res.status}` };
  spent += (d.usage && d.usage.cost) || 0;
  return { text: d.choices[0].message.content, finish: d.choices[0].finish_reason, model: d.model, in: d.usage.prompt_tokens, out: d.usage.completion_tokens, usd: d.usage.cost };
}
const out = {};
for (const c of state.chats) {
  const last = c.messages[c.messages.length - 1];
  if (c.done || last.role !== 'user') continue;
  const reporting = last.content === 'END SESSION';
  const req = cleanRequest(c.req);
  const pressed = { 'Give me a different question.': 'new', 'Give me a hint.': 'hint', 'Something is wrong with this question.': 'wrong' }[last.content] || '';
  const one = lessonBrief({ [c.lesson.lo_code]: c.lesson }, req, { rules: parts.rules, persona: null, general: '', topics: { [c.lesson.lo_code]: c.topic }, pieces: parts.pieces },
    { pressed, reporting, stuck: !pressed && (c.stuck || 0) >= 2 });
  const msgs = [{ role: 'system', content: one.blocks.join('\n\n') }, ...c.messages.slice(0, -1), { role: 'user', content: one.note ? `${last.content}\n\n${one.note}` : last.content }];
  out[c.id] = await ask(msgs, c.req.subject, reporting ? 16000 : c.req.subject === 'ENG' ? 4000 : 2000);
}
for (const j of state.jobs) {
  if (j.done) continue;
  const set = pieces.assemble(parts.pieces, j.task);
  const system = [...pieces.words(set, pieces.notFor(j.subject)), set.page.who, ...(['marker', 'essay'].includes(j.task) ? [CARE] : [])].join('\n\n');
  const user = Object.entries(j.fill).reduce((t, [k, v]) => t.split(`{${k}}`).join(v), set.page.job);
  out[j.id] = await ask([{ role: 'system', content: system }, { role: 'user', content: user }], j.subject);
}
console.log(`@@@${JSON.stringify({ spent_usd: spent, out })}@@@`);
