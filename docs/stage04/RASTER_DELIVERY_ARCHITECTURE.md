# Stage 04D Scientific Raster Delivery Architecture (`LUNARIS STREAM`)

**Layer & Inspection Service:** [visualization_service.py](../../backend/services/visualization_service.py)  
**Color Mapping:** [colormap.py](../../backend/services/colormap.py)  
**Tile Service:** [tile_service.py](../../backend/services/tile_service.py)  
**API Router:** [visualization.py](../../backend/api/v1/visualization.py)

---

## 1. Unified 19-Layer Registry

Exposes all 19 Stage 04D layers (`orthomosaic`, `boulder_polygons`, `boulder_centroids`, `physical_diameter`, `boulder_density`, `rock_abundance`, `obstacle_occupancy`, `obstacle_clearance`, `dem_elevation`, `terrain_slope`, `hazard_classification`, `observation_coverage`, `visibility_proxy`, `detectability_status`, `mission_compatibility`, `unknown_reason_mask`, `shadow_photometry`, `population_model`, `manual_review_overlay`), each carrying `layer_type`, `raster_kind`, `availability_status`, `units`, `crs_id`, `native_resolution_m`, `visualization_resolution_m`, `bounds_projected_m`, `bounds_lonlat_deg`, `zoom_range`, `tile_scheme_id`, `artifact_version`, `nodata_value`, `cog_available`, `legend`, `limitations`, and `provenance`.

## 2. Scientific Separation & Caching Rules

- **Numeric vs Visual Separation:** Styled PNG previews and pyramid tiles are strictly derived RGBA derivatives. Underlying numeric arrays and scientific point inspection (`/layers/{id}/inspect`) ALWAYS return original physical units (`metres`, `degrees`, `boulders / 100 m^2`, etc.) or `null` when unavailable/unobserved.
- **Discrete Hazard Colors:** `LOW_MAPPED_HAZARD` -> Green (`#22C55E`), `CAUTION` -> Amber (`#F59E0B`), `HIGH_MAPPED_HAZARD` -> Red (`#EF4444`), `UNKNOWN` -> Neutral Grey (`#94A3B8`), `NoData` -> transparent RGBA alpha=0.
- **Dependency-Scoped Caching:** Imagery/terrain tile caches (`orthomosaic`, `dem_elevation`, `terrain_slope`, `observation_coverage`, `visibility_proxy`) depend solely on source imagery hash + style hash, remaining `HIT` even when hazard thresholds change (`hazard_version` increments) and invalidate hazard tile caches cleanly.
