# LUNARIS V3.1 — Stage 04E Production Hardening & Resource Limits Report

All resource limits are configurable via environment variables (`LUNARIS_*`) in `backend/core/config.py` (`BackendSettings`), using conservative CPU-safe defaults appropriate for the local workstation.

## Configured Limits (`BackendSettings` Defaults)

| Setting (`LUNARIS_*`) | Default Value | Enforcement Location | HTTP Rejection |
|---|---|---|---|
| `MAX_UPLOAD_BYTES` | `67,108,864` (64 MiB) | `backend/api/v1/datasets.py` + `DatasetService.upload_imagery` | `413` |
| `MAX_DECODED_PIXELS` | `16,000,000` (16 MP) | `DatasetService.upload_imagery` (PIL & Rasterio) | `413` / `422` |
| `MAX_RASTER_DIMENSION_PX` | `8,192` px | `DatasetService.upload_imagery` | `413` / `422` |
| `MAX_RASTER_BANDS` | `8` bands | `DatasetService.upload_imagery` (`im.getbands()` + Rasterio) | `422` |
| `MAX_POLYGON_VERTICES` | `512` vertices | `AnalysisService.submit_review_revision` | `422` |
| `MAX_TILE_SIZE_PX` | `512` px | Query validation (`<= 1024` bounded) & `CachedTileService` | `422` |
| `MAX_PENDING_JOBS` | `16` active jobs | `JobService.enqueue_job` via `JobRepository.count_active_jobs()` | `429` |
| `MAX_CONCURRENT_ANALYSES` | `4` `ANALYZE_REGION` jobs | `JobService.enqueue_job` | `429` |
| `MAX_EXPORT_BYTES` | `268,435,456` (256 MiB) | `ArtifactService.publish_export_bundle` | `413` |
| `RATE_LIMIT_REQUESTS_PER_MIN` | `300` req/min/client | `InMemoryRateLimiter` in `require_read_access` / `require_mutation_access` | `429` |
| `JOB_TIMEOUT_SEC` | `600` s | `JobService.enqueue_job` | Worker abort |
| `JOB_MAX_RETRIES` | `1` | `JobService.enqueue_job` | Terminal `FAILED` |
| `READINESS_CACHE_TTL_SEC` | `30.0` s | `ReadinessCacheService` | Background refresh |
| `MODEL_CACHE_CAPACITY` | `1` detector slot | `ModelLifecycleManager` | LRU eviction |

## Decompression & Filesystem Safety
- Failed/corrupted/oversized raster uploads are immediately unlinked from managed upload storage (`stored_path.unlink(missing_ok=True)`), leaving zero orphan partial uploads.
- Identifier validation (`validate_safe_identifier`) blocks `..`, `/`, `\`, null bytes, and path escapes (`400`/`403`).
- `expose_internal_paths` defaults strictly to `False` across all deployment profiles.

