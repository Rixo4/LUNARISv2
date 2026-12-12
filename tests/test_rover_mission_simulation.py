"""Phase 7 regression tests for Rover Navigation & Mission Simulator backend contracts."""
from __future__ import annotations

import json
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from shapely.geometry import box

from backend.core.config import BackendSettings
from backend.main import create_app
from backend.services.mission_service import resolve_session_point_to_xy_m
from science.mission import (
    RoverPathfinderEngine,
    RoverProfile,
    assemble_synthetic_mission_evidence,
    standard_rover_profile,
)


def _wait_for_job(client: TestClient, job_id: str, timeout_s: float = 90.0) -> dict[str, Any]:
    deadline = time.perf_counter() + timeout_s
    last: dict[str, Any] = {}
    while time.perf_counter() < deadline:
        r = client.get(f"/v1/jobs/{job_id}")
        assert r.status_code == 200, r.text
        last = r.json()
        if last["status"] in {"COMPLETED", "FAILED", "CANCELLED"}:
            return last
        time.sleep(0.25)
    raise AssertionError(f"Job {job_id} timed out: {last}")


def test_rover_destination_validation_and_coordinate_rejection() -> None:
    ev = assemble_synthetic_mission_evidence(width_m=24.0, height_m=24.0)
    mock_session = SimpleNamespace(
        source_raster=SimpleNamespace(georeferenced=False, transform=None, nominal_gsd_m_per_px=1.0),
        hazard_result=SimpleNamespace(evidence=SimpleNamespace(grid=ev.grid)),
    )

    # Pixel -> metric handoff works for image-local coordinates
    xm, ym = resolve_session_point_to_xy_m(mock_session, {"px": 5.0, "py": 4.0}, label="destination")
    assert xm == 5.0 and ym == -4.0

    # Non-finite coordinates rejected with HTTP 400
    with pytest.raises(HTTPException) as exc_nf:
        resolve_session_point_to_xy_m(mock_session, {"x_m": float("nan"), "y_m": 2.0}, label="destination")
    assert exc_nf.value.status_code == 400

    # Lunar lon/lat rejected for Tier B image_local dataset with HTTP 400
    with pytest.raises(HTTPException) as exc_ll:
        resolve_session_point_to_xy_m(mock_session, {"lon_deg": 30.77, "lat_deg": 20.19}, label="destination")
    assert exc_ll.value.status_code == 400

    # Destination outside observed bounds abstains cleanly without snapping
    eng = RoverPathfinderEngine()
    rov = standard_rover_profile()
    res_oob = eng.plan_route_from_evidence(rov, ev, start_xy_m=(4.0, 12.0), end_xy_m=(35.0, 12.0))
    assert res_oob.feasible is False
    assert res_oob.status == "UNAVAILABLE"
    assert "END_BLOCKED_OR_OUTSIDE" in res_oob.reason_codes
    assert "OUTSIDE_OBSERVED_REGION" in res_oob.reason_codes
    assert res_oob.waypoints_px == []


def test_rover_route_success_obstacles_slope_unknown_and_g1_gates() -> None:
    eng = RoverPathfinderEngine()
    rov = standard_rover_profile()

    # 1. Successful route with boulder obstacle detour + DEM elevation profile
    elev = np.tile(np.linspace(-10.0, -4.0, 30, dtype=np.float32), (30, 1))
    ev_obs = assemble_synthetic_mission_evidence(
        width_m=30.0,
        height_m=30.0,
        obstacles=[("boulder_1", box(14.0, 11.0, 16.0, 19.0))],
        elevation_m=elev,
    )
    res_ok = eng.plan_route_from_evidence(rov, ev_obs, start_xy_m=(4.5, 15.0), end_xy_m=(25.5, 15.0))
    assert res_ok.feasible is True
    assert res_ok.status == "FEASIBLE_UNDER_MAPPED_CONSTRAINTS"
    assert (res_ok.route_length_m or 0.0) > 21.0
    assert (res_ok.min_mapped_obstacle_clearance_m or 0.0) > 0.0
    assert len(res_ok.waypoints_px) >= 2
    assert len(res_ok.elevation_profile_m) == len(res_ok.waypoints_px)
    assert all(sc.valid for sc in res_ok.segment_checks)

    # 2. Steep slope wall blocks route completely
    steep = np.zeros((24, 24), dtype=np.float32)
    steep[:, 10:13] = 28.0
    ev_slope = assemble_synthetic_mission_evidence(width_m=24.0, height_m=24.0, slope_deg=steep)
    res_slope = eng.plan_route_from_evidence(rov, ev_slope, start_xy_m=(3.5, 12.0), end_xy_m=(20.5, 12.0))
    assert res_slope.feasible is False
    assert res_slope.status == "UNAVAILABLE"
    assert "DISCONNECTED_TRAVERSABILITY_GRAPH" in res_slope.reason_codes

    # 3. Missing DEM abstains when require_terrain_evidence=True
    ev_nodem = assemble_synthetic_mission_evidence(width_m=20.0, height_m=20.0, terrain_available=False)
    res_nodem = eng.plan_route_from_evidence(rov, ev_nodem, start_xy_m=(3.5, 10.0), end_xy_m=(16.5, 10.0))
    assert res_nodem.feasible is False
    assert res_nodem.status == "EVIDENCE_LIMITED"
    assert "REQUIRED_TERRAIN_UNAVAILABLE" in res_nodem.reason_codes

    # 4. Unknown terrain policy: BLOCKED abstains vs PENALIZED_EXPLORATORY traverses
    ev_unk = assemble_synthetic_mission_evidence(
        width_m=24.0, height_m=24.0, unknown_polys=[box(10.0, 0.0, 13.0, 24.0)]
    )
    res_unk_blocked = eng.plan_route_from_evidence(rov, ev_unk, start_xy_m=(4.0, 12.0), end_xy_m=(20.0, 12.0))
    assert res_unk_blocked.feasible is False
    assert "DISCONNECTED_TRAVERSABILITY_GRAPH" in res_unk_blocked.reason_codes

    rov_penalized = RoverProfile(
        profile_id="rover_penalized",
        display_name="Exploratory Unknown Rover",
        min_hazardous_obstacle_m=2.0,
        unknown_terrain_policy="PENALIZED_EXPLORATORY",
    )
    res_unk_pen = eng.plan_route_from_evidence(
        rov_penalized, ev_unk, start_xy_m=(4.0, 12.0), end_xy_m=(20.0, 12.0)
    )
    assert res_unk_pen.feasible is True
    assert res_unk_pen.is_traversability_guaranteed is False

    # 5. Strict G1 gate enforcement: g1_validated=False blocks strict, allows exploratory clearly marked
    ev_nog1 = assemble_synthetic_mission_evidence(width_m=24.0, height_m=24.0, g1_validated=False)
    res_strict_nog1 = eng.plan_route_from_evidence(
        rov, ev_nog1, start_xy_m=(4.0, 12.0), end_xy_m=(20.0, 12.0), allow_exploratory_mapped_only=False
    )
    assert res_strict_nog1.feasible is False
    assert res_strict_nog1.status == "EVIDENCE_LIMITED"

    res_expl_nog1 = eng.plan_route_from_evidence(
        rov, ev_nog1, start_xy_m=(4.0, 12.0), end_xy_m=(20.0, 12.0), allow_exploratory_mapped_only=True
    )
    assert res_expl_nog1.feasible is True
    assert res_expl_nog1.status == "EVIDENCE_LIMITED"
    assert res_expl_nog1.is_traversability_guaranteed is False


def test_apollo17_landing_handoff_rover_route_and_scenario_persistence(tmp_path: Path) -> None:
    cfg = BackendSettings(
        deployment_profile="LOCAL_DEMO",
        environment="test",
        auth_mode="local_demo",
        runtime_data_dir=tmp_path / "rt",
    )
    app = create_app(cfg)
    with TestClient(app) as client:
        an_resp = client.post(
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
        assert an_resp.status_code == 202, an_resp.text
        aid = an_resp.json()["analysis_id"]
        assert _wait_for_job(client, an_resp.json()["job_id"])["status"] == "COMPLETED"

        # Run exploratory landing screening to get a real candidate handoff point
        l_resp = client.post(
            f"/v1/analyses/{aid}/landing",
            json={
                "profile_id": "standard_lander_4m",
                "screening_mode": "exploratory_mapped_only",
                "search_settings": {"position_step_m": 8.0, "orientation_step_deg": 45.0, "max_exact_checks": 250},
            },
        )
        assert l_resp.status_code == 202, l_resp.text
        assert _wait_for_job(client, l_resp.json()["job_id"])["status"] == "COMPLETED"
        l_list = client.get(f"/v1/analyses/{aid}/landing").json()
        latest_landing = l_list["latest"]
        cands = latest_landing["exploratory_candidates"]
        assert len(cands) >= 1
        cand = cands[0]

        # Strict rover route blocked when G1 is pending
        r_strict = client.post(
            f"/v1/analyses/{aid}/rover",
            json={
                "profile_id": "standard_rover_illustrative",
                "start": {"x_m": cand["evaluation"]["x_m"], "y_m": cand["evaluation"]["y_m"]},
                "destination": {"px": 680.0, "py": 380.0},
                "allow_exploratory_mapped_only": False,
            },
        )
        assert r_strict.status_code == 202
        assert _wait_for_job(client, r_strict.json()["job_id"])["status"] == "COMPLETED"
        strict_latest = client.get(f"/v1/analyses/{aid}/rover").json()["latest"]
        assert strict_latest["feasible"] is False
        assert strict_latest["status"] == "EVIDENCE_LIMITED"

        # Exploratory rover route succeeds from landing candidate start
        r_expl = client.post(
            f"/v1/analyses/{aid}/rover",
            json={
                "profile_id": "standard_rover_illustrative",
                "start": {"x_m": cand["evaluation"]["x_m"], "y_m": cand["evaluation"]["y_m"]},
                "destination": {"px": 680.0, "py": 380.0},
                "allow_exploratory_mapped_only": True,
            },
        )
        assert r_expl.status_code == 202
        assert _wait_for_job(client, r_expl.json()["job_id"])["status"] == "COMPLETED"
        expl_latest = client.get(f"/v1/analyses/{aid}/rover").json()["latest"]
        assert expl_latest["is_traversability_guaranteed"] is False
        assert expl_latest["revision_id"] == latest_landing["revision_id"]

        # Persist scenario capturing candidate, destination, route & revision
        notes_payload = {
            "kind": "rover_surface_simulation",
            "candidate_id": cand["candidate_id"],
            "rover_result_id": expl_latest["result_id"],
            "route_length_m": expl_latest["route_length_m"],
        }
        sc_post = client.post(
            f"/v1/analyses/{aid}/scenarios",
            json={
                "label": "Apollo 17 Rover Sim Scenario",
                "profile_id": "standard_lander_4m",
                "distribution": {},
                "screening_mode": "exploratory_mapped_only",
                "stage_mode": "two_stage",
                "notes": json.dumps(notes_payload),
            },
        )
        assert sc_post.status_code == 201, sc_post.text
        sc_rec = sc_post.json()
        assert sc_rec["analysis_id"] == aid
        assert sc_rec["revision_id"] == expl_latest["revision_id"]

        sc_list = client.get(f"/v1/analyses/{aid}/scenarios").json()
        assert sc_list["count"] >= 1
        assert any(s["scenario_id"] == sc_rec["scenario_id"] for s in sc_list["scenarios"])


def test_mission_results_sync_hazard_version_after_recalc_and_rehydrate(tmp_path: Path) -> None:
    cfg = BackendSettings(
        deployment_profile="LOCAL_DEMO",
        environment="test",
        auth_mode="local_demo",
        runtime_data_dir=tmp_path / "rt_hver",
    )
    app = create_app(cfg)
    with TestClient(app) as client:
        an_resp = client.post(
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
        assert an_resp.status_code == 202, an_resp.text
        aid = an_resp.json()["analysis_id"]
        assert _wait_for_job(client, an_resp.json()["job_id"])["status"] == "COMPLETED"

        # Recalculate hazards -> advances active_hazard_version from 1 to 2
        recalc = client.post(
            f"/v1/analyses/{aid}/hazards/recalculate",
            json={"diameter_low_upper_m": 2.5, "diameter_high_above_m": 4.5},
        )
        assert recalc.status_code in (200, 202), recalc.text
        if recalc.json().get("job_id"):
            assert _wait_for_job(client, recalc.json()["job_id"])["status"] == "COMPLETED"

    # Simulate process restart / cold rehydration from SQLite with a fresh app container
    app2 = create_app(cfg)
    with TestClient(app2) as client2:
        l_resp = client2.post(
            f"/v1/analyses/{aid}/landing",
            json={
                "profile_id": "standard_lander_4m",
                "screening_mode": "exploratory_mapped_only",
                "search_settings": {"position_step_m": 8.0, "orientation_step_deg": 45.0, "max_exact_checks": 250},
            },
        )
        assert l_resp.status_code == 202, l_resp.text
        assert _wait_for_job(client2, l_resp.json()["job_id"])["status"] == "COMPLETED"

        l_list = client2.get(f"/v1/analyses/{aid}/landing").json()
        assert l_list["active_hazard_version"] == 2
        assert l_list["results"][0]["hazard_version"] == 2
        assert l_list["results"][0]["stale"] is False
        assert l_list["latest"]["hazard_version"] == 2
        cand = l_list["latest"]["exploratory_candidates"][0]

        r_resp = client2.post(
            f"/v1/analyses/{aid}/rover",
            json={
                "profile_id": "standard_rover_illustrative",
                "start": {"x_m": cand["evaluation"]["x_m"], "y_m": cand["evaluation"]["y_m"]},
                "destination": {"px": 680.0, "py": 380.0},
                "allow_exploratory_mapped_only": True,
            },
        )
        assert r_resp.status_code == 202, r_resp.text
        assert _wait_for_job(client2, r_resp.json()["job_id"])["status"] == "COMPLETED"

        r_list = client2.get(f"/v1/analyses/{aid}/rover").json()
        assert r_list["active_hazard_version"] == 2
        assert r_list["results"][0]["hazard_version"] == 2
        assert r_list["results"][0]["stale"] is False
        assert r_list["latest"]["hazard_version"] == 2


def test_exploratory_navigation_without_dem_and_suggested_alternative() -> None:
    eng = RoverPathfinderEngine()
    rov = standard_rover_profile()

    # Image-local / no-DEM evidence with boulders + unknown patch
    ev_nodem = assemble_synthetic_mission_evidence(
        width_m=28.0,
        height_m=28.0,
        terrain_available=False,
        obstacles=[("boulder_block", box(12.0, 10.0, 16.0, 18.0))],
        unknown_polys=[box(6.0, 11.0, 9.0, 17.0)],
    )

    # Strict Scientific Navigation must abstain when DEM is missing
    strict_res = eng.plan_route_from_evidence(
        rov, ev_nodem, start_xy_m=(3.5, 14.0), end_xy_m=(24.5, 14.0), allow_exploratory_mapped_only=False
    )
    assert strict_res.feasible is False
    assert strict_res.status == "EVIDENCE_LIMITED"

    # Exploratory Navigation succeeds around boulder & across UNKNOWN without DEM
    exp_res = eng.plan_route_from_evidence(
        rov, ev_nodem, start_xy_m=(3.5, 14.0), end_xy_m=(24.5, 14.0), allow_exploratory_mapped_only=True
    )
    assert exp_res.feasible is True
    assert exp_res.status == "EVIDENCE_LIMITED"
    assert len(exp_res.waypoints_px) >= 3
    assert exp_res.diagnostics.get("navigation_mode") == "exploratory"
    assert exp_res.diagnostics.get("terrain_evidence_used") is False
    assert (exp_res.diagnostics.get("obstacles_avoided_count") or 0) >= 1
    assert all(sc.valid for sc in exp_res.segment_checks)

    # Obstructed destination inside boulder suggests nearest reachable alternative
    blk_res = eng.plan_route_from_evidence(
        rov, ev_nodem, start_xy_m=(3.5, 14.0), end_xy_m=(14.0, 14.0), allow_exploratory_mapped_only=True
    )
    assert blk_res.feasible is False
    assert "END_BLOCKED_OR_OUTSIDE" in blk_res.reason_codes
    alt = blk_res.diagnostics.get("suggested_alternative")
    assert alt is not None and len(alt["px"]) == 2
    # Planning to suggested alternative must succeed
    alt_res = eng.plan_route_from_evidence(
        rov,
        ev_nodem,
        start_xy_m=(3.5, 14.0),
        end_xy_m=(float(alt["xy_m"][0]), float(alt["xy_m"][1])),
        allow_exploratory_mapped_only=True,
    )
    assert alt_res.feasible is True
