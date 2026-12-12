# LUNARIS V3.1 — Stage 06 Spacecraft & Rover Profile Contract

**Source Module:** [`science/mission/profiles.py`](../../science/mission/profiles.py)  
**Contract Enforcement:** Physical SI units (metres, degrees), finite numeric validation, canonical SHA-256 profile digest (`canonical_digest()`).

> [!IMPORTANT]
> Built-in profiles are **illustrative engineering test profiles only** (`is_illustrative_profile: true`). Users may customize dimensions and limits interactively inside Mission Navigator without hardcoding mission-specific flight claims.

---

## 1. `SpacecraftProfile` Schema

| Field | Type / Constraint | Description |
| --- | --- | --- |
| `profile_id` | `str` (safe identifier) | Versioned profile key (`profile_version` defaults to `"1.0"`) |
| `display_name` | `str` | Human-readable workstation label |
| `body_shape` | `"rectangle" \| "circle" \| "polygon"` | Geometric hull primitive centered at local `(0, 0)` |
| `body_width_m`, `body_length_m` | `float > 0` | Horizontal metric envelope dimensions (`m`) |
| `body_polygon_local_m` | `tuple[tuple[float, float], ...]` | Custom local vertices when `body_shape == "polygon"` (min 3 points) |
| `landing_feet` | `tuple[LandingFootSpec, ...]` | Explicit landing pads (`shape`, `offset_x_m`, `offset_y_m`, `radius_m` / `width_m` / `length_m`) |
| `horizontal_clearance_margin_m` | `float >= 0` | Additive radial margin buffered around `unary_union(body, feet)` |
| `max_slope_deg` | `0 <= float <= 45` | Maximum DEM-sampled slope permitted inside landing footprint |
| `max_roughness_m` | `float >= 0 \| None` | Optional limit on native-DEM `3x3` elevation relief std-dev (`m`) |
| `min_hazardous_obstacle_m` | `float > 0` | Minimum hazardous boulder diameter threshold (`m`) used to filter evidence obstacles & check `>= 3.0 px` detectability |
| `max_allowed_unknown_fraction` | `0 <= float <= 1` | Maximum permitted overlap fraction with `UNKNOWN` / unobserved / shadow-suspected terrain (`0.0` default) |
| `min_observation_coverage_fraction` | `0 < float <= 1` | Scene observation coverage floor (`0.85` default) |
| `require_g1_validated_detector` | `bool` | Strictly blocks official recommendations when `G1 != PASSED` (`True` default) |
| `require_vertical_clearance_evidence` | `bool` | Blocks even exploratory checks if `height_m` is required (`False` in 2D V1 default) |
| `require_terrain_evidence` | `bool` | Blocks when no DEM/slope layers are registered (`True` default) |
| `position_sigma_m`, `orientation_sigma_deg` | `float >= 0` | Touchdown dispersion metadata reserved cleanly for Stage 06D Monte Carlo |

---

## 2. `RoverProfile` Schema

| Field | Key Fields & Constraints |
| --- | --- |
| Envelope & Buffer | `rover_width_m > 0`, `rover_length_m > 0`, `horizontal_clearance_m >= 0`; conservative inflation radius $r_{\text{eff}} = \frac{1}{2} w + \text{clearance\_m}$ |
| Terrain Limits | `min_hazardous_obstacle_m > 0`, `max_slope_deg in [0, 45]`, `max_roughness_m >= 0`, `require_terrain_evidence: bool` |
| Uncertainty Policy | `unknown_terrain_policy` (`"BLOCKED"` in V1 — `UNKNOWN` cells are never converted into traversable space) |
| Search & Smoothing | `connectivity` (`4 \| 8`, default `8`), `allow_segment_smoothing: bool` (only permits shortcuts passing continuous `LineString` check), non-negative `slope_penalty_weight`, `roughness_penalty_weight`, `obstacle_proximity_penalty_weight` |

---

## 3. Built-In Illustrative Presets (Verified From `profiles.py`)

| Preset ID | Width × Length (m) | Margin / Clearance (m) | Min Obstacle (m) | Max Slope (°) | Apollo 17 Resolution Check (`0.6 m/px`) |
| --- | --- | --- | --- | --- | --- |
| `micro_lander_2m` | `2.0 × 2.0` (4 pads `r=0.20 m`) | `0.5` | `1.2` (`2.00 px`) | `12.0` | **`UNSUPPORTED`** (`< 3.0 px`) |
| `standard_lander_4m` | `4.0 × 4.0` (4 pads `r=0.35 m`) | `1.0` | `2.0` (`3.33 px`) | `10.0` | Strict: `INSUFFICIENT_EVIDENCE` · Exploratory: `LIMITED_SCREENING_ONLY` |
| `heavy_lander_8m` | `8.0 × 8.0` (4 pads `r=0.55 m`) | `2.0` | `3.0` (`5.00 px`) | `8.0` | Strict: `INSUFFICIENT_EVIDENCE` · Exploratory: `LIMITED_SCREENING_ONLY` |
| `standard_rover_illustrative` | `1.2 × 1.8` | `0.5` ($r_{\text{eff}} = 1.1\text{ m}$) | `2.0` (`3.33 px`) | `12.0` | Strict: `EVIDENCE_LIMITED` · Exploratory: `EVIDENCE_LIMITED` (route mapped) |
| `small_obstacle_rover_illustrative` | `1.0 × 1.4` | `0.4` ($r_{\text{eff}} = 0.9\text{ m}$) | `0.6` (`1.00 px`) | `10.0` | **`UNSUPPORTED`** (`< 3.0 px`) |
