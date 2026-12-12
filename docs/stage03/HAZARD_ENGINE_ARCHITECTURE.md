# LUNARIS V3.1 — Stage 03C Dynamic Hazard Engine Architecture

**Branch:** `feature/stage03-geospatial`  
**Stage 03A/03B Checkpoint Commit:** `382c3a3` (`382c3a3dd9da044e701fda533bb4a3ea11b5b87d`)  
**Workspace:** `C:\FILES\LUNARIS`  

---

## 1. Pipeline Separation & Dependency-Aware Caching (`Task 11`)

Stage 03C strictly isolates expensive AI inference and geospatial vector measurement from interactive hazard recalculation:

```text
Source imagery (orthomosaic.tif, 0.6 m/px)
    ↓
Stage 02 AI inference (EXP-C fallback; G1_NOT_PASSED_FALLBACK_ACTIVE)
    ↓
Immutable Stage 03A/03B BoulderAnalysisResult catalogue (237 boulders)
    ↓
Cached Scientific Evidence Layers (1.0 m metric grid, density, union abundance,
    Feret obstacle size, EDT clearance, 2.0 m DEM slope, coverage fraction)
    ↓
Editable HazardThresholdConfig (cutoffs & analysis mode)
    ↓
Recomputed 4-Class Hazard Classification + uint32 Reason Flags + Summary
```

### Cache Invalidation Keys (`Stage03HazardPipeline`)
- **`_grid_cache`:** Keyed by `(source_sha256, cell_size_m, coverage_sha256)`.
- **`_evidence_cache`:** Keyed by `(source_sha256, detection_revision_hash, model_id, checkpoint_sha256, profile_id, dem_sha256, coverage_sha256, forbidden_sig, evidence_key_dict)` where `evidence_key_dict` tracks `window_width_m`, `window_height_m`, `cell_size_m`, `obstacle_buffer_m`, `min_boulder_diameter_m`, `min_confidence`, `include_below_detectability_floor`, and `diameter_metric`.
- Modifying diameter, density, slope, or clearance cutoffs (`Scenario A <-> B <-> C`) hits `_evidence_cache` in **`13–17 ms`** with **zero AI re-inference** and zero density/union/EDT recomputation.

---

## 2. Module Map (`science/hazards/`)

| Module | Responsibility |
| --- | --- |
| `grid.py` | Georeferenced metric analysis grid (`1.0 m` default cell aligned to source `IAU_2015:30100`, spherical AEQD surface cell area, valid `observed_mask`) |
| `density.py` | 2D integral-image moving-window centroid density normalized strictly by valid observed area + exact brute-force benchmark reference |
| `abundance.py` | Shapely `unary_union` + `STRtree` non-overlapping rock area, global/window fraction & percent, mapped-vs-total caveat |
| `obstacle_size.py` | Window `max_feret_m`, `max_equivalent_diameter_m`, uncertainty upper bound, mean diameter, size bands (`<2`, `2–4`, `>4 m`), unmasked edge max for Precedence Rule 1 |
| `clearance.py` | Rasterized obstacle occupancy (`0/1/2/255`), SciPy `distance_transform_edt` obstacle & unknown-edge distances, exact Shapely `STRtree` accuracy audit |
| `terrain.py` | Registered native `2.0 m/px` DEM elevation & finite-difference slope resampling onto analysis grid (`NaN` on NoData, never `0°`) |
| `thresholds.py` | Editable, validated `HazardThresholdConfig` (`Scenario A/B/C` presets + `terrain_inclusive` / `boulder_only` modes) |
| `classification.py` | Precedence-enforced 4-class mapping (`LOW=0`, `CAUTION=1`, `HIGH=2`, `UNKNOWN=3`) & Stage 02/GSD detectability safeguards |
| `explanations.py` | Stable `uint32` reason-flag bitmasks (`15` codes) + per-cell interactive inspection payload `explain_analysis_cell` |
| `pipeline.py` | `Stage03HazardPipeline` cache orchestrator, `.venv-geo` GeoTIFF exporter (`.gitignore`-excluded `*.tif`), and Matplotlib PNG plots |
