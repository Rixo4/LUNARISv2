# Apollo 17 & Fresh Perception Live API Integration Report (Task 19)

**Evidence Source:** [stage04_apollo17_benchmark_results.json](stage04_apollo17_benchmark_results.json) generated cleanly via live `uvicorn backend.main:app --host 127.0.0.1 --port 8000` (`scripts/run_stage04_apollo17_e2e.py`).

---

## 1. Live Apollo 17 End-to-End Verification (`an_1861d09740bd`)

| Step | Verified Endpoint | Observed Outcome |
| --- | --- | --- |
| 1–2 | `GET /`, `/health`, `/ready` | `ready: true`, `geo_bridge: true`, `model_artifacts: true` (`EXP-C` SHA `373073d0b41b...`), `scientific_data: true`, `g1_detector_passed: false`, `g2_scientific_release_passed: false`, `optional_redis_queue.available: false` (no local Redis daemon). |
| 3 | `GET /v1/models` | Lists `lunaris-v3-exp-c-yolo26s-seg` (fallback active), plus `e01-yolo26s-seg-coco` and `e05-yolo11s-seg-comparator` honestly marked `checkpoint_available=false`. |
| 4 | `GET /v1/datasets/apollo17/metadata` & `/preview` | `[840, 840]` shape (`0.6 m/px` ortho + `2.0 m/px` DTM/coverage), Lunar radius `1,737,400 m`, valid PNG bytes rendered. |
| 5–6 | `POST /v1/analyses` (`apollo17`, `research`, cached) + poll | Accepted `202` in `15.05 ms`, completed all pipeline phases cleanly in `10,006.88 ms`. |
| 7 | `GET /v1/analyses/{id}/capabilities` | `geospatial_registration: AVAILABLE`, `ai_perception` / `physical_measurements` / `dynamic_hazards` / `uncertainty_intelligence`: `AVAILABLE_WITH_LIMITATIONS`, `shadow_photometry`: `MISSING_REQUIRED_DATA`, `population_modeling`: `INSUFFICIENT_EVIDENCE`, `human_verification`: `AVAILABLE`, `scientific_export`: `AVAILABLE`. |
| 8 | `GET /boulders` (`total_filtered=237`), `/boulders/{id}`, `/spatial` | Returned all `237` Apollo 17 boulder candidates; `height_m` preserved strictly as `null` (`SOLAR_GEOMETRY_UNAVAILABLE`); spatial export returned `LunarFeatureCollection` with `IAU_2015:30100`. |
| 9 | `POST /hazards/recalculate`, `GET /hazards/inspect?row=10&col=10` | Completed synchronously in `91.06 ms` cold / `61.30 ms` warm median with `ai_inference_reexecuted: false`; cell `(10, 10)` classified as `UNKNOWN` under conservative safeguard. |
| 10–11 | `GET /evidence`, `/uncertainty`, `/photometry`, `/population`, `POST /missions/assess` | Strictly evaluated `rover_03m` (`UNSUPPORTED`) and `lander_2m` (`UNSUPPORTED` under G1/detectability gate without fabrication). |
| 12–13 | `POST /reviews`, `409 Conflict` test, `GET /revisions`, `POST /restore` | Enforced optimistic `expected_parent_revision_id`, created revision `2` (`rev_0001_1cc45d0a`, `3,095.75 ms`), preserved human-added boulder with `confidence_raw: null` (`test_05`), and verified clean revision restore. |
| 14 | `POST /exports`, `GET /exports`, `GET /v1/artifacts/{zip_id}` | Generated `22` export artifacts + verified `LUNARIS_ANALYSIS.zip` (`SHA-256: 0c6594e3501ec41b4ad0d3cabad6432f8c8f0aa1ea8ec7fc273a3c9a0f787a97`) in `14,732.36 ms`. |

---

## 2. Live Fresh AI Inference Verification (`an_06f2c18cd146`)

- Uploaded a synthetic `192 x 192` Tier-B PNG (`assumed_gsd_m_per_px=0.5`) via `POST /v1/datasets/upload` (`201 Created`).
- Executed `POST /v1/analyses` with `reuse_cached_detections=false`, `inference_profile="quick_scan"`, `execution_mode="essential"` using live `EXP-C` (`best.pt`).
- Completed cleanly in `7,387.06 ms` end-to-end with `ai_inference_runs = 1`.

---

## 3. Process Restart Persistence Verification

- Stopped Uvicorn Process 1, started clean Uvicorn Process 2 on `127.0.0.1:8000` pointing to the same SQLite DB & storage root:
  - Both analyses (`apollo17` cached + fresh Tier-B inference) and `2` revisions survived cleanly.
  - Cold post-restart `POST /v1/analyses/{id}/hazards/recalculate` reconstructed the session seamlessly (`ai_inference_reexecuted=false`, `hazard_version=9`) in `17,514.75 ms`.
