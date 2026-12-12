# LUNARIS V3.1 — Stage 03D Physical Measurement Uncertainty Report

**Module:** [measurement.py](file:///C:/FILES/LUNARIS/science/uncertainty/measurement.py)  

---

## 1. Deterministic Sensitivity Bounds

Each boulder carries deterministic lower/upper physical interval bounds computed strictly from Stage 03B half-pixel boundary quantization ($\Delta A = \pm 0.5\cdot\text{GSD}\cdot P$) plus any measured cross-layer registration offset (never fabricated statistical confidence intervals):

- `[d_low_m, d_high_m] = [max(0, d_nom - half_px_err - reg_unc), d_nom + half_px_err + reg_unc]`
- Evaluated deterministically against mission cutoffs:
  - `CLEARLY_BELOW_THRESHOLD` (`d_high_m < threshold`)
  - `INTERSECTS_THRESHOLD_UNCERTAINTY` (`d_low_m <= threshold <= d_high_m`)
  - `CLEARLY_EXCEEDS_THRESHOLD` (`d_low_m > threshold`)
  - `UNRELIABLE_OR_UNAVAILABLE` (missing GSD or missing measurement)

## 2. Apollo 17 Observed Distributions (`237` Boulders)

- **Scenario A (`2.0 m` cutoff, `0.6 m/px`):** `0` clearly below, **`14` intersect threshold uncertainty** (flagging **`1,352`** analysis grid cells with `MEASUREMENT_THRESHOLD_OVERLAP`), `223` clearly exceed `2.0 m`.
- **Scenario B (`0.3 m` cutoff):** `237 / 237` clearly exceed `0.3 m`.
- **Terrain Evidence Quality (`terrain_evidence_quality.tif`):** All `254,016` cells tagged `1: COARSE_TERRAIN_CONTEXT_VALID` (`2.0 m/px` native DEM; `height_m` strictly `null` -> `HEIGHT_ESTIMATE_UNAVAILABLE` across all `254,016` cells).
