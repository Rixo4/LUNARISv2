# LUNARIS V3.1 — Stage 03F Detection Completeness & Cutoff Selection Report

## 1. Integrated Stage 02 & Stage 03D Completeness Audit
- **Completeness Status:** **`COMPLETENESS_UNESTABLISHED`**
- **Profile Coverage Mismatch:** Apollo 17 ran `regional_scan` (`overlapping_tiled_native`), whereas `docs/stage02b/exp_c_validation_benchmark.json` (`shared_evaluation_v1/val`, 44 images, 2,803 GT instances) benchmarked `standard_yolo`, `overlapping_tiled_256`, `sahi_256`, and `adaptive_multiscale`.
- **Empirical Recall Limitations on Benchmarked Proxy Methods (`EXP-C`, best-F1):**
  - `1_to_3px` & `lt_1m` / `1_to_2m`: **0 GT instances** (`recall = null`)
  - `gt_3_to_5px`: recall `0.4113 – 0.4559`
  - `gt_5_to_10px`: recall `0.6075 – 0.6352` (still misses ~37–39%!)
  - `gt_10px`: recall `0.5881 – 0.6149`
  - Overall mask precision: `0.4850 – 0.6377` (unverified FP rate on Apollo 17 terrain).
- **Visibility Limitations:** Stage 03D visibility proxy identifies **`5.752%`** candidate-shadow-obscured and **`0.015%`** low-contrast terrain across the orthomosaic.
- **Annotation Disagreement:** `25` disputed evaluation tiles in `shared_evaluation_v1` remain flagged for adjudication.

## 2. Five-Category Population Taxonomy
1. **Directly mapped detections:** `237` (`175 >= 3.0 m` provisional 5 px floor; `62 < 3.0 m`).
2. **Potential false positives:** Unquantified on Apollo 17 (`precision ~0.49–0.64` on benchmarked proxy methods).
3. **Missed potentially resolvable objects (`>= 3.0 m`):** Likely substantial (~35–41% miss rate in proxy `>5 px` benchmark bands); **5 px is NOT 100% completeness**.
4. **Objects below detection capability:** `0.6 m` (`1 px`) to `3.0 m` (`5 px`) has zero empirical recall support.
5. **Visibility-obscured area:** `5.752%` shadow-suspect / `0.015%` low-contrast cells.

## 3. Fitting Cutoff Sensitivity (`power_law` MLE vs `d_min_m`, `B = 80` KS replicates)
| Cutoff `d_min_m` | Sample Count | `b_hat +/- SE` | KS Stat | KS `(r+1)/(B+1)` `p` |
| --- | --- | --- | --- | --- |
| `3.00 m` (`5.0 px`) | `175` | `2.3643 +/- 0.1787` | `0.11417` | `0.0123` (`B=80`) |
| `3.60 m` (`6.0 px`) | `127` | `2.7424 +/- 0.2433` | `0.11514` | `0.0123` (`B=80`) |
| `3.746 m` (`Turnaround`) | `118` | `2.8464 +/- 0.2620` | `0.10514` | `0.0247` (`B=80`) |
| `4.20 m` (`7.0 px`) | `96` | `3.3034 +/- 0.3372` | `0.10168` | `0.1481` (`B=80`) |

Monotonically increasing `b_hat` across cutoffs diagnoses systematic downward curvature relative to an unbounded power law.
