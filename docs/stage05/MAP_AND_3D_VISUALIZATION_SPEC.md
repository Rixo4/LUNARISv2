# LUNARIS V3.1 — Stage 05 Map & 3D Lunar Visualization Specification

## 1. Dual Visualization Modes (Respecting Tier A vs. Tier B)
- **Tier A (`coordinate_system_mode === "lunar_georeferenced"`):** Supports both **2D Orthorectified Lunar Canvas** and **3D CesiumJS Lunar Ellipsoid** (`R = 1,737,400 m` sphere — NEVER initialize default Earth WGS84!). Use `/terrain/metadata` and `/terrain/grid` for vertical terrain displacement with an explicit user control for `vertical_exaggeration_default` (default `1.0x`, labeled honestly as `2.0 m/px` macro DEM resolution).
- **Tier B (`coordinate_system_mode === "image_local"`):** **Disable 3D Lunar Globe mode automatically!** Render strictly inside **2D Image-Local Canvas** using pixel/metre coordinates without fake lon/lat graticules.

## 2. Layer Styling & Alpha Rules (Stage 04D Backend Match)
- **Dynamic Hazards (`hazard_classification`):**
  - `0: LOW_MAPPED_HAZARD` -> `#2A9D8F` (Teal — **only** unlocked when G1 + detectability allow)
  - `1: CAUTION` -> `#E9C46A` (Amber)
  - `2: HIGH_MAPPED_HAZARD` -> `#D62828` (Crimson)
  - `3: UNKNOWN` -> `#6C757D` (Slate Gray — **must never appear green/low-hazard!**)
  - `NoData` -> Transparent (`RGBA = [0,0,0,0]`)
- **Vector Simplification:** Request `/boulders/spatial?geometry_mode=simplified&simplify_tolerance_px=2.0` for overview zoom, switching cleanly to `geometry_mode=full` when zoomed in or inspecting an individual boulder.
- **Scale Honesty Badge:** Display `Native Imagery Resolution: 0.6 m/px | Native DEM Resolution: 2.0 m/px` on terrain views (`resolves_individual_boulders: false`).

