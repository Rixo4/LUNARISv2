# LUNARIS V3.1 — Confidence Calibration Report (`EXP-C`)

**Source Data:** `docs/stage02b/exp_c_validation_benchmark.json` (`44` `shared_evaluation_v1/val` tiles; predictions `conf >= 0.05`; leave-one-group-out out-of-fold validation across `moon_crater0031`, `moon_crater0488`, `moon_crater0559`).

> [!IMPORTANT]
> **Strict Separation Between Detection Confidence and Hazard Probability:** Calibrated detection confidence represents *P(predicted polygon matches a human-annotated visible boulder outline at IoU >= 0.50)*. It is **NOT** a physical terrain-failure probability, landing risk score, or boulder height/hazard metric.

---

## 1. Raw Model Calibration Behavior (`EXP-C`)

`EXP-C`'s raw Ultralytics confidence scores are **systematically under-confident** (empirical TP accuracy consistently exceeds predicted score in bins `>= 0.20`):

### `standard_yolo` (`7,201` Predictions, Positive Rate `0.3194`, Box IoU >= `0.50`)

| Confidence Bin | Count | Mean Raw Confidence | Observed TP Accuracy | Calibration Gap (`|Acc - Conf|`) |
| --- | ---: | ---: | ---: | ---: |
| `[0.00, 0.10)` | 2,265 | `0.0722` | `0.0627` | `-0.0095` |
| `[0.10, 0.20)` | 2,114 | `0.1428` | `0.1868` | `+0.0440` |
| `[0.20, 0.30)` | 1,116 | `0.2473` | `0.4418` | **`+0.1945`** |
| `[0.30, 0.40)` | 791 | `0.3500` | `0.6296` | **`+0.2796`** |
| `[0.40, 0.50)` | 564 | `0.4469` | `0.8014` | **`+0.3545`** |
| `[0.50, 0.60)` | 292 | `0.5399` | `0.9007` | **`+0.3608`** |
| `[0.60, 0.70)` | 57 | `0.6327` | `0.9649` | **`+0.3322`** |
| `[0.70, 0.80]` | 2 | `0.7057` | `1.0000` | `+0.2943` |

---

## 2. Out-of-Fold Calibration Comparison (10-Bin ECE & Brier Score)

| Inference Method | Evaluation Match | Raw ECE | Raw Brier | OOF Platt ECE | OOF Platt Brier | OOF Isotonic ECE | OOF Isotonic Brier |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `standard_yolo` (`n=7,201`) | Box IoU >= 0.50 | `0.12187` | `0.17253` | `0.02893` | `0.14412` | **`0.02036`** | `0.14369` |
| `standard_yolo` (`n=7,201`) | Mask IoU >= 0.50 | `0.09563` | `0.17070` | `0.02806` | — | **`0.02239`** | — |
| `overlapping_tiled_256` (`n=11,253`) | Box IoU >= 0.50 | `0.08499` | — | `0.02909` | — | **`0.01214`** | — |
| `overlapping_tiled_256` | Mask IoU >= 0.50 | `0.08615` | — | `0.02344` | — | **`0.01060`** | — |
| `sahi_256` | Box IoU >= 0.50 | `0.07051` | — | `0.02714` | — | **`0.00710`** | — |
| `sahi_256` | Mask IoU >= 0.50 | `0.06865` | — | `0.02990` | — | **`0.00733`** | — |
| `adaptive_multiscale` (`n=12,103`) | Box IoU >= 0.50 | `0.09321` | — | `0.01563` | — | **`0.00827`** | — |
| `adaptive_multiscale` | Mask IoU >= 0.50 | `0.09705` | — | `0.01219` | — | **`0.00796`** | — |

---

## 3. Calibration Conclusions & Operational Policy
1. **Isotonic regression (or 2-parameter Platt logistic scaling)** fit out-of-fold by geographic region cuts calibration error (ECE) by **76% to 91%** across every method (`standard_yolo` `0.1219 -> 0.0204`; `adaptive_multiscale` `0.0932 -> 0.0083`).
2. **Always Surface Raw + Calibrated Confidence Separately:** Store raw model score (`confidence`) alongside calibrated detection precision estimate (`calibrated_detection_prob`), never overwriting raw scores or feeding raw/calibrated detection probability directly into hazard class formulas as terrain failure likelihood.
3. **Recalibration Trigger:** Re-fit calibrators on `val` ONLY whenever weights (`E01`/`E02`/`E04`/`E05`/`E08`), `imgsz`, or tiling post-processing change.
