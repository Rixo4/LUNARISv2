# LUNARIS V3.1 — Annotation Review Disagreement Reconciliation Report

**Workspace:** `C:\FILES\LUNARIS`  
**Generated:** `2026-12-08`  
**Conflict Queue:** `scientific_data/manifests/review/disagreement_queue.csv` (`40` rows)  
**Machine Summary:** `scientific_data/manifests/review/disagreement_summary.json`

---

## 1. Dual Review Track Comparison

| Metric | Local `idxy` Track (`tracks/local_idxy/`) | GitHub `rix`/`oxo` Track (`manifests/review/`) |
| --- | ---: | ---: |
| Total Queued Tiles Reviewed | `192` | `192` |
| Approved | **`153`** | **`192`** |
| Rejected | **`39`** | **`0`** |
| `evaluation_val_test` (`98` tiles) | `74` approved, `24` rejected (`val`: 35, `test`: 39) | `98` approved, `0` rejected (`val`: 44, `test`: 54) |
| `coldspot_empty_10` (`10` tiles) | `3` approved, `7` rejected | `10` approved, `0` rejected |
| `coldspot_stratified` (`84` tiles) | `76` approved, `8` rejected | `84` approved, `0` rejected |
| Polygon Corrections | `0` edits | `1` LF-normalized edit (`M104827900_0637_image_v2.txt`, `val`) |

*Policy:* Neither track was automatically favored or overwritten. Both tracks are preserved in `C:\FILES\LUNARIS` (`scientific_data/prepared_local_idxy/` vs reconstructed `scientific_data/prepared/`).

---

## 2. Disagreement Breakdown (`40` Conflicting or Version-Differing Tiles)

| Queue / Split | Conflict Kind | Count | Geographic Groups Affected |
| --- | --- | ---: | --- |
| `evaluation_val_test \| val` | `decision_disagreement` (`idxy` rejected, `rix`/`oxo` approved) | **9** | `moon_crater0488` (4), `moon_crater0031` (3), `moon_crater0559` (2) |
| `evaluation_val_test \| val` | `label_version_difference` (`M104827900_0637_image.png` `v1` vs `v2`) | **1** | `moon_crater0488` (1) |
| `evaluation_val_test \| test` | `decision_disagreement` (`idxy` rejected, `rix`/`oxo` approved) | **15** | `moon_fresh3` (10), `moon_crater0472` (5) |
| `coldspot_empty_10 \| train` | `decision_disagreement` | **7** | Coldspot groups (`train` only) |
| `coldspot_stratified \| train` | `decision_disagreement` | **8** | Coldspot groups (`train` only) |
| **Unanimous Consensus Core (`val` / `test`)** | Identical approval & identical label hash | **34 val / 39 test** | Non-conflicting core |

---

## 3. Observed Reasons in Disputed Evaluation Tiles (`25` High-Priority Conflicts)

- **Incomplete Boulder / Crater Coverage:** Recorded explicitly on both sides on `EVAL-0033` (`local_comments: "still there are many missing detection"`, `github_comments: "all crators not covered"`, `163` instances) and `github_comments: "all crators not covered"` on `EVAL-0083` (`test`), `EVAL-0091` (`test`), `EVAL-0036` (`val`), `EVAL-0040` (`val`), `EVAL-0044` (`val`), `EVAL-0087` (`val`).
- **Heavy Deep-Shadow Fraction (`>40%` dark shadow):** Several rejected `moon_crater0472` (`test`) and `moon_crater0031` (`val`) tiles exhibit severe dark-shadow fractions (`EVAL-0042`: `0.6932`, `EVAL-0030`: `0.6639`, `EVAL-0035`: `0.6050`, `EVAL-0044`: `0.5704`, `EVAL-0050`: `0.5151`, `EVAL-0047`: `0.4384`).
- **Low-Instance / Edge Tiles in `moon_fresh3`:** `7` of `10` disputed `moon_fresh3` `test` tiles contain `1`–`12` instances.

*Scientific Caution:* Simply excluding all difficult/shadowed/incomplete tiles from `val`/`test` without independent adjudication would introduce selection bias by inflating metrics on easy sunlit terrain. Therefore, `EXP-C`'s `44 val / 54 test` results are preserved as historical baseline benchmarks tied to the `9285211d...` dataset version.

---

## 4. Independent Evaluation Protocol for Subsequent Model Development (`E01`+)

Because `EXP-C`'s metrics on the `54`-tile `shared_evaluation_v1/test` split were observed on `2026-12-08`, all subsequent model development (`E01`, `E02`, `E04`, `E05`, `E08`) **MUST** follow this strict protocol:

1. **All Hyperparameter & Architecture Selection Uses `val` ONLY (`44` tiles):** Never inspect `test` metrics while training, sweeping thresholds, choosing inference methods, or picking among `E01`/`E02`/`E04`/`E05`/`E08`. Report `val` scores on BOTH:
   - **Full `val` (`44` tiles)** — directly comparable to historical `EXP-A/B/C`.
   - **Consensus `val` (`34` unanimous identical tiles)** — sensitivity check unaffected by label/QC disagreements.
2. **Third-Reviewer Tie-Breaker Before Frozen Post-`EXP-C` Assessment:** Have an independent reviewer adjudicate the `25` high-priority rows in `disagreement_queue.csv` (recording shadow-aware incomplete coverage masks rather than silently discarding hard terrains).
3. **One-Time Frozen Final Check (`shared_evaluation_v1/test` + Independent Out-of-Region Benchmark):** Because `54`-tile `test` was observed once by `EXP-C`, label `shared_evaluation_v1/test` checks on post-`EXP-C` models as *controlled historical comparison against `EXP-C`* on the same split, and supplement with an unexposed evaluation crop / Apollo 17 independent human-annotated AOI before claiming **G1** generalization.
