# DeepFabric: MySQL and PostgreSQL deployment

For the hosted reviewer UI and protected Render configuration, see [Hosted reviewer demo](RENDER_HOSTED_DEMO.md).

## Keep the reviewer path
The take-home requires MySQL. Keep the existing MySQL setup and sample workflow for the reviewer. PostgreSQL is an additional hosted runtime, not a substitute for the assignment requirement. This patch does not copy or convert existing records.

## Compatibility changes
- The SQLAlchemy sync engine already uses READ COMMITTED, connection health checks and recycling. Keep it and the existing transaction and row-lock ordering. Alembic keeps NullPool. Model types compile on both engines.
- The seed and test fixtures now share a dialect-aware reset. PostgreSQL resets only application tables, uses one TRUNCATE RESTART IDENTITY, and does not use CASCADE. MySQL still resets through its native truncate path. Alembic history is preserved.
- PostgreSQL unique/FK violations now return the same HTTP 409/422 as MySQL. Named PostgreSQL enums are removed during downgrade; MySQL migrations are unchanged in behavior.
- PostgreSQL gets case-insensitive lookup and uniqueness for application identifiers and idempotency key/endpoint pairs, matching the tested ASCII cases under the local MySQL default collation. Broader Unicode/accent equivalence is not established. The added index migration is a no-op on MySQL.
- Add Psycopg 3 and accept URL-encoded characters through Alembic. No frontend, allocation, versioning, or AI action changes.

## Before connecting a deployed backend
1. Maintain separate development, disposable test, staging/reviewer, and production databases. Never point tests or the development seeder at a hosted production database. Use the seeder only where deleting existing application rows is intended.
2. Set DATABASE_URL only in backend/deploy secrets. Use the Supabase Session Pooler on port 5432 and the explicit SQLAlchemy driver postgresql+psycopg. Use TLS (sslmode=require at minimum; verify-full with the proper CA where available). Do not put the URL, password, or database role in frontend build variables. Keep the DB session time zone UTC and size the API pool for the pooler limit and worker count.
3. If the app uses only FastAPI to reach Postgres, disable the unused Supabase Data API or keep these tables out of its exposed schemas. Verify runtime grants and leave migrations to a separate role where feasible.
4. Rehearse the exact release commit, then run alembic upgrade head against a dedicated PostgreSQL 17 staging database. Verify health, sample data in a disposable database, and the deployed backend-to-pooler path before running production migrations. Never run downgrade or destructive seed against production.
5. Hosted reviewer sessions use configured per-role credentials and a single-worker cookie session store. Keep this demo on synthetic data: shared reviewer credentials do not establish individual identity. Use individual accounts and production-grade authentication before serving real operational data.

Supabase reference: https://supabase.com/docs/guides/database/connecting-to-postgres
Supabase Data API reference: https://supabase.com/docs/guides/api/securing-your-api

