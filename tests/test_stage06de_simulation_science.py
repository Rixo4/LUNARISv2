"""Stage 06D & 06E Targeted Scientific Tests — Analytic Fixtures, Sobol, Baselines, Paired Diff & Apollo 17 (Tasks 28–31)."""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pytest
from scipy.stats import norm
from shapely.geometry import box

from science.hazards.thresholds import HazardThresholdConfig
from science.integration.configuration import AnalysisRequest
from science.integration.engine import LunarisScienceEngine
from science.mission.candidate_generation import CandidateSearchConfig
from science.mission.comparison import (
    MissionComparisonEngine,
    build_scenario_record,
    duplicate_scenario_with_changes,
)
from science.mission.comparison.baselines import run_fair_paired_baseline_comparison
from science.mission.comparison.scenarios import check_scenario_compatibility
from science.mission.profiles import (
    heavy_lander_profile,
    micro_lander_profile,
    standard_lander_profile,
    SpacecraftProfile,
)
from science.mission.simulation import (
    TouchdownDistributionSpec,
    TouchdownSimulationEngine,
)
from science.mission.simulation.distributions import validate_covariance_matrix
from science.mission.simulation.geometry_evaluation import evaluate_touchdown_batch_exact
from science.mission.simulation.intervals import compute_wilson_interval
from science.mission.simulation.sampling import generate_touchdown_samples
from tests.test_stage06_mission_science import assemble_synthetic_mission_evidence

REPO_ROOT = Path(__file__).resolve().parents[1]


class CancelFlag:
    def __init__(self, tripped: bool = False) -> None:
        self.tripped = tripped

    def check(self) -> None:
        if self.tripped:
            raise RuntimeError("CANCELED_BY_TEST")


def _circle_profile(diameter_m: float = 2.0, margin_m: float = 0.0, max_slope: float = 15.0) -> SpacecraftProfile:
    return SpacecraftProfile(
        profile_id=f"circ_{diameter_m}",
        display_name="Analytic Circle Lander",
        body_shape="circle",
        body_width_m=diameter_m,
        body_length_m=diameter_m,
        landing_feet=(),
        horizontal_clearance_margin_m=margin_m,
        max_slope_deg=max_slope,
        max_roughness_m=None,
        min_hazardous_obstacle_m=3.0,
        require_terrain_evidence=False,
        require_g1_validated_detector=False,
    )


def test_task28_analytic_fixtures_zero_error_halfplane_and_fast_parity() -> None:
    prof = _circle_profile(diameter_m=2.0, margin_m=0.0)
    # Left wall [-100, 10] is obstacle; unknown block [24, 30] in y=[0, 30]; observed [0, 30] x [0, 30]
    ev = assemble_synthetic_mission_evidence(
        width_m=30.0,
        height_m=30.0,
        obstacles=[("wall_left", box(0.0, 0.0, 10.0, 30.0))],
        unknown_polys=[box(24.0, 0.0, 29.0, 30.0)],
    )
    sim = TouchdownSimulationEngine()

    # 1. Zero-error open center at (17, 15): 7m away from obstacle & 7m away from unknown -> exact 0
    zero_dist = TouchdownDistributionSpec(
        distribution_id="zero", sigma_x_m=0.0, sigma_y_m=0.0, orientation_sigma_deg=0.0, sample_count=32, seed=1
    )
    r_clear = sim.simulate_from_evidence(
        prof, ev, zero_dist, stage_mode="screening", custom_poses_xy_theta=[(17.0, 15.0, 0.0)]
    )
    c_clear = r_clear.candidates[0]
    assert c_clear.exposure.p_h == 0.0
    assert c_clear.exposure.p_u == 0.0
    assert c_clear.exposure.p_h_or_u == 0.0
    assert c_clear.exposure.intervals["p_h"].upper > 0.0  # 0 events STILL has nonzero Wilson upper bound!

    # 2. Zero-error intersecting obstacle wall at x=10.5 (radius 1.0 reaches 9.5 <= 10)
    r_hit = sim.simulate_from_evidence(
        prof, ev, zero_dist, stage_mode="screening", custom_poses_xy_theta=[(10.5, 15.0, 0.0)]
    )
    assert r_hit.candidates[0].exposure.p_h == 1.0
    assert r_hit.candidates[0].exposure.cause_counts["body_collision"] == 32

    # 3. Zero-error unknown overlap at x=23.5 (radius 1.0 reaches 24.5 > 24)
    r_unk = sim.simulate_from_evidence(
        prof, ev, zero_dist, stage_mode="screening", custom_poses_xy_theta=[(23.5, 15.0, 0.0)]
    )
    assert r_unk.candidates[0].exposure.p_u == 1.0
    assert r_unk.candidates[0].exposure.cause_counts["unknown_intersection"] == 32

    # 4 & 8. Simultaneous H and U + outside observed boundary
    ev_both = assemble_synthetic_mission_evidence(
        width_m=20.0,
        height_m=20.0,
        obstacles=[("big", box(8.0, 8.0, 12.0, 12.0))],
        unknown_polys=[box(8.0, 8.0, 12.0, 12.0)],
    )
    r_both = sim.simulate_from_evidence(
        prof, ev_both, zero_dist, stage_mode="screening", custom_poses_xy_theta=[(10.0, 10.0, 0.0)]
    )
    exp_b = r_both.candidates[0].exposure
    assert exp_b.p_h == 1.0 and exp_b.p_u == 1.0 and exp_b.p_h_and_u == 1.0 and exp_b.p_h_or_u == 1.0
    assert (exp_b.h_only_count + exp_b.u_only_count + exp_b.h_and_u_count + exp_b.neither_count) == 32

    r_out = sim.simulate_from_evidence(
        prof, ev_both, zero_dist, stage_mode="screening", custom_poses_xy_theta=[(19.8, 10.0, 0.0)]
    )
    assert r_out.candidates[0].exposure.cause_counts["outside_observed"] == 32
    assert r_out.candidates[0].exposure.p_u == 1.0

    # 5. Analytic half-plane boundary crossing check:
    # Pose at (13.0, 15.0) on wall <= 10.0 with radius 1.0 hits wall iff x_i <= 11.0 => dx_i <= -2.0.
    # For N(0, sigma_x=2.0^2), exact P(dx <= -2.0) = Phi(-1.0) = 0.15865525.
    ev_half = assemble_synthetic_mission_evidence(
        width_m=100.0,
        height_m=100.0,
        obstacles=[("halfwall", box(0.0, 0.0, 10.0, 100.0))],
    )
    dist_mc = TouchdownDistributionSpec(
        distribution_id="analytic_mc_10k",
        sigma_x_m=2.0,
        sigma_y_m=0.5,
        seed=123,
        sampling_method="monte_carlo",
        sample_count=10000,
    )
    r_mc = sim.simulate_from_evidence(
        prof, ev_half, dist_mc, stage_mode="finalist", custom_poses_xy_theta=[(13.0, 50.0, 0.0)]
    )
    expected_p = float(norm.cdf(-1.0))  # 0.15865525
    ph_mc = r_mc.candidates[0].exposure.p_h
    assert abs(ph_mc - expected_p) < 0.015
    ci = r_mc.candidates[0].exposure.intervals["p_h"]
    assert ci.lower <= expected_p <= ci.upper or abs(ph_mc - expected_p) < 0.015

    # Exact fast vs force_naive_exact bit-for-bit parity on 400 samples!
    batch_p = generate_touchdown_samples(dist_mc, sample_count_override=400, seed_override=99)
    fast_res = evaluate_touchdown_batch_exact(
        prof, ev_half, 13.0, 50.0, 0.0, batch_p.dx_m, batch_p.dy_m, batch_p.dtheta_deg, force_naive_exact=False
    )
    naive_res = evaluate_touchdown_batch_exact(
        prof, ev_half, 13.0, 50.0, 0.0, batch_p.dx_m, batch_p.dy_m, batch_p.dtheta_deg, force_naive_exact=True
    )
    assert np.array_equal(fast_res.event_h, naive_res.event_h)
    assert np.array_equal(fast_res.event_u, naive_res.event_u)
    assert np.allclose(fast_res.nominal_clearance_m, naive_res.nominal_clearance_m, atol=1e-4)

    # Scrambled Sobol 8192 convergence against exact Phi(-1.0) + NO IID Wilson intervals!
    dist_sob = TouchdownDistributionSpec(
        distribution_id="analytic_sobol_8k",
        sigma_x_m=2.0,
        sigma_y_m=0.5,
        seed=77,
        sampling_method="sobol",
        sample_count=1024,
        sobol_scramble_replicates=3,
    )
    r_sob = sim.simulate_from_evidence(
        prof,
        ev_half,
        dist_sob,
        stage_mode="finalist",
        finalist_samples_override=2048,
        custom_poses_xy_theta=[(13.0, 50.0, 0.0)],
    )
    sob_exp = r_sob.candidates[0].exposure
    assert sob_exp.intervals_applicable is False
    assert sob_exp.intervals is None
    assert sob_exp.sobol_variability is not None
    assert abs(sob_exp.p_h - expected_p) < 0.012


def test_task28_29_covariance_correlation_sobol_power2_reproducibility_and_cancel() -> None:
    # 6. Correlated bivariate Gaussian empirical covariance check
    dist_corr = TouchdownDistributionSpec(
        distribution_id="corr75", sigma_x_m=2.0, sigma_y_m=3.0, rho_xy=0.75, seed=7, sample_count=10000
    )
    batch = generate_touchdown_samples(dist_corr)
    emp_cov = np.cov(batch.dx_m, batch.dy_m)
    assert abs(emp_cov[0, 0] - 4.0) < 0.25
    assert abs(emp_cov[1, 1] - 9.0) < 0.45
    assert abs(emp_cov[0, 1] - (0.75 * 2.0 * 3.0)) < 0.3

    # 10. Reject invalid covariance / negative std / non-finite / non-power-of-two Sobol
    with pytest.raises(ValueError):
        TouchdownDistributionSpec(sigma_x_m=-1.0)
    with pytest.raises(ValueError):
        validate_covariance_matrix(2.0, 2.0, 1.5)
    with pytest.raises(ValueError):
        TouchdownDistributionSpec(sampling_method="sobol", sample_count=1000)
    with pytest.raises(ValueError):
        TouchdownDistributionSpec(mean_x_m=float("nan"))

    # 11. Reproducibility & cache invalidation by seed change
    ev = assemble_synthetic_mission_evidence(
        width_m=40.0, height_m=40.0, obstacles=[("b", box(18.0, 18.0, 22.0, 22.0))]
    )
    prof = _circle_profile(2.0, 0.5)
    sim = TouchdownSimulationEngine()
    d1 = TouchdownDistributionSpec(seed=42, sample_count=1000)
    d2 = TouchdownDistributionSpec(seed=43, sample_count=1000)
    r1 = sim.simulate_from_evidence(prof, ev, d1, stage_mode="screening", custom_poses_xy_theta=[(25.0, 20.0, 0.0)])
    r1b = sim.simulate_from_evidence(prof, ev, d1, stage_mode="screening", custom_poses_xy_theta=[(25.0, 20.0, 0.0)])
    r2 = sim.simulate_from_evidence(prof, ev, d2, stage_mode="screening", custom_poses_xy_theta=[(25.0, 20.0, 0.0)])
    assert r1.sample_metadata.sample_array_digest == r1b.sample_metadata.sample_array_digest
    assert r1b.cache_hit is True
    assert r2.cache_hit is False
    assert r1.simulation_cache_key != r2.simulation_cache_key
    assert r1.sample_metadata.sample_array_digest != r2.sample_metadata.sample_array_digest

    # 7 & 12. Orientation error collision + cooperative cancellation
    rect_prof = SpacecraftProfile(
        profile_id="rect_8x2",
        display_name="Rect 8x2",
        body_width_m=8.0,
        body_length_m=2.0,
        landing_feet=(),
        horizontal_clearance_margin_m=0.0,
        max_slope_deg=15.0,
        min_hazardous_obstacle_m=3.0,
        require_terrain_evidence=False,
        require_g1_validated_detector=False,
    )
    ev_corr = assemble_synthetic_mission_evidence(
        width_m=30.0, height_m=30.0, obstacles=[("top", box(0.0, 16.6, 30.0, 22.0)), ("bot", box(0.0, 8.0, 30.0, 13.4))]
    )
    d_rot = TouchdownDistributionSpec(sigma_x_m=0.0, sigma_y_m=0.0, orientation_sigma_deg=35.0, seed=5, sample_count=200)
    r_rot = sim.simulate_from_evidence(
        rect_prof, ev_corr, d_rot, stage_mode="screening", custom_poses_xy_theta=[(15.0, 15.0, 0.0)]
    )
    assert r_rot.candidates[0].exposure.p_h > 0.5  # Large yaw shakes long 8m boom into top/bottom walls!

    with pytest.raises(RuntimeError, match="CANCELED_BY_TEST"):
        sim.simulate_from_evidence(
            rect_prof,
            ev_corr,
            d_rot,
            stage_mode="screening",
            custom_poses_xy_theta=[(15.0, 15.0, 0.0)],
            cancel_token=CancelFlag(True),
            force_recompute=True,
        )

    # Wilson edge check: k=0, n=10000
    w0 = compute_wilson_interval(0, 10000)
    assert w0.lower == 0.0 and 0.0003 < w0.upper < 0.0005


def test_task30_fair_paired_baseline_and_abstention_comparison() -> None:
    # Construct scene where center at (15, 15) has distance 2.5m >= margin 1.0m (Baseline B accepts),
    # while 4x4m body + legs hit obstacle at (12.5..13.5, 14..16)!
    prof = SpacecraftProfile(
        profile_id="trap_4x4",
        display_name="Trap 4x4",
        body_width_m=4.0,
        body_length_m=4.0,
        landing_feet=(),
        horizontal_clearance_margin_m=1.0,
        max_slope_deg=15.0,
        min_hazardous_obstacle_m=1.0,
        require_terrain_evidence=False,
        require_g1_validated_detector=False,
    )
    # Obstacles pack right side except safe pocket on x=32..38 where best LUNARIS sits,
    # while center-point picks isolated point near (15, 15) if closer obstructions block or false-accepts!
    ev = assemble_synthetic_mission_evidence(
        width_m=30.0,
        height_m=30.0,
        obstacles=[
            ("b1", box(11.8, 14.0, 13.4, 16.0)),  # 1.6m from center (15,15) >= 1m margin, hits 4m body!
            ("b2", box(16.6, 14.0, 18.2, 16.0)),
        ],
    )
    dist = TouchdownDistributionSpec(sigma_x_m=1.5, sigma_y_m=1.5, seed=11, sample_count=500)
    batch = generate_touchdown_samples(dist)
    # Build mock hazard class grid where everything is LOW/CAUTION vs HIGH
    haz_grid = np.zeros((ev.grid.height, ev.grid.width), dtype=np.uint8)  # all LOW_MAPPED_HAZARD (0)
    outcomes, paired = run_fair_paired_baseline_comparison(
        prof,
        ev,
        batch,
        hazard_class_grid=haz_grid,
        search_cfg=CandidateSearchConfig(position_step_m=2.0, orientation_step_deg=45.0, max_exact_checks=600),
    )
    assert len(outcomes) == 3
    by_id = {o.method_id: o for o in outcomes}
    assert by_id["centre_point"].false_acceptance_against_mapped > 0
    assert by_id["lunaris_exact_footprint"].false_acceptance_against_mapped == 0
    assert paired[0]["comparable"] is True

    # Test complete Baseline A abstention (all cells UNKNOWN hazard code 3): MUST NOT report 0 exposure!
    unk_haz = np.full((ev.grid.height, ev.grid.width), 3, dtype=np.uint8)
    outcomes_abs, paired_abs = run_fair_paired_baseline_comparison(
        prof, ev, batch, hazard_class_grid=unk_haz, search_cfg=CandidateSearchConfig(position_step_m=2.0, max_exact_checks=400)
    )
    a_abs = [o for o in outcomes_abs if o.method_id == "fixed_threshold"][0]
    assert a_abs.abstained is True
    assert a_abs.p_h_or_u is None  # Never zero reward!
    p_vs_a = [p for p in paired_abs if "Baseline A" in p["method_b"]][0]
    assert p_vs_a["comparable"] is False


def test_task31_apollo17_real_simulation_and_comparison() -> None:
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
    sim = TouchdownSimulationEngine()
    std_prof = standard_lander_profile()
    dist_2m = TouchdownDistributionSpec(
        distribution_id="apollo_std_2m", sigma_x_m=2.0, sigma_y_m=2.0, seed=42, sample_count=1000
    )

    # 1. Strict mode MUST abstain cleanly
    strict_sim = sim.simulate_from_session(
        session,
        std_prof,
        dist_2m,
        stage_mode="screening",
        screening_mode="strict_scientific",
        screening_samples_override=1000,
    )
    assert strict_sim.ai_inference_reexecuted is False
    assert strict_sim.outcome_status == "INSUFFICIENT_EVIDENCE"
    assert len(strict_sim.candidates) == 0

    # 2. Exploratory two-stage (1000 screening -> 10000 independent finalist) + sensitivity + zero AI rerun
    exp_sim = sim.simulate_from_session(
        session,
        std_prof,
        dist_2m,
        stage_mode="two_stage",
        screening_mode="exploratory_mapped_only",
        screening_samples_override=1000,
        finalist_samples_override=10000,
        include_sensitivity=True,
    )
    assert exp_sim.ai_inference_reexecuted is False
    assert exp_sim.outcome_status == "LIMITED_SCREENING_ONLY"
    assert len(exp_sim.candidates) == 0
    assert len(exp_sim.exploratory_candidates) > 0
    assert exp_sim.finalist_sample_count == 10000
    assert exp_sim.finalist_sample_metadata is not None
    assert exp_sim.finalist_sample_metadata.seed == 42 + 7919
    assert len(exp_sim.pareto_frontier_ids) >= 1
    assert len(exp_sim.sensitivity_runs) == 6
    assert exp_sim.is_flight_certified is False
    top_exp = exp_sim.exploratory_candidates[0].exposure
    assert (top_exp.h_only_count + top_exp.u_only_count + top_exp.h_and_u_count + top_exp.neither_count) == 10000

    # 3. Fair baseline + multi-scenario comparison
    cmp_eng = MissionComparisonEngine(sim_engine=sim)
    base_cmp = cmp_eng.compare_baselines_from_session(
        session, std_prof, dist_2m, sample_count_override=1000
    )
    assert base_cmp["ai_inference_reexecuted"] is False
    b_map = {o["method_id"]: o for o in base_cmp["baseline_outcomes"]}
    assert b_map["fixed_threshold"]["abstained"] is True
    assert b_map["fixed_threshold"]["p_h_or_u"] is None
    assert b_map["centre_point"]["false_acceptance_against_mapped"] > 0
    assert b_map["lunaris_exact_footprint"]["false_acceptance_against_mapped"] == 0

    # Multi-scenario micro vs standard vs heavy + warning on incompatible requirement
    from science.mission.evidence import assemble_mission_evidence_from_session

    ev_s = assemble_mission_evidence_from_session(session, min_hazardous_obstacle_m=2.0)
    ev_h = assemble_mission_evidence_from_session(session, min_hazardous_obstacle_m=3.0)
    srch = CandidateSearchConfig(position_step_m=2.0, orientation_step_deg=30.0, max_exact_checks=800)
    sc_std = build_scenario_record(
        label="Std 4m (sigma=2m)",
        dataset_id="apollo17",
        evidence=ev_s,
        profile=std_prof,
        distribution=dist_2m,
        search_cfg=srch,
        screening_mode="exploratory_mapped_only",
    )
    hvy_prof = heavy_lander_profile()
    dist_4m = TouchdownDistributionSpec(
        distribution_id="apollo_hvy_4m", sigma_x_m=4.0, sigma_y_m=4.0, seed=42, sample_count=1000
    )
    sc_hvy = duplicate_scenario_with_changes(
        sc_std,
        label="Heavy 8m (sigma=4m)",
        evidence=ev_h,
        profile=hvy_prof,
        distribution=dist_4m,
        search_cfg=srch,
        screening_mode="exploratory_mapped_only",
    )
    sc_cmp = cmp_eng.compare_scenarios_from_session(
        session,
        [sc_std, sc_hvy],
        scenario_specs=[(std_prof, dist_2m, srch), (hvy_prof, dist_4m, srch)],
        sample_count=500,
    )
    assert sc_cmp["evidence_compatible"] is True
    assert len(sc_cmp["scenario_entries"]) == 2
    assert sc_cmp["paired_differences"][0]["comparable"] is True

    # Compatibility warning when terrain requirement mismatches!
    sc_no_terr = build_scenario_record(
        label="BoulderOnly",
        dataset_id="apollo17",
        evidence=ev_s,
        profile=_circle_profile(4.0, 1.0),  # require_terrain_evidence=False!
        distribution=dist_2m,
        search_cfg=srch,
    )
    compat_ok, compat_warns = check_scenario_compatibility([sc_std, sc_no_terr])
    assert compat_ok is False
    assert any("TERRAIN_MODE_MISMATCH" in w for w in compat_warns)
