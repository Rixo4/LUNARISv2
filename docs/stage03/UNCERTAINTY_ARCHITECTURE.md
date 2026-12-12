# LUNARIS V3.1 — Stage 03D Quantitative Uncertainty & Mission Compatibility Architecture

**Branch:** `feature/stage03-geospatial`  
**Stage 03A/03B Commit:** `382c3a3` | **Stage 03C Commit:** `3a3c2a3`  
**Workspace:** `C:\FILES\LUNARIS`  

---

## 1. End-to-End Scientific Flow (`Task 11`)

```text
Immutable imagery & DEM (Apollo 17 0.6 m/px & 2.0 m/px, IAU_2015:30100)
       ↓
AI predictions (EXP-C fallback or future Stage 02 checkpoint via LunarBoulderDetector)
       ↓
Measured boulder catalogue (immutable Stage 03A/03B catalogue + raw snapshots)
       ↓
Cached hazard evidence (`Stage03HazardPipeline`: 1.0 m grid, density, union abundance, EDT, DEM slope)
       ↓
Stage 03D Uncertainty & Detectability Analysis:
  - coverage.py        -> valid raster coverage vs observable terrain
  - visibility.py      -> provisional intensity/local-contrast shadow proxy
  - detectability.py   -> versioned Stage 02 stratified empirical recall registry + Wilson CI
  - confidence.py      -> OOF Stage 02 calibration lookup with strict checkpoint/profile guards
  - measurement.py     -> deterministic +/-0.5 px & registration sensitivity vs cutoffs
  - terrain.py         -> coarse DEM slope/elevation availability (height_m: null)
       ↓
Mission-specific compatibility & interval propagation (`compatibility.py` + `propagation.py`)
       ↓
Explainable GeoTIFF layers (`uint8`/`uint32`/`float32`, Moon CRS) + JSON + PNG maps
```

---

## 2. Caching & Invalidation (`Stage03DUncertaintyPipeline`)

- **`_visibility_cache`:** Keyed by `(source_sha256, coverage_sha256, grid_shape, vis_version, dark_quantile, contrast_window_px, has_validated_solar_geometry)`.
- **`_measurement_cache`:** Keyed strictly by `(evidence_cache_key, diameter_low_upper_m)` — intentionally decoupled from `MissionRequirements` cutoffs so switching `MissionRequirements` (`General 2.0 m` <-> `Small Rover 0.3 m` <-> `Large Lander 4.0 m`) hits ALL upstream caches cleanly (`uncertainty_cache_hit = True`, `ai_inference_reexecuted = False`, **`33.8–38.3 ms`** warm recalculation on Apollo 17).
- Changing `checkpoint_sha256`, `profile_id`, `detection_revision`, `visibility_config`, or `source_raster` cleanly invalidates only the affected downstream caches.
