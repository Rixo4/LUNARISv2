# LUNARIS V3.1 — `EXP-C` Validation Benchmark Report (`shared_evaluation_v1/val`)

**Checkpoint:** `runs/stage02b/EXP-C_yolo26s-seg_20261208T133624Z/stage2_manual/weights/best.pt`  
**SHA-256:** `373073D0B41B710206278D541D7EDC17D552C3FDAF4989C537058FA4EA9FF645`  
**Evaluation Split:** `shared_evaluation_v1/val` ONLY (`44` images, `2,803` GT boulders; held-out `test` split untouched)  
**Runtime Head Cap:** `Segment26.max_det` raised from embedded `365` to `1000` via `apply_head_max_det`  
**Raw Data Artifact:** `docs/stage02b/exp_c_validation_benchmark.json`  
**Compute Environment:** Windows CPU (`torch 2.15.0+cpu`, `ultralytics 8.4.230`, `sahi 0.14.2`); GPU latency not measured locally (no CUDA GPU on host).

---

## 1. Four-Method Validation Comparison (`44` `val` Tiles, `500x500` Native Px, Vector Polygon Evaluation)

| Inference Method | Box AP@0.50 | Box AP@0.50:0.95 | Box Best F1 (`conf`) | Mask AP@0.50 | Mask AP@0.50:0.95 | Mask F1 @ Best Box `conf` | Mean Dup Rate | Mean / p95 CPU Latency (ms/img) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `standard_yolo` (`512`) | `0.6091` | `0.2333` | `0.6268` (`0.20`) | `0.5153` | `0.1391` | `0.5721` | `0.0%` | **`331.1` / `390.3`** |
| `overlapping_tiled_256` (`25%` overlap) | `0.5759` | `0.2177` | `0.5978` (`0.25`) | `0.4468` | `0.1142` | `0.5228` | `49.61%` | `900.0` / `1,687.1` |
| `sahi_256` (`tile=256`, `25%` overlap) | `0.4720` | `0.1288` | `0.5331` (`0.25`) | `0.4438` | `0.1075` | `0.5171` | `10.62%` | `1,116.4` / `2,030.3` |
| **`adaptive_multiscale`** (`512+256` + U09) | **`0.6337`** | **`0.2475`** | **`0.6313` (`0.35`)** | **`0.5505`** | **`0.1515`** | **`0.5936`** | `39.20%` | `2,093.6` / `3,189.2` |

*Total raw predictions at `conf>=0.05`:* `standard_yolo` `7,201`; `overlapping_tiled_256` `11,253`; `sahi_256` `~3,200+` post-SAHI NMM; `adaptive_multiscale` `12,103` (`352` U09 ROIs queued across `44` tiles).

---

## 2. Precision-Recall Sweep Across Confidence Thresholds (Box IoU >= 0.50)

| `conf` | `standard_yolo` P / R / F1 | `overlapping_tiled_256` P / R / F1 | `sahi_256` P / R / F1 | `adaptive_multiscale` P / R / F1 |
| ---: | --- | --- | --- | --- |
| `0.05` | `0.3194 / 0.8205 / 0.4598` | `0.2121 / 0.8516 / 0.3396` | `—` | `0.2024 / 0.8741 / 0.3287` |
| `0.10` | `0.4372 / 0.7699 / 0.5577` | `0.3143 / 0.8266 / 0.4555` | `—` | `0.2955 / 0.8559 / 0.4393` |
| `0.15` | `0.5413 / 0.7064 / 0.6129` | `0.4062 / 0.7884 / 0.5362` | `—` | `0.3664 / 0.8377 / 0.5098` |
| `0.20` | **`0.6247 / 0.6290 / 0.6268`** | `0.4891 / 0.7260 / 0.5844` | `0.4323 / 0.6529 / 0.5202` | `0.4470 / 0.7977 / 0.5730` |
| `0.25` | `0.6893 / 0.5444 / 0.6083` | **`0.5656 / 0.6340 / 0.5978`** | **`0.5000 / 0.5708 / 0.5331`** | `0.5270 / 0.7449 / 0.6173` |
| `0.35` | `0.7888 / 0.3703 / 0.5040` | `0.7026 / 0.4577 / 0.5543` | `0.6303 / 0.4210 / 0.5048` | **`0.6783 / 0.5904 / 0.6313`** |
| `0.50` | `0.9117 / 0.1142 / 0.2029` | `—` | `0.7611 / 0.1523 / 0.2539` | `0.8341 / 0.2565 / 0.3924` |

---

## 3. Dense-Field, Tile-Boundary & Sizing Error Performance (at Optimal F1 Point)

| Metric | `standard_yolo` (`0.20`) | `overlapping_tiled_256` (`0.25`) | `sahi_256` (`0.25`) | `adaptive_multiscale` (`0.35`) |
| --- | ---: | ---: | ---: | ---: |
| Dense Tiles (`>=50` GT, `n=2,510`) Box Recall | `0.6219` | **`0.6307`** | `0.5689` | `0.5817` |
| Non-Dense Tiles (`<50` GT, `n=293`) Box Recall | **`0.6894`** | `0.6621` | `0.5870` | `0.6655` |
| Tile-Boundary Seam (`<=20 px` of `256` seams, `n=984`) Box Recall | **`0.6585`** | `0.6484` | `0.5864` | `0.6118` |
| Tile Interior (`n=1,819`) Box Recall | `0.6130` | **`0.6262`** | `0.5624` | `0.5789` |
| Mask Eq-Diam MAE / Bias (`px`) | `0.7333` / `-0.1504` | `0.7475` / `-0.2479` | `0.8878` / `+0.6451` | **`0.7171` / `-0.1880`** |
| Mask Eq-Diam MAE / Bias (`m`) | `0.6791` / **`-0.0519`** | `0.6759` / `-0.1685` | `0.8471` / `+0.6495` | **`0.6510` / `-0.0921`** |
| Mask Feret MAE / Bias (`m`) | `0.9502` / `+0.3563` | `0.9225` / **`+0.2117`** | `1.4738` / `+1.2748` | **`0.8920` / `+0.2697`** |

---

## 4. Apollo 17 Orthomosaic Cross-Check & Configurable Scan Profiles (`0.6 m/px`, `840x840`)

Using the checkpoint-agnostic interface ([ml/inference/engine.py](../../ml/inference/engine.py), `LunarBoulderDetector` defaulting to `EXP-C` `best.pt`):

| Profile (`ID`) | Method | `conf` | Raw Preds | Suppressed (Dup Rate) | Kept Detections | CPU Latency (ms) | Optimization Status |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- |
| **Quick Scan** (`quick_scan`) | `standard_yolo` (`512`) | `0.20` | `124` | `0` (`0.0%`) | `124` | `3,579.4` *(cold)* / `210` *(warm)* | `scientifically_optimized: false` |
| **Regional Scan** (`regional_scan`) | `overlapping_tiled_native` (`512`, `25%`) | `0.25` | `367` | `130` (`35.42%`) | **`237`** | **`890.4`** | `scientifically_optimized: false` |
| **Precision Scan** (`precision_scan`) | `adaptive_multiscale` (`512+256`+U09) | `0.35` | `336` | `125` (`37.20%`) | `211` | `3,559.7` | `scientifically_optimized: false` |

- `sahi` (`512`, `conf=0.25`): `249` boulders (`1,781.19 ms` CPU).
- **Duplicate Suppression Sensitivity (`Regional Scan` on Apollo 17):** Sweeping polygon deduplication `iou_threshold` across `0.35`, `0.45`, and `0.55` kept **identical counts (`237` / `367` raw, `35.42%` duplicate rate)** (`docs/stage02b/inference_profile_tradeoffs.json`), confirming clean boundary-duplicate separation from adjacent distinct boulders.
- Profiles remain explicitly flagged `scientifically_optimized: false` until G1 GPU runs (`E01`, `E05`, `E02`, `E04`, `E08`) calibrate operating thresholds on `val`.

---

## 5. Best Inference Method Selection (Not Selected by Raw Count)

- **Best Overall Accuracy & Physical Sizing Quality:** **`adaptive_multiscale`** (`Box AP50 = 0.6337`, `Mask AP50 = 0.5505`, `F1 = 0.6313` / `0.5936`, lowest `eq_diam_mae_m = 0.6510 m`, lowest calibrated `ECE = 0.00827`). Trade-off: `2.09 s`/tile CPU latency.
- **Best Accuracy-per-Compute for `<=512` Tiles:** **`standard_yolo` (`512`)** (`331.1 ms` mean / `211.4 ms` p50 CPU, `Box AP50 = 0.6091`, `Mask AP50 = 0.5153`, `0%` duplicates, smallest Eq-Diam bias `-0.052 m`).
- **Required for Large Orthomosaics (`>512 px`, e.g., Apollo 17 `840x840`):** **`overlapping_tiled_native` (`tile_size=512`, `25%` overlap)** preserves native scale without SAHI's `+0.65 m` box/mask inflation bias seen on small rocks (`+0.83 m` box / `+0.65 m` mask bias on `val` for SAHI `256`).
- **Operational Target Status (`TECHNICAL_LOCK.md` §3):** `EXP-C` does **not** yet reach `>=90%` recall at `>=70%` precision under any method; higher-resolution / COCO-pretrained GPU models (`E01`, `E02`, `E04`, `E08`) remain required.
