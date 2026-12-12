# LUNARIS V3.1 — Stage 03C Dynamic Hazard Classification & Safeguard Report

**Modules:** [thresholds.py](file:///C:/Users/shrih/../../C:/FILES/LUNARIS/science/hazards/thresholds.py), [classification.py](file:///C:/FILES/LUNARIS/science/hazards/classification.py), [explanations.py](file:///C:/FILES/LUNARIS/science/hazards/explanations.py)  

---

## 1. Numeric Class Codes (`hazard_classification.tif`)

| Code | Class Label | Color Mapping | Semantics |
| --- | --- | --- | --- |
| `0` | `LOW_MAPPED_HAZARD` | `#2a9d8f` (Teal) | All criteria strictly `< low_upper`, sufficient coverage, valid terrain (if inclusive), uncertainty margins clear, AND validated G1 + detectability support |
| `1` | `CAUTION` | `#e9c46a` (Amber) | Sufficient evidence, no hard high violation, and at least one metric in `[low_upper, high_above]` (boundary equalities belong here!) or `measurement + uncertainty >= low_upper` |
| `2` | `HIGH_MAPPED_HAZARD` | `#d62828` (Red) | Hard exceedance (`> high_above` or `< clearance_hard_high_m` or forbidden overlap), preserved even when other observations or coverage are partial/missing |
| `3` | `UNKNOWN` | `#6c757d` (Slate) | Insufficient coverage (`< 80%`), outside observed footprint, missing required DEM slope (terrain-inclusive), OR unsupported detectability / unvalidated G1 detector |
| `255` | `Raster NoData` | — | Reserved file NoData tag (`observed_mask=False` cells inside grid bounds are explicitly `3` `UNKNOWN` with `OUTSIDE_OBSERVED_AREA`) |

---

## 2. Classification Precedence Rules (`classification.py`)

1. **Hard High-Hazard Precedence:** Excess diameter (`observed_window_max > high_above`), excess density, excess slope (when `terrain_inclusive`), violated hard clearance, or forbidden overlap produces `HIGH_MAPPED_HAZARD (2)` even on partial-coverage boundary windows or missing DEM (`test_05`). Independent quality flags (`INSUFFICIENT_COVERAGE`, `DETECTABILITY_UNSUPPORTED`, `TERRAIN_DATA_UNAVAILABLE`) remain preserved in `hazard_reason_flags.tif`.
2. **Evidence & Detectability Safeguard (`UNKNOWN`):** Absent a known high hazard, ANY cell lacking required coverage (`< 0.80`), DEM slope (when `terrain_inclusive`), G1 validation (`require_g1_validated_detector=True` with `scientifically_optimized=False`), or detectable resolution (`min_detectable_px * gsd > mission_critical_diameter_m`) maps strictly to `UNKNOWN (3)`.
3. **Caution Band + Equality & Uncertainty Handling:** Exact boundary values (`== low_upper` or `== high_above`) classify as `CAUTION (1)`, and if `window_max_diameter_plus_uncertainty_m >= low_upper`, `MEASUREMENT_NEAR_THRESHOLD` prevents `LOW_MAPPED_HAZARD`.
4. **Strict Low-Hazard Qualification:** Requires all criteria, coverage, terrain (if inclusive), and G1/detectability checks to pass simultaneously.

---

## 3. Resolution-Aware Safeguard Impact on Apollo 17 (`EXP-C`, `0.6 m/px`)

- At `0.6 m/px`, the provisional `5 px` detectability floor is **`3.00 m`**. For Scenario A (`2.00 m` mission-critical limit) and Scenario B (`1.50 m`), `3.00 m` exceeds the mission-critical diameter.
- Furthermore, `EXP-C` has **`scientifically_optimized = False`** (`G1_NOT_PASSED_FALLBACK_ACTIVE`).
- Even in Scenario C (`mission_critical_diameter_m = 3.00 m`), because `EXP-C` has not passed G1, Stage 03C refuses to render zero-detection zones as green `LOW_MAPPED_HAZARD` (`0.0%` false-safe terrain across all three scenarios).

---

## 4. Machine-Readable Reason Bit Flags (`hazard_reason_flags.tif`, `uint32`)

`BOULDER_DIAMETER_EXCEEDED` (bit 0), `BOULDER_DENSITY_EXCEEDED` (1), `TERRAIN_SLOPE_EXCEEDED` (2), `CLEARANCE_VIOLATED` (3), `BOULDER_DIAMETER_CAUTION` (4), `BOULDER_DENSITY_CAUTION` (5), `TERRAIN_SLOPE_CAUTION` (6), `CLEARANCE_CAUTION` (7), `MEASUREMENT_NEAR_THRESHOLD` (8), `INSUFFICIENT_COVERAGE` (9), `OUTSIDE_OBSERVED_AREA` (10), `DETECTABILITY_UNSUPPORTED` (11), `TERRAIN_DATA_UNAVAILABLE` (12), `NO_MAPPED_BOULDERS_IN_WINDOW` (13), `FORBIDDEN_GEOMETRY_OVERLAP` (14).
