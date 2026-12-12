# UI-07 — NAVIGATOR Completion Report

**Commit:** `959c116` on branch `feature/lunaris-obsidian-ui`
**Routes Implemented:** `/mission` (`frontend/app/mission/page.tsx`), `/simulation` (`frontend/app/simulation/page.tsx`)

## 1. Mission Planner (`/mission`)
- **Secondary Navigation (`role="tablist"` inside `<main>`):**
  - `Landing Sites` (`?tab=landing`): Illustrative lander preset selector, Strict Scientific vs Exploratory Mapped-Only screening gate, Baseline Overlay switcher (`lunaris_exact_footprint`, `fixed_threshold`, `centre_point`), ranked candidates list, baseline method comparison table, and collapsible `MissionCompatibilityPanel`.
  - `Footprint Optimization` (`?tab=footprint`): Interactive SVG `FootprintSvgPreview` (`body_width_m`, `body_length_m`, `horizontal_clearance_margin_m`, `theta_deg` slider) with explicit badge separating **DRAFT PREVIEW (LOCAL SVG)** from **COMPUTED SE(2) RESULT**, custom lander geometry overrides, and honest `3D Underbody Height Clearance Gate` abstention (`height_m = null`).
  - `Rover Navigation` (`?tab=rover`): Illustrative rover preset selector, start/destination pixel inputs, interactive map point pickers (`roverPickTarget`), A* route execution, computed route summary, and Recharts segment slope chart rendered strictly from real `segment_checks` / `elevation_profile_m` data.
- **Large 2D Terrain Viewport (`Regional2DCanvas`):** Displays orthomosaic, slope, or hazard composite overlays with boulder footprints, landing candidate footprints, and rover waypoints.

## 2. Simulation Lab (`/simulation`)
- **Secondary Navigation (`role="tablist"` inside `<main>`):**
  - `Touchdown Simulation` (`?tab=touchdown`): Large `Regional2DCanvas` showing 1σ/95%/3σ dispersion contours + sampled touchdown points linked to `SimulationPanel`.
  - `Scenario Comparison` (`?tab=compare`): Full `MissionComparePanel` for creating, duplicating, and running paired seeded scenario comparisons.
  - `Sensitivity Analysis` (`?tab=sensitivity`): Discrete Recharts bar comparison across evaluated candidates (`P(H)`, `P(U)`, `P(H ∪ U)`) without fabricated continuous interpolation.
  - `Candidate Rankings` (`?tab=rankings`): Tabular ranking of simulated candidates with `Pareto` badges, `P(H)`, `P(U)`, `P(H ∪ U)`, median clearance, and `Inspect Map` action.
- **Exposure Honesty:** KPI tiles and result panels explicitly separate `P(H)` (mapped obstacle), `P(U)` (unknown / outside AOI), `P(H ∩ U)` (overlap), and `P(H ∪ U)` (combined exposure).
