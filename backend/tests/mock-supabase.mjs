// A tiny stand-in for Supabase's REST interface, backed by PGlite (PostgreSQL in WebAssembly).
// It lets you test the exact production code path (server-supabase.mjs -> supabaseRpc -> api_* functions)
// without internet access or a real Supabase project.
//   node --experimental-strip-types --no-warnings tests/mock-supabase.mjs        (listens on :8792)
import http from 'node:http';
import fs from 'node:fs';
import { PGlite } from '@electric-sql/pglite';
import { pgcrypto } from '@electric-sql/pglite/contrib/pgcrypto';

const KEY = process.env.MOCK_KEY || 'mock-key';
const db = new PGlite({ extensions: { pgcrypto } });
await db.exec(fs.readFileSync('sql/01_schema.sql', 'utf8'));
await db.exec(fs.readFileSync('sql/02_api.sql', 'utf8'));
await db.query('select api_load_seed($1)', [JSON.parse(fs.readFileSync('seed/demo-data.json', 'utf8'))]);
let chain = Promise.resolve();

http.createServer(async (req, res) => {
  const m = /^\/rest\/v1\/rpc\/([a-z_]+)$/.exec(req.url.split('?')[0]);
  const send = (status, obj) => { res.writeHead(status, { 'content-type': 'application/json' }); res.end(JSON.stringify(obj)); };
  if (!m || req.method !== 'POST') return send(404, { message: 'not found' });
  if (req.headers.apikey !== KEY || req.headers.authorization !== `Bearer ${KEY}`) return send(401, { message: 'Invalid API key' });
  const chunks = []; for await (const c of req) chunks.push(c);
  const args = JSON.parse(Buffer.concat(chunks).toString() || '{}'); const keys = Object.keys(args);
  const sql = `select ${m[1]}(${keys.map((k, i) => `${k} => $${i + 1}`).join(', ')}) as r`;
  chain = chain.then(async () => {
    try { send(200, (await db.query(sql, keys.map(k => args[k]))).rows[0].r); }
    catch (e) { send(400, { message: e.message, code: 'P0001' }); }
  });
}).listen(+(process.env.PORT || 8792), () => console.log('mock supabase on', process.env.PORT || 8792));
