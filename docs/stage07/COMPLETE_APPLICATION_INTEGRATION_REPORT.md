# Stage 07A — Complete Application Integration & API Contract Audit Report

**Audit Date:** 2026-12-10 (`feature/stage07-final-approach`)  
**Scope:** End-to-End integration across Perception -> Science Engine -> FastAPI Backend -> Worker -> Storage/SQLite -> OpenAPI -> Next.js UI + CesiumJS + 2D Canvas + 3D DEM + Mission Navigator + Exports (`Tasks 03–05`).

---

## 1. OpenAPI & Frontend Type Contract Verification (`68` Paths / `47` Schemas)

- **Live FastAPI Introspection (`backend.main:create_app()`):** `68` paths, `47` schemas.
- **Frozen Spec (`docs/stage04/openapi.json`):** `68` paths, `47` schemas.
- **Diff Result:** **`0` path diffs, `0` HTTP method diffs, `0` schema diffs** (`docs/stage04/openapi.json` and `docs/stage04/types.ts` are 100% synchronized with live FastAPI).

---

## 2. Genuine Integration Defects Found & Fixed in Stage 07A

| Defect ID | Subsystem | Finding | Root Cause & Fix Applied |
| --- | --- | --- | --- |
| **INT-01** | **Model Evidence Dashboard** (`Task 22`) | Historical Val Box mAP50, Mask mAP50, Precision/Recall, Vector AP50, and calibration ECE were silently hidden | `EvidenceDashboardPanel.tsx` checked lowercase `valMetrics.box_map50` while `model_service.py` emitted `box_mAP50`; `exp_c_validation_benchmark.json` keys were `AP50` and `leave_one_group_out_isotonic`. Fixed both backend extraction (`model_service.py`) and UI rendering (`EvidenceDashboardPanel.tsx`), verified live (`03_model_evidence_dashboard.png`). |
| **INT-02** | **Model Substitution & Historical Isolation** (`Task 05`) | Hardcoded `det_profiles`, hardcoded `g1_approved=False`, and potential re-inference when loading historical analyses after weight replacement | Updated `model_service.py` to query `DetectabilityRegistry.evaluate()` dynamically per checkpoint SHA-256 and derive `g1_approved` from `scientifically_optimized`; updated `science_service.py` (`ensure_session_loaded`) to preserve historical `baseline_analysis` when weights under that `model_id` changed, and persisted/restored full `rejected/accepted/uncertain/added/edited` revision sets across restarts. |
| **INT-03** | **Tier B Non-Georeferenced Boulders** (`Tasks 03–04`) | `LunarCesiumViewer.tsx:434` lacked `?.` on `feat.geometry.type`, crashing if `showPolygons=true` on Tier B (`geometry=null`); `Regional2DCanvas` lacked `polygon_px` on Tier B spatial responses | Added `feat.geometry?.type` null-guard (`LunarCesiumViewer.tsx`), synced nullable TS types (`types/lunaris.ts`), and added `pixel_centroid` + `polygon_px` in `visualization_service.py` when `geom is None` (zero payload impact on georeferenced datasets). |
| **INT-04** | **Cross-Dataset Export Leak** (`Task 08`) | Non-Apollo-17 export bundles (e.g. `Fresh3`) included static Apollo 17 PNG plots (`apollo17_*.png`) | Gated `pop_vis` and `phot_vis` inside `backend/workers/tasks.py` strictly to `dataset_id == "apollo17"`. Re-verified on `Fresh3` (`14/14` verified files, `0` Apollo PNGs). |
| **INT-05** | **Cross-Origin Integrity Header** (`Task 08`) | Browser `fetch()` against `http://127.0.0.1:8000` could not read `X-Lunaris-Sha256` on ZIP downloads due to CORS `expose_headers` | Added `"X-Lunaris-Sha256"`, `"Accept-Ranges"`, and `"Content-Range"` to `expose_headers` in `backend/main.py`; verified HTTP `200` + SHA-256 header readback in live Chrome E2E (`verify_stage07_browser.mjs`). |
| **INT-06** | **TypeScript DTOs & Docs** (`Task 04`) | Minor TS omissions (`LunarFeatureCollection` literal, `MissionResultsListResponse` staleness, `include_mission_intelligence`, `custom_poses_xy_theta`, `duplicateScenario` overrides) and `/api/v1/` path typo in 2 doc files | Updated `frontend/types/lunaris.ts`, `frontend/lib/api/client.ts`, `docs/stage06/ADVANCED_CAPABILITY_MATRIX.md`, and `docs/stage07/CLOUD_DEPLOYMENT_CHECKLIST.md`. |
| **INT-07** | **Docker Cloud Blueprints** (`Task 28`) | `Dockerfile.worker` exec-form `CMD` prevented `${LUNARIS_REDIS_URL}` expansion & omitted `sahi`/`matplotlib`; `docker-compose.yml` `worker` omitted `LUNARIS_AUTH_MODE`/`API_TOKEN` causing `BackendSettings` crash | Fixed `Dockerfile.worker` (`sh -c`, `sahi`, `matplotlib`) and `docker-compose.yml` (`LUNARIS_AUTH_MODE`/`API_TOKEN` + shared runtime volume). Docker Engine remains unverified on Windows host. |

---

## 3. End-to-End Component Integration Verification

All 15 subsystems specified in Task 03 (`LunarBoulderDetector` <-> `LunarisScienceEngine` <-> FastAPI <-> Worker <-> SQLite <-> Local Artifact Store <-> Next.js 15 <-> CesiumJS Moon Globe <-> 2D Regional Canvas <-> 3D WebGL DEM <-> Scientific Intel & Model Evidence Dashboard <-> Human Review Revisions <-> Navigator SE(2)/Footprint/Rover <-> Simulation/Comparison <-> SHA-256 Exports) are verified integrated cleanly in offline mode without mock data substitution.
