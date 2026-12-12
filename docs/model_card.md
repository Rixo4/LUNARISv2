# LUNARIS V3.1 — Model Card (`lunaris-v3-exp-c-yolo26s-seg`)

## 1. Model Identity
- **Model ID:** `lunaris-v3-exp-c-yolo26s-seg` (Working Fallback Baseline; **G1 NOT PASSED**)
- **Architecture:** Ultralytics `YOLO26s-seg` (`SegmentationModel`, `Segment26` head, `11,434,463` parameters, `nc=1`, class `0: boulder`, AGPL-3.0 open-source path)
- **Checkpoint Path:** `runs/stage02b/EXP-C_yolo26s-seg_20261208T133624Z/stage2_manual/weights/best.pt`
- **Size / SHA-256:** `23,317,085` bytes / `373073D0B41B710206278D541D7EDC17D552C3FDAF4989C537058FA4EA9FF645`
- **Embedded vs Runtime `max_det`:** Embedded `Segment26.max_det = 365`; apply `apply_head_max_det(model, 1000)` before inference on dense scenes (`>365` boulders).

## 2. Training Provenance
- **Training Pipeline:** Two-stage curriculum (`EXP-B` `100` ep `from_scratch_yaml` on `4,579` mixed tiles -> `EXP-C` `stage2_manual` warm-start on `553` manual tiles; `imgsz=512`, `mask_ratio=4`, `batch=4`, `AdamW`, `lr0=0.002`, `seed=42`, early-stopped at ep `21`, best ep `1`).
- **Dataset Track & Fingerprint:** `lunar_manual_v1` (`e20a5cc7...58df50`), `shared_evaluation_v1` (`9285211d...3b407`, `192/192` approved by `rix`/`oxo`; note `25` eval conflicts exist vs local `idxy` review track).
- **Hardware:** NVIDIA GeForce RTX 5070 Laptop GPU (`8,123` MB VRAM), PyTorch `2.11.0+cu128`, Ultralytics `8.4.226`.

## 3. Observed Metrics
- **Historical Ultralytics `model.val()` (`512`, `max_det=709`, `conf=0.001`, `iou=0.7`):**
  - `val` (`44` tiles / `2,803` GT): Box `mAP50=0.6090`, `mAP50-95=0.2361`; Raster Mask `mAP50=0.2684`, `mAP50-95=0.0571`; Fitness `0.2932`.
  - `test` (`54` tiles / `3,536` GT, once): Box `P=0.6142`, `R=0.5889`, `mAP50=0.59298`, `mAP50-95=0.21648`; Raster Mask `P=0.4084`, `R=0.3725`, `mAP50=0.28664`, `mAP50-95=0.07110`.
- **Integrated Vector-Polygon `val` Benchmark (`docs/stage02b/exp_c_validation_benchmark.json`):**
  - `standard_yolo` (`conf=0.20`, `331.1 ms` CPU): Box AP50 `0.6091` (F1 `0.6268`), Vector Mask AP50 `0.5153` (F1 `0.5721`), Isotonic ECE `0.0204`.
  - `adaptive_multiscale` (`conf=0.35`, `2,093.6 ms` CPU): Box AP50 `0.6337` (F1 `0.6313`), Vector Mask AP50 `0.5505` (F1 `0.5936`), Isotonic ECE `0.0083`, Eq-Diam MAE `0.6510 m`.
- **Apollo 17 `0.6 m/px` (`840x840`, `conf=0.25`):** `standard` `85` dets (`210 ms` CPU); `overlapping_tiled_native` (`512`) `237` dets (`835 ms` CPU); `sahi` (`512`) `249` dets (`1,781 ms` CPU).

## 4. Intended Use, Limitations & Abstention Boundaries
- **Intended Use:** Ground-based orbital rock/boulder segmentation research & pre-mission hazard prototyping (`IAU_2015:30100`).
- **Out-of-Scope / Prohibited:** Flight/onboard guidance, physical height/burial/volume inference, claiming `<5 px` or `<2 m` boulders are absent when undetected, or treating raw confidence as physical landing failure probability.
- **Why G1 Is Not Passed Yet:** Missed `>=90%` recall @ `>=70%` precision target (`>3–5 px` box recall `49%`–`52%`), `1–3 px` band has `0` GT samples (`unestablished`), and locked comparator `yolo11s-seg` (`E05`) has not been trained yet.
