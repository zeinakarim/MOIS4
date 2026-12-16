// Production server: serves the app at / and the API at /api, using a Supabase project as the database.
// Works on any Node host (Render, Railway, Fly.io, a VPS...). Needs Node 22.6+.
//
//   SUPABASE_URL=https://<project-ref>.supabase.co SUPABASE_KEY=<publishable key> node --experimental-strip-types server-supabase.mjs
//
// The publishable (anon) key is safe here: the tables are closed to direct access and only the api_* functions can be called.
import http from 'node:http';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { handleApi, supabaseRpc, errorFromMessage } from './tables-api.ts';

const here = path.dirname(fileURLToPath(import.meta.url));
const { SUPABASE_URL, SUPABASE_KEY } = process.env;
if (!SUPABASE_URL || !SUPABASE_KEY) { console.error('Set SUPABASE_URL and SUPABASE_KEY (see DEPLOYMENT.md).'); process.exit(1); }
const PORT = +(process.env.PORT || 8787);
const APP = process.env.APP || path.join(here, '..', 'frontend', 'tables-erp.html');
const rpc = supabaseRpc(SUPABASE_URL, SUPABASE_KEY);

http.createServer(async (req, res) => {
  try {
    const url = new URL(req.url, `http://${req.headers.host || 'localhost'}`);
    if (url.pathname === '/api' || url.pathname.startsWith('/api/')) {
      const chunks = []; for await (const c of req) chunks.push(c);
      const body = ['GET', 'HEAD', 'OPTIONS'].includes(req.method) ? undefined : Buffer.concat(chunks);
      const r = await handleApi(new Request(url, { method: req.method, headers: req.headers, body }), rpc);
      res.writeHead(r.status, Object.fromEntries(r.headers)); res.end(Buffer.from(await r.arrayBuffer())); return;
    }
    if (/^\/photos\/[a-z0-9_]+\.jpg$/.test(url.pathname)) { const f = path.join(here, '..', 'frontend', 'photos', url.pathname.slice(8)); if (fs.existsSync(f)) { res.writeHead(200, { 'content-type': 'image/jpeg', 'cache-control': 'max-age=86400' }); res.end(fs.readFileSync(f)); } else { res.writeHead(302, { location: 'https://tables-erp.lovable.app' + url.pathname }); res.end(); } return; }
    if (url.pathname === '/' || url.pathname === '/tables-erp.html') {
      res.writeHead(200, { 'content-type': 'text/html; charset=utf-8', 'cache-control': 'no-cache' });
      res.end(fs.readFileSync(APP)); return;
    }
    if (url.pathname === '/favicon.ico') { res.writeHead(204); res.end(); return; }
    res.writeHead(404, { 'content-type': 'text/plain' }); res.end('Not found');
  } catch (e) {
    const err = errorFromMessage(String(e && e.message || e));
    res.writeHead(err.status, { 'content-type': 'application/json' }); res.end(JSON.stringify({ error: err.message }));
  }
}).listen(PORT, () => console.log(`Tables ERP listening on http://localhost:${PORT}  (database: ${SUPABASE_URL})`));
