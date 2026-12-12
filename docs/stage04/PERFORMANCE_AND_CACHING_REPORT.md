# LUNARIS V3.1 — Stage 04E/04F Performance, Readiness & Evidence Caching Report

Measured live via `scripts/run_stage04ef_benchmark.py` against a real Uvicorn + ThreadPool Worker process on Apollo 17 (`840 x 840` at `0.6 m/px`, 237 mapped boulder candidates) and saved in `docs/stage04/stage04ef_benchmark_results.json`.

## Before vs. After Benchmark Comparison (`Stage 04A+04B` vs. `Stage 04E+04F`)

| Operation | Stage 04A+04B Baseline (`STAGE04AB_READINESS.json`) | Stage 04E+04F Measured (`stage04ef_benchmark_results.json`) | Improvement / Target Check |
|---|---:|---:|---|
| `GET /health` | `2.24 ms` | `4.73 ms` (live HTTP) | Zero DB/subprocess I/O (`< 10 ms`) |
| `GET /ready` (Cold / Force Refresh) | `1,463.11 ms` | `1,155.52 ms` (`?refresh=true`) | Runs `.venv-geo` probe on demand only |
| `GET /ready` (Warm Cached) | `1,463.11 ms` | **`2.52 ms` min / `2.58 ms` median** | **567x faster** (`< 100 ms` target PASSED) |
| Post-Restart Session Restore + `recalculate_hazards` | `17,514.75 ms` | **`2,074.49 ms` live Uvicorn** (`< 2 s` in pytest `test_e04`) | **8.4x faster** via JSON+NPZ evidence cache (`0` AI inference, `0` `.venv-geo` spawns) |
| Warm Threshold Recalculation (`POST /hazards/recalculate`) | `~105.00 ms` | **`76.99 ms`** | Threshold-only pass hitting in-memory grid & evidence cache |
| Apollo 17 Research Cached Run | `~17,000 ms` | **`9,496.77 ms`** | Includes 03C+03D+03E+03F research + spatial upsert + NPZ snapshot save |
| Fresh EXP-C Inference (`quick_scan`, `reuse_cached_detections=False`) | `10,971.93 ms` (live HTTP) | **`13,295.02 ms`** (`124` detections) | Full CPU inference + 03B/03C pipeline |
| Tile Render (`GET /layers/hazard_classification/tiles/0/0/0`) | — | **`70.22 ms` MISS / `20.47 ms` HIT** | Disk+SHA256 ETag cached PNG |
| Process RSS / Working Set after Live Inference | — | **`692.17 MiB` WS** (`743.49 MiB` peak) | Within CPU laptop envelope |

## Why Post-Restart Reload Dropped from `17.51 s` to `< 2.1 s`
1. **NPZ Raster Cache (`PersistentEvidenceCache.save_raster` / `try_load_raster`):** Uncompressed `.npz` + SHA-256 verified JSON eliminates 3 `.venv-geo` subprocess spawns (`load_raster_product` on imagery, DEM, coverage) after server restart (`raster_cache_hits = 3`).
2. **Registration Cache (`save_registration` / `try_load_registration`):** Reconstructs `MultiLayerRegistrationResult` arrays directly (`0` `.venv-geo` alignment subprocesses).
3. **Stage 03C/03D Evidence Cache (`save_evidence_layers` / `try_load_evidence_layers`):** Hydrates `MetricAnalysisGrid`, `CachedEvidenceLayers`, and `VisibilityAssessmentResult` directly into both `Stage03HazardPipeline` and `Stage03DUncertaintyPipeline` caches (ZERO pickle usage; `np.load(..., allow_pickle=False)` with full SHA-256 verification). Any corrupted or mismatched hash (`evidence_cache_error`) cleanly rejects the cache and recomputes from source rasters (`test_e04`).
4. **Readiness TTL Cache (`ReadinessCacheService`):** Serves cached dependency snapshots for `LUNARIS_READINESS_CACHE_TTL_SEC` (`30 s` default) with explicit `checked_at_utc`, `cache_age_sec`, `stale`, and async background refresh when stale.

