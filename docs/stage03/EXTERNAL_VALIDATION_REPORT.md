# LUNARIS V3.1 — Stage 03F External Validation & Synthetic Verification Report

## 1. Local External Validation Audit (`Apollo 17 504x504 m AOI`)
- **`has_validated_external_reference`:** **`false`**
- **Checked Sources:**
  1. **Higher-res `<0.5 m/px` single-frame LROC NAC check imagery:** Not bundled locally (`0.6 m/px` mosaic only).
  2. **Human-reviewed local boulder catalogue overlapping AOI:** Stage 01/02 review tiles are separate crater datasets (`shared_evaluation_v1`, 25 disputed tiles open); zero overlap with Apollo 17 AOI.
  3. **Apollo 17 surface traverse / descent close-up counts:** No co-registered local surface pebble/boulder survey file in workspace.
  4. **LRO Diviner Radiometer (Bandfield et al. 2011):** Excluded as individual-rock ground truth (`~120–240 m/px` thermal areal fraction only, `individual_rock_ground_truth = false`).
  5. **Published external site fits (Watkins 2019, Wang/Wu 2018):** Distinct geological regions/resolutions/definitions; prohibited as local proof.

## 2. Analytical Synthetic Parameter-Recovery Suite (Code Verification Only)
Executed via [evaluate_synthetic_population_suite](file:///C:/FILES/LUNARIS/science/population/validation.py) (`seed = 2026`):
- **`synthetic_power_law_b2p4`** (`N = 600`): true `b = 2.4000`, recovered `2.3873` (`|err| = 0.0127`, `KS p = 0.775`).
- **`synthetic_exponential_lam0p75`** (`N = 600`): true `lambda = 0.7500 m^-1`, recovered `0.7841 m^-1` (`|err| = 0.0341`, `KS p = 0.180`).
- **`synthetic_truncated_power_law_b1p9`** (`N = 600`, `[1.5, 16.0] m`): true `b = 1.9000`, recovered `1.8841` (`|err| = 0.0159`, `KS p = 0.730`).
- **`synthetic_completeness_thinned_power_law_b2p2`** (`N_true = 1000`, `N_obs = 336`): naive uncorrected `b = 1.2374`, completeness-weighted MLE **`b = 2.2149`** (`|err| = 0.0149`, recovered density `0.020904 / m^2` vs true `0.020000 / m^2`).
