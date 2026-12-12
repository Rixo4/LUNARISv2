# LUNARIS V3.1 — Scientific Layer Integration (`LUNARIS SPECTRA`)

## Dynamic Layer Registry Consumption
`frontend/components/layers/LayerManagerPanel.tsx` organizes all layers returned dynamically by `GET /v1/analyses/{analysis_id}/layers` into 5 collapsible domain panels:
1. **Surface & Terrain:** `orthomosaic`, `dem_elevation`, `terrain_slope`, `observation_coverage`
2. **Obstacles & Boulders:** `boulder_polygons`, `boulder_centroids`, `physical_diameter`, `boulder_density`, `rock_abundance`, `obstacle_occupancy`, `obstacle_clearance`
3. **Uncertainty & Visibility:** `visibility_proxy`, `detectability_status`, `unknown_reason_mask`, `mission_compatibility`
4. **Hazard Assessment:** `hazard_classification`
5. **Scientific Research Layers:** `solar_photometry` (explicitly `NOT_AVAILABLE` / `SOLAR_GEOMETRY_UNAVAILABLE` offline), `population_sfd`, `calibration_report`

## Rendering Fidelity & Categorical Protection
- **No Smooth Blurring of Categorical Classes:** In `LunarCesiumViewer.tsx`, `categorical` and `bitmask` layers explicitly enforce `TextureMinificationFilter.NEAREST` and `TextureMagnificationFilter.NEAREST`. In `Regional2DCanvas.tsx`, `ctx.imageSmoothingEnabled = false` is applied to categorical and bitmask rasters so `CAUTION` vs `HIGH_MAPPED_HAZARD` vs `UNKNOWN` boundaries never blend into intermediate false colors.
- **Cache-Key Versioning:** Image URLs built via `lunarisApi.buildLayerPreviewUrl(...)` and `lunarisApi.buildLayerTileUrl(...)` include `v={desc.artifact_version}` (`h1 -> h2 -> h3`). Adjusting layer opacity updates `imgLayer.alpha` or `ctx.globalAlpha` in-place without refetching raster textures from the backend.
- **Progressive Tile Pyramid + Backdrop:** When viewing zoomed regions (`scale >= 0.8`), `Regional2DCanvas.tsx` draws the cached preview backdrop first and composites loaded `lunaris-local-pyramid-v1` tiles (`256x256`) above it cleanly, eliminating blank half-frames while tiles stream in.

## Point Inspection & Boulder Provenance Integration
- **Raster Point Inspection (`CellInspectorPanel.tsx`):** Clicking non-boulder terrain calls `GET /v1/analyses/{id}/layers/{activeInspectLayerId}/inspect` and displays focused cell coordinates (`[row, col]`, `(X, Y)` px, `(lon, lat)` IAU_2015), authoritative backend `hazard_classification`, `boulder_density_per_100m2`, `max_mapped_diameter_m`, `rock_abundance_fraction`, `mapped_clearance_m`, `slope_deg`, `elevation_m`, and `unknown_reason_flags`.
- **Boulder Catalogue & Vector Filtering (`BoulderInspector.tsx`):** Consumes `GET /v1/analyses/{id}/boulders/spatial` (`237` Apollo 17 candidates) with `min_confidence`, `min_diameter_m`, and `geometry_mode` (`simplified`, `full`, `centroid`) filters. Selecting any candidate calls `GET /v1/analyses/{id}/boulders/{boulder_id}` and displays physical metrics while preserving `height_m: null` (`"Unavailable (solar geometry missing)"`), uncalibrated status notes, and `detector score != safety` warnings.
- **Availability Honesty:** Layers reported as `MISSING_REQUIRED_DATA` or `NOT_AVAILABLE` render disabled toggles with explicit backend availability badges (`solar_photometry`, etc.).
