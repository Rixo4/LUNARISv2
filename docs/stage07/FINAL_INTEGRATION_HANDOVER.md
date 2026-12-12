# Stage 07 Handover — Final System Integration (`FINAL_INTEGRATION_HANDOVER.md`)

**Prepared By:** LUNARIS Stage 06 Engineering Team (`feature/stage06-navigator`)  
**Scope:** End-to-End Integration, Scientific Validation (`G1–G7`), and Finals Deployment Preparation  
**Important:** Do **not** execute Stage 07 cloud deployment, Git merge to `main`, or force-pushes until explicitly authorized by the project lead.

---

## 1. Authoritative Offline Stack Currently Operational

| Component | Entry / Path | Verified Endpoint / Spec | Status |
| --- | --- | --- | --- |
| **Perception Engine (`Stage 02`)** | `lunaris/` (`LunarBoulderDetector`) | `EXP-C` YOLO26s-seg provisional fallback; profiles `quick_scan`, `regional_scan`, `precision_scan` | `FUNCTIONALLY_COMPLETE` (`G1 NOT_PASSED`) |
| **Unified Science Engine (`Stage 03`)** | `science/integration/engine.py` (`LunarisScienceEngine`) | Geospatial (`IAU_2015:30100`), physical metrics, dynamic hazards, visibility uncertainty, Stage 03E/03F contracts, SHA-256 export | `IMPLEMENTED_STAGE03A_TO_03G` (`G2 NOT_PASSED`) |
| **Mission Intelligence (`Stage 06`)** | `science/mission/` & `science/reconstruction/` | SE(2) landing (`1.0 m / 15°`), circumscribed rover A*, `PCG64` MC (`1,000->10,000`) & scrambled Sobol (`1,024->8,192`), paired comparison, Stage 06F capability discovery & 06G provenance/stale guardrails | `COMPLETE_FOR_LOCAL_OFFLINE` (`G3–G6 NOT_PASSED`) |
| **Backend API & Worker (`Stage 04+06G`)** | `backend/main.py` via `scripts/start_offline_demo.ps1` | `http://127.0.0.1:8000`, `68` OpenAPI paths, `47` schemas (`docs/stage04/openapi.json`), SQLite `001`–`003` migrations, isolated mission jobs | `COMPLETE_FOR_LOCAL_OFFLINE` |
| **Mission Control UI (`Stage 05+06G`)** | `frontend/` (`npm run build && npm run start -p 3000`) | `http://127.0.0.1:3000`, CesiumJS `IAU_2015:30100` globe, 2D Canvas, 3D DEM WebGL terrain, 5-tab `MissionNavigatorPanel`, `AdvancedCapabilitiesCard`, Polygon Editor & ZIP export | `COMPLETE_FOR_LOCAL_OFFLINE` (`G7 NOT_PASSED`) |

---

## 2. Preserved Environments & Workspaces (Do Not Remove)

- `C:\FILES\LUNARIS` — Exclusive active development repository (`feature/stage06-navigator`).
- `C:\FILES\LUNARIS_SYNC` & existing backup ZIP archives — Preserve until explicit user authorization for removal.
- `.venv-ml` & `.venv-geo` — Separate Python runtimes preserving ML (`torch`/Ultralytics) vs geospatial (`rasterio`/GDAL/`shapely`/`pyproj`) dependency isolation via subprocess contract.
- `frontend/node_modules` — Pinned `package-lock.json` including offline `@fontsource` and `cesium` local assets (`zeroExternalRequestsOffline = true`).

---

## 3. Recommended Stage 07 Integration Order

1. **Adjudicate & Retrain (`Stage 02` G1 Blocker):** Execute teammate RTX 5070 experiments (`E01`, `E05`, `E02`, `E04`, `E08`), resolve the `25`-tile disagreement queue (`127.0.0.1:8765`), and promote the best validated model checkpoint through `LunarBoulderDetector` without changing backend/UI interfaces.
2. **Independent Held-Out Terrain Validation (`G2` / `G5`):** Acquire non-Apollo-17 held-out LROC terrain (`<= 0.6 m/px` ortho + DEM) with single-acquisition solar labels or stereo pairs, then re-run `LunarisScienceEngine` + `MissionService` benchmarks.
3. **Optional Linux ASP/ISIS Worker (`G6`):** If NASA ASP / USGS ISIS / SPICE stereo DEM generation is desired in Stage 07, deploy an isolated Linux container exposing `LUNARIS_STEREO_WORKER_URL` matching `StereoPairInput` & `StereoDEMContract` (`validate_stereo_dem_output`).
4. **Live Cloud Infrastructure Bring-Up:** Provision PostgreSQL/PostGIS (with custom `IAU_2015:30100` spatial SRID registration), Supabase JWT auth (`fail-closed`), Cloudflare R2 signed object storage, and Redis + RQ worker behind TLS reverse proxy.
5. **Final Acceptance & Freeze:** Run offline finals dry-run (`OFFLINE_FINALS_ACCEPTANCE.md`) and cloud smoke checklist before tagging the STARFORGE Finals submission.
