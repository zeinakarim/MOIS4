# Deployment guide

Three ways to run Tables ERP. Each one has been tested (see the Tests section of the README).

## A. Try it with nothing to install except Node (fastest)
In-memory PostgreSQL with the demo data. Nothing is saved when you stop it.
```bash
cd backend
npm install
npm run start:local          # http://localhost:8787  (opens the app; API at /api)
```
Needs Node 22.6 or newer.

## B. Production: Lovable (front end + API) + Supabase (database)
This is how the live demo runs: **https://tables-erp.lovable.app/**

### 1. Database on Supabase
1. Create a Supabase project (free plan is enough).
2. SQL Editor → run [`backend/sql/01_schema.sql`](backend/sql/01_schema.sql), then [`backend/sql/02_api.sql`](backend/sql/02_api.sql).
3. Load the demo data once: run [`backend/sql/04_demo_data.sql`](backend/sql/04_demo_data.sql) in the SQL Editor
   (981 rows; it refuses to run if the database already has users). After that, **Settings → Reset demo data** in the app restores it any time.
4. Optional, for reviewers: run [`backend/sql/03_readonly_role.sql`](backend/sql/03_readonly_role.sql) after replacing `CHANGE_ME` with a password.

### 2. Front end + API on Lovable
The Lovable project contains: `public/tables-erp.html` (the front end), `src/lib/tables-api.ts` (copy of `backend/tables-api.ts`),
and the two API routes in [`lovable/src/routes/api/`](lovable/src/routes/api).
1. Publish the project (**Publish** button, top right of the Lovable editor; it says **Update** after the first publish).
2. The API routes point at the Supabase project whose address and publishable key are written at the top of `src/routes/api/$.ts` and `index.ts`
   (currently `tafvqubgatxtcpolgshx`). To use a different Supabase project, change those two values (or add the Lovable secrets `TABLES_DB_URL` and `TABLES_DB_KEY`, which win over the defaults), then press **Update**.
   Set the secret `TABLES_DB_URL` to `builtin` to go back to the Lovable Cloud database built into the project.
3. Check it works: open `/api/health` (should show `"ok": true`), `/api/db` (browsable database) and the app itself.

### 3. Check a deployment
```bash
cd backend && python3 -m pip install playwright && python3 -m playwright install chromium
python3 tests/e2e_ui.py https://<your-published-address>      # opens every screen as every user
node tests/http_stress.mjs https://<your-published-address>   # write/read-back, permissions, 40 concurrent requests
```
(The stress test makes temporary changes and removes them again; use **Settings → Reset demo data** afterwards if you want to be sure.)

## C. Production on any Node host (Render, Railway, Fly.io, a VPS)
Serves the front end and the API from one process, using Supabase as the database.
```bash
cd backend
SUPABASE_URL=https://<project-ref>.supabase.co \
SUPABASE_KEY=<publishable key> \
npm start                    # PORT defaults to 8787
```
Build command: none. Start command: `cd backend && npm start`. Node 22.6+.

## Why the publishable key is safe to use
All tables are closed to direct access (row-level security on, no policies for the app, no table grants to `anon`; the only exception is the optional read-only reviewer login).
The only thing the key can do is call the twelve `api_*` functions, and those enforce sign-in, roles and the pipeline rules themselves.

## Before a demo
Sign in as `admin` → **Settings → Reset demo data**. This restores the original 981 rows and signs out every session.

## Database facts
PostgreSQL 17 · 44 tables · 37 foreign keys (deferrable, checked when a save commits, so a bad record rolls the whole save back) · bcrypt password hashes (pgcrypto) · 12-hour sessions · audit log in `api_log`.
