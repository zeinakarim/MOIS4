import http from 'http'; import fs from 'fs';
import { PGlite } from '@electric-sql/pglite'; import { pgcrypto } from '@electric-sql/pglite/contrib/pgcrypto';
import { handleApi, errorFromMessage } from './tables-api.ts';
const db = new PGlite({ extensions: { pgcrypto } });
await db.exec(fs.readFileSync('../database/01_schema.sql', 'utf8')); await db.exec(fs.readFileSync('../database/02_api.sql', 'utf8'));
await db.query('select api_load_seed($1)', [JSON.parse(fs.readFileSync(process.env.SEED || '../database/seed/demo-data.json', 'utf8'))]);
let chain = Promise.resolve();
const rpc = (fn, args = {}) => { const keys = Object.keys(args); const sql = `select ${fn}(${keys.map((k, i) => `${k} => $${i + 1}`).join(', ')}) as r`;
  const p = chain.then(async () => { try { return (await db.query(sql, keys.map(k => args[k]))).rows[0].r; } catch (e) { throw errorFromMessage(e.message); } }); chain = p.catch(() => {}); return p; };
globalThis.__rpc = rpc;
http.createServer(async (req, res) => {
  const url = 'http://localhost:' + PORT + req.url;
  if (req.url.startsWith('/api')) {
    const chunks = []; for await (const c of req) chunks.push(c);
    const r = await handleApi(new Request(url, { method: req.method, headers: req.headers, body: ['GET', 'HEAD', 'OPTIONS'].includes(req.method) ? undefined : Buffer.concat(chunks) }), rpc);
    const buf = Buffer.from(await r.arrayBuffer()); if (r.status >= 400) console.log('REJECTED', req.method, req.url, r.status, buf.toString().slice(0, 200)); res.writeHead(r.status, Object.fromEntries(r.headers)); res.end(buf); return;
  }
  if (/^\/photos\/[a-z0-9_]+\.jpg$/.test(req.url)) { const f = '../frontend/photos/' + req.url.slice(8); if (fs.existsSync(f)) { res.writeHead(200, { 'content-type': 'image/jpeg', 'cache-control': 'max-age=86400' }); res.end(fs.readFileSync(f)); } else { res.writeHead(302, { location: 'https://tables-erp.lovable.app' + req.url }); res.end(); } return; }
  if (req.url.startsWith('/tables-erp.html')) { res.writeHead(200, { 'content-type': 'text/html' }); res.end(fs.readFileSync(process.env.APP || '../frontend/tables-erp.html')); return; }
  res.writeHead(200, { 'content-type': 'text/html' }); res.end('<!doctype html><title>Tables ERP</title><style>html,body{margin:0;height:100%;background:#f8f5f0;overflow:hidden}</style><iframe src="/tables-erp.html" style="border:0;width:100vw;height:100vh;display:block"></iframe>');
}).listen(+(process.env.PORT || 8787));
const PORT = +(process.env.PORT || 8787); console.log('listening', PORT);
