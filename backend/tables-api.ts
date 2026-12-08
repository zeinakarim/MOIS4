/* Tables ERP back-end API.
 * Runs on the Lovable server (TanStack Start route /api/*) and calls PostgreSQL functions (api_*) through Supabase's REST RPC.
 * The same file runs locally under Node for testing (rpc is injected).
 */
export type Rpc = (fn: string, args?: Record<string, unknown>) => Promise<unknown>;

const STATUS: Record<string, number> = { BAD_LOGIN: 401, SIGNED_OUT: 401, FORBIDDEN: 403, NOT_FOUND: 404, BAD_REQUEST: 400, CONFLICT: 409, TOO_MANY: 429 };
const CORS = { 'access-control-allow-origin': '*', 'access-control-allow-headers': 'authorization, content-type', 'access-control-allow-methods': 'GET, POST, OPTIONS' };

export class ApiError extends Error { status: number; constructor(message: string, status = 400) { super(message); this.status = status; } }

function json(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), { status, headers: { 'content-type': 'application/json; charset=utf-8', 'cache-control': 'no-store', ...CORS } });
}
function html(body: string, status = 200): Response {
  return new Response(body, { status, headers: { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-store', ...CORS } });
}
function bearer(req: Request): string {
  const h = req.headers.get('authorization') || '';
  return h.toLowerCase().startsWith('bearer ') ? h.slice(7).trim() : '';
}
async function body(req: Request): Promise<any> {
  try { return await req.json(); } catch { throw new ApiError('BAD_REQUEST: The request body must be JSON.', 400); }
}
export function errorFromMessage(msg: string): ApiError {
  const m = /^([A-Z_]+):\s*(.*)$/s.exec(msg || '');
  if (m && STATUS[m[1]]) return new ApiError(m[2], STATUS[m[1]]);
  if (/foreign key/i.test(msg)) return new ApiError('That change refers to a record that does not exist: ' + msg, 409);
  return new ApiError(msg || 'Database error', 400);
}

/** Supabase REST RPC caller used on the Lovable server. */
export function supabaseRpc(url: string, key: string): Rpc {
  return async (fn, args = {}) => {
    const r = await fetch(`${url.replace(/\/$/, '')}/rest/v1/rpc/${fn}`, {
      method: 'POST', headers: { apikey: key, authorization: `Bearer ${key}`, 'content-type': 'application/json', prefer: 'return=representation' }, body: JSON.stringify(args),
    });
    const text = await r.text();
    let data: any = null; try { data = text ? JSON.parse(text) : null; } catch { data = text; }
    if (!r.ok) throw errorFromMessage((data && (data.message || data.error)) || `Database request failed (${r.status})`);
    return data;
  };
}

export async function handleApi(req: Request, rpc: Rpc): Promise<Response> {
  const url = new URL(req.url);
  const path = url.pathname.replace(/^\/api\/?/, '').replace(/\/$/, '');
  const seg = path ? path.split('/').map(decodeURIComponent) : [];
  const origin = url.origin;
  try {
    if (req.method === 'OPTIONS') return new Response(null, { status: 204, headers: CORS });
    if (req.method === 'GET') {
      if (seg.length === 0) return html(indexPage(origin, (await rpc('api_health')) as any, (await rpc('api_log_recent', { p_limit: 12 })) as any[]));
      if (seg[0] === 'health') return json(await rpc('api_health'));
      if (seg[0] === 'bootstrap') return json(await rpc('api_bootstrap_for', { p_token: bearer(req) }));
      if (seg[0] === 'me') return json(await rpc('api_me', { p_token: bearer(req) }));
      if (seg[0] === 'log') return json(await rpc('api_log_for', { p_limit: Number(url.searchParams.get('limit') || 50), p_token: bearer(req) }));
      if (seg[0] === 'collections' && seg.length === 1) {
        const d = (await rpc('api_bootstrap_for', { p_token: bearer(req) })) as Record<string, unknown>;
        return json(Object.fromEntries(Object.entries(d).filter(([, v]) => Array.isArray(v)).map(([k, v]) => [k, { count: (v as unknown[]).length, url: `${origin}/api/collections/${k}` }])));
      }
      if (seg[0] === 'collections' && seg.length === 2) return json(await rpc('api_collection_for', { p_name: seg[1], p_token: bearer(req) }));
      if (seg[0] === 'db' && seg.length === 1) return url.searchParams.get('format') === 'json' ? json(await rpc('api_db_tables')) : html(dbPage(origin, (await rpc('api_db_tables')) as any[]));
      if (seg[0] === 'db' && seg.length === 2) {
        const page = Math.max(1, Number(url.searchParams.get('page') || 1)), size = 50;
        const data = (await rpc('api_db_rows', { p_table: seg[1], p_limit: size, p_offset: (page - 1) * size })) as any;
        if (url.searchParams.get('format') === 'json') return json(data);
        const tables = (await rpc('api_db_tables')) as any[];
        return html(tablePage(origin, data, tables.find(t => t.table === seg[1]), page, size));
      }
      throw new ApiError('No such endpoint. See ' + origin + '/api', 404);
    }
    if (req.method === 'POST') {
      if (seg[0] === 'login') { const b = await body(req); const r = (await rpc('api_login', { p_username: String(b.username || ''), p_password: String(b.password || '') })) as any; if (r && r.error) throw new ApiError(r.error, r.status || 401); return json(r); }
      if (seg[0] === 'logout') return json(await rpc('api_logout', { p_token: bearer(req) }));
      if (seg[0] === 'sync') return json(await rpc('api_sync', { p_token: bearer(req), p_payload: await body(req) }));
      if (seg[0] === 'public' && seg[1] === 'sync') return json(await rpc('api_public_sync', { p_payload: await body(req) }));
      if (seg[0] === 'reset') return json(await rpc('api_reset', { p_token: bearer(req), p_seed: await body(req) }));
      throw new ApiError('No such endpoint. See ' + origin + '/api', 404);
    }
    throw new ApiError('Method not allowed', 405);
  } catch (e: any) {
    const err = e instanceof ApiError ? e : errorFromMessage(String(e && e.message || e));
    return json({ error: err.message }, err.status);
  }
}

/* ---------------- browsable pages ---------------- */
const esc = (s: unknown) => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c] as string));
const CSS = `:root{--bg:#f8f5f0;--ink:#222;--mute:#77706a;--line:#ebe4d8;--gold:#a8793a;--goldbg:#f4ebdd}*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.5 Inter,system-ui,sans-serif}
a{color:var(--gold)}header{background:#fff;border-bottom:1px solid var(--line);padding:16px 32px;display:flex;gap:18px;align-items:center;flex-wrap:wrap}header b{font:600 24px Georgia,serif}header nav{display:flex;gap:16px}
main{max-width:1240px;margin:0 auto;padding:24px 32px 60px}h1{font:600 34px Georgia,serif;margin:0 0 6px}h2{font:600 22px Georgia,serif;margin:28px 0 10px}.mute{color:var(--mute)}
.card{background:#fff;border:1px solid var(--line);border-radius:14px;padding:18px 20px;margin-bottom:14px}.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:12px}
table{width:100%;border-collapse:collapse;font-size:12.5px;background:#fff}th{text-align:left;font-size:10.5px;letter-spacing:.1em;text-transform:uppercase;color:var(--mute);padding:7px 9px;border-bottom:1px solid var(--line);white-space:nowrap;position:sticky;top:0;background:#fff}
td{padding:7px 9px;border-bottom:1px dashed var(--line);vertical-align:top;max-width:280px;overflow-wrap:anywhere}.wrap{overflow:auto;border:1px solid var(--line);border-radius:12px;max-height:75vh}
code{background:var(--goldbg);border-radius:6px;padding:1px 6px;font-size:12.5px}.chip{display:inline-block;background:var(--goldbg);color:#8a6a36;border-radius:99px;padding:1px 9px;font-size:11.5px;font-weight:600}
.ep td:first-child{white-space:nowrap;font-weight:600}.pk{color:var(--gold);font-weight:700}.pager{display:flex;gap:10px;align-items:center;margin:12px 0}`;
function shell(title: string, origin: string, inner: string): string {
  return `<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>${esc(title)} · Tables ERP</title><style>${CSS}</style></head><body>
<header><b>✦ Tables ERP</b><nav><a href="${origin}/">Front-end (app)</a><a href="${origin}/api">Back-end API</a><a href="${origin}/api/db">Database</a></nav></header><main>${inner}</main></body></html>`;
}
function indexPage(origin: string, h: any, log: any[]): string {
  const eps = [
    ['GET', '/api/health', 'Server and database status', true], ['GET', '/api/db', 'Browse every PostgreSQL table, its columns, keys and rows', true],
    ['GET', '/api/collections', 'All data collections with record counts (JSON)', true], ['GET', '/api/collections/projects', 'Example: every event project (JSON)', true],
    ['GET', '/api/bootstrap', 'Everything the app loads at start-up (JSON)', true], ['GET', '/api/log', 'Audit trail of recent changes (JSON)', true],
    ['POST', '/api/login', 'Sign in: { username, password } → session token', false], ['POST', '/api/sync', 'Save changes (Bearer token). Role permissions enforced in PostgreSQL', false],
    ['POST', '/api/public/sync', 'Customer website bookings, deposits, ratings (restricted)', false], ['POST', '/api/reset', 'Reset demo data (admin token)', false], ['GET', '/api/me', 'Current user (Bearer token)', false]];
  return shell('Back-end API', origin, `<h1>Back-end API</h1><p class="mute">The Tables ERP front-end talks only to this API. The API calls PostgreSQL functions, which check the user's session and role before any change. Tables are closed to direct access.</p>
  <div class="grid"><div class="card"><b>Status</b><br><span class="chip">${h && h.ok ? 'Online' : 'Offline'}</span> ${esc(h && h.database)}</div><div class="card"><b>Database</b><br>${esc(h && h.tables)} tables · ${esc(h && h.projects)} projects · ${esc(h && h.users)} users</div>
  <div class="card"><b>Last change</b><br>${h && h.lastChange ? esc(new Date(h.lastChange).toLocaleString('en-GB', { timeZone: 'Africa/Cairo' })) + ' (Cairo)' : '—'}</div></div>
  <h2>Endpoints</h2><div class="wrap"><table class="ep"><thead><tr><th>Method</th><th>Path</th><th>What it does</th></tr></thead><tbody>${eps.map(([m, p, d, link]) => `<tr><td>${m}</td><td>${link ? `<a href="${origin}${p}">${p}</a>` : `<code>${p}</code>`}</td><td>${d}</td></tr>`).join('')}</tbody></table></div>
  <h2>Recent activity</h2><div class="wrap"><table><thead><tr><th>When (Cairo)</th><th>Who</th><th>Action</th><th>Detail</th></tr></thead><tbody>${(log || []).map(l => `<tr><td>${esc(new Date(l.at).toLocaleString('en-GB', { timeZone: 'Africa/Cairo' }))}</td><td>${esc(l.actor)}</td><td>${esc(l.action)}</td><td><code>${esc(JSON.stringify(l.detail || {}).slice(0, 160))}</code></td></tr>`).join('')}</tbody></table></div>`);
}
function dbPage(origin: string, tables: any[]): string {
  const total = tables.reduce((s, t) => s + Number(t.rows), 0);
  return shell('Database', origin, `<h1>PostgreSQL database</h1><p class="mute">${tables.length} tables · ${total.toLocaleString('en-GB')} rows. Click a table to browse its rows. Foreign keys link related tables; passwords are stored only as bcrypt hashes and never shown.</p>
  <div class="wrap"><table><thead><tr><th>Table</th><th>Rows</th><th>Columns</th><th>Links to</th><th>Purpose</th></tr></thead><tbody>${tables.map(t => `<tr><td><a href="${origin}/api/db/${t.table}"><b>${t.table}</b></a></td><td>${t.rows}</td><td>${(t.columns || []).length}</td>
  <td>${[...new Set((t.columns || []).filter((c: any) => c.references).map((c: any) => c.references))].map(r => `<a href="${origin}/api/db/${r}">${r}</a>`).join(', ')}</td><td class="mute">${esc(t.comment || '')}</td></tr>`).join('')}</tbody></table></div>
  <p class="mute">JSON: <a href="${origin}/api/db?format=json">${origin}/api/db?format=json</a></p>`);
}
function cell(v: unknown): string {
  if (v === null || v === undefined) return '<span class="mute">null</span>';
  if (typeof v === 'string' && v.startsWith('data:image')) return `<span class="chip">image · ${Math.round(v.length / 1024)} KB</span>`;
  if (typeof v === 'object') { const s = JSON.stringify(v).replace(/"data:image[^"]{40,}"/g, '"[image]"'); return `<code>${esc(s.length > 220 ? s.slice(0, 220) + '…' : s)}</code>`; }
  return esc(v);
}
function tablePage(origin: string, d: any, meta: any, page: number, size: number): string {
  const cols: any[] = (meta && meta.columns) || Object.keys((d.rows && d.rows[0]) || {}).map(n => ({ name: n }));
  const pages = Math.max(1, Math.ceil(d.total / size));
  return shell(d.table, origin, `<p><a href="${origin}/api/db">← All tables</a></p><h1>${esc(d.table)}</h1><p class="mute">${esc((meta && meta.comment) || '')} · ${d.total} rows</p>
  <div class="card"><b>Columns</b><br>${cols.map(c => `<code>${c.primary ? '🔑 ' : ''}${esc(c.name)}${c.type ? ' · ' + esc(c.type) : ''}${c.references ? ' → ' + `<a href="${origin}/api/db/${c.references}">${esc(c.references)}</a>` : ''}</code>`).join(' ')}</div>
  <div class="pager">${page > 1 ? `<a href="?page=${page - 1}">← Previous</a>` : ''}<span class="mute">Page ${page} of ${pages}</span>${page < pages ? `<a href="?page=${page + 1}">Next →</a>` : ''}<span style="flex:1"></span><a href="?page=${page}&format=json">JSON</a></div>
  <div class="wrap"><table><thead><tr>${cols.map(c => `<th class="${c.primary ? 'pk' : ''}">${esc(c.name)}</th>`).join('')}</tr></thead><tbody>${(d.rows || []).map((r: any) => `<tr>${cols.map(c => `<td>${c.references && r[c.name] ? `<a href="${origin}/api/db/${c.references}">${esc(r[c.name])}</a>` : cell(r[c.name])}</td>`).join('')}</tr>`).join('') || `<tr><td colspan="${cols.length}" class="mute">No rows</td></tr>`}</tbody></table></div>`);
}
