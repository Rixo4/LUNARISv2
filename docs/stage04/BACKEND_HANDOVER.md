# LUNARIS Stage 04 Backend Handover Specification

## 1. Entry Point Architecture
Stage 04 FastAPI (`backend/`) wraps **`science.integration.LunarisScienceEngine`** without duplicating scientific logic inside API routes.
- **Process Boundary:** FastAPI runs in `.venv-ml` (with `pydantic` & `fastapi` added in Stage 04 environment) and delegates GeoTIFF/pyproj I/O automatically through `science/geospatial/geo_bridge.py` -> `.venv-geo`.
- **Single-Node Worker Model:** Stage 03G provides thread-safe `CancellationToken` and `ProgressCallback` updating `ExecutionStatusRecord` (`PENDING -> RUNNING -> COMPLETED / COMPLETED_WITH_LIMITATIONS / FAILED / CANCELLED / STALE`). Background execution in Stage 04 may use in-process `ThreadPoolExecutor` / FastAPI background tasks initially before any Redis migration.

## 2. Scientific Limitations Preserved in API Layer
- Never return `NaN`/`Infinity` in HTTP JSON (always validate via `dump_strict_json` / strict Pydantic `allow_inf_nan=False`).
- Never coerce missing numeric fields (`height_m`, `estimated_unresolved_density_per_m2`) to `0.0`.
- Preserve `scientific_validation.g1_detector_optimization_passed`, `g2_stage03_scientific_acceptance_passed`, and `certified_landing_safety_score: null`.
- Separate human verification `POST /v1/analyses/{id}/reviews` strictly from Stage 02 dataset adjudication (`ml/review_app/`).

## 3. Artifact Ownership & Storage
- Analysis runs own immutable outputs keyed by `analysis_id` + `revision_id` under backend workspace storage (never writing large exports/rasters into tracked Git paths).
- Cache invalidation is handled automatically inside `LunarisScienceEngine` via `UnifiedScienceCache`.
