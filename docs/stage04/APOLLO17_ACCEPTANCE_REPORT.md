# LUNARIS V3.1 — Stage 04F End-to-End Apollo 17 Acceptance Report

Verified against live Uvicorn HTTP transport (`scripts/run_stage04ef_benchmark.py`) and offline demo orchestration (`scripts/prepare_offline_demo.ps1` + `check_services.ps1`).

## Acceptance Verification Summary
| Check | Evidence & Measured Result | Gate Honesty |
|---|---|---|
| **Offline Demo Preload (`prepare_offline_demo.ps1`)** | Verified all 5 Apollo 17 / EXP-C SHA-256 digests; ran `research` mode (`execution_state=COMPLETED_WITH_LIMITATIONS`), idempotent re-run (`created_during_prepare=false`). | `g1_detector_passed=false`, `g2_scientific_release_passed=false` |
| **Warm Service Readiness (`GET /ready`)** | Warm latency **`2.52 ms` min / `2.58 ms` median** (`cache_hit=True`), cold force-refresh `1,155.52 ms`. | Sub-100 ms target satisfied |
| **Tile Streaming & Caching (`Stage 04D`)** | First tile render `70.22 ms`; cached hit **`20.47 ms`** with `X-Tile-Cache: HIT` & SHA-256 ETag. | Preserves `UNKNOWN` / `NODATA` transparency |
| **Fresh EXP-C Live Inference (`quick_scan`)** | Executed `reuse_cached_detections=False` against Apollo 17 (`13,295.02 ms` CPU, `124` detections), working set `692.17 MiB`. | Confidences labeled uncalibrated raw scores |
| **Restart Persistence & NPZ Cache** | Restarted fresh Uvicorn process (`proc2`); reloaded evidence from disk (`raster_cache_hits=3`, `evidence_cache_hits=1`) and recalculated hazards in `2,074.49 ms` (`cache_hit=True`, `ai_inference_reexecuted=false`); subsequent warm recalc `76.99 ms`. | `17.51 s` -> `2.07 s` live process (`8.4x` faster) |
| **Verified Export ZIP (`LUNARIS_ANALYSIS.zip`)** | Generated async export ZIP (`4,771,444` bytes); downloaded HTTP SHA-256 matched `X-Lunaris-Sha256` (`export_zip_sha256_verified=true`). | Preserves null boulder heights & scientific caveats |

