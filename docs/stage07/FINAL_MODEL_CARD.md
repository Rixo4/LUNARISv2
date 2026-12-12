# Stage 07B — Final Model Card (`lunaris-v3-exp-c-yolo26s-seg`, Provisional Fallback)

**Supersedes / Extends:** `docs/model_card.md` for Stage 07B validation handover (`Task 15`).

---

## 1. Model Identity & Provenance
- **Model ID:** `lunaris-v3-exp-c-yolo26s-seg`
- **Status:** **`PROVISIONAL_FALLBACK_ACTIVE`** (**Gate G1: `NOT_PASSED`**; `scientifically_optimized = false`)
- **Architecture:** Ultralytics `YOLO26s-seg` (`SegmentationModel`, `Segment26` head, `11,434,463` parameters, `nc=1`, class `0: boulder`)
- **Checkpoint Path:** `runs/stage02b/EXP-C_yolo26s-seg_20261208T133624Z/stage2_manual/weights/best.pt`
- **File Size / SHA-256:** `23,317,085` bytes / `373073D0B41B710206278D541D7EDC17D552C3FDAF4989C537058FA4EA9FF645`
- **Head Capacity:** Embedded `max_det = 365`; runtime applies `apply_head_max_det(model, 1000)`.
- **License Note:** Ultralytics AGPL-3.0 open-source compliance path (`ml/training/model_registry.py`, `docs/TECHNICAL_LOCK.md` §8).

---

## 2. Training Data & Methodology
- **Training Pipeline:** Stage 1 `EXP-B` (`from_scratch`, `100` ep on `4,579` mixed tiles, SHA `65582c20...`) -> Stage 2 `EXP-C` manual fine-tuning (`553` manual tiles from `lunar_finetune_v1`, `512 px`, `mask_ratio=4`, `batch=4`, `AdamW`, `lr0=0.002`, `seed=42`, early-stopped ep `21`, best ep `1`, `451.05 s`).
- **Hardware:** NVIDIA GeForce RTX 5070 Laptop GPU (`8,123` MB VRAM), PyTorch `2.11.0+cu128`, Ultralytics `8.4.226`.
- **Evaluation Data:** Frozen `shared_evaluation_v1` (`44` `val` images / `3` geo groups / `2,803` GT; `54` `test` images / `3` geo groups / `3,536` GT evaluated once; `192/192` `rix`/`oxo` track with `25` disputed eval tiles vs `local_idxy`).

---

## 3. Empirical Validation, Calibration & Size-Band Detectability
- **Geographic Group Count Warning:** Only **`3` geographic groups** in `val` (`moon_crater0031`, `moon_crater0488`, `moon_crater0559`) and **`3` geographic groups** in `test` (`moon_crater0335`, `moon_crater0472`, `moon_fresh3`). Group counts are too small for reliable region-level confidence intervals; Wilson binomial CIs treat instances independently rather than clustered by region.
- **Size-Band Box / Vector-Mask Recall (`val`, `2,803` GT):**
  - `1–3 px` (`0` GT): **`null` (UNESTABLISHED — never extrapolated)**
  - `>3–5 px` (`919` GT): `0.4897 / 0.4559` (`standard_yolo`); `0.4755 / 0.4527` (`adaptive_multiscale`)
  - `>5–10 px` (`1,549` GT): `0.7024 / 0.6352` (`standard_yolo`); `0.6553 / 0.6075` (`adaptive_multiscale`)
  - `>10 px` (`335` GT): `0.6716 / 0.6149` (`standard_yolo`); `0.6060 / 0.5940` (`adaptive_multiscale`)
- **Out-of-Fold Calibration (Leave-One-Group-Out on `val`, `exp_c_validation_benchmark.json`):**
  - `standard_yolo` (`quick_scan`): Box ECE Raw `0.12187` -> Platt `0.02893` -> Isotonic `0.02036`; Mask ECE Raw `0.09563` -> Platt `0.02806` -> Isotonic `0.02239`.
  - `adaptive_multiscale` (`precision_scan`): Box ECE Raw `0.09321` -> Platt `0.01563` -> Isotonic `0.00827`; Mask ECE Raw `0.09705` -> Platt `0.01219` -> Isotonic `0.00796`.
  - **`regional_scan` (`overlapping_tiled_native`):** **Unbenchmarked on `val` tiles**; calibration and empirical detectability are reported as unavailable / unvalidated, never copied from `quick_scan` or `precision_scan`.

---

## 4. Supported vs Unsupported Operating Domains
- **Supported (Research / Screening Only):** Map-projected LROC NAC imagery (~`0.5–1.5 m/px`) for objects `>5 px` equivalent diameter where exploratory hazard/landing screening is explicitly labeled non-certified.
- **Unsupported / Prohibited:** Autonomous onboard landing guidance; guaranteed clearance below `5 px` / `<3 m` @ `0.6 m/px`; estimating physical boulder heights, depths, burial, or mass; claiming `regional_scan` empirical recall; transferring calibration weights to new checkpoints (`CHECKPOINT_MISMATCH` guard enforced).
