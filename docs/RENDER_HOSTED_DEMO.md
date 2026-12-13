# Hosted DeepFabric reviewer demo (Render and Supabase)

Keep MySQL for the take-home and normal local demo. Neither the original MySQL databases nor the Supabase production project is a test target. This guide is a provisioning plan, not a command to deploy.

## Render configuration

Set both services to the reviewed deployment branch. Keep Auto-Deploy off pending approval. Replace example hostnames with the assigned service hostnames.

| | API Web Service | Frontend Static Site |
| --- | --- | --- |
| Root | `backend` | `frontend` |
| Build | `python -m pip install .` | `npm ci && npm run build` |
| Start | `python -m uvicorn app.main:app --host 0.0.0.0 --port "$PORT" --workers 1` | Not applicable |
| Health / output | `/api/v1/health` | `dist` |
| Routing | API paths unchanged | Rewrite `/*` to `/index.html` |

**Backend environment**
- `ENVIRONMENT=production`. Render's `RENDER=true` also disables the local demo token fallback. Hosted API startup validates the configured reviewer credentials.
- `AI_PROVIDER=mock`, `LOG_LEVEL=INFO`. Configure a real AI provider only as a separate approved decision.
- For an already-approved Gemini setup, keep the existing `AI_PROVIDER=openai`, `AI_MODEL`, and `AI_BASE_URL`. Add the optional `AI_SECONDARY_API_KEY` next to `AI_API_KEY` on the API service only. Do not replace other variables or put either credential in the frontend. Save without deploying if release approval is pending. Both keys share the configured model and endpoint; a provider quota or retry window is not a reason to switch keys.
- `CORS_ORIGINS=["https://deepfabric-demo.onrender.com"]`. It is a JSON list of exact origins, with no paths or trailing slash. Keep the frontend hostname in sync.
- `DEMO_PLANNER_TOKEN` and `DEMO_SUPPORT_TOKEN` are required; set `DEMO_SUPERVISOR_TOKEN` to enable Supervisor access. Use distinct, cryptographically generated URL-safe credentials of at least 32 characters. Store them only in backend secrets and rotate them after the review.
- A synthetic demo can enable `PUBLIC_DEMO_READ_ONLY=true` for designated password-free read routes. Only with that setting and `ALLOW_SHORT_DEMO_PASSWORDS=true`, Planner and Supervisor may use shorter passwords for browser sign-in. These reusable passwords are easier to guess or share; never use the exception with real data. Support and direct API credentials retain the strong requirement.
- `APP_DB_POOL_SIZE=3`, `APP_DB_MAX_OVERFLOW=0`, `APP_DB_POOL_TIMEOUT=10`. Existing local defaults are 5, 10 and 30. Use one worker and consider overlapping instances during a rollout when sizing the pool.
- `DATABASE_URL=postgresql+psycopg://deepfabric_runtime.<project-ref>:<url-encoded-password>@<session-pooler-host>:5432/postgres?sslmode=verify-full&sslrootcert=/etc/secrets/supabase-ca.crt`. Upload the project CA as Render secret file `supabase-ca.crt`. Use the exact Session Pooler host from the project. The role/password shown are placeholders.
- Render supports a fully qualified `PYTHON_VERSION` pin; use an approved supported release such as `3.12.16`. Verify the selected cloud build before reviewer access.

**Frontend environment**
- `VITE_API_BASE_URL=https://deepfabric-api.onrender.com/api/v1` (include `/api/v1` exactly once). Frontend rebuild is required when it changes. Vite development defaults to `/api/v1` via the existing proxy.
- `NODE_VERSION=22.x`. No passwords, reviewer credentials, or database URLs in any `VITE_` variable.
- The role menu uses `GET /api/v1/me` and a server-issued, Secure, HttpOnly partitioned session cookie. Refresh restores the same role while the session is valid. Sign-out and a successful switch revoke the previous cookie session. Sign-in attempts are rate-limited per client within the API worker. Sessions expire after eight hours and are lost on backend restart; the in-memory session store requires one worker. Supervisor inherits Planner permissions but retains Supervisor identity in audit records.

## Release and recovery checkpoints

Before an approved release, record the live frontend/backend deployment IDs, the exact GitHub release commit, the database schema revision and a verified backup. Test migrations on disposable targets first. Disable auto-deploy while verifying branches, then deploy the approved API and frontend builds and confirm their commit hashes and browser health.

If a release causes a critical regression, redeploy the known working builds by their recorded commit or deployment ID. For additive migrations, prefer a compatible code rollback without downgrading the database. In particular, the Supervisor audit migration refuses to drop its table when it contains history. Treat a database restore or schema downgrade as a separate operation requiring explicit authorization and a tested recovery plan.

## Separate schema and roles (only on an authorized disposable hosted target)

1. Verify the exact new project and Session Pooler endpoint out of band. Keep the `deepfabric` schema out of Supabase Data API exposure (disable the Data API if unused). Enable enforced TLS only after client validation and approval. Do not change Control-Tower as part of rehearsal.
2. Using the administrator's secure **psql** connection profile for the verified target, execute `psql -X "service=approved_demo_admin" -v ON_ERROR_STOP=1 -1 -f scripts/deployment/supabase_roles.sql` from `backend`. Set passwords for the two new roles using psql's interactive `\password deepfabric_migrator` and `\password deepfabric_runtime`, or an approved secret workflow. No passwords appear in SQL files. If managed role ownership privileges prevent provisioning, stop and use the authorized project administrator; do not grant broad runtime rights.
3. Via the Session Pooler use usernames `deepfabric_migrator.<project-ref>` and `deepfabric_runtime.<project-ref>`. Both use TLS `verify-full` and the project's CA; use protected libpq service/password files or a secret store. Verify `SELECT current_user,current_schema(),current_setting('TimeZone')` for both; expect the intended role, `deepfabric`, `UTC`. In psql use `\conninfo` to verify TLS to the pooler; server-side `pg_stat_ssl` alone need not describe the client hop.
4. Set **only that one job's** `DATABASE_URL` to the schema-owner migration connection and run `python -m alembic upgrade head`. Run `psql -X "service=approved_demo_migrator" -v ON_ERROR_STOP=1 -1 -f scripts/deployment/supabase_runtime_grants.sql`. Keep migration credentials off the Render runtime; do not migrate in Start Command. On Render Free do this in a separately authorized manual step; the pre-deploy hook requires a paid service.
5. With the runtime role verify app reads/writes and that CREATE, TRUNCATE and audit UPDATE are denied. Audit writes are append-only at the database grants layer. Keep grants aligned when new application tables are introduced. Retain at least one spare pooled connection and check the live per-role and overall capacity with staging traffic.
   Reviewer sessions require revision `75b1f0e419c2` and the runtime grant/policy
   in step 4 before deploying the new API. The same HttpOnly cookie and origin
   checks still apply. Existing in-memory cookies require one sign-in after
   upgrade; subsequently, sessions survive backend restarts until expiry,
   sign-out or role switching. A code rollback can leave the auth table
   in place; the old process will not reuse the durable sessions. An explicit
   schema downgrade drops session rows and signs everyone out, but does not
   change operational records.


## Guarded sample data import

Never run `scripts.seed` on Supabase. It resets and truncates application tables. Instead:

1. In a separate local throwaway PostgreSQL database whose default schema is `deepfabric`, migrate to the same revision, run the synthetic seeder, then export only its generated rows with `pg_dump "service=local_seed" --data-only --schema=deepfabric --exclude-table=deepfabric.alembic_version --no-owner --no-privileges -f sample-data.sql`. Use a trusted dump generated by this workflow, never an arbitrary SQL file or production data.
2. On the explicitly approved, empty, migrated hosted demo target, check its project reference and endpoint (database name alone is not identity), stop app writes, then run from `backend`:
   ```sh
   psql -X "service=approved_demo_migrator" -1 -v ON_ERROR_STOP=1 \
     -v expected_database=postgres -v expected_revision=933ef174b035 \
     -f scripts/deployment/demo_import_guard.sql -f sample-data.sql
   ```
   The guard locks the app tables, rejects unexpected revision/database and refuses nonempty tables before any import statement. It does not truncate or clear anything. It must run in the same transaction as the dump. Only use it against a dedicated empty demo target: PostgreSQL sequence setval is not transactionally rolled back if a later statement fails.
3. The example revision is this release's head. Verify the current head and exact source/target revision before any future import. Expected reference counts: 3 locations, 15 SKUs, 4 receipts, 28 orders, 34 lines. An immediate rerun must refuse to import.

References: [Render FastAPI](https://render.com/docs/deploy-fastapi), [Render static rewrites](https://render.com/docs/redirects-rewrites), [Render environment and secret files](https://render.com/docs/configure-environment-variables), [Supabase Session Pooler and TLS](https://supabase.com/docs/guides/database/connecting-to-postgres), [Supabase Data API security](https://supabase.com/docs/guides/api/securing-your-api).


### Add only the demo supplier catalog

On an existing development MySQL database with the sample SKUs, run
`python -m scripts.seed_suppliers` from `backend/`. The full local seed also
uses the same fixture. On hosted Supabase, run
`python -m scripts.seed_suppliers --render-hosted-sql` to generate the guarded SQL
without connecting to any database. Verify the project and take a read-only
checkpoint, then review and run the SQL as the authorized migration operator.
Never use the full development seed on Supabase.

The 12 fictional suppliers are grouped by their code prefix (BOM, DEL, BLR);
the supplier model does not have a warehouse foreign key. Lead times are stored
per supplier-SKU link. Contacts use reserved .example addresses and non-dialable
demo extensions. Existing mismatched suppliers and missing sample SKUs stop
the operation instead of being overwritten.
