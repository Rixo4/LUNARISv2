"""Stage 06D & 06E Backend Simulation, Scenario & Comparison API + Persistence Tests (Tasks 19–21, 35)."""
from __future__ import annotations

import time
from pathlib import Path

from fastapi.testclient import TestClient

from backend.core.config import BackendSettings
from backend.main import create_app


def _wait_for_job(client: TestClient, job_id: str, headers: dict[str, str] | None = None, timeout_s: float = 90.0) -> dict:
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < timeout_s:
        res = client.get(f"/v1/jobs/{job_id}", headers=headers or {})
        assert res.status_code == 200
        body = res.json()
        if body["status"] in ("COMPLETED", "FAILED", "CANCELLED"):
            return body
        time.sleep(0.15)
    raise TimeoutError(f"Job {job_id} did not settle within {timeout_s}s.")


def test_stage06de_simulations_scenarios_comparisons_and_persistence(tmp_path: Path) -> None:
    cfg = BackendSettings(
        deployment_profile="LOCAL_DEMO",
        environment="test",
        auth_mode="local_demo",
        runtime_data_dir=tmp_path / "rt",
    )
    app = create_app(cfg)
    with TestClient(app) as client:
        # 1. Start cached Apollo 17 analysis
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
        assert an_resp.status_code == 202
        aid = an_resp.json()["analysis_id"]
        j_an = _wait_for_job(client, an_resp.json()["job_id"], timeout_s=60.0)
        assert j_an["status"] == "COMPLETED"
        st0 = client.get(f"/v1/analyses/{aid}/status").json()["execution_state"]

        # 2. Invalid Sobol non-power-of-two MUST fail synchronously with 400
        bad_sob = client.post(
            f"/v1/analyses/{aid}/simulations",
            json={
                "profile_id": "standard_lander_4m",
                "distribution": {"sampling_method": "sobol", "sample_count": 500},
                "stage_mode": "screening",
                "screening_mode": "exploratory_mapped_only",
            },
        )
        assert bad_sob.status_code == 400

        # 3. Strict simulation abstains cleanly (INSUFFICIENT_EVIDENCE)
        strict_post = client.post(
            f"/v1/analyses/{aid}/simulations",
            json={
                "profile_id": "standard_lander_4m",
                "distribution": {"sampling_method": "monte_carlo", "sample_count": 500, "sigma_x_m": 2.0, "sigma_y_m": 2.0},
                "stage_mode": "screening",
                "screening_mode": "strict_scientific",
                "search_settings": {"position_step_m": 6.0, "orientation_step_deg": 45.0, "max_exact_checks": 400},
            },
        )
        assert strict_post.status_code == 202
        j_strict = _wait_for_job(client, strict_post.json()["job_id"])
        assert j_strict["status"] == "COMPLETED"
        assert j_strict["result"]["outcome_status"] == "INSUFFICIENT_EVIDENCE"

        # 4. Exploratory two-stage Monte Carlo simulation with sensitivity
        exp_post = client.post(
            f"/v1/analyses/{aid}/simulations",
            json={
                "profile_id": "standard_lander_4m",
                "distribution": {"sampling_method": "monte_carlo", "sample_count": 500, "sigma_x_m": 2.0, "sigma_y_m": 2.0, "seed": 42},
                "stage_mode": "two_stage",
                "screening_mode": "exploratory_mapped_only",
                "screening_sample_count": 500,
                "finalist_sample_count": 2000,
                "search_settings": {"position_step_m": 4.0, "orientation_step_deg": 45.0, "max_exact_checks": 600},
                "include_sensitivity": True,
            },
        )
        assert exp_post.status_code == 202
        assert exp_post.json()["mission_kind"] == "SIMULATION"
        j_exp = _wait_for_job(client, exp_post.json()["job_id"])
        assert j_exp["status"] == "COMPLETED"
        assert j_exp["result"]["ai_inference_reexecuted"] is False

        # Ensure primary execution_state remained untouched!
        assert client.get(f"/v1/analyses/{aid}/status").json()["execution_state"] == st0

        sim_list = client.get(f"/v1/analyses/{aid}/simulations").json()
        assert sim_list["count"] >= 2
        sim_det = client.get(f"/v1/analyses/{aid}/simulations/{j_exp['result']['result_id']}").json()
        assert sim_det["is_flight_certified"] is False
        assert len(sim_det["candidates"]) == 0
        assert len(sim_det["exploratory_candidates"]) >= 1
        assert len(sim_det["sensitivity_runs"]) == 6
        assert sim_det["exploratory_candidates"][0]["exposure"]["intervals_applicable"] is True

        # 5. Paired Baselines Comparison
        cmp_base_post = client.post(
            f"/v1/analyses/{aid}/comparisons",
            json={
                "comparison_kind": "paired_baselines",
                "profile_id": "standard_lander_4m",
                "distribution": {"sampling_method": "monte_carlo", "sample_count": 500, "sigma_x_m": 2.0, "sigma_y_m": 2.0},
                "search_settings": {"position_step_m": 4.0, "orientation_step_deg": 45.0, "max_exact_checks": 500},
                "sample_count": 500,
            },
        )
        assert cmp_base_post.status_code == 202
        j_cmp = _wait_for_job(client, cmp_base_post.json()["job_id"])
        assert j_cmp["status"] == "COMPLETED"
        cmp_det = client.get(f"/v1/analyses/{aid}/comparisons/{j_cmp['result']['result_id']}").json()
        assert cmp_det["comparison_kind"] == "paired_baselines"
        assert len(cmp_det["baseline_outcomes"]) == 3

        # 6. Scenario registry CRUD + multi-scenario comparison
        s1 = client.post(
            f"/v1/analyses/{aid}/scenarios",
            json={
                "label": "Standard 4m (sigma=2m)",
                "profile_id": "standard_lander_4m",
                "distribution": {"sigma_x_m": 2.0, "sigma_y_m": 2.0, "sample_count": 500},
                "search_settings": {"position_step_m": 4.0, "orientation_step_deg": 45.0, "max_exact_checks": 500},
                "screening_mode": "exploratory_mapped_only",
            },
        )
        assert s1.status_code == 201
        s2 = client.post(
            f"/v1/analyses/{aid}/scenarios",
            json={
                "label": "Heavy 8m (sigma=4m)",
                "profile_id": "heavy_lander_8m",
                "distribution": {"sigma_x_m": 4.0, "sigma_y_m": 4.0, "sample_count": 500},
                "search_settings": {"position_step_m": 4.0, "orientation_step_deg": 45.0, "max_exact_checks": 500},
                "screening_mode": "exploratory_mapped_only",
                "parent_scenario_id": s1.json()["scenario_id"],
            },
        )
        assert s2.status_code == 201
        assert client.get(f"/v1/analyses/{aid}/scenarios").json()["count"] == 2

        cmp_scen = client.post(
            f"/v1/analyses/{aid}/comparisons",
            json={
                "comparison_kind": "multi_scenario",
                "scenario_ids": [s1.json()["scenario_id"], s2.json()["scenario_id"]],
                "sample_count": 400,
                "seed": 42,
            },
        )
        assert cmp_scen.status_code == 202
        j_sc = _wait_for_job(client, cmp_scen.json()["job_id"])
        assert j_sc["status"] == "COMPLETED"
        sc_det = client.get(f"/v1/analyses/{aid}/comparisons/{j_sc['result']['result_id']}").json()
        assert sc_det["comparison_kind"] == "multi_scenario"
        assert len(sc_det["scenario_entries"]) == 2
        assert sc_det["evidence_compatible"] is True
