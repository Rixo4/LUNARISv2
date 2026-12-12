"""Regression tests for GET /v1/analyses/{analysis_id}/hazards/report."""
from __future__ import annotations

import time
from pathlib import Path

from fastapi.testclient import TestClient

from backend.core.config import BackendSettings
from backend.main import create_app


def _wait_completed(client: TestClient, job_id: str, timeout_s: float = 90.0) -> None:
    deadline = time.perf_counter() + timeout_s
    while time.perf_counter() < deadline:
        r = client.get(f"/v1/jobs/{job_id}")
        assert r.status_code == 200
        st = r.json()["status"]
        if st == "COMPLETED":
            return
        if st in ("FAILED", "CANCELLED"):
            raise AssertionError(f"Job failed: {r.json()}")
        time.sleep(0.25)
    raise AssertionError("Timed out waiting for job")


def test_hazard_report_endpoint_structure_and_integrity(tmp_path: Path) -> None:
    cfg = BackendSettings(
        deployment_profile="LOCAL_DEMO",
        environment="test",
        auth_mode="local_demo",
        runtime_data_dir=tmp_path / "rt_report",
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
        _wait_completed(client, an_resp.json()["job_id"])

        rep_resp = client.get(f"/v1/analyses/{aid}/hazards/report")
        assert rep_resp.status_code == 200, rep_resp.text
        payload = rep_resp.json()
        assert payload["analysis_id"] == aid
        assert len(payload["report_sha256"]) == 64

        rj = payload["report_json"]
        assert rj["is_flight_certified"] is False
        assert rj["scientific_gates_passed"] is False
        assert rj["combined_safety_score"] is None
        assert rj["provenance"]["analysis_id"] == aid
        assert rj["provenance"]["dataset_id"] == "apollo17"
        assert rj["provenance"]["height_measurements_valid"] == 0
        assert len(rj["sections"]) == 11

        expected_titles = [
            "Executive Assessment",
            "Study Region and Dataset",
            "Key Findings",
            "Spatial Distribution of Hazards",
            "Boulder Assessment",
            "Terrain Assessment",
            "Supporting Evidence",
            "Uncertainty and Limitations",
            "Mission Implications",
            "Recommended Actions",
            "Technical Appendix",
        ]
        assert [s["title"] for s in rj["sections"]] == expected_titles
        md = payload["report_markdown"]
        for i, title in enumerate(expected_titles, start=1):
            assert f"## {i}. {title}" in md
        assert "height_m = null" in md or "height_m`) are null" in md
