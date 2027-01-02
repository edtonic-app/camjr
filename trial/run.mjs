import { readFileSync } from 'node:fs';
const jobs = JSON.parse(readFileSync(new URL('./games.json', import.meta.url)));
await Promise.all(jobs.map(async (j) => {
  const t = Date.now(); let out;
  try {
    const r = await fetch('https://openrouter.ai/api/v1/chat/completions', { method: 'POST',
      headers: { authorization: `Bearer ${process.env.OPENROUTER_KEY}`, 'content-type': 'application/json' },
      body: JSON.stringify(j.body), signal: AbortSignal.timeout(200000) });
    const d = await r.json(); const c = d.choices && d.choices[0];
    out = { s: (Date.now() - t) / 1000, finish: c && c.finish_reason, usage: d.usage, error: d.error && d.error.message, text: c && c.message.content };
  } catch (e) { out = { s: (Date.now() - t) / 1000, error: String(e) }; }
  console.log('RESULT ' + Buffer.from(JSON.stringify({ name: j.name, ...out })).toString('base64'));
}));
