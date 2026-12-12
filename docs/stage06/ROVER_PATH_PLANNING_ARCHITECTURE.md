# LUNARIS V3.1 — Stage 06C Rover Path Planning Architecture (`LUNARIS PATHFINDER`)

**Package:** [`science/mission/rover/`](../../science/mission/rover/__init__.py)

---

## 1. Pipeline Architecture

```text
MissionEvidenceBundle (mapped boulders >= min_hazardous_obstacle_m, disjoint UNKNOWN boxes, 2 m DEM/slope)
  │
  ├─► obstacle_inflation.py : Exact Shapely union.buffer(r_eff, cap/join) -> r_eff = width/2 + clearance
  ├─► traversability.py     : Bit-masked grid separating TRAV_CLEAR, TRAV_INFLATED_OBSTACLE,
  │                           TRAV_UNKNOWN_BLOCKED, TRAV_SLOPE_EXCEEDED, TRAV_ROUGHNESS_EXCEEDED
  ├─► cost_grid.py          : Multiplier >= 1.0/m (slope, 3x3 roughness, obstacle proximity decay)
  ├─► astar.py              : 4/8-neighbor A* (octile admissible h(n) <= true cost; NO corner cutting)
  ├─► segment_validation.py : Continuous LineString STRtree obstacle/unknown check + dense DEM check + safe smoothing
  └─► route_metrics.py      : Metric length, detour ratio, obstacle clearance, min/mean/max slope, elevation profile
```

---

## 2. Hard-Constraint Traversability & Admissibility Guarantees

1. **Exact Minkowski Inflation (`obstacle_inflation.py`):** Every mapped obstacle matching `diameter_m >= min_hazardous_obstacle_m` is buffered continuously by $r_{\text{eff}} = \frac{1}{2} w_{\text{rover}} + \text{horizontal\_clearance\_m}$ (`1.1 m` for `standard_rover_illustrative`), indexed in `inflated_tree`, and rasterized conservatively onto the `1.0 m` analysis grid.
2. **Strict Corner-Cutting Prevention (`astar.py`):** When taking a diagonal step `(r+dr, c+dc)` in 8-connected mode, BOTH orthogonal neighbors `(r+dr, c)` and `(r, c+dc)` **must** also satisfy `traversable_mask == True`. Checkerboard obstacle walls (`(4..5, 5..10)` touching `(5..6, 0..5)`) can never be diagonal-leaped.
3. **Admissible Heuristic & Dijkstra Parity:** Step cost equals $d_{\text{step}} \cdot \frac{1}{2}(c_u + c_v)$ where $\min c \ge 1.0$, and octile heuristic satisfies $h(n) = (|dx| + |dy| + (\sqrt{2}-2)\min(|dx|,|dy|)) \cdot 1.0 \le d_{\text{true}}$. Setting `use_zero_heuristic_dijkstra=True` verifies **exact optimality parity (`1e-6` tolerance)** while A* cuts node expansions substantially.
4. **No Silent Endpoint Snapping (`pipeline.py`):** If a user clicks a start or destination inside `TRAV_UNKNOWN_BLOCKED`, `TRAV_OUTSIDE_OBSERVED`, `TRAV_INFLATED_OBSTACLE`, or `TRAV_SLOPE_EXCEEDED`, LUNARIS immediately returns `UNAVAILABLE` with exact reason codes (`START_IN_UNKNOWN_TERRAIN`, `END_IN_UNKNOWN_TERRAIN`, etc.) — coordinates are never silently moved to nearby valid terrain.
5. **Conservative Unknown Terrain Policy:** Under default `unknown_terrain_policy = "BLOCKED"`, `UNKNOWN` / shadow-suspected / missing-DEM cells are strictly non-traversable.
6. **Sub-2 m Micro-Hazard Disclosure:** At Apollo 17 (`0.6 m/px` imagery, `2.0 m/px` DEM), rover feasibility reports **`EVIDENCE_LIMITED`** (`is_traversability_guaranteed: false`) even in exploratory mapped-only mode whenever `G1=NOT_PASSED` or DEM/imagery leaves sub-pixel / vertical obstacles uncertified.
