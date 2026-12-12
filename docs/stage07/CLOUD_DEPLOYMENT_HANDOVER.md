# Stage 07C/07D — Cloud, Container & Production Deployment Handover

**Status:** **`HANDOVER_READY_UNEXECUTED`** (Docker Engine, live Supabase, Cloudflare R2, Managed Redis, and Vercel were **not** provisioned or deployed during Stage 07A/07B).  
**Important Rule:** Do not execute Stage 07C/07D public deployment or create paid cloud infrastructure until explicitly authorized.

---

## 1. Container & Compose Architecture (`deploy/docker/`)

1. **`deploy/docker/docker-compose.yml`** defines `postgres` (`postgis/postgis:16-3.4`), `redis` (`redis:7-alpine`), `api` (`Dockerfile.api`), and `worker` (`Dockerfile.worker`).
2. **Stage 07A Fixes Applied to Blueprints:**
   - Updated `Dockerfile.worker` to install `sahi` & `matplotlib` and changed `CMD` to `sh -c` so `${LUNARIS_REDIS_URL}` and `${LUNARIS_REDIS_QUEUE_NAME}` expand at container boot.
   - Added `LUNARIS_AUTH_MODE`, `LUNARIS_API_TOKEN`, `LUNARIS_SUPABASE_JWT_SECRET`, and shared `/app/backend/runtime_data` volume to `worker` in `docker-compose.yml` so `BackendSettings()` boots cleanly in `CLOUD`/`production` mode.
3. **Container Build Prerequisites Before `docker compose up`:**
   - Mount or copy `runs/stage02b/EXP-C_yolo26s-seg_20261208T133624Z/stage2_manual/weights/best.pt`, `docs/stage02a/evaluation_fingerprint.json`, `docs/stage02b/{final_model_record,exp_c_validation_benchmark}.json`, and `scientific_data/sample_regions/apollo17/` into container `/app/` so `GET /ready` passes `model_artifacts` and `scientific_data`.
   - Maintain separate `.venv-ml` & `.venv-geo` environment bridge where GDAL/Rasterio vs CUDA Torch versions conflict, or pin exact Linux wheels from `requirements-geo.txt` + `backend/requirements.txt` + `ml/requirements-ml.txt`.

---

## 2. Cloud Infrastructure Matrix & Required Environment Variables (Names Only)

| Component | Target Host / Service | Required Variable Names Only | Critical Verification Before Production |
| --- | --- | --- | --- |
| **PostgreSQL + PostGIS** | Supabase / Managed PostGIS 16+ | `LUNARIS_DATABASE_BACKEND=postgres`, `LUNARIS_DATABASE_URL`, `LUNARIS_POSTGRES_PASSWORD` | Apply `backend/database/migrations/001..003`; verify `IAU_2015:30100` (`R=1,737,400 m`) spatial registration (zero Earth `EPSG:4326` distance fallback) |
| **Supabase Auth (Fail-Closed)** | Supabase Project | `LUNARIS_DEPLOYMENT_PROFILE=CLOUD`, `LUNARIS_ENVIRONMENT=production`, `LUNARIS_AUTH_MODE=supabase`, `LUNARIS_SUPABASE_URL`, `LUNARIS_SUPABASE_JWT_SECRET`, `LUNARIS_SUPABASE_JWT_AUDIENCE`, *(optional fallback: `LUNARIS_API_TOKEN`)* | Verify fail-closed rejection on unauthenticated calls & BOLA isolation across two distinct project roles |
| **Cloudflare R2 Storage** | R2 Private S3 Bucket | `LUNARIS_STORAGE_BACKEND=r2`, `LUNARIS_R2_ENDPOINT_URL`, `LUNARIS_R2_BUCKET`, `LUNARIS_R2_REGION=auto`, `LUNARIS_R2_ACCESS_KEY_ID`, `LUNARIS_R2_SECRET_ACCESS_KEY`, `LUNARIS_R2_PRESIGN_TTL_SEC=300` | Verify 307 presigned download URLs + `X-Lunaris-Sha256` CORS exposure (`expose_headers` enabled in `backend/main.py`) |
| **Redis + RQ Worker** | Managed Redis 7 / Worker Host | `LUNARIS_QUEUE_BACKEND=redis`, `LUNARIS_REDIS_URL`, `LUNARIS_REDIS_QUEUE_NAME=lunaris_science`, `LUNARIS_JOB_TIMEOUT_SEC=600` | Set worker timeout `>= 180 s` for cold two-stage Sobol/MC `10,000`-draw runs |
| **Frontend Hosting (Vercel)** | Vercel Next.js 15 | `NEXT_PUBLIC_LUNARIS_API_URL`, `NEXT_PUBLIC_CESIUM_ION_TOKEN` *(optional if online Ion used)* | Sync Cesium assets (`npm run sync:cesium`), restrict backend `CORS_ORIGINS` to Vercel HTTPS origin, verify `@fontsource` offline fallback |
