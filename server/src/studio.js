// CamJr Studio's side of the server: who may use it, its AI calls (with a monthly spending cap), and the money log.
// The books, papers, extracted text, approvals and prompt drafts stay in the owner's Google Drive: nothing here keeps
// them (drive.js passes them between the Drive and invited people). Pages sent for reading pass through to the AI and are not stored. Only the numbers of each call are kept.

import { driveRoutes, driveStatus } from './drive.js';

export const PERMISSIONS = ['upload', 'process', 'review', 'approve', 'map', 'prompts_edit', 'prompts_approve',
  'persona_edit', 'persona_approve', 'publish', 'manage_users', 'accounting', 'settings'];
export const DEFAULT_ROLES = {
  administrator: PERMISSIONS,
  subject_expert: ['upload', 'process', 'review', 'approve', 'map'],
  prompt_engineer: ['process', 'prompts_edit', 'persona_edit', 'prompts_approve', 'persona_approve'],
};
export const DEFAULT_MODEL = 'anthropic/claude-haiku-5.5';
// 0.47.0: quick reference sheets made by an image model. The text default must never be used for a picture.
export const IMAGE_MODEL = 'openai/gpt-image-2.6-sunburst';
const CHECK_MODEL = 'anthropic/claude-sonnet-5.5';
export const DEFAULT_CONF = { cap_inr: 2000, reserve_inr: 3, roles: DEFAULT_ROLES, models: { default: DEFAULT_MODEL } };

const TOKEN_SECONDS = 30 * 86400;          // the user is checked against the list on every request as well
const IST = 19800;                          // the cap and the monthly totals go by Indian time
const TASKS = { extract: 'process', mapping: 'process', generate: 'process', maths_test: 'process',
  prompt_test: 'prompts_edit', simulate: 'persona_edit',
  notes: 'process', notes_check: 'process', exam_style: 'process', exam_report: 'process', villain: 'process', blueprint: 'process',
  quick_ref: 'process', quick_ref_check: 'process', plain_words: 'process' };
const MAX_OUT = 32000;

export async function studioConf(env) {
  const row = await env.DB.prepare('SELECT json FROM studio_conf WHERE id = 1').first();
  const own = row ? JSON.parse(row.json) : {};
  return { ...DEFAULT_CONF, ...own, roles: { ...DEFAULT_ROLES, ...(own.roles || {}), administrator: PERMISSIONS },
    models: { default: DEFAULT_MODEL, ...(own.models || {}) } };
}

const permissionsOf = (conf, roles) => [...new Set(roles.flatMap((r) => conf.roles[r] || []))];

const b64u = (text) => btoa(String.fromCharCode(...new TextEncoder().encode(text))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
const unb64u = (text) => new TextDecoder().decode(Uint8Array.from(atob(text.replace(/-/g, '+').replace(/_/g, '/')), (c) => c.charCodeAt(0)));

export async function studioToken(env, h, email) {
  const exp = h.now() + TOKEN_SECONDS;
  return `T.${b64u(email)}.${exp}.${await h.hmac(env.TOKEN_SECRET, `studio:${email}:${exp}`)}`;
}

export async function studioMember(env, email) {
  return env.DB.prepare('SELECT * FROM studio_users WHERE email = ? AND active = 1').bind(String(email).toLowerCase()).first();
}

/** Who is asking: the owner (admin key) or a signed-in person on the list. */
export async function studioUser(request, env, h) {
  const conf = await studioConf(env);
  const key = request.headers.get('x-admin-key');
  if (key) {
    h.requireAdmin(request, env);
    return { email: 'owner', name: 'Owner', roles: ['administrator'], permissions: PERMISSIONS, owner: true, conf };
  }
  const auth = request.headers.get('authorization') || '';
  const parts = (auth.startsWith('Bearer ') ? auth.slice(7).trim() : '').split('.');
  const out = () => new h.HttpError(401, 'studio_signed_out', 'Please sign in to CamJr Studio with Google again.');
  if (parts.length !== 4 || parts[0] !== 'T') throw out();
  let email;
  try { email = unb64u(parts[1]); } catch (e) { throw out(); }
  if (!(Number(parts[2]) > h.now()) || !h.sameText(parts[3], await h.hmac(env.TOKEN_SECRET, `studio:${email}:${parts[2]}`))) throw out();
  const row = await studioMember(env, email);
  if (!row) throw new h.HttpError(403, 'not_a_member', 'You are no longer on the list of Studio users.');
  const roles = JSON.parse(row.roles || '[]');
  return { email: row.email, name: row.name || row.email, roles, permissions: permissionsOf(conf, roles), owner: false, conf };
}

export function need(user, h, permission) {
  if (!user.permissions.includes(permission)) throw new h.HttpError(403, 'not_allowed', 'Your role does not allow this.');
}

export function monthStart(t, offset = 0) {
  const d = new Date((t + IST) * 1000);
  return Math.floor(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + offset, 1) / 1000) - IST;
}

async function spentThisMonth(env, h) {
  const row = await env.DB.prepare(`SELECT COALESCE(SUM(cost_usd * inr_per_usd), 0) AS inr FROM studio_usage
      WHERE at >= ? AND status != 'released'`).bind(monthStart(h.now())).first();
  return row.inr;
}

function checkContent(messages, h) {
  const bad = (why) => new h.HttpError(400, 'bad_messages', why);
  if (!Array.isArray(messages) || !messages.length || messages.length > 60) throw bad('Send 1 to 60 messages.');
  for (const m of messages) {
    if (!m || !['system', 'user', 'assistant'].includes(m.role)) throw bad('Unknown message role.');
    if (typeof m.content === 'string') continue;
    if (!Array.isArray(m.content) || !m.content.length) throw bad('A message is empty.');
    for (const p of m.content) {
      if (p && p.type === 'text' && typeof p.text === 'string') continue;
      if (p && p.type === 'image_url' && /^data:image\/(png|jpeg|webp);base64,/.test(String(p.image_url && p.image_url.url))) continue;
      throw bad('Only text and pictures can be sent.');
    }
  }
}

async function studioAi(request, env, h, user) {
  const body = await h.readJson(request);
  const task = String(body.task || '');
  if (!TASKS[task]) throw new h.HttpError(400, 'bad_task', 'Unknown task.');
  const permission = TASKS[task];
  if (!(user.permissions.includes(permission) || (task === 'simulate' && user.permissions.includes('prompts_edit')))) need(user, h, permission);
  checkContent(body.messages, h);
  if (!env.OPENROUTER_KEY) throw new h.HttpError(503, 'no_ai', 'The AI key is not set on the server.');
  const settings = await h.loadSettings(env.DB);
  const subject = /^[A-Z]{2,8}$/.test(String(body.subject || '')) ? body.subject : '';
  const models = user.conf.models;
  const chosen = user.permissions.includes('settings') && /^[a-z0-9_.:/-]{3,100}$/i.test(String(body.model || '')) ? body.model : '';
  const picture = task === 'quick_ref';
  const fallback = picture ? IMAGE_MODEL : task === 'quick_ref_check' ? CHECK_MODEL : models.default;
  const model = chosen || models[`${task}/${subject}`] || models[task] || fallback;

  const rate = settings.inr_per_usd;
  const spent = await spentThisMonth(env, h);
  if (spent >= user.conf.cap_inr) {
    throw new h.HttpError(402, 'cap_reached', `This month's Studio AI limit of ₹${user.conf.cap_inr} is used up. The owner can raise it.`);
  }
  const t = h.now();
  const pages = Number.isInteger(body.pages) && body.pages > 0 ? Math.min(body.pages, 100) : 0;
  const row = await env.DB.prepare(`INSERT INTO studio_usage (at, email, task, file, subject, model, pages, cost_usd, inr_per_usd, status)
      VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'held')`)
    .bind(t, user.email, task, String(body.file || '').slice(0, 200), subject, model, pages, (picture ? Math.max(12, user.conf.reserve_inr || 0) : user.conf.reserve_inr || 0) / rate, rate).run();
  const id = row.meta.last_row_id;
  const release = (why) => env.DB.prepare("UPDATE studio_usage SET status = 'released', cost_usd = 0, reason = ? WHERE id = ?")
    .bind(String(why).slice(0, 300), id).run();

  const maxTokens = Number.isInteger(body.max_tokens) && body.max_tokens > 0 ? Math.min(body.max_tokens, MAX_OUT) : 4000;
  // 0.43.0: thinking level, only when Studio asks for one. Without it the call is exactly as before.
  const thinking = ['off', 'low', 'medium', 'high'].includes(body.thinking) ? body.thinking : '';
  // 0.48.1: OpenAI's image models are asked through OpenRouter's Images API: one prompt in, the picture in data[].
  const viaImages = picture && model.startsWith('openai/');
  const url = viaImages ? env.OPENROUTER_IMAGES_URL || 'https://openrouter.ai/api/v1/images'
    : env.OPENROUTER_URL || 'https://openrouter.ai/api/v1/chat/completions';
  let data;
  try {
    const res = await fetch(url, {
      method: 'POST',
      headers: { authorization: `Bearer ${env.OPENROUTER_KEY}`, 'content-type': 'application/json',
        'HTTP-Referer': 'https://edtonic.com', 'X-Title': 'CamJr Studio' },
      body: JSON.stringify(viaImages ? { model, aspect_ratio: '2:3', quality: 'high',
        prompt: body.messages.map((m) => (typeof m.content === 'string' ? m.content : '')).join('\n\n').trim() }
        : { model, messages: body.messages, max_tokens: maxTokens,
          ...(picture ? { modalities: ['image', 'text'], image_config: { aspect_ratio: '2:3' } } : {}),
          ...(thinking ? { reasoning: thinking === 'off' ? { enabled: false } : { effort: thinking, exclude: true } } : {}) }),
      signal: AbortSignal.timeout(240000),
    });
    data = await res.json().catch(() => null);
    const answered = data && (viaImages ? data.data : data.choices);
    if (!res.ok || !Array.isArray(answered) || !answered.length) {
      const detail = (data && data.error && data.error.message) || `HTTP ${res.status}`;
      await release(detail);
      return h.fail(502, 'ai_unavailable', `The AI did not answer (${detail}). Nothing was counted.`);
    }
  } catch (e) {
    await release((e && e.message) || 'network');
    return h.fail(502, 'ai_unavailable', 'The AI did not answer. Nothing was counted.');
  }
  const usage = data.usage || {};
  const cost = typeof usage.cost === 'number' && usage.cost > 0 ? usage.cost : 0;
  await env.DB.prepare(`UPDATE studio_usage SET status = 'done', model = ?, tokens_in = ?, tokens_out = ?, cost_usd = ? WHERE id = ?`)
    .bind(String(data.model || model).slice(0, 120), usage.prompt_tokens || 0, usage.completion_tokens || 0, cost, id).run();
  const choice = viaImages ? { message: { images: data.data.map((d) => ({ image_url: {
    url: d && d.b64_json ? `data:${d.media_type || 'image/png'};base64,${d.b64_json}` : '' } })) } } : data.choices[0];
  const images = ((choice.message && choice.message.images) || []).map((i) => i && i.image_url && i.image_url.url)
    .filter((u) => typeof u === 'string' && /^data:image\/(png|jpeg|webp);base64,/.test(u)).slice(0, 1);
  return h.reply({ ...(picture ? { images } : {}), text: String((choice.message && choice.message.content) || ''), finish_reason: choice.finish_reason || '',
    model: data.model || model, tokens_in: usage.prompt_tokens || 0, tokens_out: usage.completion_tokens || 0,
    cost_inr: cost * rate, spent_inr: spent + cost * rate, cap_inr: user.conf.cap_inr });
}

async function usageList(request, env, h, user) {
  const q = new URL(request.url).searchParams;
  const offset = Math.max(-36, Math.min(0, Number(q.get('month')) || 0));
  const from = monthStart(h.now(), offset);
  const to = monthStart(h.now(), offset + 1);
  const all = user.permissions.includes('accounting');
  const mine = all ? '' : ' AND email = ?';
  const bind = (stmt, ...a) => (all ? stmt.bind(...a) : stmt.bind(...a, user.email));
  const rows = await bind(env.DB.prepare(`SELECT at, email, task, file, subject, model, pages, tokens_in, tokens_out,
      cost_usd * inr_per_usd AS cost_inr FROM studio_usage WHERE status = 'done' AND at >= ? AND at < ?${mine} ORDER BY id DESC LIMIT 1000`), from, to).all();
  const month = await bind(env.DB.prepare(`SELECT COUNT(*) AS calls, COALESCE(SUM(cost_usd * inr_per_usd), 0) AS cost_inr
      FROM studio_usage WHERE status = 'done' AND at >= ? AND at < ?${mine}`), from, to).first();
  const total = await bind(env.DB.prepare(`SELECT COUNT(*) AS calls, COALESCE(SUM(cost_usd * inr_per_usd), 0) AS cost_inr
      FROM studio_usage WHERE status = 'done' AND at >= ?${mine}`), 0).first();
  return h.reply({ from, to, rows: rows.results, month, total, cap_inr: user.conf.cap_inr, spent_inr: await spentThisMonth(env, h),
    everyone: all });
}

// The books of account, in pieces (the app asks again with ?after= until it gets an empty list).
async function accounting(request, env, h, user) {
  need(user, h, 'accounting');
  const q = new URL(request.url).searchParams;
  const sheet = q.get('sheet');
  const after = Math.max(0, Number(q.get('after')) || 0);
  const settings = await h.loadSettings(env.DB);
  let sql;
  if (sheet === 'learner') {
    sql = `SELECT l.id AS n, l.at, l.account_id AS account, l.kind, l.level, l.model, l.tokens_in, l.tokens_out, l.cost_usd,
        m.inr_per_usd, m.topic, -l.amount AS charged_paise FROM ledger l LEFT JOIN usage_meta m ON m.ledger_id = l.id
        WHERE l.id > ? AND l.kind IN ('chat', 'voice') AND l.status = 'done' ORDER BY l.id LIMIT 2000`;
  } else if (sheet === 'topups') {
    sql = `SELECT rowid AS n, paid_at AS at, account_id AS account, amount AS amount_paise, payment_id FROM topups
        WHERE rowid > ? AND status = 'paid' ORDER BY rowid LIMIT 2000`;
  } else if (sheet === 'studio') {
    sql = `SELECT id AS n, at, email, task, file, subject, model, pages, tokens_in, tokens_out, cost_usd, inr_per_usd
        FROM studio_usage WHERE id > ? AND status = 'done' ORDER BY id LIMIT 2000`;
  } else throw new h.HttpError(400, 'bad_sheet', 'Unknown sheet.');
  const rows = await env.DB.prepare(sql).bind(after).all();
  return h.reply({ rows: rows.results, inr_per_usd_now: settings.inr_per_usd });
}

async function users(request, env, h, user) {
  need(user, h, 'manage_users');
  if (request.method === 'PUT') {
    const body = await h.readJson(request);
    const email = String(body.email || '').trim().toLowerCase();
    if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email) || email.length > 200) throw new h.HttpError(400, 'bad_email', 'That is not an email address.');
    const roles = (Array.isArray(body.roles) ? body.roles : []).filter((r) => user.conf.roles[r]);
    if (body.active !== false && !roles.length) throw new h.HttpError(400, 'bad_roles', 'Choose at least one role.');
    await env.DB.prepare(`INSERT INTO studio_users (email, name, roles, active, added_at) VALUES (?1, ?2, ?3, ?4, ?5)
        ON CONFLICT(email) DO UPDATE SET name = ?2, roles = ?3, active = ?4`)
      .bind(email, String(body.name || '').slice(0, 100), JSON.stringify(roles), body.active === false ? 0 : 1, h.now()).run();
  }
  const rows = await env.DB.prepare('SELECT email, name, roles, active FROM studio_users ORDER BY email').all();
  return h.reply({ users: rows.results.map((r) => ({ ...r, roles: JSON.parse(r.roles || '[]'), active: !!r.active })) });
}

async function conf(request, env, h, user) {
  need(user, h, 'settings');
  if (request.method === 'PUT') {
    const body = await h.readJson(request);
    const row = await env.DB.prepare('SELECT json FROM studio_conf WHERE id = 1').first();
    const next = row ? JSON.parse(row.json) : {};
    if (body.cap_inr !== undefined) {
      const cap = Number(body.cap_inr);
      if (!Number.isFinite(cap) || cap < 0 || cap > 10_000_000) throw new h.HttpError(400, 'bad_cap', 'The limit must be a number of rupees.');
      next.cap_inr = cap;
    }
    if (body.models !== undefined) {
      const models = {};
      for (const [k, v] of Object.entries(body.models || {}).slice(0, 60)) {
        if (/^[a-z_]{3,20}(\/[A-Z]{2,8})?$/.test(k) && /^[a-z0-9_.:/-]{3,100}$/i.test(String(v))) models[k] = String(v);
      }
      next.models = models;
    }
    if (body.roles !== undefined) {
      const roles = {};
      for (const [k, v] of Object.entries(body.roles || {}).slice(0, 12)) {
        if (/^[a-z_]{3,30}$/.test(k) && Array.isArray(v)) roles[k] = v.filter((p) => PERMISSIONS.includes(p));
      }
      next.roles = roles;
    }
    await env.DB.prepare('INSERT INTO studio_conf (id, json) VALUES (1, ?1) ON CONFLICT(id) DO UPDATE SET json = ?1')
      .bind(JSON.stringify(next)).run();
  }
  return h.reply({ ...(await studioConf(env)), permissions: PERMISSIONS });
}

// 0.43.0: what learners marked as wrong in a lesson. Studio gets the question and the objective, not who sent it.
async function learnerReports(env, h, user) {
  need(user, h, 'process');
  const rows = await env.DB.prepare(`SELECT id, at, subject, lo_code, question FROM learner_reports
      ORDER BY id DESC LIMIT 300`).all();
  return h.reply({ reports: rows.results });
}

export async function studioRoutes(request, env, path, h) {
  const user = await studioUser(request, env, h);
  const m = request.method;
  if (path === '/v1/studio/me' && m === 'GET') {
    return h.reply({ email: user.email, name: user.name, roles: user.roles, permissions: user.permissions, models: user.conf.models,
      cap_inr: user.conf.cap_inr, spent_inr: await spentThisMonth(env, h), role_names: Object.keys(user.conf.roles),
      drive: await driveStatus(env) });
  }
  if (path.startsWith('/v1/studio/drive/') || path === '/v1/studio/files' || path.startsWith('/v1/studio/files/')) {
    return driveRoutes(request, env, path, h, user);
  }
  if (path === '/v1/studio/ai' && m === 'POST') return studioAi(request, env, h, user);
  if (path === '/v1/studio/usage' && m === 'GET') return usageList(request, env, h, user);
  if (path === '/v1/studio/levels' && m === 'GET') {
    if (!user.permissions.includes('prompts_edit')) need(user, h, 'settings');
    return h.reply({ levels: h.lessonModels(await h.loadSettings(env.DB)) });
  }
  if (path === '/v1/studio/reports' && m === 'GET') return learnerReports(env, h, user);
  if (path === '/v1/studio/accounting' && m === 'GET') return accounting(request, env, h, user);
  if (path === '/v1/studio/users' && (m === 'GET' || m === 'PUT')) return users(request, env, h, user);
  if (path === '/v1/studio/conf' && (m === 'GET' || m === 'PUT')) return conf(request, env, h, user);
  if (path === '/v1/studio/preview' && m === 'POST') {
    if (!user.permissions.includes('prompts_edit')) need(user, h, 'persona_edit');
    return h.preview(request, env);
  }
  throw new h.HttpError(404, 'not_found', 'Unknown request.');
}
