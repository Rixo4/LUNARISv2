"""Regression tests for built-in Apollo 17 and uploaded dataset filesystem path resolution."""
from __future__ import annotations

import io
from pathlib import Path

from fastapi import HTTPException
from PIL import Image
import pytest

from backend.core.config import BackendSettings
from backend.infrastructure.database import SQLiteDatabase
from backend.repositories import (
    SQLiteAnalysisRepository,
    SQLiteArtifactRepository,
    SQLiteBoulderSpatialRepository,
    SQLiteDatasetRepository,
    SQLiteHazardVersionRepository,
    SQLiteModelRepository,
    SQLiteRevisionRepository,
)
from backend.infrastructure.storage import LocalArtifactStorage
from backend.services.artifact_service import ArtifactService
from backend.services.dataset_service import DatasetService
from backend.services.model_service import ModelRegistryService
from backend.services.science_service import ScienceCoordinatorService


def _make_png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 64), color=(120, 120, 120)).save(buf, format="PNG")
    return buf.getvalue()


def _create_fake_apollo17_tree(repo_root: Path, *, include_dem: bool = True, include_cov: bool = True) -> dict[str, Path]:
    base = repo_root / "scientific_data" / "sample_regions" / "apollo17"
    ortho = base / "imagery" / "orthomosaic.tif"
    dem = base / "terrain" / "dem.tif"
    cov = base / "masks" / "coverage.tif"
    ortho.parent.mkdir(parents=True, exist_ok=True)
    ortho.write_bytes(b"II*\x00dummy-ortho")
    if include_dem:
        dem.parent.mkdir(parents=True, exist_ok=True)
        dem.write_bytes(b"II*\x00dummy-dem")
    if include_cov:
        cov.parent.mkdir(parents=True, exist_ok=True)
        cov.write_bytes(b"II*\x00dummy-cov")
    return {"imagery": ortho, "dem": dem, "coverage": cov}


def _insert_apollo17_row(ds_repo: SQLiteDatasetRepository) -> None:
    ds_repo.upsert(
        {
            "dataset_id": "apollo17",
            "name": "Apollo 17 Taurus-Littrow AOI",
            "tier": "tier_a_geotiff",
            "coordinate_system_mode": "lunar_georeferenced",
            "crs_id": "IAU_2015:30100",
            "width_px": 840,
            "height_px": 840,
            "gsd_m_per_px": 0.6,
            "imagery_sha256": "0" * 64,
            "imagery_storage_key": "builtin://apollo17/imagery",
            "dem_storage_key": "builtin://apollo17/dem",
            "coverage_storage_key": "builtin://apollo17/coverage",
            "metadata": {"product_id": "NAC_DTM_APOLLO17_2M_MOSAIC_60CM"},
            "is_immutable": True,
            "created_utc": "2026-12-12T00:00:00+00:00",
        }
    )


def _build_services(tmp_path: Path, repo_root: Path, *, preseed_apollo17_row: bool = False):
    cfg = BackendSettings(
        repo_root=repo_root,
        runtime_data_dir=tmp_path / "runtime",
        environment="test",
        auth_mode="local_demo",
    )
    db = SQLiteDatabase(cfg.sqlite_db_path)
    from backend.database.migrations.runner import apply_sqlite_migrations

    apply_sqlite_migrations(db)
    storage = LocalArtifactStorage(cfg.artifact_storage_dir)
    ds_repo = SQLiteDatasetRepository(db)
    if preseed_apollo17_row:
        _insert_apollo17_row(ds_repo)
    ds_svc = DatasetService(settings=cfg, dataset_repo=ds_repo, storage=storage)
    return cfg, db, storage, ds_repo, ds_svc


def test_builtin_apollo17_imagery_dem_coverage_resolution_without_memory_cache(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    expected = _create_fake_apollo17_tree(repo_root, include_dem=True, include_cov=True)
    cfg, db, storage, ds_repo, ds_svc = _build_services(tmp_path, repo_root, preseed_apollo17_row=True)
    try:
        # Simulate cold worker / fresh instance where _builtin_paths was not populated
        ds_svc._builtin_paths.clear()

        files = ds_svc.resolve_internal_files("apollo17")
        assert files["imagery"] == expected["imagery"]
        assert files["dem"] == expected["dem"]
        assert files["coverage"] == expected["coverage"]
        assert "builtin:" not in str(files["imagery"])
    finally:
        db.close()


def test_builtin_apollo17_missing_optional_dem_and_missing_imagery(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    expected = _create_fake_apollo17_tree(repo_root, include_dem=False, include_cov=False)
    cfg, db, storage, ds_repo, ds_svc = _build_services(tmp_path, repo_root, preseed_apollo17_row=True)
    try:
        ds_svc._builtin_paths.clear()
        files = ds_svc.resolve_internal_files("apollo17")
        assert files["imagery"] == expected["imagery"]
        assert files["dem"] is None
        assert files["coverage"] is None

        expected["imagery"].unlink()
        with pytest.raises(HTTPException) as exc_info:
            ds_svc.resolve_internal_files("apollo17")
        assert exc_info.value.status_code == 404
        assert "orthomosaic.tif" in str(exc_info.value.detail)
        assert "artifacts" not in str(exc_info.value.detail)
    finally:
        db.close()


def test_analysis_request_receives_actual_filesystem_paths(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    expected = _create_fake_apollo17_tree(repo_root, include_dem=True, include_cov=True)
    # Copy EXP-C checkpoint & model metadata reference from actual workspace
    real_root = Path(__file__).resolve().parents[2]
    real_ckpt = real_root / "runs" / "stage02b" / "EXP-C_yolo26s-seg_20261208T133624Z" / "stage2_manual" / "weights" / "best.pt"
    target_ckpt = repo_root / "runs" / "stage02b" / "EXP-C_yolo26s-seg_20261208T133624Z" / "stage2_manual" / "weights" / "best.pt"
    target_ckpt.parent.mkdir(parents=True, exist_ok=True)
    target_ckpt.write_bytes(b"pt-stub") if not real_ckpt.is_file() else target_ckpt.write_bytes(real_ckpt.read_bytes())

    cfg, db, storage, ds_repo, ds_svc = _build_services(tmp_path, repo_root, preseed_apollo17_row=True)
    try:
        ds_svc._builtin_paths.clear()

        model_repo = SQLiteModelRepository(db)
        model_svc = ModelRegistryService(settings=cfg, model_repo=model_repo)
        artifact_svc = ArtifactService(settings=cfg, artifact_repo=SQLiteArtifactRepository(db), storage=storage)
        science_svc = ScienceCoordinatorService(
            settings=cfg,
            analysis_repo=SQLiteAnalysisRepository(db),
            revision_repo=SQLiteRevisionRepository(db),
            hazard_repo=SQLiteHazardVersionRepository(db),
            dataset_service=ds_svc,
            model_service=model_svc,
            artifact_service=artifact_svc,
            storage=storage,
            boulder_spatial_repo=SQLiteBoulderSpatialRepository(db),
        )

        req = science_svc.build_analysis_request(
            analysis_id="an_test_apollo17",
            dataset_id="apollo17",
            model_id="lunaris-v3-exp-c-yolo26s-seg",
            inference_profile="regional_scan",
            execution_mode="scientific",
            reuse_cached_detections=False,
            confidence_threshold=None,
            hazard_config={},
            mission_requirements={},
            is_demonstration=True,
        )
        assert req.source_imagery_path == expected["imagery"]
        assert req.dem_path == expected["dem"]
        assert req.coverage_path == expected["coverage"]
        assert req.source_imagery_path.is_file()
    finally:
        db.close()


def test_uploaded_dataset_path_resolution_remains_functional(tmp_path: Path) -> None:
    repo_root = tmp_path / "repo"
    cfg, db, storage, ds_repo, ds_svc = _build_services(tmp_path, repo_root)
    try:
        res = ds_svc.upload_imagery(
            filename="sample_patch.png",
            content_bytes=_make_png_bytes(),
            dataset_name="Sample Patch",
            assumed_gsd_m_per_px=0.6,
        )
        ds_id = res["dataset"]["dataset_id"]
        files = ds_svc.resolve_internal_files(ds_id)
        assert files["imagery"] is not None
        assert files["imagery"].is_file()
        assert files["dem"] is None
        assert files["coverage"] is None
    finally:
        db.close()
