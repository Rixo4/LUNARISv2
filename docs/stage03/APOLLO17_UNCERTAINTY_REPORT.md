# LUNARIS V3.1 — Apollo 17 Stage 03D Uncertainty & Mission Compatibility Report

**Pipeline:** `python -m science.pipelines.apollo17_uncertainty_demo`  
**Output Directory:** `C:\FILES\LUNARIS\science\reports\apollo17_uncertainty_v1\`  
**Cache & AI Policy:** Reuses `237` cached `EXP-C` detections from `apollo17_exp_c_regional_v1/boulder_catalogue.json` (`150.44 ms` load; **zero** AI inference repeated).  

---

## 1. Mission Scenario Outcomes (`253,706.748 m²` Observed Area)

| Metric | Scenario A — General Screening (`2.0 m`) | Scenario B — Small Rover (`0.3 m`) | Scenario C — Large Lander (`4.0 m`) |
| --- | --- | --- | --- |
| **Nominal Object Extent @ `0.6 m/px`** | `3.3333 px` (`gt_3_to_5px`) | **`0.5000 px`** (`subpixel_lt_1px`) | `6.6667 px` (`gt_5_to_10px`) |
| **`geometry_feasible`** | `False` | `False` | **`True`** |
| **`empirical_recall_supported`** | `False` (`G1` pending & no `regional_scan` table) | `False` | `False` |
| **Overall Compatibility** | **`UNSUPPORTED`** | **`UNSUPPORTED`** | **`INSUFFICIENT_EVIDENCE`** |
| **Visibility (`clear / shadow / low contrast`)** | `94.233% / 5.752% / 0.015%` | `94.233% / 5.752% / 0.015%` | `94.233% / 5.752% / 0.015%` |
| **Propagated `HIGH_MAPPED_HAZARD`** | `41,232.21 m²` (**`16.252%`**) | `55,266.01 m²` (**`21.783%`**) | `41,232.21 m²` (**`16.252%`**) |
| **Propagated `UNKNOWN`** | `212,474.54 m²` (**`83.748%`**) | `198,440.74 m²` (**`78.217%`**) | `212,474.54 m²` (**`83.748%`**) |
| **Propagated `LOW_MAPPED_HAZARD` / `CAUTION`** | `0.0%` | `0.0%` | `0.0%` |
| **Cache Hit / AI Re-executed** | Cold / `False` | Partial / `False` | **`True` / `False`** |
| **Recalculation Runtime** | `36.22 ms` | `38.27 ms` | **`33.85 ms`** (`warm check: 37.82 ms`) |

---

## 2. Unknown-Reason Cell Counts (`254,016` Total Grid Cells)

- `MODEL_VALIDATION_PENDING`: `254,016` (A, B, C)
- `INSUFFICIENT_EVALUATION_SAMPLES`: `254,016` (A, B, C — `regional_scan` not benchmarked in `val`)
- `CALIBRATION_NOT_APPLICABLE`: `254,016` (A, B, C — `PROFILE_MISMATCH`)
- `HEIGHT_ESTIMATE_UNAVAILABLE`: `254,016` (A, B, C — `height_m: null`)
- `UNSUPPORTED_OBJECT_SIZE`: `254,016` (Scenario A) | `UNSUPPORTED_RESOLUTION`: `254,016` (Scenario B) | `0` (Scenario C)
- `SHADOW_SUSPECTED`: **`14,610`** (`213` connected dark components, `5.752%` of terrain)
- `LOW_LOCAL_CONTRAST`: **`38`** (`0.015%`)
- `MEASUREMENT_THRESHOLD_OVERLAP`: **`1,352`** (Scenarios A & C around `2.0 m` cutoff)

---

## 3. Exported Artifacts (`apollo17_uncertainty_v1/<scenario>/`)

- **9 Uncertainty GeoTIFFs + Propagated Hazard GeoTIFF** (`.gitignore`-excluded): `observation_coverage.tif`, `visibility_proxy.tif`, `visibility_quality.tif`, `resolution_limit.tif`, `detectability_status.tif`, `measurement_quality.tif`, `terrain_evidence_quality.tif`, `mission_compatibility.tif`, `unknown_reason_flags.tif`, `hazard_classification.tif`.
- **JSON & PNGs:** `uncertainty_summary.json`, `artifact_manifest.json`, `visibility_detectability_compatibility.png`, `uncertainty_diagnostics_and_sensitivity.png`, plus top-level `apollo17_uncertainty_scenarios_summary.json` and `apollo17_uncertainty_comparison.png`.
