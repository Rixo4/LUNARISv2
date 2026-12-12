# Stage 07B — Final Scientific Evidence Dashboard & Honesty Report

**Audit Date:** 2026-12-10 (`Task 22`)  
**Components Updated & Verified:** `backend/services/model_service.py` & `frontend/components/scientific/EvidenceDashboardPanel.tsx`

---

## 1. Stage 07A Fix Applied to Model Evidence Dashboard

Previously, `EvidenceDashboardPanel.tsx` queried lowercase `box_map50` and `mask_map50`, whereas `model_service.py` emitted `box_mAP50` and `mask_mAP50` (`final_model_record.json`) and missed uppercase `AP50` + `leave_one_group_out_isotonic` from `exp_c_validation_benchmark.json`. Both backend extraction and UI display were fixed in Stage 07A and visually verified in Chrome (`stage07_screenshots/03_model_evidence_dashboard.png`).

---

## 2. Metrics Displayed Honestly on Live Dashboard (`EXP-C`)

- **Active Checkpoint:** `lunaris-v3-exp-c-yolo26s-seg` (`373073d0b4`) — badge `AVAILABLE_WITH_LIMITATIONS` (`G1: G1_NOT_PASSED_FALLBACK_ACTIVE`); `e01-yolo26s-seg-coco` and `e05-yolo11s-seg-comparator` listed as `MISSING_REQUIRED_DATA` (`NOT_TRAINED_PENDING_GPU`).
- **Evaluation Protocol:** `Stage 02B frozen 44-img shared_evaluation_v1/val (2,803 GT) + 54-img test once; 0.2684 is mask_ratio=4 raster vs 0.5153-0.5505 vector AP50; regional_scan unbenchmarked on tiles.`
- **Native GSD & Provenance:** `0.6 m/px (lunar_georeferenced)` / `IAU_2015:30100`.
- **Independent Eval Status:** **`NOT_BLIND (54-img test used once; 25 eval conflicts open)`**.
- **Calibration Status:** `quick_scan, precision_scan (Isotonic OOF)`.
- **Detectability Floor:** `Limited (>= 5 px provisional; 1-3 px empty)`.
- **Actual Validated Metrics:**
  - `Val Box P / R / mAP50`: `0.605 / 0.623 / 0.6090`
  - `Val Raster Mask mAP50 (ratio=4)`: `0.2684`
  - `Vector Mask AP50 (Quick / Prec.)`: `0.5153 / 0.5505`
  - `Mask ECE (Raw -> Isotonic, Prec.)`: `0.0970 -> 0.0080`
- **No Fabricated Aggregates:** `Combined Safety / Accuracy %: null (Never Fabricated)`, `Valid Conditional Heights: 0 / 237 boulders`, `Solar Photometry Status: NOT_REQUESTED` / `SOLAR_GEOMETRY_UNAVAILABLE`, `Population Extrapolation: NOT_AVAILABLE` / `DESCRIPTIVE_ONLY`.
- **Scientific Gates Banner:** Header & Provenance cards continuously display `G1: NOT_PASSED (EXP-C Provisional)`, `G2: PENDING` / `NOT_PASSED`.
