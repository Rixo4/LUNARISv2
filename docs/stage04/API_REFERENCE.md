# LUNARIS CORE — Versioned API Reference (`/v1`)

**OpenAPI Specification:** [openapi.json](openapi.json) (`40` paths, `33` component schemas)  
**Interactive Docs:** `GET /docs` (Swagger UI), `GET /redoc`, `GET /openapi.json`  
**HTTP Examples:** [api_requests.http](api_requests.http)

---

## Endpoint Summary

| Group | Method & Path | Sync/Async | Notes |
| --- | --- | --- | --- |
| **Root & Health** | `GET /`, `GET /health`, `GET /ready` | Sync | Multi-subsystem readiness checks DB, storage, worker, `.venv-geo`, `EXP-C`, `apollo17`, and optional Redis; explicitly reports `g1_detector_passed=false`, `g2_scientific_release_passed=false`. |
| **Models** | `GET /v1/models`, `GET /v1/models/{model_id}`, `GET /v1/models/{model_id}/capabilities` | Sync | Registers `lunaris-v3-exp-c-yolo26s-seg` fallback (`checkpoint_available=true`, `g1_status="G1_NOT_PASSED_FALLBACK_ACTIVE"`) and pending GPU models `e01-yolo26s-seg-coco`, `e05-yolo11s-seg-comparator` (`checkpoint_available=false`). |
| **Datasets** | `GET /v1/datasets`, `GET /v1/datasets/{id}`, `GET /v1/datasets/{id}/metadata`, `GET /v1/datasets/{id}/preview`, `POST /v1/datasets/upload` | Sync | Pre-registers `apollo17`. Validates magic bytes, 64 MiB upload cap, 16 MP decoded pixel cap, Tier C/Earth CRS rejections, and SHA-256 deduplication. |
| **Analyses** | `POST /v1/analyses`, `GET /v1/analyses`, `GET /v1/analyses/{id}`, `GET /v1/analyses/{id}/status`, `GET /v1/analyses/{id}/capabilities`, `POST /v1/analyses/{id}/cancel` | Async `202` on POST `/analyses` | Supports `essential`, `scientific`, and `research` modes, `reuse_cached_detections`, and `idempotency_key` deduplication. |
| **Boulders** | `GET /v1/analyses/{id}/boulders`, `GET /v1/analyses/{id}/boulders/{boulder_id}`, `GET /v1/analyses/{id}/boulders/statistics`, `GET /v1/analyses/{id}/boulders/spatial` | Sync | Pagination (`limit`, `offset`), sorting (`boulder_id`, `equivalent_diameter_m`, `feret_max_m`, `confidence_raw`, `area_m2`, `dem_slope_deg`), confidence/diameter/flag/review-status/bbox filters, GeoJSON `LunarFeatureCollection`. |
| **Hazards** | `GET /v1/analyses/{id}/hazards`, `GET /v1/analyses/{id}/hazards/summary`, `GET /v1/analyses/{id}/hazards/inspect`, `POST /v1/analyses/{id}/hazards/recalculate` | Sync cached (`200`) OR Async rebuild (`202`) | Recalculates cached hazards synchronously with `ai_inference_reexecuted=false`; triggers async job cleanly only when grid/window/buffer evidence inputs change. |
| **Missions & Evidence** | `POST /v1/analyses/{id}/missions/assess`, `GET /v1/analyses/{id}/missions/compatibility`, `GET /v1/analyses/{id}/evidence`, `GET /v1/analyses/{id}/uncertainty`, `GET /v1/analyses/{id}/photometry`, `GET /v1/analyses/{id}/population` | Sync | Computes mission compatibility against empirical detectability & evidence gates without fabricating hazard probabilities or sub-pixel confidence. |
| **Human Reviews** | `GET /v1/analyses/{id}/reviews`, `GET /v1/analyses/{id}/revisions`, `POST /v1/analyses/{id}/reviews`, `POST /v1/analyses/{id}/revisions/{rev}/restore` | Async `202` on mutations | Enforces `expected_parent_revision_id` optimistic locking (`409 Conflict` on stale parent). Preserves immutable AI baseline and append-only lineage. |
| **Artifacts & Exports** | `GET /v1/analyses/{id}/layers`, `GET /v1/analyses/{id}/artifacts`, `POST /v1/analyses/{id}/exports`, `GET /v1/analyses/{id}/exports`, `GET /v1/artifacts/{artifact_id}` | Async `202` on POST `/exports` | Packages verified GeoTIFF, JSON, GeoJSON, CSV, provenance, and `LUNARIS_ANALYSIS.zip` with `X-Lunaris-Sha256` download headers. |
| **Jobs** | `GET /v1/jobs/{job_id}`, `GET /v1/jobs/{job_id}/events` (`?stream=true` for SSE), `POST /v1/jobs/{job_id}/cancel` | Sync / SSE stream | Streams incremental ordered job events (`after_seq`, `stream=true`). |
