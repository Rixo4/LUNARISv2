# LUNARIS V3.1 — Stage 03D Visibility & Shadow Proxy Report

**Module:** [visibility.py](file:///C:/FILES/LUNARIS/science/uncertainty/visibility.py)  
**Outputs:** `visibility_proxy.tif` (`uint8`: `0=outside, 1=clear, 2=candidate_dark_shadow, 3=low_contrast`) and `visibility_quality.tif` (`float32` normalized contrast proxy)  

---

## 1. Methodology & Native-Scale Discipline

1. Operates on native `0.6 m/px` `orthomosaic.tif` luminance **before** resampling to the `1.0 m` analysis grid.
2. Computes exact local contrast (`std_local` over a `15 x 15 px` ~ `9 x 9 m` rolling window via $O(H\cdot W)$ integral images) plus histogram percentiles and Otsu threshold.
3. Segments candidate dark/shadow regions below the adaptive threshold (`27.0` DN on Apollo 17), applies `3 x 3` morphological open/close smoothing, and removes tiny fragments `< 16 px`.
4. Flags low-contrast ambiguous regions (`std_local < 3.5` DN on Apollo 17) independently from dark connected components.

---

## 2. Apollo 17 Observed Results (`840 x 840` Native -> `504 x 504` Metric Grid)

| Visibility Class | Cell Count | Observed Fraction |
| --- | ---: | ---: |
| `1: CLEARLY_OBSERVABLE` | `239,368` | **`94.233%`** |
| `2: CANDIDATE_SHADOW_OBSCURED` (`213` connected components) | `14,610` | **`5.752%`** |
| `3: LOW_CONTRAST_AMBIGUOUS` | `38` | **`0.015%`** |
| `0: OUTSIDE_VALID_COVERAGE` | `0` | `0.000%` |

---

## 3. Explicit Scientific Limitations

- `100%` valid finite raster pixels (`valid_raster_fraction = 1.0`) did **NOT** imply `100%` observable terrain: **`5.767%`** of Apollo 17 exhibited shadow-suspect or low-contrast degradation (concentrated inside the NE and interior crater walls).
- Dark pixels do **NOT** prove physical shadows when local albedo darkens or when solar incidence/azimuth and physical shadow truth are absent; outputs remain explicitly flagged **`is_provisional_proxy = True`**.
