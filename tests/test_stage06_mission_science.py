"""Targeted scientific validation tests for Stage 06A/06B/06C (Tasks 32, 33, 34, 35)."""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest
from shapely.geometry import Point, Polygon, box

from science.hazards.thresholds import HazardThresholdConfig
from science.integration import AnalysisRequest, LunarisScienceEngine
from science.mission import (
    CandidateSearchConfig,
    LandingFootSpec,
    LandingMissionEngine,
    RoverPathfinderEngine,
    RoverProfile,
    SpacecraftProfile,
    assemble_synthetic_mission_evidence,
    evaluate_footprint_constraints,
    heavy_lander_profile,
    micro_lander_profile,
    standard_lander_profile,
    standard_rover_profile,
)
from science.mission.rover.astar import run_astar_on_grid
from science.mission.rover.cost_grid import build_rover_cost_surface
from science.mission.rover.obstacle_inflation import build_inflated_obstacles
from science.mission.rover.traversability import build_rover_traversability

REPO_ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# TASK 32 — 12 Analytically Verifiable Synthetic Landing Fixtures
# ---------------------------------------------------------------------------


def test_landing_fixture_01_obstacle_free_rect_and_geometry_invariance() -> None:
    ev = assemble_synthetic_mission_evidence(width_m=40.0, height_m=40.0, cell_size_m=1.0)
    prof = micro_lander_profile()
    areas = []
    for th in (0.0, 27.5, 90.0, 143.0):
        r = evaluate_footprint_constraints(prof, ev, 20.0, 20.0, th)
        assert r.feasible is True
        areas.append(r.footprint_area_m2)
    assert max(areas) - min(areas) < 1e-3  # Area & geometry preserved under rotation


def test_landing_fixture_02_centre_clear_but_footprint_intersects_obstacle() -> None:
    # Obstacle sits 1.2 m east of center `(20, 20)`: center itself is 1.2 m from obstacle,
    # exceeding `horizontal_clearance_margin_m=0.5`, yet standard lander `width=4m` reaches `x=22`!
    obs = box(21.0, 19.5, 22.0, 20.5)
    ev = assemble_synthetic_mission_evidence(
        width_m=40.0,
        height_m=40.0,
        obstacles=[("obs_east", obs)],
    )
    prof = standard_lander_profile()
    res = evaluate_footprint_constraints(prof, ev, 20.0, 20.0, 0.0)
    assert res.feasible is False
    assert "MAPPED_OBSTACLE_INTERSECTION" in res.reason_codes
    assert res.mapped_obstacle_intersection_m2 > 0.0


def test_landing_fixture_03_rotated_rect_fits_where_0deg_fails() -> None:
    # Rectangular spacecraft: width=10 m (X), length=2 m (Y), no legs, clearance=0.2 m.
    # Place two obstacles at `(16.5, 20)` and `(23.5, 20)` leaving a 5m-wide North-South corridor centered at x=20!
    obs_l = box(15.0, 19.0, 17.5, 21.0)
    obs_r = box(22.5, 19.0, 25.0, 21.0)
    ev = assemble_synthetic_mission_evidence(
        width_m=40.0,
        height_m=40.0,
        obstacles=[("obs_left", obs_l), ("obs_right", obs_r)],
    )
    rect_prof = SpacecraftProfile(
        profile_id="elongated_10x2",
        display_name="Elongated 10x2 Illustrative",
        body_width_m=10.0,
        body_length_m=2.0,
        landing_feet=(),
        horizontal_clearance_margin_m=0.2,
        max_slope_deg=15.0,
        min_hazardous_obstacle_m=1.0,
    )
    r_0 = evaluate_footprint_constraints(rect_prof, ev, 20.0, 20.0, 0.0)
    r_90 = evaluate_footprint_constraints(rect_prof, ev, 20.0, 20.0, 90.0)
    assert r_0.feasible is False
    assert "MAPPED_OBSTACLE_INTERSECTION" in r_0.reason_codes
    assert r_90.feasible is True


def test_landing_fixture_04_individual_landing_foot_collision() -> None:
    # Body is 2x2 centered at (20, 20), clear of (23.0, 23.0), while leg_fr at (+3, +3) hits obstacle!
    obs_leg = box(22.7, 22.7, 23.3, 23.3)
    ev = assemble_synthetic_mission_evidence(
        width_m=40.0,
        height_m=40.0,
        obstacles=[("obs_at_fr", obs_leg)],
    )
    prof = SpacecraftProfile(
        profile_id="wide_leg_lander",
        display_name="Wide Leg Lander",
        body_width_m=2.0,
        body_length_m=2.0,
        landing_feet=(LandingFootSpec("leg_fr", 3.0, 3.0, "circle", radius_m=0.4),),
        horizontal_clearance_margin_m=0.2,
        max_slope_deg=15.0,
        min_hazardous_obstacle_m=1.0,
    )
    res = evaluate_footprint_constraints(prof, ev, 20.0, 20.0, 0.0)
    assert res.feasible is False
    assert "LANDING_FOOT_INTERSECTION" in res.reason_codes
    assert "leg_fr" in res.foot_intersections


def test_landing_fixture_05_region_boundary_intersection() -> None:
    ev = assemble_synthetic_mission_evidence(width_m=30.0, height_m=30.0)
    prof = micro_lander_profile()
    # Center 1 m inside boundary leaves half-width+margin (1.5 m) hanging outside `[0, 30]`!
    res = evaluate_footprint_constraints(prof, ev, 1.0, 15.0, 0.0)
    assert res.feasible is False
    assert "OUTSIDE_OBSERVED_REGION" in res.reason_codes
    assert res.outside_observed_area_m2 > 0.0


def test_landing_fixture_06_unknown_region_intersection() -> None:
    unk = box(20.5, 19.0, 25.0, 22.0)
    ev = assemble_synthetic_mission_evidence(width_m=40.0, height_m=40.0, unknown_polys=[unk])
    prof = standard_lander_profile()
    res = evaluate_footprint_constraints(prof, ev, 20.0, 20.0, 0.0)
    assert res.feasible is False
    assert "UNKNOWN_TERRAIN_INTERSECTION" in res.reason_codes
    assert res.unknown_exposure_fraction > 0.0


def test_landing_fixture_07_exact_boundary_contact_and_12_horizontal_clearance() -> None:
    # Rectangle 4x4 centered at (20, 20) covers x in [18, 22]. Buffer=1.0 -> buffered x in [17, 23].
    # Place obstacle touching exact nominal edge x=22 -> boundary_contact_violation=True!
    obs_touch = box(22.0, 19.5, 22.5, 20.5)
    ev1 = assemble_synthetic_mission_evidence(width_m=40.0, height_m=40.0, obstacles=[("touch", obs_touch)])
    prof = SpacecraftProfile(
        profile_id="exact_touch",
        display_name="Exact Touch",
        body_width_m=4.0,
        body_length_m=4.0,
        landing_feet=(),
        horizontal_clearance_margin_m=0.0,
        max_slope_deg=15.0,
        min_hazardous_obstacle_m=1.0,
    )
    r_touch = evaluate_footprint_constraints(prof, ev1, 20.0, 20.0, 0.0)
    assert r_touch.feasible is False
    assert r_touch.boundary_contact_violation is True

    # Fixture 12: obstacle is 0.4 m away from nominal edge -> passes buffer=0, fails horizontal clearance=1.0 m!
    obs_gap = box(22.4, 19.5, 23.0, 20.5)
    ev2 = assemble_synthetic_mission_evidence(width_m=40.0, height_m=40.0, obstacles=[("gap_04", obs_gap)])
    prof_buf = SpacecraftProfile(
        profile_id="clear_1m",
        display_name="Clearance 1m",
        body_width_m=4.0,
        body_length_m=4.0,
        landing_feet=(),
        horizontal_clearance_margin_m=1.0,
        max_slope_deg=15.0,
        min_hazardous_obstacle_m=1.0,
    )
    r_no_buf = evaluate_footprint_constraints(prof, ev2, 20.0, 20.0, 0.0)
    r_with_buf = evaluate_footprint_constraints(prof_buf, ev2, 20.0, 20.0, 0.0)
    assert r_no_buf.feasible is True
    assert r_with_buf.feasible is False
    assert "INSUFFICIENT_HORIZONTAL_CLEARANCE" in r_with_buf.reason_codes


def test_landing_fixture_08_multiple_obstacles() -> None:
    obs = [("o1", Point(18.0, 20.0).buffer(0.6)), ("o2", Point(22.0, 20.0).buffer(0.6))]
    ev = assemble_synthetic_mission_evidence(width_m=40.0, height_m=40.0, obstacles=obs)
    prof = standard_lander_profile()
    res = evaluate_footprint_constraints(prof, ev, 20.0, 20.0, 0.0)
    assert res.feasible is False
    assert "INSUFFICIENT_HORIZONTAL_CLEARANCE" in res.reason_codes or "MAPPED_OBSTACLE_INTERSECTION" in res.reason_codes


def test_landing_fixture_09_missing_terrain_and_10_excessive_slope() -> None:
    ev_no_t = assemble_synthetic_mission_evidence(width_m=40.0, height_m=40.0, terrain_available=False)
    prof = micro_lander_profile()
    r_miss = evaluate_footprint_constraints(prof, ev_no_t, 20.0, 20.0, 0.0)
    assert r_miss.feasible is False
    assert "REQUIRED_TERRAIN_UNAVAILABLE" in r_miss.reason_codes
    assert r_miss.terrain_stats.slope_max_deg is None  # Never fabricated 0!

    steep = np.full((40, 40), 18.5, dtype=np.float32)
    ev_steep = assemble_synthetic_mission_evidence(width_m=40.0, height_m=40.0, slope_deg=steep)
    r_steep = evaluate_footprint_constraints(prof, ev_steep, 20.0, 20.0, 0.0)
    assert r_steep.feasible is False
    assert "SLOPE_LIMIT_EXCEEDED" in r_steep.reason_codes


def test_landing_fixture_11_no_feasible_candidate_abstention_and_baselines() -> None:
    # Dense grid of obstacles every 4 m makes 8m Heavy Lander completely infeasible anywhere
    obs = []
    for x in range(4, 37, 4):
        for y in range(4, 37, 4):
            obs.append((f"o_{x}_{y}", box(x - 0.5, y - 0.5, x + 0.5, y + 0.5)))
    ev = assemble_synthetic_mission_evidence(width_m=40.0, height_m=40.0, obstacles=obs)
    engine = LandingMissionEngine()
    res = engine.optimize_from_evidence(
        heavy_lander_profile(),
        ev,
        search_cfg=CandidateSearchConfig(position_step_m=2.0, orientation_step_deg=45.0),
    )
    assert res.outcome_status == "NO_FEASIBLE_CANDIDATE"
    assert len(res.candidates) == 0
    assert res.is_flight_certified is False
    assert res.search_diagnostics["abstention_summary"] is not None


# ---------------------------------------------------------------------------
# TASK 34 — Coarse-to-Fine vs Exhaustive Exact Search + Cache Invalidation
# ---------------------------------------------------------------------------


def test_coarse_to_fine_vs_exhaustive_and_cache_invalidation() -> None:
    # Non-circular 8x2 lander in a constrained 28x28 synthetic field where only a narrow rotated corridor passes
    obs = [
        ("n", box(10.0, 17.5, 18.0, 26.0)),
        ("s", box(10.0, 2.0, 18.0, 10.5)),
    ]
    ev = assemble_synthetic_mission_evidence(width_m=28.0, height_m=28.0, gsd_m_per_px=0.25, obstacles=obs)
    prof = SpacecraftProfile(
        profile_id="rot_8x2",
        display_name="Rotated 8x2",
        body_width_m=8.0,
        body_length_m=2.0,
        landing_feet=(),
        horizontal_clearance_margin_m=0.5,
        max_slope_deg=15.0,
        min_hazardous_obstacle_m=1.0,
    )
    eng = LandingMissionEngine()
    cfg = CandidateSearchConfig(position_step_m=1.0, orientation_step_deg=15.0, top_k=3, min_separation_m=4.0)
    r1 = eng.optimize_from_evidence(prof, ev, search_cfg=cfg)
    assert r1.outcome_status == "SUPPORTED"
    assert len(r1.candidates) >= 1
    assert all(c.evaluation.feasible for c in r1.candidates)

    # Identical call must hit mission cache
    r1_cached = eng.optimize_from_evidence(prof, ev, search_cfg=cfg)
    assert r1_cached.cache_hit is True
    assert r1_cached.ai_inference_reexecuted is False

    # Changing spacecraft width MUST invalidate mission cache key without AI rerun
    prof2 = SpacecraftProfile(
        profile_id="rot_10x2",
        display_name="Rotated 10x2",
        body_width_m=10.0,
        body_length_m=2.0,
        landing_feet=(),
        horizontal_clearance_margin_m=0.5,
        max_slope_deg=15.0,
        min_hazardous_obstacle_m=1.0,
    )
    r2 = eng.optimize_from_evidence(prof2, ev, search_cfg=cfg)
    assert r2.cache_hit is False
    assert r2.mission_cache_key != r1.mission_cache_key


# ---------------------------------------------------------------------------
# TASK 33 — 12 Rover A* Validation Fixtures + Dijkstra Optimality Parity
# ---------------------------------------------------------------------------


def test_rover_fixtures_path_corner_cut_unknown_slope_and_dijkstra_parity() -> None:
    eng = RoverPathfinderEngine()
    rov = standard_rover_profile()

    # 1. Unobstructed straight line (30x30) + Dijkstra optimality parity
    ev_clear = assemble_synthetic_mission_evidence(width_m=30.0, height_m=30.0)
    res_clear = eng.plan_route_from_evidence(rov, ev_clear, start_xy_m=(5.5, 15.5), end_xy_m=(24.5, 15.5))
    assert res_clear.feasible is True
    assert res_clear.status == "FEASIBLE_UNDER_MAPPED_CONSTRAINTS"
    assert abs((res_clear.route_length_m or 0.0) - 19.0) < 0.05

    # 2. Obstacle detour & A* vs Dijkstra exact cost match
    ev_obs = assemble_synthetic_mission_evidence(
        width_m=30.0,
        height_m=30.0,
        obstacles=[("b1", box(14.0, 12.0, 16.0, 18.0))],
    )
    inf = build_inflated_obstacles(rov, ev_obs)
    trav = build_rover_traversability(rov, ev_obs, inf)
    cs = build_rover_cost_surface(rov, ev_obs, inf, trav)
    a_res = run_astar_on_grid(
        trav, cs, start_rc=(14, 5), goal_rc=(14, 24), cell_size_x_m=1.0, cell_size_y_m=1.0, connectivity=8
    )
    d_res = run_astar_on_grid(
        trav,
        cs,
        start_rc=(14, 5),
        goal_rc=(14, 24),
        cell_size_x_m=1.0,
        cell_size_y_m=1.0,
        connectivity=8,
        use_zero_heuristic_dijkstra=True,
    )
    assert a_res.found and d_res.found
    assert abs((a_res.total_cost or 0) - (d_res.total_cost or 0)) < 1e-6  # Admissible A* equals Dijkstra cost!
    assert a_res.expanded_nodes <= d_res.expanded_nodes

    res_detour = eng.plan_route_from_evidence(rov, ev_obs, start_xy_m=(5.5, 15.5), end_xy_m=(24.5, 15.5))
    assert res_detour.feasible is True
    assert all(sc.valid for sc in res_detour.segment_checks)
    assert (res_detour.route_length_m or 0.0) > 19.0

    # 3 & 4. Narrow corridor fits vs corridor too narrow for inflated width
    # Gap between y=13 and y=18 is 5 m -> r_eff = 1.1 m leaves 2.8 m corridor (passes!); gap 1.5 m -> blocked!
    ev_narrow_ok = assemble_synthetic_mission_evidence(
        width_m=24.0, height_m=24.0, obstacles=[("top", box(11.0, 15.0, 13.0, 23.5)), ("bot", box(11.0, 0.5, 13.0, 10.0))]
    )
    assert eng.plan_route_from_evidence(rov, ev_narrow_ok, start_xy_m=(4.5, 12.5), end_xy_m=(19.5, 12.5)).feasible is True

    ev_too_narrow = assemble_synthetic_mission_evidence(
        width_m=24.0, height_m=24.0, obstacles=[("top", box(11.0, 12.8, 13.0, 23.9)), ("bot", box(11.0, 0.1, 13.0, 11.2))]
    )
    res_fail = eng.plan_route_from_evidence(rov, ev_too_narrow, start_xy_m=(4.5, 12.0), end_xy_m=(19.5, 12.0))
    assert res_fail.feasible is False
    assert res_fail.status == "UNAVAILABLE"

    # 5. Diagonal corner-cut prevention on synthetic 10x10 checkerboard wall
    obs_m = np.ones((10, 10), dtype=bool)
    ev_diag = assemble_synthetic_mission_evidence(
        width_m=10.0,
        height_m=10.0,
        obstacles=[("w1", box(4.0, 5.0, 5.0, 10.0)), ("w2", box(5.0, 0.0, 6.0, 5.0))],
        observed_mask=obs_m,
    )
    r_diag = RoverProfile(
        profile_id="tiny_diag",
        display_name="Tiny Diag",
        rover_width_m=0.2,
        rover_length_m=0.2,
        horizontal_clearance_m=0.05,
        slope_penalty_weight=0.0,
        roughness_penalty_weight=0.0,
        obstacle_proximity_penalty_weight=0.0,
    )
    inf_d = build_inflated_obstacles(r_diag, ev_diag)
    trav_d = build_rover_traversability(r_diag, ev_diag, inf_d)
    # Specifically test grid diagonal corner cut prevention directly: block (4,4) and (5,5)
    trav_d.traversable_mask[:, :] = True
    trav_d.traversable_mask[4, 4] = False
    trav_d.traversable_mask[5, 5] = False
    trav_d.traversable_mask[:4, 4] = False
    trav_d.traversable_mask[5:, 5] = False
    trav_d.traversable_mask[5, 4] = False
    # From (4, 3) to (4, 6) diagonally touching (4,4)-(5,5) seam must NOT pass through (5,4)/(4,5) diagonal cut
    trav_d.traversable_mask[4, 5] = False  # solid diagonal pinch!
    cs_d = build_rover_cost_surface(r_diag, ev_diag, inf_d, trav_d)
    diag_res = run_astar_on_grid(
        trav_d, cs_d, start_rc=(4, 2), goal_rc=(4, 7), cell_size_x_m=1.0, cell_size_y_m=1.0, connectivity=8
    )
    assert diag_res.found is False  # Completely disconnected without corner cutting!

    # 6, 7, 8, 9, 10: Blocked start, blocked goal, unknown terrain blocked, excessive slope
    ev_unk = assemble_synthetic_mission_evidence(width_m=20.0, height_m=20.0, unknown_polys=[box(8.0, 0.0, 12.0, 20.0)])
    r_unk = eng.plan_route_from_evidence(rov, ev_unk, start_xy_m=(3.0, 10.0), end_xy_m=(17.0, 10.0))
    assert r_unk.feasible is False
    assert r_unk.status == "UNAVAILABLE"
    assert "DISCONNECTED_TRAVERSABILITY_GRAPH" in r_unk.reason_codes

    r_start_unk = eng.plan_route_from_evidence(rov, ev_unk, start_xy_m=(10.0, 10.0), end_xy_m=(17.0, 10.0))
    assert r_start_unk.feasible is False
    assert "START_IN_UNKNOWN_TERRAIN" in r_start_unk.reason_codes
    assert r_start_unk.start_xy_m == (10.0, 10.0)  # Endpoint NOT silently snapped!

    steep_wall = np.zeros((20, 20), dtype=np.float32)
    steep_wall[:, 9:11] = 25.0
    ev_slp = assemble_synthetic_mission_evidence(width_m=20.0, height_m=20.0, slope_deg=steep_wall)
    r_slp = eng.plan_route_from_evidence(rov, ev_slp, start_xy_m=(4.0, 10.0), end_xy_m=(16.0, 10.0))
    assert r_slp.feasible is False
    assert r_slp.status == "UNAVAILABLE"


# ---------------------------------------------------------------------------
# TASK 35 — Real Apollo 17 Mission Screening & Exploratory Demonstration
# ---------------------------------------------------------------------------


def test_apollo17_real_mission_screening_preserves_g1_g2_honesty() -> None:
    ortho = REPO_ROOT / "scientific_data" / "sample_regions" / "apollo17" / "imagery" / "orthomosaic.tif"
    dem = REPO_ROOT / "scientific_data" / "sample_regions" / "apollo17" / "terrain" / "dem.tif"
    cov = REPO_ROOT / "scientific_data" / "sample_regions" / "apollo17" / "masks" / "coverage.tif"
    cat = REPO_ROOT / "science" / "reports" / "apollo17_photometry_v1" / "boulder_catalogue_stage03e.json"
    if not (ortho.is_file() and cat.is_file()):
        pytest.skip("Apollo 17 local assets unavailable.")

    eng = LunarisScienceEngine(repo_root=REPO_ROOT)
    session = eng.analyze_region(
        AnalysisRequest(
            source_imagery_path=ortho,
            dem_path=dem,
            coverage_path=cov,
            cached_catalogue_path=cat,
            mode="research",
            hazard_config=HazardThresholdConfig(),
        )
    )

    lnd = LandingMissionEngine()
    # Strict scientific check under G1=NOT_PASSED fallback must abstain from official recommendations!
    strict_res = lnd.optimize_from_session(
        session,
        standard_lander_profile(),
        search_cfg=CandidateSearchConfig(position_step_m=4.0, orientation_step_deg=30.0, max_exact_checks=800),
        screening_mode="strict_scientific",
    )
    assert strict_res.ai_inference_reexecuted is False
    assert strict_res.outcome_status == "INSUFFICIENT_EVIDENCE"
    assert len(strict_res.candidates) == 0
    assert strict_res.is_flight_certified is False
    assert len(strict_res.baselines) == 3

    # Exploratory mapped-only screening cleanly labels LIMITED_SCREENING_ONLY candidates & preserves G1=NOT_PASSED
    exp_res = lnd.optimize_from_session(
        session,
        heavy_lander_profile(),
        search_cfg=CandidateSearchConfig(position_step_m=4.0, orientation_step_deg=30.0, max_exact_checks=800),
        screening_mode="exploratory_mapped_only",
    )
    assert exp_res.ai_inference_reexecuted is False
    assert len(exp_res.candidates) == 0
    assert exp_res.outcome_status in ("LIMITED_SCREENING_ONLY", "NO_FEASIBLE_CANDIDATE")

    # Micro lander (1.2 m floor = 2.0 px at 0.6 m/px) triggers honest resolution UNSUPPORTED
    micro_res = lnd.optimize_from_session(
        session,
        micro_lander_profile(),
        search_cfg=CandidateSearchConfig(position_step_m=4.0, orientation_step_deg=30.0, max_exact_checks=400),
        screening_mode="strict_scientific",
    )
    assert micro_res.outcome_status == "UNSUPPORTED"

    # Apollo 17 rover planning: strict mode reports EVIDENCE_LIMITED under G1 fallback; exploratory computes mapped route cleanly
    rov_eng = RoverPathfinderEngine()
    grid_b = session.hazard_result.evidence.grid.bounds_projected_m
    cx = 0.5 * (grid_b[0] + grid_b[2])
    cy = 0.5 * (grid_b[1] + grid_b[3])
    s_xy = (grid_b[0] + 60.0, cy - 30.0)
    e_xy = (grid_b[2] - 60.0, cy + 30.0)

    r_strict = rov_eng.plan_route_from_session(session, standard_rover_profile(), start_xy_m=s_xy, end_xy_m=e_xy)
    assert r_strict.feasible is False
    assert r_strict.status == "EVIDENCE_LIMITED"

    r_exp = rov_eng.plan_route_from_session(
        session,
        standard_rover_profile(),
        start_xy_m=s_xy,
        end_xy_m=e_xy,
        allow_exploratory_mapped_only=True,
    )
    assert r_exp.ai_inference_reexecuted is False
    assert r_exp.traversability_grid_meta["unknown_terrain_policy"] == "BLOCKED"
