# LUNARIS V3.1 — Stage 04E/04F Operational Runbook

## 1. Local Offline Development / Judges Demo Startup
```powershell
cd C:\FILES\LUNARIS
powershell -ExecutionPolicy Bypass -File scripts\setup_backend.ps1
powershell -ExecutionPolicy Bypass -File scripts\start_offline_demo.ps1 -Background
powershell -ExecutionPolicy Bypass -File scripts\check_services.ps1 -WaitSeconds 30
```
- **API Base:** `http://127.0.0.1:8000` (`Swagger UI`: `/docs`, `OpenAPI JSON`: `/openapi.json`)
- **Stop Cleanly:** `powershell -ExecutionPolicy Bypass -File scripts\stop_services.ps1`

## 2. Cloud Production Pre-Flight Checklist
- Set `LUNARIS_DEPLOYMENT_PROFILE=CLOUD` and `LUNARIS_ENVIRONMENT=production`.
- Provide strong `LUNARIS_AUTH_MODE=supabase` (`LUNARIS_SUPABASE_JWT_SECRET` / `LUNARIS_SUPABASE_URL`) or `LUNARIS_AUTH_MODE=token` (`LUNARIS_API_TOKEN` >= 12 chars).
- Configure Postgres/PostGIS (`LUNARIS_DATABASE_BACKEND=postgres`, `LUNARIS_DATABASE_URL`), apply migrations under `backend/database/migrations/postgres/`.
- Configure private Cloudflare R2 (`LUNARIS_STORAGE_BACKEND=r2`, `LUNARIS_R2_*`).
- Start Redis (`LUNARIS_QUEUE_BACKEND=redis`, `LUNARIS_REDIS_URL`) and separate RQ worker (`scripts/start_worker.ps1`).

## 3. Replacing EXP-C After Teammate RTX 5070 GPU Validation
1. Register new validated checkpoint in `ModelRegistryService` (`backend/services/model_service.py`) with exact SHA-256 and Stage 02 validation metrics.
2. Only mark `g1_detector_passed=True` when formal G1 gate checks pass on held-out evaluation splits.
3. All geospatial, hazard classification, evidence caching, visualization layers, and API contracts automatically swap the checkpoint without route changes.

