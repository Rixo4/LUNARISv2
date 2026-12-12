# Stage 07B — Stage 02 Model Artifact & Training Provenance Audit

**Audit Scope:** All Stage 02 checkpoints, metadata, and training runs present under `C:\FILES\LUNARIS\runs/` and `C:\FILES\LUNARIS\ml/` (`Task 10`).

---

## 1. Local Checkpoint Binary Inventory (Verified SHA-256)

| Artifact Path | Role | Size (Bytes) | Exact SHA-256 | Notes |
| --- | --- | --- | --- | --- |
| `runs/stage02b/EXP-C_yolo26s-seg_20261208T133624Z/stage2_manual/weights/best.pt` | **Active Fallback Model (`EXP-C`)** | `23,317,085` | `373073D0B41B710206278D541D7EDC17D552C3FDAF4989C537058FA4EA9FF645` | `YOLO26s-seg` (`Segment26`, `11,434,463` params, `nc=1`, `max_det=365` raised to `1000` at inference); `last.pt` absent locally |
| `ml/runs/E00_smoke_test_yolo26n/weights/best.pt` | `E00` Smoke Verification Best | `6,563,165` | `8453589B57962E090A35D479372E0427B88F0E0858AEA0468766AEC706701DEE` | Synthetic CPU pipeline smoke test only (`1` ep, `imgsz=320`); never registered for scientific inference |
| `ml/runs/E00_smoke_test_yolo26n/weights/last.pt` | `E00` Smoke Verification Last | `6,563,165` | `753FA5B9C2F711A50CCD318F65DBEE3DDEAE571A89680E37E41E2C2D3656C1F6` | Pipeline smoke test artifact only |
| `ml/weights/yolo26n-seg.pt` | Pretrained Nano Smoke Base | `6,719,965` | `361FBFABAB285C3237700B6BB91D7ECFA602CD945FFFDA8DBE1242829B71E73F` | Un-fine-tuned base weight file; refused auto-activation by `ModelRegistryService` |

*Weights residing only on teammate's RTX 5070 machine (excluded from Git via `.gitignore`):* `EXP-A` (`20261207T154401Z` & `20261207T154808Z`) `{best,last}.pt` and `EXP-B` (`20261207T172232Z`) `{best,last}.pt` (though `EXP-B` `best.pt` SHA-256 `65582c20f692c0007599350702d0c79d277012a43dc88ab686ec6eefdd44d473` is recorded in `EXP-C` `run_metadata.json`).

---

## 2. Historical & Planned Experiment Matrix

| Exp ID | Arch & Base | Dataset & Fingerprint | Training & Hardware Provenance | Status | Val / Peak Training Observed Metrics |
| --- | --- | --- | --- | --- | --- |
| **EXP-A** (2-ep) | `yolo26s-seg` (`from_scratch`) | `lunar_manual_v1` (`e20a5cc7...`) | RTX 5070, `seed=42`, `imgsz=512`, `mask_ratio=4`, `70.04 s` | Historical smoke | Ep2 Box mAP50 `0.00018`, Mask mAP50 `0.00083` |
| **EXP-A** (100-ep) | `yolo26s-seg` (`from_scratch`) | `lunar_manual_v1` (`e20a5cc7...`) | RTX 5070, `seed=42`, `imgsz=512`, `100` ep (`2,136.46 s`) | Historical baseline | Peak Box mAP50 `0.47145` (ep70); Frozen `val`: Box mAP50 `0.47772`, Mask mAP50 `0.19899`, Fitness `0.21316` |
| **EXP-B** | `yolo26s-seg` (`from_scratch`) | `lunar_mixed_v1` (`80ad793b...`, `4,579` tiles) | RTX 5070, `seed=42`, `imgsz=512`, `100` ep (`34,233.3 s`) | Historical Stage 1 | Peak Box mAP50 `0.62184` (ep92); Frozen `val`: Box mAP50 `0.62801`, Mask mAP50 `0.21310`, Fitness `0.26936` |
| **EXP-C** | `yolo26s-seg` (from `EXP-B` `best.pt`) | `lunar_finetune_v1` (`e20a5cc7...` stage2 manual) | RTX 5070 (`8,123` MB), PyTorch `2.11.0+cu128`, Ultralytics `8.4.226`, `21` ep completed / best ep `1` (`451.05 s`) | **Fallback Active** | Frozen `val` (44 img): Box mAP50 `0.60900`, Mask mAP50 `0.26841`, Fitness `0.29320` (Vector AP50 `0.5505` precision_scan) |
| **E00** | `yolo26n-seg` | Synthetic temp (`1` ep, `320 px`) | Host CPU (`3.82 s`) | Pipeline test only | Not scientific metrics |
| **E01** | `yolo26s-seg.pt` (COCO) | `EXP-A` (`lunar_manual_v1`) | Pending RTX 5070 execution (`640 px`, `mask_ratio=2`, `max_det=1000`) | **`NOT_TRAINED_PENDING_GPU`** | **Required from teammate:** `ml/runs/E01_*/weights/best.pt`, `results.csv`, `run_metadata.json`, `benchmark.json` |
| **E05** | `yolo11s-seg.pt` (COCO) | `EXP-A` (`lunar_manual_v1`) | Pending RTX 5070 execution (`640 px`, `mask_ratio=2`, `max_det=1000`) | **`NOT_TRAINED_PENDING_GPU` (`G1 BLOCKER`)** | **Required from teammate:** `ml/runs/E05_*/weights/best.pt`, `results.csv`, `run_metadata.json`, `benchmark.json` |
| **E02, E03, E04, E06–E12** | `yolo26s-seg`, `yolo26m-seg`, `yolov8s-seg`, `p2`, `rf-detr` | `EXP-A`/`EXP-B`/`EXP-C`/`shared_evaluation_v1` | Configs prepared (`ml/configs/experiments/*.yaml`) | **`NOT_TRAINED_PENDING_GPU`** | 0 runs present; `E11` (`rfdetr`) marked `supported: false` |
