# LUNARIS V3.1 — Apollo 17 Taurus-Littrow Mission Screening Report

**AOI & Revision:** Apollo 17 (`504 × 504 m`, `840 × 840 px` @ `0.6 m/px` ortho, `2.0 m/px` DEM/slope, `rev_0000_ai_baseline`, `237` mapped boulders)  
**Active Detector:** `lunaris-v3-exp-c-yolo26s-seg` (`regional_scan`, **`G1 = NOT_PASSED`** fallback)  
**CRS:** `IAU_2015:30100` (Reference Radius `1,737,400 m`, Moon 2015 planetocentric lon/lat & projected metres)

---

## 1. Strict Scientific vs. Exploratory Outcomes (Apollo 17)

| Mission Query | Screening Mode | Outcome / Status | Results Returned | Key Scientific Findings & Limitations |
| --- | --- | --- | --- | --- |
| `micro_lander_2m` (`1.2 m` min obs) | `strict_scientific` | **`UNSUPPORTED`** | `0` | `1.2 m / 0.6 m/px = 2.00 px < 3.0 px` minimum physical resolution floor |
| `standard_lander_4m` (`2.0 m` min obs) | `strict_scientific` | **`INSUFFICIENT_EVIDENCE`** | `0` official | Abstains due to `G1=NOT_PASSED` (`EXP-C` fallback) + missing `height_m` (`null`) |
| `standard_lander_4m` (`2.0 m` min obs) | `exploratory_mapped_only` | **`LIMITED_SCREENING_ONLY`** | **`5`** exploratory | Rank-1 `cand_-4252109.00_612195.00_0.0`: `46.433 m` nominal clearance (`orthomosaic_b0166`), `5.9°` mean / `6.961°` max slope, `0.102 m` roughness (`2 m/px` DEM), `0.0 m²` intersection, `0.0%` unknown exposure |
| `heavy_lander_8m` (`3.0 m` min obs) | `exploratory_mapped_only` | **`LIMITED_SCREENING_ONLY`** | **`4`** exploratory | Tighter `8.0 × 8.0 m` hull + `2.0 m` margin reduces coarse survivors to `48,408` and limits exact feasible evaluations (`244 / 800`, `556` slope failures) |
| `small_obstacle_rover_illustrative` (`0.6 m` min obs) | `strict_scientific` | **`UNSUPPORTED`** | `0` | `0.6 m / 0.6 m/px = 1.00 px < 3.0 px` boundary |
| `standard_rover_illustrative` (`(-4252630, 612242)` -> `(-4252246, 612302)`) | `strict_scientific` | **`EVIDENCE_LIMITED`** | Abstains | Blocks route synthesis on uncertified `G1=NOT_PASSED` fallback |
| `standard_rover_illustrative` (`(-4252630, 612242)` -> `(-4252246, 612302)`) | `exploratory_mapped_only` (`allow_exploratory_mapped_only=true`) | **`EVIDENCE_LIMITED`** (`feasible=false` official / mapped route computed) | **`4` waypoints** | Length `388.9121 m` vs `388.6592 m` straight (`detour 1.0007`), `min_clearance = 1.2289 m`, `max_slope = 8.425°`, `mean_slope = 2.342°`, `max_roughness = 0.124 m`, `UNKNOWN = BLOCKED` (`0%` unknown exposure), all `3` chords continuously valid |

> [!NOTE]
> In the live browser E2E test (`(-4252110±...)` UI click across ~324.89 m horizontal corridor), the interactive UI rendered a `324.96 m` smoothed A* route (`19,157` expanded nodes, `1.37 m` min clearance, `EVIDENCE_LIMITED`) with `UNKNOWN` blocked cleanly (`0` external requests).

---

## 2. Why Strict Honesty Is Preserved

1. **Zero Flight Certification Claims:** `is_flight_certified = false` and `is_traversability_guaranteed = false` across all API and UI responses.
2. **Unresolved Obstacles & Heights Disclosed:** Apollo 17 terrain leaves sub-2 m DEM micro-topography and all boulder `height_m` values (`null`) unquantified; V1 only checks 2D mapped horizontal boulders and `2.0 m/px` DEM slope/roughness.
3. **`14,648` `UNKNOWN` Pixels Protected:** Neither landing screening nor rover planning treats `UNKNOWN`, shadow-suspected, or low-contrast regions as safe.
