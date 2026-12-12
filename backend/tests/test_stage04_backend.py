"""Comprehensive Automated Test Suite for Stage 04A + 04B (LUNARIS CORE Backend)."""
from __future__ import annotations

import io
import json
import math
import time
import zipfile
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from backend.core.config import BackendSettings
from backend.core.logging import redact_secrets
from backend.infrastructure.queue_adapter import RedisRQQueueAdapter
from backend.main import create_app


def _wait_for_job(client: TestClient, job_id: str, timeout_sec: float = 90.0) -> dict[str, Any]:
    deadline = time.perf_counter() + timeout_sec
    last_payload: dict[str, Any] = {}
    while time.perf_counter() < deadline:
        resp = client.get(f"/v1/jobs/{job_id}")
        assert resp.status_code == 200, resp.text
        last_payload = resp.json()
        if last_payload["status"] in {"COMPLETED", "FAILED", "CANCELLED"}:
            return last_payload
        time.sleep(0.25)
    raise AssertionError(f"Job {job_id} did not finish within {timeout_sec}s; last={last_payload}")


def _make_lunar_png_bytes(width: int = 256, height: int = 256) -> bytes:
    rng = np.random.default_rng(42)
    bg = np.clip(rng.normal(loc=115, scale=14, size=(height, width)), 20, 220).astype(np.uint8)
    img = Image.fromarray(bg, mode="L").convert("RGB")
    draw = ImageDraw.Draw(img)
    # Draw synthetic boulder-like sunlit/shadow pairs for fresh detector execution
    draw.ellipse([70, 80, 106, 116], fill=(35, 35, 35))
    draw.ellipse([66, 76, 98, 108], fill=(195, 195, 195))
    draw.ellipse([160, 140, 186, 166], fill=(40, 40, 40))
    draw.ellipse([156, 136, 180, 160], fill=(185, 185, 185))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _assert_no_nan_inf_or_host_paths(obj: Any, *, forbidden_prefix: str = "C:\\FILES") -> None:
    serialized = json.dumps(obj, allow_nan=False)
    assert forbidden_prefix.lower() not in serialized.lower(), f"Internal host path leaked in payload: {serialized[:300]}"
    assert "nan" not in serialized.lower().split(), serialized[:200]


@pytest.fixture()
def isolated_app(tmp_path: Path) -> TestClient:
    cfg = BackendSettings(
        runtime_data_dir=tmp_path / "runtime",
        environment="test",
        auth_mode="local_demo",
        worker_concurrency=1,
    )
    app = create_app(cfg, start_worker=True)
    with TestClient(app) as client:
        yield client


def test_01_health_readiness_and_security_headers(isolated_app: TestClient) -> None:
    root = isolated_app.get("/", headers={"X-Correlation-ID": "cid-smoke-001"})
    assert root.status_code == 200
    assert root.headers["X-Correlation-ID"] == "cid-smoke-001"
    assert root.headers["X-Content-Type-Options"] == "nosniff"
    assert root.headers["X-Frame-Options"] == "DENY"
    assert root.json()["scientific_release_approved"] is False

    health = isolated_app.get("/health")
    assert health.status_code == 200
    assert health.json()["g1_detector_passed"] is False
    assert health.json()["g2_scientific_release_passed"] is False

    ready = isolated_app.get("/ready")
    assert ready.status_code == 200
    r = ready.json()
    assert r["ready"] is True
    assert r["model_artifacts"]["available"] is True
    assert r["scientific_data"]["available"] is True
    assert r["geo_bridge"]["available"] is True
    assert r["g1_detector_passed"] is False
    assert r["g2_scientific_release_passed"] is False
    # Honest offline reporting when Redis daemon is not running
    assert isinstance(r["optional_redis_queue"]["available"], bool)


def test_02_deployment_guard_and_secret_redaction(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="LUNARIS_AUTH_MODE=token"):
        BackendSettings(runtime_data_dir=tmp_path, environment="production", auth_mode="local_demo")

    with pytest.raises(ValueError, match="LUNARIS_AUTH_MODE=token"):
        BackendSettings(runtime_data_dir=tmp_path, host="0.0.0.0", auth_mode="local_demo")

    cfg = BackendSettings(
        runtime_data_dir=tmp_path / "rt",
        environment="production",
        host="0.0.0.0",
        auth_mode="token",
        api_token="super-secret-token-1234",
        worker_concurrency=1,
    )
    assert "super-secret-token-1234" not in json.dumps(cfg.redacted_summary())
    redacted = redact_secrets("Bearer super-secret-token-1234 redis://user:pass@localhost:6379/0")
    assert "super-secret-token-1234" not in redacted
    assert "pass@" not in redacted

    app = create_app(cfg, start_worker=True)
    with TestClient(app) as client:
        # Health stays reachable without token; protected v1 endpoints require Bearer token
        assert client.get("/health").status_code == 200
        assert client.get("/v1/models").status_code in (401, 403)
        authed = client.get("/v1/models", headers={"Authorization": "Bearer super-secret-token-1234"})
        assert authed.status_code == 200


def test_03_model_registry_truthfulness_and_rejection(isolated_app: TestClient) -> None:
    models = isolated_app.get("/v1/models").json()
    by_id = {m["model_id"]: m for m in models}
    assert "lunaris-v3-exp-c-yolo26s-seg" in by_id
    exp_c = by_id["lunaris-v3-exp-c-yolo26s-seg"]
    assert exp_c["checkpoint_available"] is True
    assert exp_c["g1_status"] == "G1_NOT_PASSED_FALLBACK_ACTIVE"
    assert exp_c["is_fallback"] is True

    # E01 & E05 must NOT falsely claim readiness
    assert by_id["e01-yolo26s-seg-coco"]["checkpoint_available"] is False
    assert by_id["e05-yolo11s-seg-comparator"]["checkpoint_available"] is False

    detail = isolated_app.get("/v1/models/lunaris-v3-exp-c-yolo26s-seg").json()
    _assert_no_nan_inf_or_host_paths(detail)
    assert len(detail["checkpoint_sha256"]) == 64

    caps = isolated_app.get("/v1/models/lunaris-v3-exp-c-yolo26s-seg/capabilities").json()
    assert "regional_scan" in caps["profiles"]

    # Reject unknown or unavailable model cleanly
    assert isolated_app.get("/v1/models/not-a-real-model").status_code == 404
    bad_req = isolated_app.post(
        "/v1/analyses",
        json={"dataset_id": "apollo17", "model_id": "e01-yolo26s-seg-coco"},
    )
    assert bad_req.status_code in (400, 409, 422)


def test_04_datasets_upload_validation_and_security_guards(isolated_app: TestClient, tmp_path: Path) -> None:
    ds_list = isolated_app.get("/v1/datasets").json()
    assert any(d["dataset_id"] == "apollo17" for d in ds_list)

    meta = isolated_app.get("/v1/datasets/apollo17/metadata")
    assert meta.status_code == 200
    meta_json = meta.json()
    _assert_no_nan_inf_or_host_paths(meta_json)
    assert meta_json["lunar_radius_m"] == pytest.approx(1_737_400.0)
    assert meta_json["has_dem"] is True

    prev = isolated_app.get("/v1/datasets/apollo17/preview?max_dim=256")
    assert prev.status_code == 200
    assert prev.headers["content-type"].startswith("image/png")
    assert prev.content[:8] == b"\x89PNG\r\n\x1a\n"

    # Path traversal rejected cleanly
    assert isolated_app.get("/v1/datasets/..%2F..%2Fsecret/metadata").status_code in (400, 404)
    assert isolated_app.get("/v1/artifacts/..%2Fsecret").status_code in (400, 404)

    # Reject corrupt non-image bytes claiming PNG
    bad_magic = isolated_app.post(
        "/v1/datasets/upload",
        data={"dataset_name": "Corrupt Fake PNG", "assumed_gsd_m_per_px": "0.5"},
        files={"file": ("bad.png", b"NOT_A_REAL_IMAGE_PAYLOAD", "image/png")},
    )
    assert bad_magic.status_code in (400, 422)

    # Reject NaN in JSON body strictly via StrictApiModel
    nan_resp = isolated_app.post(
        "/v1/analyses",
        content='{"dataset_id": "apollo17", "confidence_threshold": NaN}',
        headers={"Content-Type": "application/json"},
    )
    assert nan_resp.status_code == 422

    # Valid Tier-B PNG upload + deduplication check
    png_bytes = _make_lunar_png_bytes(192, 192)
    up1 = isolated_app.post(
        "/v1/datasets/upload",
        data={"dataset_name": "Synthetic Lunar Patch", "assumed_gsd_m_per_px": "0.5"},
        files={"file": ("patch.png", png_bytes, "image/png")},
    )
    assert up1.status_code == 201, up1.text
    d1 = up1.json()
    assert d1["deduplicated"] is False
    assert d1["dataset"]["tier"] == "tier_b_nongeoreferenced"
    assert d1["dataset"]["coordinate_system_mode"] == "image_local"

    up2 = isolated_app.post(
        "/v1/datasets/upload",
        data={"dataset_name": "Synthetic Lunar Patch Duplicate", "assumed_gsd_m_per_px": "0.5"},
        files={"file": ("patch.png", png_bytes, "image/png")},
    )
    assert up2.status_code == 201
    assert up2.json()["deduplicated"] is True
    assert up2.json()["dataset"]["dataset_id"] == d1["dataset"]["dataset_id"]


def test_05_apollo17_full_scientific_workflow_revisions_hazards_and_exports(isolated_app: TestClient) -> None:
    # 1. Create Apollo 17 analysis asynchronously (research mode, cached catalogue)
    create_payload = {
        "dataset_id": "apollo17",
        "model_id": "lunaris-v3-exp-c-yolo26s-seg",
        "inference_profile": "regional_scan",
        "execution_mode": "research",
        "reuse_cached_detections": True,
        "idempotency_key": "test-apollo17-e2e-001",
    }
    accepted = isolated_app.post("/v1/analyses", json=create_payload)
    assert accepted.status_code == 202, accepted.text
    acc = accepted.json()
    assert acc["deduplicated"] is False
    analysis_id = acc["analysis_id"]
    job_id = acc["job_id"]

    # Idempotent replay returns same analysis_id/job_id
    replay = isolated_app.post("/v1/analyses", json=create_payload)
    assert replay.status_code == 202
    assert replay.json()["deduplicated"] is True
    assert replay.json()["analysis_id"] == analysis_id

    # 2. Wait for background job completion and verify phase events
    job_final = _wait_for_job(isolated_app, job_id, timeout_sec=120.0)
    assert job_final["status"] == "COMPLETED", job_final
    events = isolated_app.get(f"/v1/jobs/{job_id}/events").json()
    assert len(events) >= 2
    assert events[-1]["status"] == "COMPLETED"

    # 3. Inspect analysis detail, capabilities, boulders & GeoJSON
    detail = isolated_app.get(f"/v1/analyses/{analysis_id}").json()
    _assert_no_nan_inf_or_host_paths(detail)
    assert detail["execution_state"] in {"COMPLETED", "COMPLETED_WITH_LIMITATIONS"}
    rev1_id = detail["active_revision_id"]

    caps = isolated_app.get(f"/v1/analyses/{analysis_id}/capabilities").json()
    entries = caps["entries"]
    assert entries["dynamic_hazards"]["status"] in {"AVAILABLE", "AVAILABLE_WITH_LIMITATIONS"}
    assert entries["shadow_photometry"]["status"] in {"MISSING_REQUIRED_DATA", "INSUFFICIENT_EVIDENCE", "NOT_AVAILABLE"}

    boulders_page = isolated_app.get(
        f"/v1/analyses/{analysis_id}/boulders?limit=20&offset=0&sort_by=equivalent_diameter_m&sort_dir=desc"
    ).json()
    assert boulders_page["total_filtered"] == 237
    assert len(boulders_page["records"]) == 20
    first_boulder_id = boulders_page["records"][0]["boulder_id"]

    boulder_one = isolated_app.get(f"/v1/analyses/{analysis_id}/boulders/{first_boulder_id}").json()
    assert boulder_one["record"]["boulder_id"] == first_boulder_id
    assert boulder_one["record"]["height_m"] is None  # Solar geometry unavailable -> null height preserved

    stats = isolated_app.get(f"/v1/analyses/{analysis_id}/boulders/statistics").json()
    assert stats["total_boulders"] == 237
    assert stats["heights_null_count"] == 237

    spatial = isolated_app.get(f"/v1/analyses/{analysis_id}/boulders/spatial").json()
    assert spatial["type"] == "LunarFeatureCollection"
    assert len(spatial["features"]) == 237

    # 4. Fast synchronous cached hazard recalculation (no AI rerun!)
    recalc = isolated_app.post(
        f"/v1/analyses/{analysis_id}/hazards/recalculate",
        json={
            "config_version": "v3.1-test-strict",
            "mode": "terrain_inclusive",
            "diameter_low_upper_m": 1.5,
            "diameter_high_above_m": 3.5,
            "density_low_upper_per_100m2": 1.5,
            "density_high_above_per_100m2": 4.0,
        },
    )
    assert recalc.status_code == 200, recalc.text
    rec_json = recalc.json()
    assert rec_json["mode"] == "synchronous_cached"
    assert rec_json["ai_inference_reexecuted"] is False
    assert rec_json["hazard_summary"]["cache_hit"] is True
    assert rec_json["hazard_version"] == 2

    inspect_cell = isolated_app.get(f"/v1/analyses/{analysis_id}/hazards/inspect?row=10&col=10").json()
    assert inspect_cell["hazard_classification"] in {"LOW_MAPPED_HAZARD", "CAUTION", "HIGH_MAPPED_HAZARD", "UNKNOWN"}
    assert "reason_codes" in inspect_cell

    # 5. Evidence, uncertainty, photometry, population & strict mission assessment
    assert isolated_app.get(f"/v1/analyses/{analysis_id}/evidence").status_code == 200
    assert isolated_app.get(f"/v1/analyses/{analysis_id}/uncertainty").status_code == 200
    phot = isolated_app.get(f"/v1/analyses/{analysis_id}/photometry").json()
    _assert_no_nan_inf_or_host_paths(phot)
    pop = isolated_app.get(f"/v1/analyses/{analysis_id}/population").json()
    _assert_no_nan_inf_or_host_paths(pop)

    mission = isolated_app.post(
        f"/v1/analyses/{analysis_id}/missions/assess",
        json={
            "mission_id": "strict_rover_check",
            "display_name": "Strict Small Rover (Illustrative)",
            "min_hazardous_diameter_m": 0.5,
            "min_required_recall": 0.90,
            "require_g1_validated_detector": True,
        },
    )
    assert mission.status_code == 200, mission.text
    mc = mission.json()["mission_compatibility"]
    mc_state = mc.get("overall_status") or mc.get("status")
    assert mc_state in {"UNSUPPORTED", "INSUFFICIENT_EVIDENCE", "LIMITED"}

    # 6. Human review revision + optimistic concurrency conflict check + revision restore
    stale_review = isolated_app.post(
        f"/v1/analyses/{analysis_id}/reviews",
        json={
            "expected_parent_revision_id": "rev-wrong-stale-id",
            "summary_reason": "Stale parent test",
            "actions": [
                {"action": "accept_detection", "target_boulder_id": first_boulder_id, "reason": "Test"}
            ],
        },
    )
    assert stale_review.status_code == 409

    rev_acc = isolated_app.post(
        f"/v1/analyses/{analysis_id}/reviews",
        json={
            "expected_parent_revision_id": rev1_id,
            "summary_reason": "Accept top boulder & add manual boulder",
            "actions": [
                {"action": "accept_detection", "target_boulder_id": first_boulder_id, "reason": "Clear rim"},
                {
                    "action": "add_missed_boulder",
                    "polygon_px": [[40.0, 40.0], [52.0, 40.0], [52.0, 52.0], [40.0, 52.0]],
                    "reason": "Visible boulder missed by EXP-C",
                },
            ],
            "is_demonstration_only": True,
        },
    )
    assert rev_acc.status_code == 202, rev_acc.text
    rev_job = _wait_for_job(isolated_app, rev_acc.json()["job_id"], timeout_sec=60.0)
    assert rev_job["status"] == "COMPLETED", rev_job

    revs = isolated_app.get(f"/v1/analyses/{analysis_id}/revisions").json()
    assert len(revs) == 2
    assert revs[-1]["active_boulder_count"] == 238
    assert revs[-1]["human_added_count"] == 1
    assert revs[-1]["human_verified_not_ground_truth"] is True
    rev2_id = revs[-1]["revision_id"]

    # Added boulder keeps null AI confidence
    added_b = isolated_app.get(f"/v1/analyses/{analysis_id}/boulders?review_status=HUMAN_ADDED").json()
    assert added_b["total_filtered"] == 1
    assert added_b["records"][0]["confidence_raw"] is None

    # Restore back to rev1_id safely without deleting history
    restore = isolated_app.post(
        f"/v1/analyses/{analysis_id}/revisions/{rev1_id}/restore",
        json={"expected_parent_revision_id": rev2_id, "reason": "Revert demo revision"},
    )
    assert restore.status_code == 202, restore.text
    restore_job = _wait_for_job(isolated_app, restore.json()["job_id"], timeout_sec=60.0)
    assert restore_job["status"] == "COMPLETED"
    revs_after = isolated_app.get(f"/v1/analyses/{analysis_id}/revisions").json()
    assert len(revs_after) == 3

    # 7. Layers, artifacts & asynchronous ZIP export download
    layers = isolated_app.get(f"/v1/analyses/{analysis_id}/layers").json()
    assert isinstance(layers["layers"], list) and len(layers["layers"]) == 19
    export_resp = isolated_app.post(
        f"/v1/analyses/{analysis_id}/exports",
        json={"create_zip": True, "include_visualizations": False},
    )
    assert export_resp.status_code == 202, export_resp.text
    exp_job = _wait_for_job(isolated_app, export_resp.json()["job_id"], timeout_sec=60.0)
    assert exp_job["status"] == "COMPLETED", exp_job

    exp_list = isolated_app.get(f"/v1/analyses/{analysis_id}/exports").json()
    assert exp_list["zip_available"] is True
    assert exp_list["export_artifact_count"] >= 4
    dl_url = exp_list["latest_zip"]["download_url"]

    dl = isolated_app.get(dl_url)
    assert dl.status_code == 200
    assert len(dl.headers.get("X-Lunaris-Sha256", "")) == 64
    with zipfile.ZipFile(io.BytesIO(dl.content)) as zf:
        names = zf.namelist()
        assert len(names) >= 4
        assert any(name.endswith(".json") for name in names)


def test_06_fresh_inference_and_restart_persistence(tmp_path: Path) -> None:
    rt_dir = tmp_path / "persistent_runtime"
    cfg1 = BackendSettings(runtime_data_dir=rt_dir, environment="test", auth_mode="local_demo")
    app1 = create_app(cfg1, start_worker=True)
    with TestClient(app1) as c1:
        # Upload Tier-B patch and run REAL fresh EXP-C inference (reuse_cached_detections=False)
        png_bytes = _make_lunar_png_bytes(192, 192)
        up = c1.post(
            "/v1/datasets/upload",
            data={"dataset_name": "Fresh Inference Test Patch", "assumed_gsd_m_per_px": "0.5"},
            files={"file": ("fresh_patch.png", png_bytes, "image/png")},
        )
        assert up.status_code == 201
        ds_id = up.json()["dataset"]["dataset_id"]

        created = c1.post(
            "/v1/analyses",
            json={
                "dataset_id": ds_id,
                "model_id": "lunaris-v3-exp-c-yolo26s-seg",
                "inference_profile": "quick_scan",
                "execution_mode": "essential",
                "reuse_cached_detections": False,
                "confidence_threshold": 0.15,
            },
        )
        assert created.status_code == 202, created.text
        analysis_id = created.json()["analysis_id"]
        job_id = created.json()["job_id"]
        final_job = _wait_for_job(c1, job_id, timeout_sec=120.0)
        assert final_job["status"] == "COMPLETED", final_job

        detail1 = c1.get(f"/v1/analyses/{analysis_id}").json()
        assert final_job["result"]["ai_inference_runs"] >= 1
        assert detail1["manifest"]["inference"]["profile_id"] == "quick_scan"

    # Restart brand new FastAPI app instance against the exact same SQLite DB & storage directory!
    cfg2 = BackendSettings(runtime_data_dir=rt_dir, environment="test", auth_mode="local_demo")
    app2 = create_app(cfg2, start_worker=True)
    with TestClient(app2) as c2:
        listed = c2.get("/v1/analyses").json()
        assert any(item["analysis_id"] == analysis_id for item in listed)
        detail2 = c2.get(f"/v1/analyses/{analysis_id}")
        assert detail2.status_code == 200
        assert detail2.json()["active_revision_id"] == detail1["active_revision_id"]
        # Fast cached hazard recalculation works cleanly after restart reconstruction!
        recalc2 = c2.post(
            f"/v1/analyses/{analysis_id}/hazards/recalculate",
            json={"config_version": "post-restart-recalc", "mode": "boulder_only"},
        )
        assert recalc2.status_code == 200
        assert recalc2.json()["ai_inference_reexecuted"] is False


def test_07_redis_rq_adapter_serialization_and_cancellation(isolated_app: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    # Verify RedisRQQueueAdapter serializes ONLY primitive job_id string via RQ enqueue
    captured: dict[str, Any] = {}

    class FakeRQJob:
        id = "rq-fake-job-123"

    class FakeQueue:
        def __init__(self, name: str, connection: Any, **kwargs: Any) -> None:
            self.name = name
            self.connection = connection
            self.kwargs = kwargs

        def enqueue(self, fn: str, *args: Any, **kwargs: Any) -> FakeRQJob:
            captured["fn"] = fn
            captured["args"] = args
            captured["kwargs"] = kwargs
            return FakeRQJob()

    import rq
    import redis

    monkeypatch.setattr(redis.Redis, "from_url", staticmethod(lambda url: object()))
    monkeypatch.setattr(rq, "Queue", FakeQueue)

    adapter = RedisRQQueueAdapter(redis_url="redis://127.0.0.1:6379/0", queue_name="lunaris_science")
    backend_id = adapter.enqueue("job_abc123", job_type="ANALYZE_REGION", timeout_sec=300)
    assert backend_id == "rq:rq-fake-job-123"
    assert captured["fn"] == "backend.workers.tasks.execute_job_entrypoint"
    assert captured["args"] == ("job_abc123",)
    assert captured["kwargs"]["job_id"] == "job_abc123"

    # Cancellation API endpoint works cleanly (either cancels active job or reports already finished cleanly)
    acc = isolated_app.post(
        "/v1/analyses",
        json={
            "dataset_id": "apollo17",
            "model_id": "lunaris-v3-exp-c-yolo26s-seg",
            "inference_profile": "regional_scan",
            "execution_mode": "scientific",
            "reuse_cached_detections": True,
        },
    ).json()
    cancel_resp = isolated_app.post(f"/v1/analyses/{acc['analysis_id']}/cancel")
    assert cancel_resp.status_code == 200
    _wait_for_job(isolated_app, acc["job_id"], timeout_sec=120.0)
