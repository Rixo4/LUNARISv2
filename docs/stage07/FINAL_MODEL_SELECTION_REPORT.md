# Stage 07B — Model Selection & Comparison Protocol Report

**Reference:** `docs/TECHNICAL_LOCK.md` §3 (*Model selection and release gates*), `docs/stage02b/final_model_record.json`, `docs/stage02b/exp_c_validation_benchmark.json`  
**Audit Date:** 2026-12-10 (`Task 12` & `Task 14`)

---

## 1. Frozen Historical Model Comparison (`val` Only, `44` Tiles, `2,803` GT)

Evaluated identically under Ultralytics `model.val()` (`FP32`, `imgsz=512`, `batch=4`, `max_det=709`, `conf=0.001`, `iou=0.7`):

| Model | Box mAP50 | Box mAP50:95 | Raster Mask mAP50 (`ratio=4`) | Raster Mask mAP50:95 | Fitness | Selection Verdict |
| --- | --- | --- | --- | --- | --- | --- |
| `EXP-A` (`yolo26s-seg`, manual only, 100 ep) | `0.47772` | `0.16572` | `0.19899` | `0.04744` | `0.21316` | Rejected (`val` inferior) |
| `EXP-B` (`yolo26s-seg`, mixed coldspots, 100 ep) | `0.62801` | `0.22753` | `0.21310` | `0.04183` | `0.26936` | Stage 1 pretrain weights for `EXP-C` |
| **`EXP-C`** (`EXP-B` warm-start -> manual, best ep1) | **`0.60900`** | **`0.23607`** | **`0.26841`** | **`0.05714`** | **`0.29320`** | **Selected as Provisional Fallback (`G1 NOT_PASSED`)** |
| **`E01`** (`yolo26s-seg.pt` COCO) | — | — | — | — | — | **Not Trained (`NOT_TRAINED_PENDING_GPU`)** |
| **`E05`** (`yolo11s-seg.pt` COCO comparator) | — | — | — | — | — | **Not Trained (`G1 BLOCKER`)** |

*Note on Test Isolation:* `EXP-C` `test` (`54` tiles, `3,536` GT) was evaluated **once** after validation selection (`evaluation_count: 1`: Box P `0.6142`, R `0.5889`, mAP50 `0.5930`, mAP50:95 `0.2165`; Raster Mask P `0.4084`, R `0.3725`, mAP50 `0.2866`, mAP50:95 `0.0711`). Test metrics were never used for selection.

---

## 2. Raster-Mask vs Vector-Polygon Evaluation Method Distinction (`EXP-C` `val`)

Scoring Ultralytics `mask_ratio=4` (`128x128` prototype grid) penalizes small `3–8 px` boulder boundaries (`0.2684` raster Mask mAP50). Evaluating the identical weights with extracted vector polygons (`masks.xy`, `max_det=1000`, `44` `val` tiles):

| Inference Method | Profile Mapping | Best F1 Conf | Box AP50 / AP50:95 | Box P / R / F1 | Vector Mask AP50 / AP50:95 | Mask P / R / F1 | Eq-Diam MAE / Bias (m) | CPU Latency Mean (ms) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `standard_yolo` (512) | `quick_scan` | `0.20` | `0.6091` / `0.2333` | `0.6247 / 0.6290 / 0.6268` | `0.5153` / `0.1391` | `0.5702 / 0.5740 / 0.5721` | `0.6791` / `-0.0519` | `331.1` |
| `overlapping_tiled_256` | — | `0.25` | `0.5759` / `0.2177` | `0.5656 / 0.6340 / 0.5978` | `0.4468` / `0.1142` | `0.4946 / 0.5544 / 0.5228` | `0.6759` / `-0.1685` | — |
| `sahi_256` | — | `0.25` | `0.4720` / `0.1288` | `0.5000 / 0.5708 / 0.5331` | `0.4438` / `0.1075` | `0.4850 / 0.5537 / 0.5171` | `0.8471` / `+0.6495` | — |
| `adaptive_multiscale` (512+256+U09) | `precision_scan` | `0.35` | `0.6337` / `0.2475` | `0.6783 / 0.5904 / 0.6313` | `0.5505` / `0.1515` | `0.6377 / 0.5551 / 0.5936` | `0.6510` / `-0.0921` | `2,093.6` |
| `overlapping_tiled_native` (512) | **`regional_scan`** | `0.25` *(Apollo 17)* | **No `val` benchmark** | — | **No `val` benchmark** | — | — | — |

---

## 3. Operational Target Check (`>= 90% Recall @ >= 70% Precision`)

- **Target Status:** **`NOT_MET`** (`EXP-C` fails the provisional engineering target of `>=90%` recall for resolvable obstacles at `>=70%` precision: `adaptive_multiscale` reaches `0.6783` P / `0.5904` R @ `0.35`; `standard_yolo` at `conf=0.35` reaches `0.7888` P / `0.3703` R).
- **Decision:** Retain `lunaris-v3-exp-c-yolo26s-seg` as provisional fallback only, block automatic promotion of any unverified checkpoint, and keep `G1 = NOT_PASSED` across API, UI, and Stage 07 handover.
