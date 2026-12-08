# Lovable server routes

These files are the parts of the Lovable project (TanStack Start) that this app adds. Copy them into the Lovable project at the same paths:

| File here | Path in the Lovable project |
|---|---|
| `src/routes/api/$.ts`, `src/routes/api/index.ts` | same |
| `../backend/tables-api.ts` | `src/lib/tables-api.ts` |
| `../tables-erp.html` | `public/tables-erp.html` |

The home page (`src/routes/index.tsx`) is a full-screen iframe that opens `/tables-erp.html`.

**Which database?** The live app uses the separate Supabase project `tafvqubgatxtcpolgshx` (address and publishable key are the defaults in the route files).
Override with the Lovable secrets `TABLES_DB_URL` / `TABLES_DB_KEY`, or set `TABLES_DB_URL` to `builtin` to use the Lovable Cloud database built into the project. See `../DEPLOYMENT.md`.
