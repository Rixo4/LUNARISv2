"""Stage 06F (LUNARIS RECONSTRUCT) + Stage 06G (MISSION READY) + Task 00 Audit Verification Tests."""
from __future__ import annotations

import hashlib
import io
import json
import time
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient
from shapely.geometry import box

from backend.core.config import BackendSettings
from backend.main import create_app
from science.mission.advanced import (
    assess_height_aware_underbody_clearance,
    audit_g3_to_g6_gates,
    build_residual_population_exposure_summary,
    build_unified_mission_provenance,
    evaluate_mission_staleness,
)
from science.mission.candidate_generation import CandidateSearchConfig
from science.mission.profiles import SpacecraftProfile
from science.mission.simulation.exposure import summarize_exposure_metrics
from science.mission.simulation.geometry_evaluation import evaluate_touchdown_batch_exact
from science.reconstruction import (
    RepeatedObservationRecord,
    StereoDEMContract,
    StereoPairInput,
    discover_advanced_capabilities,
)
from science.reconstruction.illumination import fuse_repeated_observations
from science.reconstruction.stereo import (
    assess_stereo_pair_eligibility,
    detect_stereo_stack,
    validate_stereo_dem_output,
)
from tests.test_stage06_mission_science import assemble_synthetic_mission_evidence

import numpy as np


def _wait_job(client: TestClient, jid: str, timeout_s: float = 90.0) -> dict:
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < timeout_s:
        r = client.get(f"/v1/jobs/{jid}")
        assert r.status_code == 200
        b = r.json()
        if b["status"] in ("COMPLETED", "FAILED", "CANCELLED"):
            return b
        time.sleep(0.35)
    raise TimeoutError(f"Job {jid} timed out.")


def test_task00_audit_notation_defaults_and_fast_exact_parity() -> None:
    # 1. Starter locked CandidateSearchConfig defaults 1.0 m / 15 deg
    cfg = CandidateSearchConfig()
    assert cfg.position_step_m == 1.0
    assert cfg.orientation_step_deg == 15.0

    # 2. P(H ∪ U) vs conditional P(H | U) separation + SE(2) fast vs naive exact equivalence
    prof = SpacecraftProfile(
        profile_id="audit_rect",
        display_name="Audit Rect",
        body_shape="rectangle",
        body_width_m=2.0,
        body_length_m=3.0,
        horizontal_clearance_margin_m=0.5,
        max_slope_deg=10.0,
        max_roughness_m=1.0,
        min_hazardous_obstacle_m=2.0,
        require_terrain_evidence=False,
        require_g1_validated_detector=False,
    )
    ev = assemble_synthetic_mission_evidence(
        width_m=40.0,
        height_m=40.0,
        obstacles=[("obs_1", box(8.0, 18.0, 12.0, 22.0))],
        unknown_polys=[box(10.0, 19.0, 16.0, 23.0)],
    )
    rng = np.random.Generator(np.random.PCG64(7))
    dx = rng.normal(0.0, 4.0, size=128)
    dy = rng.normal(0.0, 4.0, size=128)
    dth = rng.normal(0.0, 35.0, size=128)

    fast = evaluate_touchdown_batch_exact(prof, ev, 13.0, 20.0, 25.0, dx, dy, dth, force_naive_exact=False)
    naive = evaluate_touchdown_batch_exact(prof, ev, 13.0, 20.0, 25.0, dx, dy, dth, force_naive_exact=True)
    assert np.array_equal(fast.event_h, naive.event_h)
    assert np.array_equal(fast.event_u, naive.event_u)
    assert np.array_equal(fast.body_collision, naive.body_collision)
    assert np.array_equal(fast.foot_collision, naive.foot_collision)
    assert np.array_equal(fast.unknown_intersection, naive.unknown_intersection)
    assert np.array_equal(fast.outside_observed, naive.outside_observed)
    assert np.allclose(fast.nominal_clearance_m, naive.nominal_clearance_m)

    exp = summarize_exposure_metrics(fast, sampling_method="monte_carlo")
    if exp.u_count > 0:
        assert exp.p_h_given_u == round(exp.h_and_u_count / float(exp.u_count), 8)
    # Union P(H ∪ U) follows inclusion-exclusion strictly
    assert exp.h_or_u_count == exp.h_count + exp.u_count - exp.h_and_u_count


def test_stage06f_height_aware_clearance_all_seven_cases_and_null_abstention() -> None:
    # 1. Known obstacle height below clearance -> COMPATIBLE_UNDERBODY (synthetic labeled!)
    r1 = assess_height_aware_underbody_clearance(
        [{"boulder_id": "b1", "height_m": 0.4, "height_lower_m": 0.3, "height_upper_m": 0.5}],
        underbody_clearance_m=1.2,
        geometry_verified=True,
        terrain_available=True,
        vertical_reference_compatible=True,
        is_synthetic=True,
    )
    assert r1.status == "COMPATIBLE_UNDERBODY" and r1.vertical_clearance_verified is True and r1.is_synthetic is True

    # 2. Height exceeds clearance
    r2 = assess_height_aware_underbody_clearance(
        [{"boulder_id": "b2", "height_m": 1.6, "height_lower_m": 1.4, "height_upper_m": 1.8}],
        underbody_clearance_m=1.2,
        geometry_verified=True,
        terrain_available=True,
        vertical_reference_compatible=True,
        is_synthetic=True,
    )
    assert r2.status == "HEIGHT_EXCEEDS_UNDERBODY" and r2.vertical_clearance_verified is False

    # 3. Uncertainty interval overlapping clearance threshold
    r3 = assess_height_aware_underbody_clearance(
        [{"boulder_id": "b3", "height_m": 1.0, "height_lower_m": 0.8, "height_upper_m": 1.35}],
        underbody_clearance_m=1.2,
        geometry_verified=True,
        terrain_available=True,
        vertical_reference_compatible=True,
        is_synthetic=True,
    )
    assert r3.status == "HEIGHT_UNCERTAINTY_OVERLAP" and r3.vertical_clearance_verified is False

    # 4. Unknown obstacle height -> HEIGHT_EVIDENCE_UNAVAILABLE
    r4 = assess_height_aware_underbody_clearance(
        [{"boulder_id": "b4", "height_m": None, "height_lower_m": None, "height_upper_m": None}],
        underbody_clearance_m=1.2,
        geometry_verified=True,
        terrain_available=True,
        vertical_reference_compatible=True,
        is_synthetic=True,
    )
    assert r4.status == "HEIGHT_EVIDENCE_UNAVAILABLE" and r4.vertical_clearance_verified is False

    # 5. Landing-foot intersection preserves hard 2D exclusion regardless of tiny height
    r5 = assess_height_aware_underbody_clearance(
        [{"boulder_id": "b5", "height_m": 0.1, "height_lower_m": 0.05, "height_upper_m": 0.15}],
        underbody_clearance_m=2.0,
        geometry_verified=True,
        terrain_available=True,
        vertical_reference_compatible=True,
        foot_intersects_obstacle=True,
        is_synthetic=True,
    )
    assert r5.status == "FOOT_HORIZONTAL_EXCLUSION" and r5.conservative_2d_preserved is True

    # 6 & 7. Missing terrain or incompatible vertical reference
    r6 = assess_height_aware_underbody_clearance(
        [{"boulder_id": "b6", "height_m": 0.3, "height_lower_m": 0.2, "height_upper_m": 0.4}],
        underbody_clearance_m=1.2,
        geometry_verified=True,
        terrain_available=False,
        vertical_reference_compatible=True,
    )
    assert r6.status == "MISSING_TERRAIN_OR_VERTICAL_REF"
    r7 = assess_height_aware_underbody_clearance(
        [{"boulder_id": "b7", "height_m": 0.3, "height_lower_m": 0.2, "height_upper_m": 0.4}],
        underbody_clearance_m=1.2,
        geometry_verified=True,
        terrain_available=True,
        vertical_reference_compatible=False,
    )
    assert r7.status == "MISSING_TERRAIN_OR_VERTICAL_REF"


def test_stage06f_multi_illumination_stereo_residual_and_capabilities() -> None:
    def _obs(
        oid: str,
        *,
        gsd: float = 0.6,
        bounds: tuple[float, float, float, float] = (0.0, 0.0, 100.0, 100.0),
        dets: tuple[dict, ...] = (),
        obscured: tuple[tuple[float, float, float, float], ...] = (),
        mosaic: bool = False,
        crs: str = "IAU_2015:30100",
    ) -> RepeatedObservationRecord:
        return RepeatedObservationRecord(
            observation_id=oid,
            source_image_id=f"img_{oid}",
            dataset_id="synth",
            acquisition_utc="2010-07-28T19:35:36",
            solar_incidence_deg=45.0,
            solar_azimuth_ccw_deg=180.0,
            emission_deg=10.0,
            phase_deg=55.0,
            source_raster_hash="sha_abc",
            native_gsd_m=gsd,
            crs_id=crs,
            transform_list=(gsd, 0.0, bounds[0], 0.0, -gsd, bounds[3]),
            bounds_projected_m=bounds,
            valid_coverage_fraction=1.0,
            registration_quality_note="synthetic fixture",
            model_id="exp_c",
            checkpoint_sha256="sha_c",
            inference_profile="regional_scan",
            is_blended_mosaic=mosaic,
            is_synthetic=True,
            detection_records=dets,
            obscured_regions_xy_m=obscured,
        )

    obs_a = _obs(
        "obs_a",
        dets=(
            {"boulder_id": "a1", "x_m": 20.0, "y_m": 20.0, "diameter_m": 3.0, "confidence_raw": 0.85},
            {"boulder_id": "a_shadow", "x_m": 50.0, "y_m": 50.0, "diameter_m": 2.5, "confidence_raw": 0.72},
            {"boulder_id": "a_conflict", "x_m": 70.0, "y_m": 70.0, "diameter_m": 2.0, "confidence_raw": 0.61},
        ),
    )
    obs_b = _obs(
        "obs_b",
        bounds=(0.0, 0.0, 90.0, 90.0),
        obscured=((45.0, 45.0, 55.0, 55.0),),
        dets=(
            # Shifted by -0.5m in x -> registration offset +0.5 restores match cleanly!
            {"boulder_id": "b1", "x_m": 19.6, "y_m": 20.1, "diameter_m": 3.1, "confidence_raw": 0.90},
            {"boulder_id": "b_only", "x_m": 82.0, "y_m": 82.0, "diameter_m": 2.8, "confidence_raw": 0.68},
        ),
    )
    fused = fuse_repeated_observations(
        [obs_a, obs_b],
        registration_shifts_xy_m={"obs_b": (0.5, 0.0)},
        control_point_residuals_by_obs={"obs_b": (0.2, 0.3, 0.15)},
    )
    assert fused.usable_evidence_merged is True
    assert fused.state_counts["matched"] == 1
    assert fused.state_counts["visibility_insufficient"] == 1  # shadow missed != vanished boulder!
    assert fused.state_counts["conflicting_observations"] >= 1
    matched_rec = [a for a in fused.associations if a.association_state == "matched"][0]
    assert matched_rec.raw_confidence_preserved == (0.85, 0.90)  # never averaged into fake prob!

    # Reject blended mosaic, incompatible scale >2x, and invalid residuals
    bad_mosaic = _obs("mos", mosaic=True)
    bad_scale = _obs("coarse", gsd=2.5)
    f_bad = fuse_repeated_observations([obs_a, bad_mosaic, bad_scale])
    assert f_bad.registration_reports[0].usable is False
    assert f_bad.registration_reports[1].usable is False

    # Stereo: probe + same-NAC-pair rejection + unverified RMSE blocking
    stack = detect_stereo_stack()
    assert stack["ready"] is False  # Local Windows host has no ASP/ISIS
    nac_pair = StereoPairInput(
        left_image_id="M134985003LC",
        right_image_id="M134985003RC",
        left_orbit_id="orb_100",
        right_orbit_id="orb_100",
        same_nac_left_right_strip=True,
        convergence_angle_deg=20.0,
        solar_incidence_diff_deg=1.0,
        overlap_fraction=0.9,
        isis_calibrated=True,
        spice_kernels_available=True,
    )
    elig = assess_stereo_pair_eligibility(nac_pair, stack_probe=stack)
    assert elig["eligible"] is False and any("SAME_OBSERVATION_NAC_PAIR_NOT_ELIGIBLE" in r for r in elig["rejection_reasons"])

    bad_dem = StereoDEMContract(
        source_left_id="L",
        source_right_id="R",
        output_dem_hash="sha123",
        native_gsd_m=2.0,
        vertical_reference="IAU_2015:30100",
        valid_coverage_fraction=0.9,
        registration_residual_m=0.4,
        completeness_fraction=0.85,
        reference_comparison_performed=False,
        rmse_vs_reference_m=0.95,  # MUST fail without reference_comparison_performed=True!
        is_synthetic=True,
    )
    dem_chk = validate_stereo_dem_output(bad_dem)
    assert dem_chk["valid"] is False

    # Residual population preserves null unresolved official estimates & isolates experimental scenarios
    res_pop = build_residual_population_exposure_summary(
        {
            "schema_record": {"validation_status": "EXPERIMENTAL_CONDITIONAL", "observed_boulder_count": 237},
            "completeness": {"completeness_established": False},
            "external_validation": {"status": "UNAVAILABLE"},
            "encounter_estimates": [{"footprint_id": "std", "min_hazardous_diameter_m": 2.0, "expected_count": 0.4, "poisson_ge_1_probability": 0.33}],
        }
    )
    assert res_pop["official_unresolved_exposure"] is None
    assert res_pop["modifies_authoritative_hazard_masks"] is False
    assert len(res_pop["experimental_poisson_scenarios"]) == 1

    caps = discover_advanced_capabilities()
    assert caps["operational_count"] == 0 and caps["total_count"] == 6
    gates = audit_g3_to_g6_gates()
    assert "NOT_PASSED" in gates["gates"]["G5_comparative_science"]["formal_status"]


def test_stage06g_backend_capabilities_stale_clone_report_and_lunar_export(tmp_path: Path) -> None:
    cfg = BackendSettings(
        deployment_profile="LOCAL_DEMO",
        environment="test",
        auth_mode="local_demo",
        runtime_data_dir=tmp_path / "rt",
        rate_limit_requests_per_min=1200,
    )
    app = create_app(cfg)
    with TestClient(app) as client:
        an = client.post(
            "/v1/analyses",
            json={
                "dataset_id": "apollo17",
                "model_id": "lunaris-v3-exp-c-yolo26s-seg",
                "inference_profile": "regional_scan",
                "execution_mode": "research",
                "reuse_cached_detections": True,
                "is_demonstration": True,
            },
        )
        assert an.status_code == 202
        aid = an.json()["analysis_id"]
        assert _wait_job(client, an.json()["job_id"])["status"] == "COMPLETED"

        # 1. Mission Capabilities -> 0/6 real operational on Apollo 17
        caps = client.get(f"/v1/analyses/{aid}/mission-capabilities").json()
        assert caps["capabilities"]["total_count"] == 6
        assert caps["capabilities"]["entries"]["stereo_reconstruction"]["validation_status"] == "UNSUPPORTED_PREREQUISITES"

        # 2. Real Apollo 17 height check MUST return HEIGHT_EVIDENCE_UNAVAILABLE; synthetic fixture works clearly marked
        h_real = client.post(
            f"/v1/analyses/{aid}/mission-height-check",
            json={"underbody_clearance_m": 1.5, "use_synthetic_fixture": False},
        ).json()
        assert h_real["status"] == "HEIGHT_EVIDENCE_UNAVAILABLE" and h_real["is_synthetic"] is False
        h_syn = client.post(
            f"/v1/analyses/{aid}/mission-height-check",
            json={"underbody_clearance_m": 1.5, "use_synthetic_fixture": True},
        ).json()
        assert h_syn["is_synthetic"] is True and h_syn["status"] == "HEIGHT_UNCERTAINTY_OVERLAP"

        # 3. Run exploratory simulation -> verify locked starter 1.0 m / 15 deg provenance & P(H union U) notation
        sim = client.post(
            f"/v1/analyses/{aid}/simulations",
            json={
                "profile_id": "standard_lander_4m",
                "distribution": {"sampling_method": "monte_carlo", "sample_count": 200, "sigma_x_m": 2.0, "sigma_y_m": 2.0},
                "stage_mode": "screening",
                "screening_mode": "exploratory_mapped_only",
            },
        )
        assert sim.status_code == 202
        sim_job = _wait_job(client, sim.json()["job_id"])
        assert sim_job["status"] == "COMPLETED"
        sim_detail = client.get(f"/v1/analyses/{aid}/simulations/{sim_job['result']['result_id']}").json()
        assert sim_detail["stale"] is False
        assert sim_detail["diagnostics"]["search_configuration"]["position_step_m"] == 1.0
        assert sim_detail["diagnostics"]["search_configuration"]["orientation_step_deg"] == 15.0

        # 4. Save + Duplicate scenario preserving parent_scenario_id
        sc1 = client.post(
            f"/v1/analyses/{aid}/scenarios",
            json={
                "label": "Baseline 4m",
                "profile_id": "standard_lander_4m",
                "distribution": {"sigma_x_m": 2.0, "sigma_y_m": 2.0, "sample_count": 200},
                "screening_mode": "exploratory_mapped_only",
                "stage_mode": "screening",
            },
        ).json()
        sc2_resp = client.post(
            f"/v1/analyses/{aid}/scenarios/{sc1['scenario_id']}/duplicate",
            json={"label": "Clone Wide 4m", "distribution": {"sigma_x_m": 4.0, "sigma_y_m": 4.0, "sample_count": 200}},
        )
        assert sc2_resp.status_code == 201
        assert sc2_resp.json()["parent_scenario_id"] == sc1["scenario_id"]

        # 5. Mission Decision-Support Report
        rep_resp = client.get(f"/v1/analyses/{aid}/mission-report")
        assert rep_resp.status_code == 200, rep_resp.text
        rep = rep_resp.json()
        assert rep["report_json"]["is_flight_certified"] is False
        assert "NOT flight-certified" in rep["report_markdown"]

        # 6. Export ZIP includes mission/ folder with Lunar CRS (NOT Earth WGS84) + verified SHA-256!
        exp_req = client.post(
            f"/v1/analyses/{aid}/exports",
            json={"create_zip": True, "include_visualizations": False, "include_mission_intelligence": True},
        )
        assert exp_req.status_code == 202
        exp_done = _wait_job(client, exp_req.json()["job_id"])
        assert exp_done["status"] == "COMPLETED"
        zip_bytes = client.get(exp_done["result"]["zip_download_url"]).content
        with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
            names = set(zf.namelist())
            assert "LUNARIS_ANALYSIS/mission/mission_report.md" in names
            assert "LUNARIS_ANALYSIS/mission/advanced_capabilities.json" in names
            assert "LUNARIS_ANALYSIS/mission/touchdown_simulations.json" in names
            chk_lines = zf.read("LUNARIS_ANALYSIS/checksums.sha256").decode("utf-8").splitlines()
            for line in chk_lines:
                expected_sha, rel = line.split("  ", 1)
                assert hashlib.sha256(zf.read(f"LUNARIS_ANALYSIS/{rel}")).hexdigest() == expected_sha

        # 7. Revision mutation triggers stale=True on older simulation results without erasing history!
        boulders_fc = client.get(f"/v1/analyses/{aid}/boulders/spatial").json()
        first_bid = boulders_fc["features"][0]["id"]
        rev_post = client.post(
            f"/v1/analyses/{aid}/reviews",
            json={
                "expected_parent_revision_id": "rev_0000_ai_baseline",
                "summary_reason": "Mark boulder uncertain to verify stale mission tracking",
                "is_demonstration_only": True,
                "actions": [{"action": "mark_uncertain", "target_boulder_id": first_bid, "reason": "Test staleness"}],
            },
        )
        assert rev_post.status_code == 202
        assert _wait_job(client, rev_post.json()["job_id"])["status"] == "COMPLETED"
        stale_sim = client.get(f"/v1/analyses/{aid}/simulations/{sim_job['result']['result_id']}").json()
        assert stale_sim["stale"] is True
        assert any("REVISION_CHANGED" in r for r in stale_sim["staleness"]["reasons"])
