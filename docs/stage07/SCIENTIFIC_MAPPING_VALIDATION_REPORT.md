# Stage 07B — Scientific Mapping Validation Report (`Gate G2`)

**Audit Date:** 2026-12-10 (`Task 16`)  
**Formal Gate G2 Status:** **`NOT_PASSED`** (`scientifically_validated = false`)

---

## 1. Known-Scale Synthetic & Geometric Accuracy (`COMPLETE_AND_VERIFIED`)

| Verification Test / Report | Test Condition | Observed Measured Error | Acceptance Bound |
| --- | --- | --- | --- |
| **Lunar Coordinate Roundtrip** (`science/tests/test_stage03_geospatial.py`, `LUNAR_CRS_REPORT.md`) | Apollo 17 `840x840` `0.6 m/px` (`IAU_2015:30100`, `R=1,737,400 m`, 25-point grid) | `max_pixel_error_px = 1.58e-09 px`; `max_projected_error_m = 9.39e-10 m`; `max_surface_error_m = 9.64e-11 m` | `pyproj 3.8.0` parity `< 1e-8°` / `< 1e-6 m` |
| **Rotated Non-Square Geometry** (`test_03`) | `30°` rotated `20x10 px` @ `0.5 x 1.0 m` (`10 x 10 m` true) | `pixel_area = 200.0` (tol `1e-3`), `area_m2 = 100.0` (`delta=0.1`), `feret_min_m = 10.0` (`delta=0.02`), `feret_max_m = hypot(10,10)` (`delta=0.02`), `aspect_ratio = 1.0` (`delta=0.01`) | Within exact tolerances |
| **Polar AEQD Accuracy** (`test_04`) | South Pole (`-89°`), `r = 25 m` circle | `feret_min_m`, `feret_max_m = 50.0` | `delta = 0.05` |
| **Control-Point Affine Registration** (`test_06`) | 3 non-collinear GCPs | `gcp_rmse_m = 0.0` (8 decimal places) | Exact affine fit |
| **Cross-Layer Terrain Registration** (`apollo17/validation_report.json`) | Ortho (`0.6 m/px`) vs DEM/coverage (`2.0 m/px`, `504x504 m`) | `origin_dx_m = -1.097e-06 m`, `origin_dy_m = +1.556e-07 m`, Euclidean `1.108e-06 m`, `99.99999975%` overlap | `< 0.05 m` tolerance; RGB browse `slope.tif` excluded (`numeric_physical_values=False`) |
| **Clearance EDT vs Exact Shapely** (`CLEARANCE_VALIDATION_REPORT.md`) | `1.0 m` raster EDT vs exact Shapely `STRtree` (`n=250` cells) | `MAE = 0.2407 m`, `RMSE = 0.2916 m`, `P95 = 0.5288 m`, `Max = 0.7062 m` | Inside `0.7071 m` half-pixel diagonal bound |
| **Synthetic Shadow Height** (`BOULDER_HEIGHT_ESTIMATION_REPORT.md`) | 6 synthetic cases (non-square `0.4x0.8 m` `4.00 m` true) | `max_height_error_m = 0.3070 m` (`est = 4.3070 m`) | Real Apollo 17 = `null` (`SOLAR_GEOMETRY_UNAVAILABLE`) |
| **Synthetic Population Recovery** (`EXTERNAL_VALIDATION_REPORT.md`) | 4 synthetic distributions (`N=600`/`1000`) | `max_abs_param_error = 0.0341` (`exponential lambda = 0.7500` true, `0.7841 m^-1` est) | Real Apollo 17 = `COMPLETENESS_UNESTABLISHED`, `DESCRIPTIVE_ONLY` |

---

## 2. Dynamic Hazard & Physical Outline Distinctions

- **Density & Unioned Abundance:** Moving-window density divides strictly by **valid observed area** (`nodata` windows exceeding threshold marked `UNKNOWN`), and rock abundance uses geometric Shapely union (`3,989.33 m^2` unioned vs `3,990.41 m^2` summed polygons on Apollo 17).
- **High-Hazard Precedence & Unknown Protection:** Mapped `HIGH_MAPPED_HAZARD` stays visible regardless of missing terrain; `UNKNOWN` prevents unqualified `LOW_MAPPED_HAZARD` (`safeguard_low_hazard_supported = false` when `G1 = NOT_PASSED`).
- **Real Reviewed Measurement Accuracy:** On `EXP-C` `val` (`2,803` GT reviewed projected outlines), `adaptive_multiscale` achieves `eq_diam MAE = 0.6510 m` (`bias = -0.0921 m`) and `feret MAE = 0.8920 m` (`bias = +0.2697 m`). These measure projected mask outlines against human outlines, **not** independent field measurements of physical boulder extent or subsurface burial.

---

## 3. Why Gate G2 Remains `NOT_PASSED`

1. Upstream `G1` is `NOT_PASSED` (`EXP-C` provisional fallback active).
2. Apollo 17 orthomosaic combines 6 NAC strips with distinct illumination (`SOLAR_GEOMETRY_UNAVAILABLE`), preserving all `237` individual boulder heights as `null`.
3. Unresolved boulder population extrapolation lacks empirical detection completeness and co-located `<0.3 m/px` independent ground truth (`official_unresolved_exposure = null`).
