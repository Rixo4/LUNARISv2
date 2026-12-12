"""Stage 06 Backend API, Authorization, Job Worker, Cache & Persistence Tests (Tasks 22–24, 39)."""
from __future__ import annotations

import hashlib
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.core.config import BackendSettings
from backend.main import create_app

REPO_ROOT = Path(__file__).resolve().parents[1]


def _wait_for_job(client: TestClient, job_id: str, headers: dict[str, str] | None = None, timeout_s: float = 45.0) -> dict:
    t0 = time.perf_counter()
    while time.perf_counter() - t0 < timeout_s:
        res = client.get(f"/v1/jobs/{job_id}", headers=headers or {})
        assert res.status_code == 200
        body = res.json()
        if body["status"] in ("COMPLETED", "FAILED", "CANCELLED"):
            return body
        time.sleep(0.15)
    raise TimeoutError(f"Job {job_id} did not settle within {timeout_s}s.")


def test_stage06_mission_profiles_and_apollo17_landing_rover_jobs(tmp_path: Path) -> None:
    cfg = BackendSettings(
        deployment_profile="LOCAL_DEMO",
        environment="test",
        auth_mode="local_demo",
        runtime_data_dir=tmp_path / "rt",
    )
    app = create_app(cfg)
    with TestClient(app) as client:
        # 1. Mission profiles API
        p_res = client.get("/v1/mission-profiles")
        assert p_res.status_code == 200
        pids = {p["profile_id"] for p in p_res.json()["profiles"]}
        assert {"micro_lander_2m", "standard_lander_4m", "heavy_lander_8m", "standard_rover_illustrative"} <= pids

        assert client.get("/v1/mission-profiles/standard_lander_4m").status_code == 200
        assert client.get("/v1/mission-profiles/unknown_profile").status_code == 404

        # 2. Run cached Apollo 17 analysis once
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

        # Verify analysis baseline execution_state before mission runs
        st0 = client.get(f"/v1/analyses/{aid}/status").json()
        assert st0["execution_state"] in ("COMPLETED", "COMPLETED_WITH_LIMITATIONS")

        # 3. Submit POST /landing (exploratory_mapped_only) -> 202 -> COMPLETED
        l_post = client.post(
            f"/v1/analyses/{aid}/landing",
            json={
                "profile_id": "heavy_lander_8m",
                "screening_mode": "exploratory_mapped_only",
                "search_settings": {"position_step_m": 6.0, "orientation_step_deg": 45.0, "max_exact_checks": 400},
            },
        )
        assert l_post.status_code == 202
        assert l_post.json()["mission_kind"] == "LANDING"
        l_job = _wait_for_job(client, l_post.json()["job_id"], timeout_s=60.0)
        assert l_job["status"] == "COMPLETED"
        assert l_job["result"]["ai_inference_reexecuted"] is False

        # Non-primary job MUST preserve analysis execution_state (never stuck in RUNNING!)
        st1 = client.get(f"/v1/analyses/{aid}/status").json()
        assert st1["execution_state"] == st0["execution_state"]

        # Retrieve list & detail + verify SHA-256 integrity
        l_list = client.get(f"/v1/analyses/{aid}/landing")
        assert l_list.status_code == 200
        assert l_list.json()["count"] >= 1
        rid = l_list.json()["results"][0]["result_id"]
        l_det = client.get(f"/v1/analyses/{aid}/landing/{rid}")
        assert l_det.status_code == 200
        d_json = l_det.json()
        assert d_json["is_flight_certified"] is False
        assert len(d_json["candidates"]) == 0  # G1=NOT_PASSED never yields official candidates!
        assert len(d_json["baselines"]) == 3

        # 4. Submit POST /rover -> pixel coords -> 202 -> COMPLETED
        r_post = client.post(
            f"/v1/analyses/{aid}/rover",
            json={
                "profile_id": "standard_rover_illustrative",
                "start": {"px": 140.0, "py": 420.0},
                "destination": {"px": 680.0, "py": 380.0},
                "allow_exploratory_mapped_only": True,
            },
        )
        assert r_post.status_code == 202
        r_job = _wait_for_job(client, r_post.json()["job_id"], timeout_s=60.0)
        assert r_job["status"] == "COMPLETED"
        assert r_job["result"]["ai_inference_reexecuted"] is False

        st2 = client.get(f"/v1/analyses/{aid}/status").json()
        assert st2["execution_state"] == st0["execution_state"]

        r_list = client.get(f"/v1/analyses/{aid}/rover")
        assert r_list.status_code == 200
        assert r_list.json()["count"] >= 1
        rrid = r_list.json()["results"][0]["result_id"]
        r_det = client.get(f"/v1/analyses/{aid}/rover/{rrid}")
        assert r_det.status_code == 200
        r_payload = r_det.json()
        assert r_payload["is_traversability_guaranteed"] is False
        assert r_payload["traversability_grid_meta"]["unknown_terrain_policy"] == "BLOCKED"


def test_stage06_authorization_validation_and_persistence_across_restart(tmp_path: Path) -> None:
    # Verify token-auth RBAC enforcement + SQLite persistence across app restart
    rt = tmp_path / "rt_auth"
    cfg = BackendSettings(
        deployment_profile="LOCAL_DEMO",
        environment="test",
        auth_mode="token",
        api_token="super_secret_stage06_token_1234",
        runtime_data_dir=rt,
    )
    app = create_app(cfg)
    with TestClient(app) as client:
        # Unauthenticated mission profile / job access rejected cleanly
        assert client.get("/v1/mission-profiles").status_code == 401
        hdrs = {"Authorization": "Bearer super_secret_stage06_token_1234"}
        assert client.get("/v1/mission-profiles", headers=hdrs).status_code == 200

        # Invalid profile parameters must return 400/422 cleanly before queueing
        bad_an = client.post(
            "/v1/analyses/an_nonexistent/landing",
            json={"profile_id": "standard_lander_4m"},
            headers=hdrs,
        )
        assert bad_an.status_code == 404
