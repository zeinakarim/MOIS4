// HTTP-level test of a running server: write -> read back, role limits, and concurrent load.
//   node tests/http_stress.mjs http://localhost:8787
const BASE = (process.argv[2] || 'http://localhost:8787').replace(/\/$/, '');
const j = async (path, opt = {}) => { const r = await fetch(BASE + '/api' + path, { ...opt, headers: { 'content-type': 'application/json', ...(opt.headers || {}) }, body: opt.body ? JSON.stringify(opt.body) : undefined }); return { s: r.status, b: await r.json().catch(() => null) }; };
const login = async (u, p) => (await j('/login', { method: 'POST', body: { username: u, password: p } })).b;
let ok = 0, bad = [];
const t = (n, c, x = '') => c ? ok++ : bad.push(n + ' ' + x);
const admin = await login('admin', 'admin123'), fin = await login('raghda', 'raghda123'), keeper = await login('keeper', 'keeper123');
const auth = tk => ({ authorization: 'Bearer ' + tk.token });
t('login returns token + user', !!admin.token && admin.user.username === 'admin');
const boot = (await j('/bootstrap', { headers: auth(admin) })).b; const p1 = boot.projects.find(p => p.id === 'p1');
let r = await j('/sync', { method: 'POST', headers: auth(admin), body: { upserts: { projects: [{ ...p1, notes: 'stress-test note' }] } } });
t('admin sync ok', r.s === 200 && r.b.ok, JSON.stringify(r.b));
t('write visible to everyone', (await j('/bootstrap', { headers: auth(admin) })).b.projects.find(p => p.id === 'p1').notes === 'stress-test note');
r = await j('/sync', { method: 'POST', headers: auth(keeper), body: { upserts: { quotations: [boot.quotations[0]] } } }); t('keeper blocked (403)', r.s === 403, r.s);
r = await j('/sync', { method: 'POST', headers: auth(fin), body: { config: { depositPercent: 99 } } }); t('finance settings blocked (403)', r.s === 403, r.s);
r = await j('/sync', { method: 'POST', body: { upserts: {} } }); t('no token blocked (401)', r.s === 401, r.s);
r = await j('/sync', { method: 'POST', headers: { authorization: 'Bearer nope' }, body: { upserts: {} } }); t('bad token blocked (401)', r.s === 401, r.s);
r = await j('/login', { method: 'POST', body: { username: 'admin', password: 'x' } }); t('wrong password (401)', r.s === 401, r.s);
r = await fetch(BASE + '/api/sync', { method: 'POST', headers: { 'content-type': 'application/json', ...auth(admin) }, body: '{not json' }); t('bad JSON (400)', r.status === 400, r.status);
t('unknown endpoint is not 200', (await fetch(BASE + '/api/nothing-here')).status >= 400);
t('/api/health ok', (await j('/health')).b.ok === true);
t('/api/db lists tables', (await j('/db?format=json')).b.length >= 43);
t('/api/db/users hides hashes', !JSON.stringify((await j('/db/users')).b).includes('password_hash'));
// concurrency: 40 requests at once (mix of reads, logins, a write each)
const t0 = Date.now();
const many = await Promise.all(Array.from({ length: 40 }, (_, i) => i % 4 === 0 ? j('/bootstrap', { headers: auth(admin) }) : i % 4 === 1 ? j('/login', { method: 'POST', body: { username: 'nour', password: 'nour123' } }) : i % 4 === 2 ? j('/health') : j('/sync', { method: 'POST', headers: auth(admin), body: { upserts: { customers: [{ id: 'cLoad' + i, name: 'Load ' + i, primaryPhone: '1' }] } } })));
t('40 concurrent requests all succeed', many.every(x => x.s === 200), many.filter(x => x.s !== 200).map(x => x.s).join(','));
t('concurrent writes all stored', (await j('/bootstrap', { headers: auth(admin) })).b.customers.filter(c => c.id.startsWith('cLoad')).length === 10);
// clean up: remove test customers, restore note
await j('/sync', { method: 'POST', headers: auth(admin), body: { deletes: { customers: Array.from({ length: 10 }, (_, k) => 'cLoad' + (k * 4 + 3)) }, upserts: { projects: [p1] } } });
t('cleanup restored data', (await j('/bootstrap', { headers: auth(admin) })).b.customers.filter(c => c.id.startsWith('cLoad')).length === 0 && (await j('/bootstrap', { headers: auth(admin) })).b.projects.find(p => p.id === 'p1').notes === (p1.notes ?? ''));
// anonymous visitors get only the public view; repeated bad passwords are throttled (HTTP 429)
{ const pub = (await j('/bootstrap')).b; t('anonymous bootstrap hides staff data', pub.employees.length === 0 && pub.expenses.length === 0 && pub.suppliers.length === 0 && pub.customers.every(c => pub.projects.some(x => x.booking && x.customerId === c.id)));
  t('anonymous cannot read a collection', (await j('/collections/customers')).s === 401);
  t('anonymous cannot read the audit log', (await j('/log')).s === 403);
  let last = 0; for (let i = 0; i < 6; i++) last = (await j('/login', { method: 'POST', body: { username: 'throttle_probe', password: 'x' } })).s;
  t('6th bad sign-in is throttled (429)', last === 429, last); }
console.log(`${ok} checks passed, ${bad.length} failed (${Date.now() - t0} ms for the load burst)`); bad.forEach(b => 
console.log('  FAIL:', b)); process.exit(bad.length ? 1 : 0);
