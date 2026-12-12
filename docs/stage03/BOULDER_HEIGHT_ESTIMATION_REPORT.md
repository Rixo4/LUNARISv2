# LUNARIS V3.1 — Stage 03E Conditional Height Estimation & Validation Report

**Modules:** [shadow_measurement.py](file:///C:/FILES/LUNARIS/science/photometry/shadow_measurement.py), [terrain_correction.py](file:///C:/FILES/LUNARIS/science/photometry/terrain_correction.py), [height_estimation.py](file:///C:/FILES/LUNARIS/science/photometry/height_estimation.py), [validation.py](file:///C:/FILES/LUNARIS/science/photometry/validation.py)  

---

## 1. Conditional Formulations Implemented

- **Flat-Terrain Conditional (`FLAT_TERRAIN_CONDITIONAL`):**
  $$H = L_{\text{shadow}} \tan(90^\circ - i_{\text{sphere}})$$
- **DEM Terrain-Corrected Conditional (`TERRAIN_CORRECTED_CONDITIONAL`):**
  $$H = L_{\text{shadow}} \tan(90^\circ - i_{\text{sphere}}) + z_{\text{shadow\_tip}} - z_{\text{boulder\_base}}$$
  Enforces matching lunar sphere vertical reference (`1,737,400 m`), prevents double-counting when `incidence_reference == "local_terrain_relative"`, rejects non-positive inconsistent heights cleanly (`height_m = null`), and never infers height from horizontal boulder diameter.

---

## 2. Analytical Synthetic Mathematical Validation Suite (`evaluate_synthetic_suite`)

Verified across rotations, non-square pixels, and uphill/downhill terrain slopes:

| Validation Case | True Height (m) | Expected Shadow (m) | Measured Shadow (m) | Estimated Height (m) | Abs Error (m) | Method |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `flat_60inc_90az` | `5.00` | `8.6603` | `8.7775` | **`5.0677`** | `0.0677` | `FLAT_TERRAIN_CONDITIONAL` |
| `flat_75inc_210az` | `3.50` | `13.0622` | `13.2790` | **`3.5581`** | `0.0581` | `FLAT_TERRAIN_CONDITIONAL` |
| `rotated_25deg` | `4.20` | `9.0069` | `9.3306` | **`4.3509`** | `0.1509` | `FLAT_TERRAIN_CONDITIONAL` |
| `nonsquare_px` (`0.4x0.8 m`) | `4.00` | `6.9282` | `7.4600` | **`4.3070`** | `0.3070` | `FLAT_TERRAIN_CONDITIONAL` |
| `uphill_slope` (`+1.5 m`) | `6.00` | `9.6503` | `9.7775` | **`6.0790`** | `0.0790` | `TERRAIN_CORRECTED_CONDITIONAL` |
| `downhill_slope` (`-1.5 m`) | `5.00` | `13.9393` | `14.2775` | **`5.1213`** | `0.1213` | `TERRAIN_CORRECTED_CONDITIONAL` |

**Validation Scope Distinction:** These synthetic benchmarks confirm **mathematical & coordinate-transform correctness only (`IMPLEMENTED_AND_TESTED`)** — physical height accuracy on real lunar regolith cannot be established (`SCIENTIFICALLY_VALIDATED`) until paired single-orbit illuminated imagery with independent ground-truth height references is evaluated.
