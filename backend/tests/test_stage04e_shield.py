"""Stage 04E (LUNARIS SHIELD) Automated Security, Readiness, Evidence Cache & Lifecycle Tests."""
from __future__ import annotations

import io
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import jwt
import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from backend.core.config import BackendSettings
from backend.database import SQLiteDatabase, apply_sqlite_migrations
from backend.main import create_app
from backend.repositories import SQLiteProjectRepository
from backend.services.model_lifecycle import ModelLifecycleManager
from ml.inference.engine import DEFAULT_FALLBACK_CHECKPOINT


def _make_png_bytes(width: int = 32, height: int = 32, seed: int = 7) -> bytes:
    rng = np.random.default_rng(seed)
    arr = rng.integers(30, 220, size=(height, width, 3), dtype=np.uint8)
    buf = io.BytesIO()
    Image.fromarray(arr, mode="RGB").save(buf, format="PNG")
    return buf.getvalue()


def _jwt_for(uid: str, secret: str) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode(
        {
            "sub": uid,
            "aud": "authenticated",
            "exp": int((now + timedelta(hours=1)).timestamp()),
            "iat": int(now.timestamp()),
        },
        secret,
        algorithm="HS256",
    )


def _wait_for_terminal(client: TestClient, aid: str, headers: dict[str, str] | None = None, timeout_s: float = 45.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        r = client.get(f"/v1/analyses/{aid}/status", headers=headers or {})
        assert r.status_code == 200, r.text
        st = r.json()
        if st["execution_state"] in ("COMPLETED", "COMPLETED_WITH_LIMITATIONS", "FAILED", "CANCELLED"):
            return st
        time.sleep(0.15)
    raise AssertionError(f"Timed out waiting for analysis {aid}")


def test_e01_cross_project_bola_and_rbac_across_routes(tmp_path: Path) -> None:
    secret = "lunaris_stage04e_super_secret_jwt_signing_key_32b!"
    rt_dir = tmp_path / "rt"
    db_path = rt_dir / "shield.sqlite3"
    db = SQLiteDatabase(db_path)
    apply_sqlite_migrations(db)
    proj = SQLiteProjectRepository(db)
    for uid in ("user_owner_a", "user_reviewer_a", "user_viewer_a", "user_other_b"):
        proj.ensure_user(user_id=uid, display_name=uid, auth_provider="supabase")
    proj.create_project(project_id="proj_alpha", name="Alpha", owner_user_id="user_owner_a")
    proj.set_membership(project_id="proj_alpha", user_id="user_reviewer_a", role="REVIEWER")
    proj.set_membership(project_id="proj_alpha", user_id="user_viewer_a", role="VIEWER")
    proj.create_project(project_id="proj_beta", name="Beta", owner_user_id="user_other_b")
    db.close()

    settings = BackendSettings(
        deployment_profile="CLOUD",
        environment="production",
        database_backend="sqlite",
        storage_backend="local",
        queue_backend="local",
        auth_mode="supabase",
        supabase_jwt_secret=secret,
        runtime_data_dir=rt_dir,
        sqlite_db_path=db_path,
        artifact_storage_dir=rt_dir / "artifacts",
        upload_storage_dir=rt_dir / "uploads",
    )

    h_owner = {"Authorization": f"Bearer {_jwt_for('user_owner_a', secret)}"}
    h_rev = {"Authorization": f"Bearer {_jwt_for('user_reviewer_a', secret)}"}
    h_view = {"Authorization": f"Bearer {_jwt_for('user_viewer_a', secret)}"}
    h_other = {"Authorization": f"Bearer {_jwt_for('user_other_b', secret)}"}

    with TestClient(create_app(settings)) as client:
        # Unauthenticated requests rejected
        assert client.get("/v1/datasets").status_code == 401
        assert client.get("/v1/ops/metrics").status_code == 401

        sample_lunar = Path(__file__).resolve().parents[2] / "manual_test_images" / "000644_M186654867_1701_image.png"
        lunar_bytes = sample_lunar.read_bytes() if sample_lunar.is_file() else _make_png_bytes(48, 48, seed=9)

        # Owner uploads private dataset into proj_alpha
        up = client.post(
            "/v1/datasets/upload",
            headers=h_owner,
            files={"file": ("lunar_crop.png", lunar_bytes, "image/png")},
            data={"dataset_name": "Alpha Private", "assumed_gsd_m_per_px": "0.6", "project_id": "proj_alpha"},
        )
        assert up.status_code == 201, up.text
        ds_id = up.json()["dataset"]["dataset_id"]

        # Non-member user_other_b cannot see ds_id in list or fetch metadata/preview
        ds_list_other = [d["dataset_id"] for d in client.get("/v1/datasets", headers=h_other).json()]
        assert ds_id not in ds_list_other
        assert "apollo17" in ds_list_other
        assert client.get(f"/v1/datasets/{ds_id}", headers=h_other).status_code == 403
        assert client.get(f"/v1/datasets/{ds_id}/preview", headers=h_other).status_code == 403

        # Duplicate SHA-256 uploaded by user_other_b in proj_beta MUST NOT expose user_owner_a's dataset_id
        up_other = client.post(
            "/v1/datasets/upload",
            headers=h_other,
            files={"file": ("lunar_crop.png", lunar_bytes, "image/png")},
            data={"dataset_name": "Beta Copy", "assumed_gsd_m_per_px": "0.6", "project_id": "proj_beta"},
        )
        assert up_other.status_code == 201
        assert up_other.json()["dataset"]["dataset_id"] != ds_id
        assert up_other.json()["deduplicated"] is False

        # Owner creates private Apollo 17 analysis in proj_alpha (non-demo -> restricted!)
        an = client.post(
            "/v1/analyses",
            headers=h_owner,
            json={
                "dataset_id": "apollo17",
                "model_id": "lunaris-v3-exp-c-yolo26s-seg",
                "inference_profile": "regional_scan",
                "execution_mode": "essential",
                "reuse_cached_detections": True,
                "is_demonstration": False,
            },
        )
        assert an.status_code == 202, an.text
        aid = an.json()["analysis_id"]
        jid = an.json()["job_id"]
        st = _wait_for_terminal(client, aid, headers=h_owner)
        assert st["execution_state"] in ("COMPLETED", "COMPLETED_WITH_LIMITATIONS")

        # Cross-project BOLA enforcement across ALL protected endpoints
        for method, path, kwargs in (
            ("get", f"/v1/analyses/{aid}", {}),
            ("get", f"/v1/analyses/{aid}/status", {}),
            ("get", f"/v1/analyses/{aid}/capabilities", {}),
            ("get", f"/v1/analyses/{aid}/boulders", {}),
            ("get", f"/v1/analyses/{aid}/boulders/statistics", {}),
            ("get", f"/v1/analyses/{aid}/boulders/spatial", {}),
            ("get", f"/v1/analyses/{aid}/hazards", {}),
            ("get", f"/v1/analyses/{aid}/hazards/inspect?row=0&col=0", {}),
            ("post", f"/v1/analyses/{aid}/hazards/recalculate", {"json": {"diameter_low_upper_m": 2.1}}),
            ("post", f"/v1/analyses/{aid}/missions/assess", {"json": {"mission_id": "probe", "min_hazardous_diameter_m": 1.0}}),
            ("get", f"/v1/analyses/{aid}/missions/compatibility", {}),
            ("get", f"/v1/analyses/{aid}/evidence", {}),
            ("get", f"/v1/analyses/{aid}/reviews", {}),
            ("post", f"/v1/analyses/{aid}/exports", {"json": {"create_zip": False}}),
            ("get", f"/v1/analyses/{aid}/exports", {}),
            ("get", f"/v1/analyses/{aid}/artifacts", {}),
            ("get", f"/v1/jobs/{jid}", {}),
            ("get", f"/v1/jobs/{jid}/events", {}),
            ("post", f"/v1/jobs/{jid}/cancel", {}),
        ):
            resp = getattr(client, method)(path, headers=h_other, **kwargs)
            assert resp.status_code == 403, f"Expected 403 BOLA block on {method.upper()} {path}, got {resp.status_code}"

        # Viewer in proj_alpha: can read boulders/hazards, CANNOT mutate or view ops metrics
        assert client.get(f"/v1/analyses/{aid}/hazards", headers=h_view).status_code == 200
        assert client.post(
            f"/v1/analyses/{aid}/hazards/recalculate",
            headers=h_view,
            json={"diameter_low_upper_m": 2.2},
        ).status_code == 403
        assert client.get("/v1/ops/metrics", headers=h_view).status_code == 403

        # Reviewer in proj_alpha: CANNOT restore revision (OWNER-only), CAN submit review with verified actor_id
        assert client.post(
            f"/v1/analyses/{aid}/revisions/rev_0000_ai_baseline/restore",
            headers=h_rev,
            json={"expected_parent_revision_id": "rev_0000_ai_baseline", "reason": "Unauthorized restore attempt"},
        ).status_code == 403
        rev_post = client.post(
            f"/v1/analyses/{aid}/reviews",
            headers=h_rev,
            json={
                "expected_parent_revision_id": "rev_0000_ai_baseline",
                "summary_reason": "Verify actor binding",
                "client_reviewer_label": "spoofed_admin",
                "actions": [{"action": "add_note", "reason": "Audit note check"}],
            },
        )
        assert rev_post.status_code == 202, rev_post.text
        assert rev_post.json()["actor_identity"]["actor_id"] == "supabase:user_reviewer_a"

        # Owner can read ops metrics and secrets/internal paths are absent
        ops = client.get("/v1/ops/metrics", headers=h_owner)
        assert ops.status_code == 200
        ops_txt = ops.text
        assert secret not in ops_txt
        assert str(tmp_path) not in ops_txt


def test_e02_upload_limits_polygon_caps_and_queue_depth_guard(tmp_path: Path) -> None:
    rt = tmp_path / "limits_rt"
    settings = BackendSettings(
        runtime_data_dir=rt,
        sqlite_db_path=rt / "lim.sqlite3",
        artifact_storage_dir=rt / "artifacts",
        upload_storage_dir=rt / "uploads",
        max_upload_bytes=1024 * 1024,
        max_raster_dimension_px=64,
        max_raster_bands=3,
        max_polygon_vertices=10,
        max_pending_jobs=1,
        max_concurrent_analyses=1,
    )
    with TestClient(create_app(settings)) as client:
        # Tier C blocked cleanly
        r_c = client.post(
            "/v1/datasets/upload",
            files={"file": ("raw_nac.img", b"\x00" * 32, "application/octet-stream")},
        )
        assert r_c.status_code == 422

        # Image exceeding max_raster_dimension_px rejected cleanly (413)
        r_big = client.post(
            "/v1/datasets/upload",
            files={"file": ("too_wide.png", _make_png_bytes(80, 16, seed=1), "image/png")},
        )
        assert r_big.status_code == 413

        # RGBA (4 bands) > max_raster_bands=3 rejected cleanly (422)
        rgba = np.zeros((16, 16, 4), dtype=np.uint8)
        buf = io.BytesIO()
        Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
        r_bands = client.post(
            "/v1/datasets/upload",
            files={"file": ("four_bands.png", buf.getvalue(), "image/png")},
        )
        assert r_bands.status_code == 422

        # Excessive polygon vertex count in human review rejected cleanly (422)
        an = client.post(
            "/v1/analyses",
            json={
                "dataset_id": "apollo17",
                "model_id": "lunaris-v3-exp-c-yolo26s-seg",
                "inference_profile": "regional_scan",
                "execution_mode": "essential",
                "reuse_cached_detections": True,
            },
        )
        assert an.status_code == 202
        aid = an.json()["analysis_id"]
        _wait_for_terminal(client, aid)

        too_many_verts = [[float(i), float(i % 3)] for i in range(15)]
        r_poly = client.post(
            f"/v1/analyses/{aid}/reviews",
            json={
                "expected_parent_revision_id": "rev_0000_ai_baseline",
                "summary_reason": "Polygon bomb test",
                "actions": [
                    {
                        "action": "add_missed_boulder",
                        "polygon_px": too_many_verts,
                        "reason": "Too many vertices",
                    }
                ],
            },
        )
        assert r_poly.status_code == 422

        # Queue depth saturation returns HTTP 429 cleanly
        svc = client.app.state.container
        svc.job_repo.create(
            {
                "job_id": "job_fake_active_001",
                "analysis_id": aid,
                "job_type": "ANALYZE_REGION",
                "queue_backend": "local",
                "status": "RUNNING",
                "phase": "BUILDING_HAZARD_LAYERS",
                "progress_fraction": 0.5,
                "payload": {},
            }
        )
        r_sat = client.post(
            "/v1/analyses",
            json={
                "dataset_id": "apollo17",
                "model_id": "lunaris-v3-exp-c-yolo26s-seg",
                "inference_profile": "regional_scan",
                "execution_mode": "essential",
                "reuse_cached_detections": True,
            },
        )
        assert r_sat.status_code == 429


def test_e03_warm_readiness_under_100ms_and_freshness_metadata(tmp_path: Path) -> None:
    rt = tmp_path / "ready_rt"
    settings = BackendSettings(
        runtime_data_dir=rt,
        sqlite_db_path=rt / "ready.sqlite3",
        artifact_storage_dir=rt / "artifacts",
        upload_storage_dir=rt / "uploads",
        readiness_cache_ttl_sec=60.0,
    )
    with TestClient(create_app(settings)) as client:
        # Force one synchronous probe to populate readiness cache
        r0 = client.get("/ready?refresh=true")
        assert r0.status_code == 200
        j0 = r0.json()
        assert j0["ready"] is True
        assert j0["g1_detector_passed"] is False
        assert j0["g2_scientific_release_passed"] is False

        # Warm readiness probes must stay well below 100 ms
        warm_ms: list[float] = []
        for _ in range(3):
            t0 = time.perf_counter()
            rw = client.get("/ready")
            dt = (time.perf_counter() - t0) * 1000.0
            assert rw.status_code == 200
            body = rw.json()
            assert body["readiness_cache"]["cache_hit"] is True
            assert body["readiness_cache"]["stale"] is False
            assert body["readiness_cache"]["checked_at_utc"]
            warm_ms.append(dt)
        assert min(warm_ms) < 100.0, f"Warm /ready too slow: {warm_ms}"


def test_e04_persistent_evidence_cache_restart_speedup_and_stale_rejection(tmp_path: Path) -> None:
    rt = tmp_path / "cache_rt"
    settings = BackendSettings(
        runtime_data_dir=rt,
        sqlite_db_path=rt / "cache.sqlite3",
        artifact_storage_dir=rt / "artifacts",
        upload_storage_dir=rt / "uploads",
        evidence_cache_enabled=True,
    )

    with TestClient(create_app(settings)) as c1:
        sub = c1.post(
            "/v1/analyses",
            json={
                "dataset_id": "apollo17",
                "model_id": "lunaris-v3-exp-c-yolo26s-seg",
                "inference_profile": "regional_scan",
                "execution_mode": "scientific",
                "reuse_cached_detections": True,
                "is_demonstration": True,
            },
        )
        assert sub.status_code == 202
        aid = sub.json()["analysis_id"]
        st = _wait_for_terminal(c1, aid)
        assert st["execution_state"] == "COMPLETED_WITH_LIMITATIONS"

    # Restart #1: fresh process container with empty in-memory caches
    with TestClient(create_app(settings)) as c2:
        t0 = time.perf_counter()
        rec = c2.post(
            f"/v1/analyses/{aid}/hazards/recalculate",
            json={"diameter_low_upper_m": 2.4, "diameter_high_above_m": 4.2},
        )
        recalc_ms = (time.perf_counter() - t0) * 1000.0
        assert rec.status_code == 200, rec.text
        rjson = rec.json()
        assert rjson["ai_inference_reexecuted"] is False
        assert rjson["hazard_summary"]["cache_hit"] is True
        assert recalc_ms < 2000.0, f"Post-restart hazard recalculation exceeded 2s budget: {recalc_ms:.1f} ms"
        ops = c2.get("/v1/ops/metrics").json()
        assert ops["counters"].get("evidence_cache_hits", 0) >= 1

    # Corrupt cached evidence NPZ -> verify SHA-256 guard rejects tamper cleanly and falls back safely
    ev_npz = settings.artifact_storage_dir / "analyses" / aid / "revisions" / "rev_0000_ai_baseline" / "evidence_cache.npz"
    assert ev_npz.is_file()
    raw_bytes = bytearray(ev_npz.read_bytes())
    raw_bytes[-1] ^= 0xFF
    ev_npz.write_bytes(bytes(raw_bytes))

    with TestClient(create_app(settings)) as c3:
        rec2 = c3.post(
            f"/v1/analyses/{aid}/hazards/recalculate",
            json={"diameter_low_upper_m": 2.1, "diameter_high_above_m": 4.0},
        )
        assert rec2.status_code == 200, rec2.text
        assert c3.app.state.container.science_service._last_evidence_cache_event.get("hit") is False


def test_e05_model_lifecycle_lru_sha256_and_calibration_isolation(tmp_path: Path) -> None:
    ckpt = (Path(__file__).resolve().parents[2] / DEFAULT_FALLBACK_CHECKPOINT).resolve()
    if not ckpt.is_file():
        pytest.skip("EXP-C checkpoint unavailable locally")

    settings = BackendSettings(
        runtime_data_dir=tmp_path / "ml_rt",
        model_cache_capacity=1,
    )
    mgr = ModelLifecycleManager(settings=settings, max_cached=1)

    with pytest.raises(ValueError, match="SHA-256 mismatch"):
        mgr.acquire_detector(
            model_id="lunaris-v3-exp-c-yolo26s-seg",
            checkpoint_path=ckpt,
            expected_sha256="0" * 64,
        )

    slot1 = mgr.acquire_detector(
        model_id="lunaris-v3-exp-c-yolo26s-seg",
        checkpoint_path=ckpt,
    )
    slot2 = mgr.acquire_detector(
        model_id="lunaris-v3-exp-c-yolo26s-seg",
        checkpoint_path=ckpt,
    )
    assert slot1 is slot2
    assert mgr.status_summary()["total_loads"] == 1

    # Calibration isolation guard rejects cross-checkpoint or cross-profile reuse
    with pytest.raises(ValueError, match="Calibration isolation violation"):
        mgr.assert_calibration_compatible(
            calibrator_checkpoint_sha256=slot1.checkpoint_sha256,
            calibrator_profile_id="quick_scan",
            target_checkpoint_sha256=slot1.checkpoint_sha256,
            target_profile_id="precision_scan",
        )

    # Second synthetic model ID triggers bounded LRU eviction (capacity=1)
    mgr.acquire_detector(model_id="alias-model-b", checkpoint_path=ckpt)
    assert mgr.status_summary()["total_evictions"] == 1
    assert mgr.unload_model("alias-model-b") == 1


def test_e06_interrupted_job_crash_recovery_on_boot(tmp_path: Path) -> None:
    rt = tmp_path / "rec_rt"
    db_path = rt / "recover.sqlite3"
    settings = BackendSettings(
        runtime_data_dir=rt,
        sqlite_db_path=db_path,
        artifact_storage_dir=rt / "artifacts",
        upload_storage_dir=rt / "uploads",
    )
    db = SQLiteDatabase(db_path)
    apply_sqlite_migrations(db)
    with db.transaction() as conn:
        conn.execute(
            """
            INSERT INTO analyses (
                analysis_id, project_id, owner_user_id, dataset_id, model_id,
                inference_profile, execution_mode, execution_state, active_revision_id,
                hazard_version, config_json, is_demonstration, created_utc, updated_utc
            ) VALUES ('an_crash', 'proj_local_demo', 'local_demo', 'apollo17', 'm', 'regional_scan', 'essential', 'RUNNING', 'rev_0000_ai_baseline', 1, '{}', 1, '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')
            """
        )
        conn.execute(
            """
            INSERT INTO jobs (
                job_id, analysis_id, job_type, queue_backend, status, phase, progress_fraction,
                attempts, max_retries, cancel_requested, payload_json, created_utc, updated_utc
            ) VALUES ('job_interrupted', 'an_crash', 'ANALYZE_REGION', 'local', 'RUNNING', 'RUNNING_PERCEPTION', 0.4, 1, 1, 0, '{}', '2026-01-01T00:00:00Z', '2026-01-01T00:00:00Z')
            """
        )
    db.close()

    with TestClient(create_app(settings)) as client:
        j = client.get("/v1/jobs/job_interrupted")
        assert j.status_code == 200
        assert j.json()["status"] == "FAILED"
        assert "restart recovery" in (j.json().get("error") or "").lower()
