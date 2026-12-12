# LUNARIS V3.1 — Stage 03F Observed Apollo 17 Size-Frequency Report

**Source Raster:** `orthomosaic.tif` (`0.6 m/px`, `IAU_2015:30100`)  
**Detector / Profile:** `EXP-C YOLO26s-seg` / `regional_scan` (`G1_NOT_PASSED_FALLBACK_ACTIVE`)  
**Valid Surveyed Area (Coverage-Verified):** `253,706.748 m^2` (`0.253707 km^2`, not uncorrected nominal raster extent)

## 1. Observed Descriptive Statistics (`N = 237`)
- **Equivalent Circular Diameter (`equivalent_diameter_m`):**
  - `min`: `1.5868 m`, `q25`: `2.988 m`, `median`: `3.7368 m`, `mean`: `4.2252 m`, `p90`: `6.7663 m`, `max`: `13.4645 m`.
- **Maximum Feret Diameter (`feret_max_m`, reported separately):**
  - `min`: `2.1616 m`, `median`: `5.0881 m`, `mean`: `5.4699 m`, `p90`: `8.5234 m`, `max`: `17.7244 m`.
- **Mapped Surface Density & Fractional Area:**
  - `total_density_per_100m2`: `0.093415 / 100 m^2` (`934.15 / km^2`)
  - **Summed Per-Boulder Polygon Area:** `3,990.4129 m^2` -> **`1.5728%`** (`0.015728`)
  - **Unioned Non-Overlapping Occupied Area (Stage 03C `unary_union` clipped to AOI):** `3,989.3341 m^2` -> **`1.5724%`** (`1.0788 m^2` difference from merging adjacent overlapping masks across 237 -> 235 components + AOI boundary clipping)
  - Non-empty R10 logarithmic size bins (`10^0.1 ≈ 1.2589`): `10` bins.

## 2. Invariants Maintained
- Equivalent circular diameter and maximum Feret diameter are never averaged or merged.
- All densities use exact AEQD coverage-verified area (`253,706.748 m^2`).
- Detailed bin table exported in [apollo17_population_summary.json](file:///C:/FILES/LUNARIS/science/reports/apollo17_population_v1/apollo17_population_summary.json).
