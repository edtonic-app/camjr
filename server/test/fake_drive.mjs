// A stand-in for the small part of Google Drive the server uses, for tests and for trying things by hand.
import { createHash } from 'node:crypto';

export function fakeDrive() {
  const files = new Map();      // id -> {id, name, parents, data, modifiedTime, trashed, mimeType}
  const sessions = new Map();
  const state = { apiOff: false, revoked: false, scope: 'openid email https://www.googleapis.com/auth/drive.file', n: 0, files };
  let clock = Date.now();
  const stamp = () => new Date(clock = Math.max(clock + 1, Date.now())).toISOString();
  const meta = (f) => ({ id: f.id, name: f.name, mimeType: f.mimeType, trashed: false, modifiedTime: f.modifiedTime,
    ...(f.data ? { size: String(f.data.length), md5Checksum: createHash('md5').update(f.data).digest('hex') } : {}) });

  /** Answers a Drive request and returns true, or returns false for anything else. */
  state.handle = (req, res, buf, base) => {
    const url = new URL(req.url, base);
    const json = (code, body, headers = {}) => { res.writeHead(code, { 'content-type': 'application/json', ...headers }); res.end(JSON.stringify(body)); return true; };
    if (!url.pathname.startsWith('/drive/') && !url.pathname.startsWith('/upload/')) return false;
    if (url.pathname.startsWith('/upload/session/')) {
      const s = sessions.get(url.pathname.split('/').pop());
      if (!s || buf.length !== s.length) return json(400, { error: 'bad upload' });
      const f = s.id ? files.get(s.id) : { id: `file${++state.n}`, name: s.meta.name, parents: s.meta.parents, mimeType: 'application/octet-stream' };
      f.data = Buffer.from(buf);
      f.modifiedTime = stamp();
      files.set(f.id, f);
      return json(200, meta(f));
    }
    if (req.headers.authorization !== 'Bearer drive-access') return json(401, { error: 'no token' });
    if (state.apiOff) return json(403, { error: { errors: [{ reason: 'accessNotConfigured' }] } });
    let m = url.pathname.match(/^\/upload\/drive\/v3\/files(?:\/(\w+))?$/);
    if (m) {
      const key = `s${++state.n}`;
      sessions.set(key, { id: m[1], meta: JSON.parse(buf.toString() || '{}'), length: Number(req.headers['x-upload-content-length']) });
      return json(200, {}, { location: `${base}/upload/session/${key}` });
    }
    if (url.pathname === '/drive/v3/files' && req.method === 'POST') {
      const b = JSON.parse(buf.toString());
      const f = { id: `folder${++state.n}`, name: b.name, mimeType: b.mimeType, parents: [], modifiedTime: stamp() };
      files.set(f.id, f);
      return json(200, { id: f.id });
    }
    if (url.pathname === '/drive/v3/files') {
      const q = url.searchParams.get('q');
      const parent = (q.match(/'(\w+)' in parents/) || [])[1];
      const name = (q.match(/name = '([^']*)'/) || [])[1];
      const since = (q.match(/modifiedTime > '([^']*)'/) || [])[1];
      const all = [...files.values()].filter((f) => f.parents.includes(parent) && (name === undefined || f.name === name)
        && (!since || f.modifiedTime > since)).sort((a, b) => a.modifiedTime.localeCompare(b.modifiedTime));
      const from = Number(url.searchParams.get('pageToken') || 0);
      const size = state.pageSize || 1000;
      return json(200, { files: all.slice(from, from + size).map(meta), ...(from + size < all.length ? { nextPageToken: String(from + size) } : {}) });
    }
    m = url.pathname.match(/^\/drive\/v3\/files\/(\w+)$/);
    const f = m && files.get(m[1]);
    if (!f) return json(404, { error: 'not found' });
    if (url.searchParams.get('alt') === 'media') {
      res.writeHead(200, { 'content-type': 'application/octet-stream', 'content-length': f.data.length });
      res.end(f.data);
      return true;
    }
    return json(200, meta(f));
  };

  /** The token address: the first exchange of a code, and later refreshes. */
  state.tokens = (form) => {
    if (form.get('grant_type') === 'refresh_token') {
      return state.revoked || form.get('refresh_token') !== 'drive-refresh' ? [400, { error: 'invalid_grant' }]
        : [200, { access_token: 'drive-access', expires_in: 3600 }];
    }
    return null;
  };
  state.grant = () => ({ access_token: 'drive-access', refresh_token: 'drive-refresh', scope: state.scope });
  return state;
}
