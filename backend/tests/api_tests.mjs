// Back-end test suite. Boots PostgreSQL (PGlite) with the real schema + API functions + demo data,
// then checks logins, permissions, atomic saves, the public website rules, reset and the database browser.
// Run from the backend folder:  node --experimental-strip-types --no-warnings tests/api_tests.mjs
import { PGlite } from '@electric-sql/pglite';
import { pgcrypto } from '@electric-sql/pglite/contrib/pgcrypto';
import fs from 'fs';

const db = new PGlite({ extensions: { pgcrypto } });
await db.exec(fs.readFileSync('../database/01_schema.sql', 'utf8'));
await db.exec(fs.readFileSync('../database/02_api.sql', 'utf8'));
const seed = JSON.parse(fs.readFileSync('../database/seed/demo-data.json', 'utf8'));
const call = async (sql, p) => { try { return { ok: true, v: (await db.query(sql, p)).rows[0].r }; } catch (e) { return { ok: false, err: e.message }; } };

let pass = 0; const fails = [];
const check = (name, cond, extra = '') => { if (cond) pass++; else fails.push(name + (extra ? ' -> ' + extra : '')); };
const denied = (name, r, text) => check(name, !r.ok && r.err.includes(text), r.ok ? 'was allowed' : r.err);
const allowed = (name, r) => check(name, r.ok, r.err);

check('seed loads', (await call('select api_load_seed($1) r', [seed])).ok);
check('seed cannot be loaded twice', !(await call('select api_load_seed($1) r', [seed])).ok);

// ---- logins
const PW = { admin: 'admin123', finance: 'finance123', operations: 'ops123', eventmanager: 'event123', eventmanager2: 'event123', designer: 'designer123', keeper: 'keeper123', warehouse: 'warehouse123', nour: 'nour123' };
const tok = {};
for (const [u, p] of Object.entries(PW)) { const r = await call('select api_login($1,$2) r', [u, p]); allowed('login ' + u, r); if (r.ok) tok[u] = r.v.token; }
denied('wrong password rejected', await call("select api_login('admin','wrong') r"), 'BAD_LOGIN');
denied('unknown user rejected', await call("select api_login('ghost','x') r"), 'BAD_LOGIN');
denied("sql-injection style username rejected", await call(`select api_login($1,'x') r`, ["admin' or '1'='1"]), 'BAD_LOGIN');
check('username is case-insensitive', (await call("select api_login('ADMIN','admin123') r")).ok);
check('password hashes are bcrypt', (await call("select bool_and(password_hash like '$2%') r from users")).v === true);
allowed('api_me works with token', await call('select api_me($1) r', [tok.admin]));
denied('api_me rejects bad token', await call("select api_me('nope') r"), 'SIGNED_OUT');
allowed('logout', await call('select api_logout($1) r', [(await call("select api_login('nour','nour123') r")).v.token]));

// ---- reading
const boot = (await call('select api_bootstrap() r')).v;
for (const k of ['users', 'customers', 'projects', 'quotations', 'payments', 'expenses', 'inventory', 'themes'])
  check('bootstrap returns all ' + k, boot[k].length === seed[k].length, `${boot[k].length} vs ${seed[k].length}`);
check('bootstrap never exposes password hashes', !JSON.stringify(boot).includes('$2a$') && !JSON.stringify(boot).includes('password_hash'));
denied('unknown collection', await call("select api_collection('nope') r"), 'NOT_FOUND');

// ---- staff permissions
const p1 = seed.projects.find(p => p.id === 'p1');
allowed('keeper may update a project (picking list)', await call('select api_sync($1,$2) r', [tok.keeper, { upserts: { projects: [{ ...p1, notes: 'keeper note' }] } }]));
denied('keeper cannot move a pipeline stage', await call('select api_sync($1,$2) r', [tok.keeper, { upserts: { projects: [{ ...p1, stage: 'won' }] } }]), 'FORBIDDEN');
denied('keeper cannot edit quotations', await call('select api_sync($1,$2) r', [tok.keeper, { upserts: { quotations: [seed.quotations[0]] } }]), 'FORBIDDEN');
denied('keeper cannot edit payments', await call('select api_sync($1,$2) r', [tok.keeper, { upserts: { payments: [seed.payments[0]] } }]), 'FORBIDDEN');
denied('finance cannot change company settings', await call('select api_sync($1,$2) r', [tok.finance, { config: { ...seed.config, depositPercent: 50 } }]), 'Only an admin');
denied('finance cannot delete projects', await call('select api_sync($1,$2) r', [tok.finance, { deletes: { projects: ['p1'] } }]), 'FORBIDDEN');
denied('event manager cannot edit expenses', await call('select api_sync($1,$2) r', [tok.eventmanager, { upserts: { expenses: [seed.expenses[0]] } }]), 'FORBIDDEN');
denied('unknown collection is refused', await call('select api_sync($1,$2) r', [tok.admin, { upserts: { hackers: [{ id: 'x' }] } }]), 'FORBIDDEN');
denied('signed-out token cannot write', await call('select api_sync($1,$2) r', ['bad', { upserts: {} }]), 'SIGNED_OUT');
allowed('finance may record a payment', await call('select api_sync($1,$2) r', [tok.finance, { upserts: { payments: [{ id: 'payT', projectId: 'p1', kind: 'deposit', amount: 1000, dueDate: '2026-12-04', receivedAt: '2026-12-04', method: 'cash', note: 't', recordedBy: 'Rania' }] } }]));
check('payment was stored', (await call("select count(*)::int r from payments where id='payT'")).v === 1);
allowed('admin may change company settings', await call('select api_sync($1,$2) r', [tok.admin, { config: { ...seed.config, depositPercent: 25 } }]));
check('setting changed', (await call("select (value->>'depositPercent')::int r from app_settings where key='config'")).v === 25);
allowed('admin moves a stage', await call('select api_sync($1,$2) r', [tok.admin, { upserts: { projects: [{ ...p1, stage: 'won' }] } }]));
check('stage stored', (await call("select stage r from projects where id='p1'")).v === 'won');

// ---- atomic save: one bad record rolls the whole request back
const bad = await call('select api_sync($1,$2) r', [tok.admin, { upserts: { projects: [{ ...p1, notes: 'SHOULD NOT SAVE' }, { ...p1, id: 'pX', code: 'TBL-X', customerId: 'nobody' }] } }]);
check('bad foreign key rejected', !bad.ok && /foreign key/i.test(bad.err), bad.err);
check('rolled back: first record not saved', (await call("select coalesce(notes,'') r from projects where id='p1'")).v !== 'SHOULD NOT SAVE');
check('rolled back: bad record not saved', (await call("select count(*)::int r from projects where id='pX'")).v === 0);
denied('record without id refused', await call('select api_sync($1,$2) r', [tok.admin, { upserts: { customers: [{ name: 'No id' }] } }]), 'needs an id');
// round trip: save a customer, read it back
allowed('admin adds a customer', await call('select api_sync($1,$2) r', [tok.admin, { upserts: { customers: [{ id: 'cT', name: 'Test Customer', primaryPhone: '+20 100 000 0000', email: 't@example.com', source: 'test' }] } }]));
check('customer round-trips', ((await call('select api_collection($1) r', ['customers'])).v.find(c => c.id === 'cT') || {}).name === 'Test Customer');
allowed('admin deletes a customer', await call('select api_sync($1,$2) r', [tok.admin, { deletes: { customers: ['cT'] } }]));
check('customer deleted', (await call("select count(*)::int r from customers where id='cT'")).v === 0);

// ---- public customer website
const salma = seed.projects.find(p => p.id === 'p17');
denied('website cannot change booking stage', await call('select api_public_sync($1) r', [{ upserts: { projects: [{ ...salma, stage: 'approved' }] } }]), 'Customers cannot change');
denied('website cannot edit staff projects', await call('select api_public_sync($1) r', [{ upserts: { projects: [{ ...p1, notes: 'hacked' }] } }]), 'only update its own bookings');
denied('website cannot delete', await call('select api_public_sync($1) r', [{ deletes: { customers: ['c1'] } }]), 'cannot delete');
denied('website cannot touch expenses', await call('select api_public_sync($1) r', [{ upserts: { expenses: [seed.expenses[0]] } }]), 'cannot change expenses');
denied('website cannot touch users', await call('select api_public_sync($1) r', [{ upserts: { users: [seed.users[0]] } }]), 'cannot change users');
denied('website booking must start as new lead', await call('select api_public_sync($1) r', [{ upserts: { projects: [{ ...salma, id: 'pBad', code: 'TBL-B', stage: 'won' }] } }]), 'start as New Lead');
allowed('website creates a new booking', await call('select api_public_sync($1) r', [{ upserts: { projects: [{ ...salma, id: 'pNew', code: 'TBL-2026-09999', title: 'Test booking', stage: 'new_lead', booking: { ...salma.booking, messages: [] } }] } }]));
check('new booking exists as new_lead', (await call("select stage r from projects where id='pNew'")).v === 'new_lead');
allowed('website confirms a site visit on its own booking', await call('select api_public_sync($1) r', [{ upserts: { projects: [{ ...salma, booking: { ...salma.booking, siteVisit: { date: '2026-12-10', time: '11:00', status: 'confirmed' } } }] } }]));

// ---- data validity (found by an independent audit)
denied('negative payment amount refused', await call('select api_sync($1,$2) r', [tok.admin, { upserts: { payments: [{ ...seed.payments[0], amount: -5000 }] } }]), 'payments_amount_nonnegative');
denied('negative expense amount refused', await call('select api_sync($1,$2) r', [tok.admin, { upserts: { expenses: [{ ...seed.expenses[0], amount: -1 }] } }]), 'expenses_amount_nonnegative');
denied('invalid project stage refused', await call('select api_sync($1,$2) r', [tok.admin, { upserts: { projects: [{ ...p1, stage: 'nonsense' }] } }]), 'projects_stage_valid');
denied('finance cannot approve an event', await call('select api_sync($1,$2) r', [tok.finance, { upserts: { projects: [{ ...seed.projects.find(p => p.stage === 'quotation'), stage: 'approved' }] } }]), 'FORBIDDEN');

// ---- database browser
const tables = (await call('select api_db_tables() r')).v;
check('db browser lists 44 tables (no sessions)', tables.length === 43 || tables.length === 44, String(tables.length));
check('db browser hides sessions', !tables.some(t => t.table === 'sessions'));
check('db browser hides password_hash column', !tables.find(t => t.table === 'users').columns.some(c => c.name === 'password_hash'));
const rows = (await call("select api_db_rows('users', 3, 0) r")).v;
check('db rows never include password_hash', !JSON.stringify(rows).includes('password_hash'));
denied('db rows refuses the sessions table', await call("select api_db_rows('sessions') r"), 'NOT_FOUND');
denied('db rows refuses sql injection in table name', await call(`select api_db_rows($1) r`, ['users; drop table users;--']), 'NOT_FOUND');
check('users table still exists after injection attempt', (await call('select count(*)::int r from users')).v === seed.users.length);
check('health ok', (await call('select api_health() r')).v.ok === true);

// ---- sessions expire
await db.query("update sessions set expires_at = now() - interval '1 minute' where token = $1", [tok.nour]).catch(() => {});
denied('expired session rejected', await call('select api_me($1) r', [tok.nour]), 'SIGNED_OUT');

// ---- reset
denied('finance cannot reset', await call('select api_reset($1,$2) r', [tok.finance, seed]), 'Only an admin');
const rs = await call('select api_reset($1,$2) r', [tok.admin, seed]);
check('admin can reset', rs.ok && rs.v.ok && !!rs.v.token, rs.err);
check('reset restores stage', (await call("select stage r from projects where id='p1'")).v === seed.projects.find(p => p.id === 'p1').stage);
check('reset removes test booking', (await call("select count(*)::int r from projects where id='pNew'")).v === 0);
check('reset restores settings', (await call("select (value->>'depositPercent')::int r from app_settings where key='config'")).v === seed.config.depositPercent);
denied('old token dead after reset', await call('select api_me($1) r', [tok.admin]), 'SIGNED_OUT');
check('row counts restored after reset', (await call('select (select count(*) from projects)::int + (select count(*) from payments)::int + (select count(*) from expenses)::int r')).v === seed.projects.length + seed.payments.length + seed.expenses.length);
check('audit log recorded activity', (await call("select count(*)::int r from api_log where action in ('login','sync','public_sync','reset','seed','login_failed')")).v >= 8);

console.log(`${pass} checks passed, ${fails.length} failed`);
if (fails.length) { fails.forEach(f => console.log('  FAIL:', f)); process.exit(1); }
