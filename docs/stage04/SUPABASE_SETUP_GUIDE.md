# Supabase Integration & Setup Guide (`backend/auth/supabase.py`)

**Live Cloud Status:** Integration code, HS256 JWT verifier, REST membership resolver, PostgreSQL+PostGIS DDL, and RLS policies are implemented and tested offline with real signed HS256 JWTs (`test_c03_supabase_jwt_rbac_and_cloud_fail_closed`). Live remote Supabase connectivity is **pending** user project credentials.

---

## Required Environment Variables (Set in `.env` or secret manager; NEVER commit values)

- `LUNARIS_DEPLOYMENT_PROFILE=CLOUD`
- `LUNARIS_DATABASE_BACKEND=postgres`
- `LUNARIS_DATABASE_URL` (Supabase Postgres connection string with SSL enabled)
- `LUNARIS_AUTH_MODE=supabase`
- `LUNARIS_SUPABASE_URL` (e.g. `https://<project-ref>.supabase.co`)
- `LUNARIS_SUPABASE_ANON_KEY`
- `LUNARIS_SUPABASE_SERVICE_ROLE_KEY`
- `LUNARIS_SUPABASE_JWT_SECRET`
- `LUNARIS_SUPABASE_JWT_AUDIENCE=authenticated`

## Schema & RLS Policies Included in `001_initial_vault.sql`

- Enables PostGIS extension + registers custom lunar SRID `930100` (`IAU_2015:30100`).
- Creates `users`, `projects`, `project_memberships` (`OWNER`, `RESEARCHER`, `REVIEWER`, `VIEWER`), `datasets`, `analyses`, `boulders`, `artifacts`, and all Stage 04C tables.
- Enables PostgreSQL Row-Level Security (`ALTER TABLE ... ENABLE ROW LEVEL SECURITY`) with project-member / public-demo read policies (`auth.uid()::text`).
