# Stage 07 — Cloud & Staging Deployment Checklist

**Important Constraint:** Cloud deployment (`Supabase`, `Cloudflare R2`, `PostgreSQL/PostGIS`, `Redis`) was **not** executed or verified in Stage 04–06 because live cloud credentials were outside local offline scope. Treat every item below as mandatory verification before exposing LUNARIS outside localhost.

---

## 1. Environment & Fail-Closed Auth Verification

- [ ] Set `LUNARIS_OFFLINE_DEMO=false` (fail-closed mode; refuse unauthenticated requests in non-localhost deployments).
- [ ] Configure `SUPABASE_URL`, `SUPABASE_JWT_SECRET` / JWKS endpoint, and verify JWT signature + `sub` identity propagation across all `backend/api/v1/` routes (including `/missions*`, `/artifacts*`, `/reviews*`, `/datasets*`).
- [ ] Verify BOLA / RBAC project-membership isolation with at least two distinct test user accounts.
- [ ] Configure explicit production `CORS_ORIGINS` (disable wildcard `*`).

## 2. Database & PostGIS Lunar Spatial Setup

- [ ] Provision PostgreSQL 15+ with PostGIS enabled.
- [ ] Run Alembic / SQL migrations `001` through `003` (`backend/database/migrations/`), verifying `mission_scenarios` and `mission_sim_results` tables and indexes.
- [ ] Register custom lunar spatial reference `IAU_2015:30100` (sphere radius `1,737,400 m`, east-positive `[-180, 180)` longitude) cleanly in `spatial_ref_sys`; **verify zero WGS84 `EPSG:4326` fallback for lunar geometry calculations**.

## 3. Object Storage (`Cloudflare R2`) & Integrity

- [ ] Configure S3-compatible R2 endpoint, bucket, access keys, and short-lived presigned artifact download URLs.
- [ ] Verify uploaded GeoTIFF magic bytes, max decoded pixel bounds, CRS guards, and `checksums.sha256` verification on downloaded `LUNARIS_ANALYSIS.zip` bundles (including `mission/*`).

## 4. Background Workers & Optional Stereo Worker

- [ ] Provision Redis + RQ worker running `.venv-ml` / `.venv-geo` subprocess bridge cleanly without exhausting container RAM (track cold two-stage Sobol/MC `10,000`-draw worker timeout `>= 180 s`).
- [ ] Ensure `SIMULATE_TOUCHDOWN`, `COMPARE_MISSION_SCENARIOS`, `LANDING_OPTIMIZATION`, and `ROVER_ROUTE` never mutate parent analysis `execution_state`.
- [ ] *(Optional for G6)* Deploy Linux ASP / USGS ISIS / SPICE stereo worker container and export `LUNARIS_STEREO_WORKER_URL`; verify `GET /v1/analyses/{id}/mission-capabilities` transitions `stereo_stack_probe.ready` accurately.

## 5. Frontend Production Build & Container Smoke Test

- [ ] Build `frontend/` with production `NEXT_PUBLIC_LUNARIS_API_URL` and verify CesiumJS static workers, `@fontsource` fonts, and CSP headers serve with zero console errors and zero broken asset requests.
