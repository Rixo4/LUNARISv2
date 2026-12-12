# LUNARIS V3.1 — Dynamic Hazard Controls & Mission Compatibility Report

## Backend-Authoritative Hazard Thresholds (`HazardControlsPanel.tsx`)
All hazard classification thresholds run strictly on the Stage 04 backend (`POST /v1/analyses/{id}/hazards/recalculate`), with zero duplicated grid classification math in JavaScript:
- **Configurable Parameters:**
  - `mode`: `"terrain_inclusive"` | `"boulder_only"`
  - `diameter_metric`: `"feret_max_m"` | `"equivalent_diameter_m"`
  - `diameter_low_upper_m`, `diameter_high_above_m`
  - `density_low_upper_per_100m2`, `density_high_above_per_100m2`
  - `slope_low_upper_deg`, `slope_high_above_deg`
  - `obstacle_buffer_m`
- **Illustrative Presets:** `Conservative` (`1.5 / 3.0 m`, `1.5 / 4.0 /100m^2`, `4 / 8 deg`), `Default` (`2.0 / 4.0 m`, `2.0 / 5.0 /100m^2`, `5 / 10 deg`), `Permissive` (`2.5 / 5.0 m`, `3.0 / 6.0 /100m^2`, `7 / 12 deg`) — explicitly captioned as illustrative parameters, never certified lander criteria.
- **Race-Condition Protection:** `useHazardRecalculateMutation` cancels stale superseded requests using an `AbortController` and monotonic sequence counter (`seqRef`), invalidating `["hazard-summary", analysisId]`, `["layers", analysisId]`, `["analysis-status", analysisId]`, and `["analysis-detail", analysisId]` on latest response completion.
- **G1 Safe-Zone Safeguard Display:** Even under `Permissive` presets, when backend `safeguard_low_hazard_supported === false` (`EXP-C` unvalidated / `0.6 m/px` `5 px = 3.0 m` detectability floor), the UI faithfully displays `LOW MAPPED = 0%` alongside the explicit explanatory notice rather than showing green landing zones.

## Mission Compatibility Screening (`MissionCompatibilityPanel.tsx`)
Consumes `POST /v1/analyses/{id}/missions/assess` with configurable:
- `min_hazardous_diameter_m`
- `max_acceptable_slope_deg`
- `min_observation_coverage_fraction`
- `require_terrain_products`
- `require_obstacle_height`
- Illustrative screening profiles (`General (2.0m)`, `Rover (0.5m)`, `Lander (1.5m)`), accompanied by explicit notice that Stage 06 footprint simulation is not active.

## Live Headless Chrome Verification Evidence
- Updating `Diameter Caution Cutoff (m)` to `2.3` and submitting **Apply Thresholds** incremented `hazard_version` (`h2 -> h3`) in **`492 ms` UI round-trip** (`229.6 ms (Cache HIT)` reported by backend) with **zero AI re-execution**.
- Selecting **Rover (0.5m)** assessed compatibility on backend (`UNSUPPORTED`, reporting nominal `0.8 px` at `0.60 m/px`, below `3.0 m` floor, and `G1 NOT_PASSED`).
