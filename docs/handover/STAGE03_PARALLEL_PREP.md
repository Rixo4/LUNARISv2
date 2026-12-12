# LUNARIS V3.1 — Stage 03 Parallel Development Preparation

**Active Workspace:** `C:\FILES\LUNARIS` (`integration/stage02-sync`)  
**Prerequisite Stage 02 Status:** `FUNCTIONALLY_COMPLETE (scientific validation & RTX 5070 GPU optimization pending; G1: NOT_PASSED)`

---

## 1. Parallel Development Contract (Decoupled From Checkpoint Re-Training)
Teammate GPU runs (`E01`, `E05`, `E02`, `E04`, `E08`) improve mask fidelity and satisfy **G1** independently while Stage 03 builds against `LunarBoulderDetector` ([ml/inference/engine.py](../../ml/inference/engine.py)) + `EXP-C` fallback weights (`lunaris-v3-exp-c-yolo26s-seg`). Substituting improved weights later requires zero downstream API changes.

---

## 2. Stage 02 -> Stage 03 Data Interfaces ([ml/hazard/](../../ml/hazard/__init__.py))
- **Producer:** `LunarBoulderDetector.predict(...)` (`quick_scan`, `regional_scan`, `precision_scan`).
- **Handoff Envelope:** `Stage02PerceptionEnvelope` (`source_image_id`, `model_id`, `checkpoint_sha256`, `profile_id`, `gsd_m_per_px`, `detections`, `g1_status="G1_NOT_PASSED_FALLBACK_ACTIVE"`, `crs_wkt_or_id="IAU_2015:30100"`).
- **Available Demo Inputs (`C:\FILES\LUNARIS\scientific_data\sample_regions\apollo17\`):**
  - Orthomosaic: `imagery/orthomosaic.tif` (`840x840`, `0.6 m/px`, `504x504 m`) — `regional_scan` (`237` boulders, `890.4 ms` CPU) verified.
  - Terrain: `dem/dtm.tif`, `dem/slope.tif`, `dem/coverage.tif` (`252x252`, `2.0 m/px`, aligned to `IAU_2015:30100`).

---

## 3. Mandatory Safeguards Until G1 Passes
1. Stamp every Stage 03 preview/artifact produced with fallback `EXP-C` weights as `g1_status: "G1_NOT_PASSED_FALLBACK_ACTIVE"` (never falsely present outputs as G1-validated).
2. Respect the `5 px` (`~3.0 m` at Apollo 17 `0.6 m/px` GSD) resolution detectability boundary: flag `<5 px` / `<2 m` thresholds with `unknown`/abstain warnings (`HazardThresholds` provisional defaults, NOT physical mission safety guarantees).
3. Keep detection confidence (`detection_confidence_raw` / `calibrated_detection_prob`) strictly separate from physical slope/boulder hazard severity and never infer boulder height, burial, or volume.
