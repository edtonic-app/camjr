// The shared Studio files, kept in the OWNER'S Google Drive so that invited people need nothing but their Google
// sign-in. The server holds the owner's permission (limited by Google to files this app itself created) and passes
// files through. It keeps no copy of any file. Nobody can delete or overwrite an uploaded file through it; only the
// syllabus list (curriculum.json) is replaced.

export const DRIVE_SCOPE = 'https://www.googleapis.com/auth/drive.file';
const FOLDER_NAME = 'CamJr Studio';
const MAX_BYTES = 95 * 1024 * 1024;
const SEG = '[A-Za-z0-9 ._()-]{1,160}';
const NAME = new RegExp(`^(records/\\d{4}-\\d{2}/${SEG}\\.json|originals/${SEG}/${SEG}|pictures/${SEG}\\.jpg|curriculum\\.json)$`);
const LOST = 'The shared Drive is not connected. The owner needs to open CamJr Studio, Settings, and click Connect my Google Drive.';

const api = (env) => env.GOOGLE_DRIVE_API || 'https://www.googleapis.com';

async function sealKey(env) {
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(`drive:${env.TOKEN_SECRET}`));
  return crypto.subtle.importKey('raw', digest, 'AES-GCM', false, ['encrypt', 'decrypt']);
}
const toB64 = (bytes) => btoa(String.fromCharCode(...bytes));
const fromB64 = (text) => Uint8Array.from(atob(text), (c) => c.charCodeAt(0));
async function seal(env, text) {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const data = await crypto.subtle.encrypt({ name: 'AES-GCM', iv }, await sealKey(env), new TextEncoder().encode(text));
  return `${toB64(iv)}.${toB64(new Uint8Array(data))}`;
}
async function open(env, sealed) {
  const [iv, data] = sealed.split('.');
  return new TextDecoder().decode(await crypto.subtle.decrypt({ name: 'AES-GCM', iv: fromB64(iv) }, await sealKey(env), fromB64(data)));
}

const row = (env) => env.DB.prepare('SELECT * FROM studio_drive WHERE id = 1').first();

export async function driveStatus(env) {
  const r = await row(env);
  return r ? { connected: true, folder: r.folder, email: r.email } : { connected: false };
}

let cached = null;      // the short-lived access token, per server instance

async function access(env, h) {
  const r = await row(env);
  if (!r) throw new h.HttpError(409, 'drive_off', LOST);
  if (cached && cached.sealed === r.token && cached.until > h.now()) return { token: cached.token, folder: r.folder };
  let refresh;
  try { refresh = await open(env, r.token); } catch (e) { throw new h.HttpError(409, 'drive_lost', LOST); }
  const res = await fetch(env.GOOGLE_TOKEN_URL || 'https://oauth2.googleapis.com/token', {
    method: 'POST',
    headers: { 'content-type': 'application/x-www-form-urlencoded' },
    body: new URLSearchParams({ client_id: env.GOOGLE_CLIENT_ID, client_secret: env.GOOGLE_CLIENT_SECRET,
      refresh_token: refresh, grant_type: 'refresh_token' }).toString(),
  });
  const data = await res.json().catch(() => null);
  if (!res.ok || !data || !data.access_token) {
    if (data && data.error === 'invalid_grant') throw new h.HttpError(409, 'drive_lost', LOST);
    throw new h.HttpError(502, 'drive_unavailable', 'Google Drive did not answer. Try again in a minute.');
  }
  cached = { sealed: r.token, token: data.access_token, until: h.now() + Math.max(60, (data.expires_in || 3600) - 120) };
  return { token: data.access_token, folder: r.folder };
}

async function failed(res, h) {
  const detail = await res.text().catch(() => '');
  console.error('drive', res.status, detail.slice(0, 500));
  if (/storageQuotaExceeded/.test(detail)) return new h.HttpError(507, 'drive_full', "The owner's Google Drive is full.");
  return new h.HttpError(502, 'drive_unavailable', `Google Drive did not accept the request (${res.status}). Try again in a minute.`);
}

/** After the owner has said yes at Google: remember the permission and make the one folder. Returns '' or why not. */
export async function driveConnect(env, h, tokens, email) {
  if (!tokens.refresh_token || !String(tokens.scope || '').split(' ').includes(DRIVE_SCOPE)) return 'no_drive';
  const auth = { authorization: `Bearer ${tokens.access_token}` };
  const old = await row(env);
  let folder = '';
  if (old) {                                      // connecting again: keep using the same folder if this account has it
    const res = await fetch(`${api(env)}/drive/v3/files/${encodeURIComponent(old.folder)}?fields=id,trashed`, { headers: auth });
    const data = res.ok ? await res.json() : null;
    if (data && !data.trashed) folder = old.folder;
  }
  if (!folder) {
    const res = await fetch(`${api(env)}/drive/v3/files?fields=id`, {
      method: 'POST', headers: { ...auth, 'content-type': 'application/json' },
      body: JSON.stringify({ name: FOLDER_NAME, mimeType: 'application/vnd.google-apps.folder' }),
    });
    if (!res.ok) {
      const detail = await res.text().catch(() => '');
      console.error('drive folder', res.status, detail.slice(0, 500));
      return /accessNotConfigured|SERVICE_DISABLED|has not been used/.test(detail) ? 'api_off' : 'no_folder';
    }
    folder = (await res.json()).id;
  }
  await env.DB.prepare(`INSERT INTO studio_drive (id, email, folder, token, connected_at) VALUES (1, ?1, ?2, ?3, ?4)
      ON CONFLICT(id) DO UPDATE SET email = ?1, folder = ?2, token = ?3, connected_at = ?4`)
    .bind(email, folder, await seal(env, tokens.refresh_token), h.now()).run();
  return '';
}

const entry = (f) => ({ id: f.id, name: f.name, size: Number(f.size || 0), md5: f.md5Checksum || '', modified: f.modifiedTime || '' });
const FIELDS = 'id,name,size,md5Checksum,modifiedTime';

async function search(env, h, token, q, page) {
  const u = new URL(`${api(env)}/drive/v3/files`);
  u.search = new URLSearchParams({ q, pageSize: '1000', fields: `nextPageToken,files(${FIELDS})`, orderBy: 'modifiedTime',
    ...(page ? { pageToken: page } : {}) }).toString();
  const res = await fetch(u, { headers: { authorization: `Bearer ${token}` } });
  if (!res.ok) throw await failed(res, h);
  return res.json();
}

async function list(request, env, h) {
  const q = new URL(request.url).searchParams;
  const since = q.get('since') || '';
  if (since && !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?Z$/.test(since)) throw new h.HttpError(400, 'bad_since', 'Unknown time.');
  const { token, folder } = await access(env, h);
  const data = await search(env, h, token, `'${folder}' in parents and trashed = false${since ? ` and modifiedTime > '${since}'` : ''}`,
    q.get('page') || '');
  return h.reply({ folder, files: (data.files || []).filter((f) => NAME.test(f.name)).map(entry), next: data.nextPageToken || '' });
}

async function download(env, h, id) {
  const { token } = await access(env, h);
  const res = await fetch(`${api(env)}/drive/v3/files/${encodeURIComponent(id)}?alt=media`, { headers: { authorization: `Bearer ${token}` } });
  if (res.status === 404) throw new h.HttpError(404, 'no_file', 'That file is no longer in the shared Drive.');
  if (!res.ok) throw await failed(res, h);
  const headers = { 'content-type': 'application/octet-stream', 'cache-control': 'no-store' };
  if (res.headers.get('content-length')) headers['content-length'] = res.headers.get('content-length');
  return new Response(res.body, { headers });
}

async function upload(request, env, h, user) {
  const name = new URL(request.url).searchParams.get('name') || '';
  // two dots inside a file name ("Unit 1..pdf") are fine; a folder step of "." or ".." is not
  if (!NAME.test(name) || name.split('/').some((part) => part === '.' || part === '..')) throw new h.HttpError(400, 'bad_name', 'That file name is not allowed.');
  if (!name.startsWith('records/') && !user.permissions.includes('upload')) {
    throw new h.HttpError(403, 'not_allowed', 'Your role does not allow adding files.');
  }
  const length = Number(request.headers.get('content-length'));
  if (!Number.isInteger(length) || length <= 0 || !request.body) throw new h.HttpError(400, 'empty', 'The file is empty.');
  if (length > MAX_BYTES) throw new h.HttpError(413, 'too_big', 'A file may be at most 95 MB. Split it into chapters.');
  const { token, folder } = await access(env, h);
  const found = (await search(env, h, token, `'${folder}' in parents and trashed = false and name = '${name}'`)).files || [];
  if (found.length && name !== 'curriculum.json') {
    await request.body.cancel();
    return h.reply({ ...entry(found[0]), created: false });
  }
  const target = found.length ? `/upload/drive/v3/files/${encodeURIComponent(found[0].id)}` : '/upload/drive/v3/files';
  const start = await fetch(`${api(env)}${target}?uploadType=resumable&fields=${FIELDS}`, {
    method: found.length ? 'PATCH' : 'POST',
    headers: { authorization: `Bearer ${token}`, 'content-type': 'application/json; charset=UTF-8',
      'x-upload-content-type': 'application/octet-stream', 'x-upload-content-length': String(length) },
    body: JSON.stringify(found.length ? {} : { name, parents: [folder] }),
  });
  const location = start.headers.get('location');
  if (!start.ok || !location) throw await failed(start, h);
  const { readable, writable } = new FixedLengthStream(length);
  const piping = request.body.pipeTo(writable);
  const res = await fetch(location, { method: 'PUT', headers: { 'content-type': 'application/octet-stream' }, body: readable });
  await piping;
  if (!res.ok) throw await failed(res, h);
  return h.reply({ ...entry(await res.json()), created: !found.length });
}

export async function driveRoutes(request, env, path, h, user) {
  const m = request.method;
  if (path === '/v1/studio/drive/connect' && m === 'POST') {
    if (!user.owner) throw new h.HttpError(403, 'not_allowed', 'Only the owner can connect the Google Drive.');
    return h.startSignin(request, env, 'D');
  }
  if (path === '/v1/studio/files' && m === 'GET') return list(request, env, h);
  if (path === '/v1/studio/files' && m === 'PUT') return upload(request, env, h, user);
  const one = path.match(/^\/v1\/studio\/files\/([A-Za-z0-9_-]{1,100})$/);
  if (one && m === 'GET') return download(env, h, one[1]);
  throw new h.HttpError(404, 'not_found', 'Unknown request.');
}
