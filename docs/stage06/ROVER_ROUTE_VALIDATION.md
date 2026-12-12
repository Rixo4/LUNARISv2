# LUNARIS V3.1 — Stage 06C Rover Route & Continuous Validation Report

**Verification Tests:** [`tests/test_stage06_mission_science.py`](../../tests/test_stage06_mission_science.py) + `bench_stage06_perf.py`

---

## 1. Synthetic Verification Matrix (12 Fixtures + Dijkstra Parity)

| Fixture | Verified Invariant | Status |
| --- | --- | --- |
| Clear open field (`30 × 30 m`) | Euclidean geodesic length (`19.00 m ± 0.05 m`) | `PASSED` |
| Central obstacle detour & Dijkstra parity | Admissible A* `total_cost` matches Dijkstra (`< 1e-6`), `expanded_nodes(A*) <= expanded_nodes(Dijkstra)` | `PASSED` |
| Narrow corridor (`5 m` gap, `r_eff=1.1 m`) | `2.8 m` effective corridor passes cleanly | `PASSED` |
| Corridor narrower than inflated width (`1.6 m` gap) | Blocked with `UNAVAILABLE` (no gap tunneling) | `PASSED` |
| Checkerboard corner-cut trap (`10 × 10 m`) | Diagonal corner transition strictly forbidden; `UNAVAILABLE` | `PASSED` |
| Steep ridge (`25° > 12°`) | Blocked by `SLOPE_LIMIT_EXCEEDED` | `PASSED` |
| Unknown shadow corridor (`BLOCKED` policy) | Blocked cleanly; routes cannot cross unknown holes | `PASSED` |
| Start/goal inside `UNKNOWN` terrain | Immediate `UNAVAILABLE` with `START_IN_UNKNOWN_TERRAIN`; **endpoints not silently snapped** | `PASSED` |
| Endpoint outside observed AOI | Blocked with `OUTSIDE_OBSERVED_REGION` | `PASSED` |
| String-pulling obstacle grazing guard | Continuous `LineString` check keeps corner detour intact instead of cutting across inflated obstacle | `PASSED` |
| Missing DEM (`Tier B`, `require_terrain_evidence=True`) | Blocked cleanly with `EVIDENCE_LIMITED` | `PASSED` |
| Sub-3 px small rover (`0.6 m` @ `0.6 m/px`) | Abstains honestly as `UNSUPPORTED` (`1.00 px < 3.0 px`) | `PASSED` |

---

## 2. Continuous Segment Validation (`segment_validation.py`)

Discrete grid shortest paths can produce chords during string-pull smoothing that graze sub-grid inflated boulder corners or thin `UNKNOWN` strips. `validate_single_segment` verifies **every** consecutive segment `(p0, p1)` against:
- Exact Shapely `LineString.intersects(poly)` (plus `1e-6 m` boundary length guard) on `inflated.inflated_tree`
- Full `LineString.intersection(observed_region_poly_m).length >= seg_len - 1e-3`
- Continuous intersection with disjoint `unknown_tree` rectangles
- Dense sub-cell DEM sampling every `max(0.25 m, 0.5 * cell_size)` verifying `slope_max_deg`, `roughness_max_m`, and zero missing DEM samples

On Apollo 17 (`(-4252630, 612242)` -> `(-4252246, 612302)`), A* produced `385` grid cells, safe string-pulling compressed them into **`4` continuous waypoints**, and `100%` of segments passed exact validation with zero obstacle or `UNKNOWN` crossings.
