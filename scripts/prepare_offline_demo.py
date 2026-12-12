"""Prepare & Verify Reproducible Offline LUNARIS Demonstration Package (Stage 04F Task 15)."""
from __future__ import annotations

import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.core.config import BackendSettings
from backend.api.dependencies import build_app_container
from backend.schemas.analyses_api import AnalysisCreateRequest


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest().lower()


def main() -> int:
    rt_dir = REPO_ROOT / "backend" / "runtime_data" / "offline_demo"
    rt_dir.mkdir(parents=True, exist_ok=True)
    db_path = rt_dir / "lunaris_core.sqlite3"
    art_dir = rt_dir / "artifacts"
    up_dir = rt_dir / "uploads"

    required_assets = {
        "apollo17_orthomosaic": REPO_ROOT / "scientific_data" / "sample_regions" / "apollo17" / "imagery" / "orthomosaic.tif",
        "apollo17_dem": REPO_ROOT / "scientific_data" / "sample_regions" / "apollo17" / "terrain" / "dem.tif",
        "apollo17_coverage": REPO_ROOT / "scientific_data" / "sample_regions" / "apollo17" / "masks" / "coverage.tif",
        "apollo17_cached_catalogue": REPO_ROOT / "science" / "reports" / "apollo17_photometry_v1" / "boulder_catalogue_stage03e.json",
        "exp_c_checkpoint": REPO_ROOT / "runs" / "stage02b" / "EXP-C_yolo26s-seg_20261208T133624Z" / "stage2_manual" / "weights" / "best.pt",
    }

    asset_records: dict[str, Any] = {}
    for name, path in required_assets.items():
        if not path.is_file():
            raise FileNotFoundError(f"Offline demo prerequisite missing: {path}")
        asset_records[name] = {
            "relative_path": path.relative_to(REPO_ROOT).as_posix(),
            "size_bytes": path.stat().st_size,
            "sha256": _sha256_file(path),
            "verified": True,
        }

    cfg = BackendSettings(
        deployment_profile="LOCAL_DEMO",
        environment="development",
        auth_mode="local_demo",
        database_backend="sqlite",
        storage_backend="local",
        queue_backend="local",
        runtime_data_dir=rt_dir,
        sqlite_db_path=db_path,
        artifact_storage_dir=art_dir,
        upload_storage_dir=up_dir,
        evidence_cache_enabled=True,
    )

    container = build_app_container(cfg, start_worker=True)
    try:
        # Check whether an offline demo analysis is already persisted
        existing = [
            a
            for a in container.analysis_repo.list_all(limit=50, offset=0)
            if a.get("dataset_id") == "apollo17"
            and a.get("is_demonstration")
            and a.get("execution_state") in ("COMPLETED", "COMPLETED_WITH_LIMITATIONS")
        ]
        demo_aid = existing[0]["analysis_id"] if existing else None
        created_new = False

        if demo_aid is None:
            req_payload = AnalysisCreateRequest(
                dataset_id="apollo17",
                model_id="lunaris-v3-exp-c-yolo26s-seg",
                inference_profile="regional_scan",
                execution_mode="research",
                reuse_cached_detections=True,
                is_demonstration=True,
            ).model_dump()
            accepted, _ = container.analysis_service.submit_analysis(req_payload)
            demo_aid = accepted["analysis_id"]
            job_id = accepted["job_id"]
            assert container.worker_service is not None
            container.worker_service.wait_for_job(job_id, timeout=120.0)
            created_new = True

        # Prime readiness probe cleanly
        container.readiness_service.get_probe_snapshot(force_refresh=True)
        status_row = container.analysis_service.get_analysis_status(demo_aid)
        if status_row["execution_state"] not in ("COMPLETED", "COMPLETED_WITH_LIMITATIONS"):
            raise RuntimeError(f"Offline demo preparation failed: analysis {demo_aid} state={status_row['execution_state']} err={status_row.get('error')}")
        manifest = {
            "package_name": "LUNARIS V3.1 Offline Demonstration Environment",
            "stage": "04F",
            "generated_utc": datetime.now(timezone.utc).isoformat(),
            "internet_required_at_runtime": False,
            "contains_secrets_or_credentials": False,
            "offline_demo_runtime_dir": "backend/runtime_data/offline_demo",
            "database_file": "lunaris_core.sqlite3",
            "preloaded_demo_analysis": {
                "analysis_id": demo_aid,
                "dataset_id": "apollo17",
                "execution_state": status_row["execution_state"],
                "active_revision_id": status_row["active_revision_id"],
                "hazard_version": status_row["hazard_version"],
                "created_during_prepare": created_new,
                "prewarmed_evidence_cache": True,
            },
            "verified_assets": asset_records,
            "g1_detector_passed": False,
            "g2_scientific_release_passed": False,
        }
        out_path = rt_dir / "offline_demo_manifest.json"
        out_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        print(json.dumps(manifest, indent=2))
        return 0
    finally:
        container.shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
