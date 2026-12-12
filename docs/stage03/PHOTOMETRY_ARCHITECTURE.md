# LUNARIS V3.1 — Stage 03E PHOTON Shadow Photometry Architecture

**Branch:** `feature/stage03-geospatial`  
**Prior Stage Commits:** `382c3a3` (Stage 03A/03B), `3a3c2a3` (Stage 03C), `34e38e0` (Stage 03D)  
**Workspace:** `C:\FILES\LUNARIS`  

---

## 1. Module Design (`science/photometry/`)

Stage 03E builds modular shadow-photometry and boulder-height estimation while reusing Stage 03D native visibility segmentation, Stage 03A/03B 6-parameter affine/CRS/AEQD transformations, and cached Stage 02 boulder detections (zero repeated AI inference):

| Module | Responsibility |
| --- | --- |
| `solar_geometry.py` | `SolarGeometrySpec` validation, incidence-to-elevation conversion, ISIS3->geographic azimuth transform, full affine pixel anti-solar projection |
| `metadata.py` | Apollo 17 LROC mosaic provenance audit & versioned multi-illumination observation schema |
| `shadow_detection.py` | Reuses Stage 03D native visibility proxy, PCA orientation, ring contrast, crater/terrain dark separation |
| `shadow_association.py` | Shapely `STRtree` anti-solar cone matching returning `DIRECTION_CONSISTENT`, `AMBIGUOUS`, `MULTIPLE_CANDIDATES`, `SHADOW_CLIPPED`, `SHADOW_NOT_FOUND`, `SOLAR_GEOMETRY_UNAVAILABLE` |
| `shadow_measurement.py` | Anti-solar ray intersection from boulder casting rim to shadow endpoint; geodesic `LunarLocalAEQD` length in metres; `< 2 px` subpixel rejection |
| `terrain_correction.py` | Samples DEM endpoint minus base elevation (`z_end - z_base`), guarding against double-counting local terrain incidence |
| `height_estimation.py` | `FLAT_TERRAIN_CONDITIONAL`, `TERRAIN_CORRECTED_CONDITIONAL`, `INSUFFICIENT_GEOMETRY`, `UNAVAILABLE` (never guesses heights from diameter) |
| `uncertainty.py` | Deterministic sensitivity bounds (`deterministic_sensitivity_NOT_statistical_ci`) + optional seeded Monte Carlo with documented sigmas |
| `validation.py` | Analytical synthetic scenes across rotations, non-square pixels, slopes, clipping, and competing candidates |
| `pipeline.py` | `Stage03EPhotometryPipeline` producing backward-compatible Stage 03E enriched catalogue & height-aware mission screening |

---

## 2. Methodological Safeguards & Caveats

- **Five-Pixel Detectability Floor:** Preserved strictly as a **provisional screening criterion** (`5.0 px` = `3.0 m` at `0.6 m/px`), NOT an empirically established limit.
- **Stage 03D Binomial Assumption Caveat:** Empirical Wilson score intervals in `DetectabilityRegistry` assume binomial independence across instances and do **not** fully account for within-tile or within-region geographic correlation across the `3` validation crater groups.
- **Stage Status:** `IMPLEMENTED_AND_TESTED` (analytical/synthetic verification complete; Apollo 17 physical heights remain unvalidated `null` without single-acquisition solar geometry). Stage 03F and 03G remain outstanding.
