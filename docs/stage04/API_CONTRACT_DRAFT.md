# LUNARIS V3.1 — Stage 04 Proposed REST API Contract Draft

> **Note:** These routes are proposed integration specifications for Stage 04; zero FastAPI routes are implemented in Stage 03G.

## Proposed Endpoints

| Method & Path | Delegates To (`LunarisScienceEngine`) | Notes |
| --- | --- | --- |
| `GET /health` | Service health + `.venv-geo` bridge ping | Returns loaded package versions & default model availability. |
| `GET /v1/models` | Checkpoint registry inspector | Lists configured/verified weights (`EXP-C` fallback vs `E01`/`E05`) & calibration applicability. |
| `POST /v1/analyses` | `engine.analyze_region(AnalysisRequest)` | Accepts imagery/DEM/coverage IDs, `mode` (`essential` \| `scientific` \| `research`), returns `analysis_id` + `202 Accepted` / status. |
| `GET /v1/analyses/{id}` | `engine.get_manifest(id)` | Returns `schema_version: "1.0"` unified `AnalysisManifest` (`404` on unknown ID). |
| `GET /v1/analyses/{id}/status` | `engine.get_status(id)` | Returns `ExecutionStatusRecord` (`state`, `current_step`, `progress_fraction`, `stale_components`). |
| `GET /v1/analyses/{id}/boulders` | Active `DetectionRevision.active_records` (+ `inspect_boulder`) | Supports pagination & `LunarFeatureCollection` toggle; `confidence_raw: null` on human-added detections. |
| `GET /v1/analyses/{id}/layers` | Hazard/uncertainty raster paths + cell query (`inspect_cell`) | Serves exported Cloud/web tiles or cell-level JSON explanations. |
| `GET /v1/analyses/{id}/evidence` | `engine.get_evidence_dashboard(id)` | Six-domain evidence summary (`combined_accuracy_or_safety_pct: null`). |
| `POST /v1/analyses/{id}/hazards/recalculate` | `engine.recalculate_hazards(id, HazardThresholdConfig)` | Fast warm-cache recalculation (~15-240 ms) without AI inference (`200 OK`). |
| `POST /v1/analyses/{id}/missions/assess` | `engine.assess_mission_compatibility(id, MissionRequirements)` | Updates `mission_compatibility` status (`SUPPORTED` / `LIMITED` / `UNSUPPORTED` / `INSUFFICIENT_EVIDENCE`). |
| `POST /v1/analyses/{id}/reviews` | `engine.apply_review_revision(...)` / `restore_revision(...)` | Applies `ReviewActionInput[]` with required `reviewer_id` & `reason`; returns updated manifest & audit trail. |
| `GET /v1/analyses/{id}/exports` | `engine.export_analysis(id, export_root, create_zip=True)` | Streams verified `LUNARIS_ANALYSIS.zip` or individual artifacts alongside SHA-256 checksums. |

## Standard Error Envelope
- `400 Bad Request` / `422 Unprocessable Entity`: Invalid threshold/mission geometry, malformed polygon (`<3` vertices), `StrictContractError` (`NaN`/Earth CRS).
- `404 Not Found`: Unknown `analysis_id`, `boulder_id`, or `revision_id`.
- `409 Conflict`: Operation requested on `CANCELLED` or `FAILED` session without re-run.
