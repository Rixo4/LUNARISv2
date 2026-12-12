# Stage 07 — Scientific Validation & Gate Clearance Backlog (`G1–G7`)

All items below must be backed by empirical measurements before marking any of `G1–G7` as `PASSED`. Zero synthetic/mocked data may be promoted into scientific validation evidence.

---

## Gate-by-Gate Scientific Backlog

### 1. `G1` — Detector Scientific Approval (`NOT_PASSED`)
- Execute teammate RTX 5070 Laptop GPU runs (`docs/handover/GPU_WORKSTATION_GUIDE.md`):
  - **Priority 1:** `E01` (`yolo11s-seg` comparator) & `E05` (loss/scale sensitivity).
  - **Priority 2:** `E02`, `E04`, `E08` on reconciled splits.
- Adjudicate the `25` disputed evaluation tiles (`disagreement_queue.csv`) using the dedicated third-reviewer UI (`127.0.0.1:8765`) without automatically dropping hard boundary rocks.
- Verify geographically independent held-out evaluation and recall across native `1–3 px`, `>3–5 px`, and `>5 px` bands; calibrate detection confidence (Platt/Isotonic) strictly on validation data.

### 2. `G2` — Geospatial, Photometry & Population Validation (`NOT_PASSED`)
- Acquire single-acquisition LROC NAC calibrated CDR/RDR source images (non-blended strips) with verifiable solar incidence, solar azimuth, emission angle, and PDS/SPICE geometry backplanes so `shadow_photometry` can exit `SOLAR_GEOMETRY_UNAVAILABLE`.
- Validate shadow-derived boulder height inversions against an independent LROC NAC stereo DEM or laser altimetry truth reference before changing `height_m` from `null`.
- Empirically measure size-dependent detection completeness (`<0.3 m/px` co-located reference imagery) before enabling `official_unresolved_exposure` in `build_residual_population_exposure_summary`.

### 3. `G4` — Touchdown Dispersion & 3D Underbody Clearance (`NOT_PASSED`)
- Unblocked once **G1** passes for horizontal touchdown risk.
- For 3D height-aware underbody screening (`assess_height_aware_underbody_clearance`), supply validated `height_m` + `height_lower_m`/`height_upper_m` bounds and spacecraft-specific foot/leg/underbody kinematics. Until then, Stage 06 strictly enforces conservative 2D horizontal exclusion.

### 4. `G5` — Comparative Baseline Superiority on Held-Out Terrain (`NOT_PASSED`)
- Apollo 17 paired comparison (`Baseline B` accepted `12,835` centers with `5,091` mapped footprint violations; `LUNARIS Exact` recorded `0` false acceptances in the live mission comparison) proves engineering parity on the offline demo only.
- Run paired `LUNARIS Exact` vs `Baseline A` vs `Baseline B` on **independent held-out reviewed lunar sites** spanning sparse, moderate, and dense boulder fields to pass `G5`.

### 5. `G6` — Multi-Illumination & Stereo (`NOT_PASSED`)
- Register `>= 2` single-orbit distinct-illumination LROC NAC strips for one common AOI, record tie-point registration residuals, run per-strip native detections + shadow masks, and verify `fuse_repeated_observations` outcomes against manual truth.
- Provision a distinct-orbit stereo pair + remote Linux NASA ASP / USGS ISIS / SPICE worker (`LUNARIS_STEREO_WORKER_URL`), and validate reconstructed DEM elevation RMSE against reference truth (`reference_comparison_performed = True`).

### 6. `G3` & `G7` — End-to-End & Finals Readiness (`NOT_PASSED`)
- Clear **G1–G6** dependencies and pass `CLOUD_DEPLOYMENT_CHECKLIST.md` + `OFFLINE_FINALS_ACCEPTANCE.md` end-to-end.
