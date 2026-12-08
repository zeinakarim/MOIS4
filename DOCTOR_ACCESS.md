# Access guide for reviewers

Everything below is a demo with fictional data. Nothing here is a secret that protects real information.

## Links
| What | Link |
|---|---|
| **Front end (the app)** | https://tables-erp.lovable.app/ |
| Customer booking website | https://tables-erp.lovable.app/tables-erp.html#/c |
| **Back end** (API health check) | https://tables-erp.lovable.app/api/health |
| API index (every endpoint) | https://tables-erp.lovable.app/api |
| **Database browser** (every table, read-only) | https://tables-erp.lovable.app/api/db |
| Source code | https://github.com/zeinakarim/MOIS4 |

## Demo accounts (sign in at the app link)
| Username | Password | Person / role |
|---|---|---|
| `admin` | `admin123` | Founder / Admin (can do everything, can reset the demo) |
| `finance` | `finance123` | Rania Soliman, Finance Manager |
| `operations` | `ops123` | Karim Nabil, Operations Manager |
| `eventmanager` | `event123` | Amr, Event Manager |
| `eventmanager2` | `event123` | Yasmine, Event Manager |
| `designer` | `designer123` | Mariam Fawzy, Lead Designer |
| `keeper` | `keeper123` | Hossam Abdelrahman, Warehouse Keeper |
| `warehouse` | `warehouse123` | Lead Designer + Warehouse Keeper |
| `nour` | `nour123` | Nour Saleh, Lead Designer |

Tip: on the sign-in page each demo account can be clicked to fill the form. Different roles see and may change different things, which is a good thing to test.

## Database access
**The live app saves into the Supabase project below**, a PostgreSQL 17 database that is separate from Lovable. Anything typed in the app is stored there.

**Easiest way to look:** open the database browser link above. It lists the 44 tables with their columns, keys and rows (password hashes are hidden).

**Supabase project:**
| | |
|---|---|
| Project | `tables-erp-database` (reference `tafvqubgatxtcpolgshx`, region eu-central-1) |
| Dashboard | https://supabase.com/dashboard/project/tafvqubgatxtcpolgshx |
| API address | `https://tafvqubgatxtcpolgshx.supabase.co` |
| Publishable (public) API key | `sb_publishable_1TMOCDBNsOGa1klwUah6zA_dsNHmKkW` |

The publishable key is public by design. All tables are closed to it; it can only call the twelve `api_*` functions, which enforce sign-in, roles and rules. Example:
```bash
curl -X POST https://tafvqubgatxtcpolgshx.supabase.co/rest/v1/rpc/api_health \
  -H "apikey: sb_publishable_1TMOCDBNsOGa1klwUah6zA_dsNHmKkW" -H "content-type: application/json" -d '{}'
```

**Direct SQL access** (DBeaver, pgAdmin, psql): a read-only login named `doctor_readonly` exists. It can read every table but cannot change anything.
The password and connection details were given to you separately by the team (they are intentionally not in this public repository).

## What to test
- Sign in as each role and check what each can open and change (for example the keeper cannot move a pipeline stage; only admin can change company settings).
- The customer booking website: make a booking, then see it appear as a *New Lead* in the pipeline.
- Try to break it: wrong passwords, empty fields, large inputs. Failed saves roll back completely.
- After testing: sign in as `admin` → **Settings → Reset demo data**.

## Automated tests
`cd backend && npm install && npm test` runs 78 checks on a real PostgreSQL. The browser and load tests are described in [`DEPLOYMENT.md`](DEPLOYMENT.md).
