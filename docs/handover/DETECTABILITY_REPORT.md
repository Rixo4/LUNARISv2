# LUNARIS V3.1 — Resolution-Aware Detectability & Box-vs-Mask Analysis

**Dataset:** `shared_evaluation_v1/val` (`44` tiles, `2,803` GT boulders; GSD range `0.50`–`1.56 m/px`)  
**Model:** `EXP-C` `best.pt` (`imgsz=512`, `mask_ratio=4`, `runs/stage02b/EXP-C_yolo26s-seg_20261208T133624Z`)  
**Evidence File:** `docs/stage02b/exp_c_validation_benchmark.json`

---

## 1. Native Pixel-Size Band Performance (TASK 06)

Measured at each method's best validation F1 operating threshold (`standard=0.20`, `tiled=0.25`, `sahi=0.25`, `adaptive=0.35`):

| Native `bbox_max_dim_px` Band | GT Count (`val`) | `standard` Box / Mask Recall | `tiled_256` Box / Mask Recall | `sahi_256` Box / Mask Recall | `adaptive` Box / Mask Recall | Status |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| **`1 – 3 px`** | **`0`** (`min=4.00 px`) | `—` (`0` samples) | `—` (`0` samples) | `—` (`0` samples) | `—` (`0` samples) | **UNESTABLISHED (No GT <4 px)** |
| **`>3 – 5 px`** | `919` (`32.8%`) | `0.4897` / `0.4559` | **`0.5180`** / `0.4494` | `0.4276` / `0.4113` | `0.4755` / `0.4527` | Poor (`<52%` recall) |
| **`>5 – 10 px`** | `1,549` (`55.3%`) | `0.7024` / **`0.6352`** | **`0.7030`** / `0.6094` | `0.6443` / `0.6249` | `0.6553` / `0.6075` | Moderate (`~70%` box) |
| **`>10 px`** | `335` (`12.0%`) | **`0.6716`** / **`0.6149`** | `0.6328` / `0.5881` | `0.6239` / `0.6149` | `0.6060` / `0.5940` | Moderate (`~67%` box) |

*Cross-check by equivalent circular diameter (`eq_diam_px`):* `min_eq_px = 3.04 px`; `1–3 px`: **`0`** GT; `>3–5 px`: `1,026` GT; `>5–10 px`: `1,554` GT; `>10 px`: `223` GT.

---

## 2. Physical Diameter Band Performance (Verified Per-Tile GSD)

| Physical `eq_diam_m` Band | GT Count (`val`) | `standard` Box / Mask Recall | `tiled_256` Box / Mask Recall | `sahi_256` Box / Mask Recall | `adaptive` Box / Mask Recall | Interpretation |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| **`< 1 m`** | `0` | `—` | `—` | `—` | `—` | **Abstain** (below dataset GSD scale `0.5–1.56 m/px`) |
| **`1 – 2 m`** | `0` | `—` | `—` | `—` | `—` | **Abstain** (`0` resolved GT instances in `val`) |
| **`2 – 4 m`** | `993` | **`0.5791`** / **`0.5136`** | `0.5780` / `0.4914` | `0.4854` / `0.4834` | `0.5297` / `0.5025` | Partial sensitivity (`~50–58%`) |
| **`>= 4 m`** | `1,810` | `0.6564` / **`0.6072`** | **`0.6646`** / `0.5890` | `0.6177` / `0.5923` | `0.6238` / `0.5840` | Primary operational band (`~62–66%`) |

*Minimum reliably detectable object size:* **Not yet meeting the `>=90%` reliability threshold in any band**. Empirically, detectability drops sharply below `5 px` (`49%`–`52%` box recall vs `70%` above `5 px`), validating the provisional **`5 px`** (`3.0–7.8 m` depending on local GSD) screening floor and strict **abstention** below `5 px` / `< 2 m` on current weights.

---

## 3. Box-vs-Mask Performance Gap Investigation (TASK 08)

Historical `EXP-C` test metrics (`docs/stage02b/final_model_record.json`) reported:
- **Box mAP50:** `0.59298` (`mAP50:95`: `0.21648`)
- **Mask mAP50:** `0.28664` (`mAP50:95`: `0.07110`)

### Established Evidence vs Untested Hypotheses
1. **Established Factor — `mask_ratio=4` Raster Prototype Quantization During Ultralytics `model.val()`:**
   - When `EXP-C` `best.pt` is evaluated on the exact same `44` `val` images (`0.6090` box mAP50) using Ultralytics' `model.val()`, raster Mask mAP50 is **`0.2684`**.
   - When the **exact same `best.pt` weights** are evaluated using native extracted vector polygons `masks.xy` (`669/670` real polygons = `99.85%` non-fallback!) on `val`, vector Mask AP50 jumps to **`0.5153`** (`standard_yolo`) and **`0.5505`** (`adaptive_multiscale`)!
   - *Conclusion:* At `imgsz=512` and `mask_ratio=4`, Ultralytics evaluates internal `128x128` prototype grids (`4 px` per proto cell!), which heavily quantizes `3–5 px` boulders during raster mask IoU scoring even when smooth upsampled vector contours align near `0.52–0.55` AP50!
2. **Established Factor — Small-Object (`>3–5 px`) Population Dominance:**
   - `32.8%` (`919 / 2,803`) of `val` instances fall in `>3–5 px`, where box recall is `0.4897` (vs `0.7024` at `>5–10 px`) and small geometric shifts sharply penalize `IoU>=0.50` masks (`mask_AP50_95` `0.1391`).
3. **Hypothesized Factors (Not Yet Controlled — Require `E01`/`E02`/`E04`/`E08` GPU Runs):**
   - **Training initialization (`from_scratch_yaml`):** `EXP-A`/`EXP-B` trained from scratch rather than COCO `yolo26s-seg.pt` (`E01`).
   - **Stage-2 Learning Rate (`lr0=0.002`):** `EXP-C` peaked at Epoch 1 and stopped early at Epoch 21 (`E04` tests `lr0=0.0002`, `cos_lr=true`).
   - **Image resolution & `mask_ratio=1`/`2`:** `E01` (`640, mask_ratio=2`) and `E02` (`1024, mask_ratio=1`) directly test whether finer proto grids close the remaining mask gap (`0.55` vs `0.63`).
   - **Label completeness in shadowed/disputed regions:** `disagreement_queue.csv` highlights suspected missing boulders (`EVAL-0033` etc.), which depress precision when predicted unannotated rocks are penalized as false positives.
