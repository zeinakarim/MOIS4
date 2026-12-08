# Tables ERP

Event-management ERP for a luxury event-décor studio (MOIS 4202 group project, AUC).
One system with three tiers, all in this repository.

**Live demo: https://tables-erp.lovable.app/** · API health: https://tables-erp.lovable.app/api/health · Database browser: https://tables-erp.lovable.app/api/db

| Tier | What | Where in this repo |
|---|---|---|
| **Front end** | The ERP (18 screens, 9 roles) and the customer booking website, published on Lovable: **https://tables-erp.lovable.app/**. Its source is a single file, kept here for reference. | [`tables-erp.html`](tables-erp.html) (served by the Lovable project as `public/tables-erp.html`) |
| **Back end** | REST API (`/api/...`): sign-in, role permissions, saving, public website rules, database browser. TypeScript. | [`backend/tables-api.ts`](backend/tables-api.ts), [`lovable/`](lovable) (Lovable server routes), [`backend/server-supabase.mjs`](backend/server-supabase.mjs) (standalone server) |
| **Database** | PostgreSQL 17 on Supabase: 44 tables, 37 foreign keys, row-level security, all business rules as `api_*` functions. | [`backend/sql/`](backend/sql), demo data in [`backend/seed/`](backend/seed) |

```
Browser ──► front end (tables-erp.html)
              │  fetch /api/...
              ▼
          back end (TypeScript API)  ──►  Supabase PostgreSQL (api_* functions, 44 tables)
```

**For the reviewer:** see [`DOCTOR_ACCESS.md`](DOCTOR_ACCESS.md) (links, demo logins, keys) and [`DEPLOYMENT.md`](DEPLOYMENT.md) (how to run and deploy it).

## Tests
All automated, all in [`backend/tests/`](backend/tests):

| Test | What it proves |
|---|---|
| `api_tests.mjs` | 78 back-end checks on a real PostgreSQL: all 9 logins, bcrypt hashes, role permissions, stage rules, all-or-nothing saves, customer-website restrictions, SQL-injection attempts, session expiry, reset |
| `http_stress.mjs` | A running server: write then read back, 401/403/400 responses, 40 simultaneous requests |
| `e2e_ui.py` | A real browser signs in as every user and opens every screen (162 screens): no JavaScript errors, no failed API calls, no broken text |
| `mock-supabase.mjs` | Stands in for Supabase so the production code path can be tested offline |

```bash
cd backend && npm install && npm test
```

## Repository layout
```
tables-erp.html        front end (the whole app)
backend/
  tables-api.ts        REST API (framework-independent)
  server-supabase.mjs  standalone production server (any Node host)
  server.mjs           local server with an in-memory PostgreSQL (no setup)
  sql/01_schema.sql    tables, keys, indexes, row-level security
  sql/02_api.sql       api_* functions (sign-in, sync, permissions, ...)
  sql/03_readonly_role.sql  read-only login for reviewers
  sql/04_demo_data.sql      demo data (981 rows), run once
  seed/                demo data
  tests/               automated tests
  gen_sql.py           generates the SQL from one specification
lovable/               the server routes used in the Lovable project
archive/               the first prototype (kept for history)
```
