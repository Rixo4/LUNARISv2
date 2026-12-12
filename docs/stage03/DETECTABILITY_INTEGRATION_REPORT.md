# LUNARIS V3.1 — Stage 03D Detectability Registry & Confidence Calibration Report

**Modules:** [detectability.py](file:///C:/FILES/LUNARIS/science/uncertainty/detectability.py), [confidence.py](file:///C:/FILES/LUNARIS/science/uncertainty/confidence.py)  
**Primary Empirical Source:** `docs/stage02b/exp_c_validation_benchmark.json` (`44` `shared_evaluation_v1/val` tiles across `3` geographic groups, `2,803` GT instances; `test` split untouched)  

---

## 1. Versioned Detectability Registry (`DetectabilityRegistry`)

Entries are indexed strictly by `(checkpoint_sha256, benchmark_method_or_profile, eval_fingerprint_sha256, size_band)` and compute 95% **Wilson binomial intervals** (`wilson_binomial_interval(tp, gt_count)`) without extrapolating across missing bands:

| `EXP-C` Mask Recall (`val` Best F1) | `1–3 px` (`0` GT) | `>3–5 px` (`919` GT) | `>5–10 px` (`1,549` GT) | `>10 px` (`335` GT) |
| --- | ---: | ---: | ---: | ---: |
| `standard_yolo` (`quick_scan`, `conf=0.20`) | `null` (0 samples) | `0.4559` `[0.4239, 0.4882]` | `0.6352` `[0.6110, 0.6588]` | `0.6149` `[0.5618, 0.6655]` |
| `overlapping_tiled_256` (`conf=0.25`) | `null` (0 samples) | `0.4494` | `0.6094` | `0.5881` |
| `sahi_256` (`conf=0.25`) | `null` (0 samples) | `0.4113` | `0.6249` | `0.6149` |
| `adaptive_multiscale` (`precision_scan`, `conf=0.35`) | `null` (0 samples) | `0.4527` | `0.6075` | `0.5940` |

- On Apollo 17 (`0.6 m/px`) with `regional_scan` (`overlapping_tiled_native` @ `512 px`), NO Stage 02 validation table exists yet for that exact profile -> flagged honestly (`INSUFFICIENT_EVALUATION_SAMPLES`, no silent substitution with `overlapping_tiled_256`!).
- Across all evaluated methods, `EXP-C` has **`0` GT boulders in `1–3 px`, `<1 m`, and `1–2 m`**, falls below the `0.90` target everywhere, and retains **`G1_NOT_PASSED_FALLBACK_ACTIVE`**.

---

## 2. Detection Confidence Intelligence (`DetectionConfidenceIntelligence`)

- Loads Stage 02 leave-one-group-out empirical reliability curves (raw ECE `0.09563 -> 0.02239` OOF Isotonic for `standard_yolo` mask IoU `>= 0.50`; `0.09705 -> 0.00796` for `adaptive_multiscale`).
- **Strict Applicability Enforcement:** Verified (`test_02`) that mismatched checkpoints (`CHECKPOINT_MISMATCH`) or unmatched methods like `regional_scan` (`PROFILE_MISMATCH`) refuse silent transfer (`confidence_calibrated = None`, `CALIBRATION_NOT_APPLICABLE`).
- **Five-Concept Separation:** Calibrated confidence denotes *P(predicted mask matches an annotated visible boulder outline at IoU >= 0.50)* only — never hazard exposure, recall, physical uncertainty, or probability that a patch is safe.
