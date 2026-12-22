# Tables ERP

Event-management ERP for an event-décor company. MOIS 4202 group project, AUC.

## Try it

| | |
|---|---|
| **Live app (front end)** | https://tables-erp.lovable.app/ |
| Customer booking site | https://tables-erp.lovable.app/#/c |
| Back-end API | https://tables-erp.lovable.app/api |
| Database browser (read-only, every table) | https://tables-erp.lovable.app/api/db |

Anything typed into the live app is saved in the PostgreSQL database below.

**Demo logins** (username / password): `admin` / `admin123` sees everything. Others: `aliaa` / `aliaa123` (leads and kickoff), `raghda` / `raghda123` (finance + internal operations), `shereen` / `shereen123` (external operations), `eventmanager` / `event123`, `eventmanager2` / `event123`, `designer` / `designer123`, `keeper` / `keeper123`, `warehouse` / `warehouse123`, `nour` / `nour123`.
To restore the original data at any time: sign in as `admin`, then **Settings → Reset demo data**.

## How it fits together

```
Front end (frontend/)  ──►  Back end API (backend/)  ──►  Database (database/)
 the web app                 TypeScript, on Lovable         PostgreSQL 17 on Supabase
```

| Tier | What it is | Folder |
|---|---|---|
| **Front end** | The ERP (18 screens, 9 roles) and the customer booking site, in one file. Published on Lovable. | [`frontend/`](frontend) |
| **Back end** | TypeScript API: sign-in, role permissions, saving. Lovable server routes call the database. | [`backend/`](backend) |
| **Database** | 44 tables (the browser lists 43; the sessions table is hidden), 37 foreign keys, validity checks, row-level security. Business rules live in 12 `api_*` functions. Hosted on Supabase, separate from the app. | [`database/`](database) |

```
frontend/tables-erp.html     the whole front end
backend/tables-api.ts        the API
backend/lovable/             the two server routes used in the Lovable project
backend/server*.mjs          standalone servers (see "Run it yourself")
backend/tests/               automated tests
database/01_schema.sql       tables, keys, security
database/02_api.sql          the api_* functions
database/03_readonly_role.sql  optional read-only login
database/04_demo_data.sql    demo data
database/seed/ , source/     demo data in JSON; generator for the SQL
```

## Security notes
- Not signed in: only the public customer website's data is returned (packages, prices, date availability, and website bookings). No staff data, no other customers.
- Signed in: data and saves are limited by role; only an admin can approve events, change settings or read the audit log.
- 5 wrong passwords for one username lock it for a minute. Failed sign-ins are recorded in the audit log, as is every stage change.
- The database refuses invalid stages and negative amounts. Two events may share a day but not a venue.
- `/api/db` is a read-only demo browser; turn it off before any real data goes in.
- Known limits: two people saving the same record at once is last-save-wins; the deposit check before "In Execution" is in the screens (admin override).

## Tests (all passing)
```bash
cd backend && npm install && npm test        # 78 back-end checks on a real PostgreSQL
```
| Test | Covers |
|---|---|
| `api_tests.mjs` | logins, password hashing, role permissions, all-or-nothing saves, SQL-injection attempts |
| `http_stress.mjs` | running server: write then read back, 401/403/400 responses, 40 simultaneous requests |
| `e2e_ui.py` | a real browser opens all 162 screens as every user: no errors |

## Run it yourself
```bash
cd backend && npm install
npm run start:local     # app + API with a built-in demo database, http://localhost:8787
```
To use your own Supabase project: run `database/01_schema.sql`, `02_api.sql` and `04_demo_data.sql` in its SQL Editor, then
`SUPABASE_URL=... SUPABASE_KEY=<publishable key> npm start`.

Requires Node 22.6 or newer.
