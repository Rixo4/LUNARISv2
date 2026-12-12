# LUNARIS V3.1 — Stage 06B Exact Footprint Geometry & Validation Report

**Modules:** [`geometry.py`](../../science/mission/geometry.py), [`footprint.py`](../../science/mission/footprint.py)  
**Test Verification:** [`tests/test_stage06_mission_science.py`](../../tests/test_stage06_mission_science.py)

---

## 1. Exact SE(2) Spacecraft Polygon Construction (`build_spacecraft_geometry`)

Given pose `(x_m, y_m, theta_deg)` in projected lunar metric coordinates:
1. Constructs local centered `body_polygon_m` (`rectangle`, `circle` via `Point(0, 0).buffer(w/2, quad_segs=16)`, or arbitrary valid `polygon`) and each `LandingFootSpec` (`circle` / `rectangle`) in spacecraft-local `(x, y)` coordinates.
2. Applies `shapely.affinity.rotate(..., theta_deg, origin=(0, 0), use_radians=False)` followed by `shapely.affinity.translate(..., xoff=x_m, yoff=y_m)`, preserving metric area and orientation identically across arbitrary angles (`theta_deg % 360`).
3. Computes `nominal_union_m = unary_union([body_world, *feet_world])` and buffers by `horizontal_clearance_margin_m` (`quad_segs=12`) to obtain `buffered_envelope_m`.

---

## 2. Exact Constraint Verification (`evaluate_footprint_constraints`)

Each pose is audited independently using `STRtree` spatial queries and vectorized terrain sampling:

| Constraint | Verification Rule & Failure Reason Code |
| --- | --- |
| **1. Mapped Obstacle Clearance** | Queries `evidence.obstacle_tree` against `buffered_envelope_m`. Exact clearance $\min d(\text{nominal\_union}, \text{obstacle})$ and $d(\text{buffered\_envelope}, \text{obstacle})$ are computed. Fails with `MAPPED_OBSTACLE_INTERSECTION` if obstacle overlaps body, any landing foot (`foot_intersections` logged individually), or buffered clearance (`nominal_clearance_m < margin - 1e-6`), or `BOUNDARY_CONTACT_VIOLATION` on exact edge tangency within `1e-6 m`. |
| **2. Observed Region Containment** | Computes exact `buffered_envelope_m.difference(observed_region_poly_m).area`. Any outside area `> 1e-6 m^2` records `outside_observed_area_m2` and fails with `OUTSIDE_OBSERVED_REGION`. |
| **3. `UNKNOWN` Terrain Exposure** | Queries `evidence.unknown_tree` (pairwise-disjoint row-run boxes). Sums exact `intersection.area` divided by `buffered_envelope_m.area`. Fails with `UNKNOWN_EXPOSURE_EXCEEDED` if `unknown_exposure_fraction > profile.max_allowed_unknown_fraction + 1e-6`. |
| **4. Vectorized DEM Terrain Sampling** | `sample_footprint_terrain_stats` samples `elevation_m`, `slope_deg`, and `roughness_m` strictly inside `pad_geom` using Shapely `contains_xy`. Rejects (`REQUIRED_TERRAIN_UNAVAILABLE`) if DEM is missing or valid coverage fraction `< 1.0`, `SLOPE_LIMIT_EXCEEDED` if `slope_max_deg > profile.max_slope_deg`, and `ROUGHNESS_LIMIT_EXCEEDED` if `roughness_max_m > profile.max_roughness_m`. |

---

## 3. Synthetic Validation Suite Summary (`test_stage06_mission_science.py`)

The 12 synthetic landing verification cases exercise and assert:
1. Open terrain pass (`4 m` footprint area `~16 m^2`, `0.0` overlap).
2. Central boulder direct hit -> rejected with `MAPPED_OBSTACLE_INTERSECTION`.
3. **Orientation-sensitive narrow corridor:** Square/rectangular body passes only at aligned azimuth (`0 deg`) and fails rotated (`45 deg` / `90 deg`).
4. **Leg-only collision while body center is clear:** Landing foot overlaps nearby boulder (`foot_intersections` populated) while center & main hull stay outside -> rejected!
5. Exact boundary contact (`distance < 1e-6 m`) -> flagged `boundary_contact_violation = True`.
6. Clearance margin violation without physical body contact -> rejected cleanly.
7. Edge overhang past `observed_region_poly_m` -> rejected with `OUTSIDE_OBSERVED_REGION`.
8. Partial overlap with `UNKNOWN` / shadow-suspected mask -> rejected with `UNKNOWN_EXPOSURE_EXCEEDED` (NEVER converted to clear).
9. Slope exceedance (`15 deg > 10 deg`) -> rejected with `SLOPE_LIMIT_EXCEEDED`.
10. Roughness exceedance (`> max_roughness_m`) -> rejected with `ROUGHNESS_LIMIT_EXCEEDED`.
11. Tier B missing-DEM abstention (`require_terrain_evidence=True`) vs explicit obstacle-only override.
12. Polygon hull winding preservation and exact coordinate conversion (`projected_m` <-> `px` <-> `lon/lat`).
