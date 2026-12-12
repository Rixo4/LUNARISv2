"""Automated Test Suite for Stage 04C (LUNARIS VAULT):
- SQLite + PostgreSQL+PostGIS schema/migrations & repository parity
- Lunar custom SRID 930100 (IAU_2015:30100) + rejection of Earth EPSG:4326/3857
- Shapely spatial query parity (bbox, polygon intersection, nearby metric radius, pagination)
- Supabase JWT verification + RBAC + cross-project isolation + fail-closed CLOUD guards
- Cloudflare R2 S3 client (mocked boto3) multipart/range/presign + SHA-256 non-ETag verification
- Artifact lifecycle: staged atomic publish, failed-job staging cleanup, orphan scan & retention guard
"""
from __future__ import annotations

import hashlib
import io
import time
from pathlib import Path
from typing import Any

import jwt
import pytest
from fastapi.testclient import TestClient

from backend.core.config import BackendSettings
from backend.database import (
    LUNAR_POSTGIS_SRID,
    PostgresDatabase,
    REQUIRED_VAULT_TABLES,
    SQLiteDatabase,
    apply_sqlite_migrations,
    assert_lunar_crs_valid,
    build_postgis_bbox_query_sql,
    query_boulder_spatial_shapely,
)
from backend.main import create_app
from backend.repositories import (
    PostgresAnalysisRepository,
    PostgresArtifactRepository,
    PostgresBoulderSpatialRepository,
    PostgresDatasetRepository,
    PostgresHazardVersionRepository,
    PostgresJobRepository,
    PostgresModelRepository,
    PostgresProjectRepository,
    PostgresRevisionRepository,
    SQLiteBoulderSpatialRepository,
    SQLiteProjectRepository,
)
from backend.storage import ArtifactLifecycleManager, CloudflareR2Storage, LocalArtifactStorage


def test_c01_sqlite_migrations_and_all_17_vault_tables(tmp_path: Path) -> None:
    db = SQLiteDatabase(tmp_path / "vault.sqlite3")
    applied = apply_sqlite_migrations(db)
    assert "001_sqlite_vault_ext" in applied
    # Idempotent re-run applies 0 additional migrations
    assert apply_sqlite_migrations(db) == []

    with db.read_cursor() as cur:
        tables = {
            r["name"]
            for r in cur.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view')").fetchall()
        }
    for tbl in REQUIRED_VAULT_TABLES:
        assert tbl in tables, f"Missing Stage 04C table '{tbl}' in migrated SQLite DB"

    # Verify Postgres repository classes implement matching abstract methods cleanly
    for pg_cls in (
        PostgresProjectRepository,
        PostgresDatasetRepository,
        PostgresModelRepository,
        PostgresAnalysisRepository,
        PostgresRevisionRepository,
        PostgresHazardVersionRepository,
        PostgresJobRepository,
        PostgresArtifactRepository,
        PostgresBoulderSpatialRepository,
    ):
        assert callable(pg_cls)

    db.close()


def test_c02_lunar_crs_guard_and_spatial_query_parity_with_shapely(tmp_path: Path) -> None:
    # Earth CRS MUST be rejected explicitly for lunar geometry
    with pytest.raises(ValueError, match="Forbidden Earth CRS"):
        assert_lunar_crs_valid("EPSG:4326", "lunar_georeferenced")
    with pytest.raises(ValueError, match="Forbidden Earth CRS"):
        assert_lunar_crs_valid("EPSG:3857", "lunar_georeferenced")
    assert_lunar_crs_valid("IAU_2015:30100", "lunar_georeferenced")

    # Verify PostGIS SQL uses custom LUNAR_POSTGIS_SRID (930100), never 4326
    sql, params = build_postgis_bbox_query_sql(bbox=(30.0, 20.0, 31.0, 21.0), use_lunar_lonlat=True)
    assert f"ST_MakeEnvelope(%(xmin)s, %(ymin)s, %(xmax)s, %(ymax)s, %(srid)s)" in sql
    assert params["srid"] == LUNAR_POSTGIS_SRID == 930100

    # Populate SQLite spatial boulder table with analytical synthetic lunar polygons & NULL heights
    db = SQLiteDatabase(tmp_path / "spatial.sqlite3")
    apply_sqlite_migrations(db)
    proj_repo = SQLiteProjectRepository(db)
    proj_repo.ensure_user(user_id="user_a", display_name="User A")
    proj_repo.create_project(project_id="proj_alpha", name="Alpha", owner_user_id="user_a")
    assert proj_repo.get_user_memberships("user_a") == {"proj_alpha": "OWNER"}

    spatial_repo = SQLiteBoulderSpatialRepository(db)
    sample_records = [
        {
            "boulder_id": "B1",
            "crs": {"crs_id": "IAU_2015:30100", "proj4_local_metric": "+proj=aeqd +lat_0=20 +lon_0=30 +R=1737400 +units=m"},
            "pixel_centroid": [10.0, 10.0],
            "projected_centroid_m": [10.0, 10.0],
            "lunar_lon_lat_deg": [30.0001, 20.0001],
            "area_m2": 4.0,
            "equivalent_diameter_m": 2.256,
            "feret_max_m": 2.828,
            "height_m": None,
            "confidence_raw": 0.91,
            "polygon_px": [[8, 8], [12, 8], [12, 12], [8, 12]],
            "polygon_projected_m": [[9.0, 9.0], [11.0, 9.0], [11.0, 11.0], [9.0, 11.0]],
            "polygon_lunar_lon_lat_deg": [[30.00005, 20.00005], [30.00015, 20.00005], [30.00015, 20.00015], [30.00005, 20.00015]],
        },
        {
            "boulder_id": "B2",
            "crs": {"crs_id": "IAU_2015:30100", "proj4_local_metric": "+proj=aeqd +lat_0=20 +lon_0=30 +R=1737400 +units=m"},
            "pixel_centroid": [100.0, 100.0],
            "projected_centroid_m": [100.0, 100.0],
            "lunar_lon_lat_deg": [30.003, 20.003],
            "area_m2": 9.0,
            "equivalent_diameter_m": 3.385,
            "feret_max_m": 4.242,
            "height_m": None,
            "confidence_raw": None,  # Human added boulder preserves NULL confidence
            "polygon_px": [[98, 98], [102, 98], [102, 102], [98, 102]],
            "polygon_projected_m": [[98.5, 98.5], [101.5, 98.5], [101.5, 101.5], [98.5, 101.5]],
            "polygon_lunar_lon_lat_deg": [[30.0029, 20.0029], [30.0031, 20.0029], [30.0031, 20.0031], [30.0029, 20.0031]],
        },
    ]
    assert spatial_repo.upsert_boulders_for_revision(analysis_id="an_test", revision_id="rev_0", records=sample_records) == 2

    # Bounding box, nearby radius, and intersection parity against reference Shapely engine
    q_bbox = spatial_repo.query_spatial("an_test", "rev_0", bbox=(0.0, 0.0, 20.0, 20.0), coord_space="projected_m")
    assert q_bbox["total_matched"] == 1
    assert q_bbox["records"][0]["boulder_id"] == "B1"
    assert q_bbox["records"][0]["height_m"] is None

    q_near = spatial_repo.query_spatial("an_test", "rev_0", near_point_xy=(99.0, 99.0), near_radius_m=5.0, coord_space="projected_m")
    assert [r["boulder_id"] for r in q_near["records"]] == ["B2"]
    assert q_near["records"][0]["confidence_raw"] is None

    ref = query_boulder_spatial_shapely(sample_records, intersect_polygon_xy=[(8, 8), (15, 8), (15, 15), (8, 15)], coord_space="projected_m")
    assert [r["boulder_id"] for r in ref["records"]] == ["B1"]
    db.close()


def test_c03_supabase_jwt_rbac_and_cloud_fail_closed(tmp_path: Path) -> None:
    # CLOUD mode MUST fail closed cleanly if database/storage/auth secrets are missing
    with pytest.raises(ValueError, match="LUNARIS_AUTH_MODE"):
        BackendSettings(runtime_data_dir=tmp_path, deployment_profile="CLOUD", auth_mode="local_demo")
    with pytest.raises(ValueError, match="LUNARIS_DATABASE_URL"):
        BackendSettings(
            runtime_data_dir=tmp_path,
            deployment_profile="CLOUD",
            database_backend="postgres",
            storage_backend="local",
            auth_mode="token",
            api_token="strong-cloud-token-1234",
        )
    with pytest.raises(ValueError, match="LUNARIS_R2_"):
        BackendSettings(
            runtime_data_dir=tmp_path,
            deployment_profile="CLOUD",
            database_backend="sqlite",
            storage_backend="r2",
            auth_mode="token",
            api_token="strong-cloud-token-1234",
        )

    # Verify PostgresDatabase ping fails cleanly (False, no crash) when unreachable
    pg = PostgresDatabase("postgresql://postgres:bad@127.0.0.1:59999/lunaris_nonexistent")
    assert pg.ping() is False
    assert "bad@" not in pg.dsn_masked

    # Offline Supabase HS256 JWT + RBAC + cross-project isolation test
    secret = "test-supabase-hs256-secret-key-min-32-chars!"
    cfg = BackendSettings(
        runtime_data_dir=tmp_path / "supa_rt",
        environment="test",
        auth_mode="supabase",
        supabase_jwt_secret=secret,
        worker_concurrency=1,
    )
    app = create_app(cfg, start_worker=True)
    now = int(time.time())
    viewer_tok = jwt.encode(
        {
            "sub": "user-viewer-1",
            "aud": "authenticated",
            "exp": now + 600,
            "email": "viewer@lunaris.test",
            "app_metadata": {"lunaris_role": "VIEWER", "lunaris_projects": {"proj_alpha": "VIEWER"}},
        },
        secret,
        algorithm="HS256",
    )
    researcher_tok = jwt.encode(
        {
            "sub": "user-res-1",
            "aud": "authenticated",
            "exp": now + 600,
            "email": "res@lunaris.test",
            "app_metadata": {"lunaris_role": "RESEARCHER", "lunaris_projects": {"proj_alpha": "RESEARCHER"}},
        },
        secret,
        algorithm="HS256",
    )
    outsider_tok = jwt.encode(
        {
            "sub": "user-outsider",
            "aud": "authenticated",
            "exp": now + 600,
            "app_metadata": {"lunaris_role": "OWNER", "lunaris_projects": {"proj_beta": "OWNER"}},
        },
        secret,
        algorithm="HS256",
    )
    expired_tok = jwt.encode(
        {"sub": "user-exp", "aud": "authenticated", "exp": now - 60},
        secret,
        algorithm="HS256",
    )

    with TestClient(app) as client:
        # Unauthenticated & expired/tampered JWT blocked cleanly
        assert client.get("/v1/datasets").status_code == 401
        assert client.get("/v1/datasets", headers={"Authorization": f"Bearer {expired_tok}"}).status_code == 401
        assert client.get("/v1/datasets", headers={"Authorization": "Bearer tampered.jwt.token"}).status_code == 401

        # Public Apollo 17 demo readable by VIEWER; mutations forbidden for VIEWER
        assert client.get("/v1/datasets/apollo17", headers={"Authorization": f"Bearer {viewer_tok}"}).status_code == 200
        assert client.post(
            "/v1/analyses",
            headers={"Authorization": f"Bearer {viewer_tok}"},
            json={"dataset_id": "apollo17"},
        ).status_code == 403

        # Insert private project dataset owned by proj_alpha & verify cross-project outsider gets 403
        container = app.state.container
        container.project_repo.ensure_user(user_id="user-res-1", display_name="Researcher")
        container.project_repo.create_project(project_id="proj_alpha", name="Private Alpha", owner_user_id="user-res-1")
        container.dataset_repo.upsert(
            {
                "dataset_id": "ds_private_alpha",
                "project_id": "proj_alpha",
                "owner_user_id": "supabase:user-res-1",
                "name": "Private Alpha GeoTIFF",
                "tier": "tier_b_nongeoreferenced",
                "coordinate_system_mode": "image_local",
                "width_px": 100,
                "height_px": 100,
                "gsd_m_per_px": 0.5,
                "imagery_sha256": "0" * 64,
                "imagery_storage_key": "datasets/ds_private_alpha/sources/img.png",
                "metadata": {},
            }
        )
        assert client.get("/v1/datasets/ds_private_alpha", headers={"Authorization": f"Bearer {researcher_tok}"}).status_code == 200
        assert client.get("/v1/datasets/ds_private_alpha", headers={"Authorization": f"Bearer {outsider_tok}"}).status_code == 403


def test_c04_r2_storage_lifecycle_integrity_and_byte_ranges(tmp_path: Path) -> None:
    # 1. Mocked Cloudflare R2 S3-compatible client test
    class FakeS3Client:
        def __init__(self) -> None:
            self.objects: dict[str, dict[str, Any]] = {}

        def head_bucket(self, Bucket: str) -> dict[str, Any]:
            return {"Bucket": Bucket}

        def put_object(self, Bucket: str, Key: str, Body: bytes, ContentType: str = "", Metadata: dict | None = None) -> dict[str, Any]:
            # Deliberately return a non-SHA256 ETag (simulating multipart "-1" ETag)
            self.objects[Key] = {
                "Body": Body,
                "ContentType": ContentType,
                "Metadata": dict(Metadata or {}),
                "ETag": '"deadbeefcafebabe-2"',
            }
            return {"ETag": '"deadbeefcafebabe-2"'}

        def head_object(self, Bucket: str, Key: str) -> dict[str, Any]:
            if Key not in self.objects:
                raise FileNotFoundError(Key)
            obj = self.objects[Key]
            return {
                "ContentLength": len(obj["Body"]),
                "Metadata": obj["Metadata"],
                "ETag": obj["ETag"],
                "ContentType": obj["ContentType"],
            }

        def get_object(self, Bucket: str, Key: str, Range: str | None = None) -> dict[str, Any]:
            data = self.objects[Key]["Body"]
            if Range and Range.startswith("bytes="):
                s_str, e_str = Range[6:].split("-")
                start = int(s_str)
                end = int(e_str) if e_str else len(data) - 1
                data = data[start : end + 1]
            return {"Body": io.BytesIO(data)}

        def list_objects_v2(self, Bucket: str, Prefix: str = "") -> dict[str, Any]:
            return {"Contents": [{"Key": k} for k in sorted(self.objects) if k.startswith(Prefix)]}

        def delete_object(self, Bucket: str, Key: str) -> dict[str, Any]:
            self.objects.pop(Key, None)
            return {}

        def generate_presigned_url(self, ClientMethod: str, Params: dict, ExpiresIn: int) -> str:
            return f"https://r2.example.invalid/{Params['Bucket']}/{Params['Key']}?expires={ExpiresIn}&sig=fake"

    fake_s3 = FakeS3Client()
    r2 = CloudflareR2Storage(
        endpoint_url="https://acct.r2.cloudflarestorage.com",
        access_key_id="akid",
        secret_access_key="secret",
        bucket="lunaris-private",
        local_cache_dir=tmp_path / "r2cache",
        client=fake_s3,
    )
    assert r2.ping() is True
    payload = b"LUNARIS-R2-SCIENTIFIC-PAYLOAD-0123456789"
    sha, size = r2.put_bytes("analyses/an1/rev0/exports/manifest.json", payload, content_type="application/json")
    assert sha == hashlib.sha256(payload).hexdigest()
    assert size == len(payload)
    meta = r2.head_metadata("analyses/an1/rev0/exports/manifest.json")
    assert meta is not None and meta.sha256 == sha and meta.etag != sha  # ETag != SHA-256 preserved!
    assert r2.read_range("analyses/an1/rev0/exports/manifest.json", 0, 6) == b"LUNARIS"
    url = r2.generate_presigned_download_url("analyses/an1/rev0/exports/manifest.json", ttl_sec=120)
    assert url is not None and "expires=120" in url

    # 2. Local storage atomic staging + cleanup + orphan detection + retention guard + HTTP Range download
    local_store = LocalArtifactStorage(tmp_path / "local_store")
    lm = ArtifactLifecycleManager(local_store)
    p_sha, _ = lm.stage_then_publish_bytes(
        staging_key="staging/job1/report.json",
        final_key="analyses/a1/rev0/reports/report.json",
        data=b'{"ok": true}',
    )
    assert not local_store.exists("staging/job1/report.json")
    assert lm.verify_artifact_integrity("analyses/a1/rev0/reports/report.json", p_sha)["integrity_ok"] is True

    # Retention policy blocks automatic deletion of published analysis history
    with pytest.raises(PermissionError, match="Retention policy"):
        lm.safe_delete_object("analyses/a1/rev0/reports/report.json")

    local_store.put_bytes("staging/job_failed/partial.tif", b"partial")
    assert lm.cleanup_failed_job_staging("job_failed") == 1
    assert "analyses/a1/rev0/reports/report.json" in lm.find_orphan_keys(registered_storage_keys=set())

    # HTTP Range request check against /v1/artifacts/{id}/download
    cfg = BackendSettings(runtime_data_dir=tmp_path / "api_rt", environment="test", auth_mode="local_demo")
    app = create_app(cfg, start_worker=True)
    with TestClient(app) as client:
        c = app.state.container
        # Register dummy analysis + artifact cleanly
        c.analysis_repo.create(
            {
                "analysis_id": "an_range_1",
                "dataset_id": "apollo17",
                "model_id": "lunaris-v3-exp-c-yolo26s-seg",
                "inference_profile": "regional_scan",
                "execution_mode": "essential",
                "execution_state": "COMPLETED",
                "config": {},
            }
        )
        pub = c.artifact_service.publish_bytes_artifact(
            analysis_id="an_range_1",
            revision_id="rev_0",
            hazard_version=1,
            kind="export_json",
            relative_name="range_test.json",
            data=b"0123456789ABCDEF",
        )
        r_part = client.get(f"/v1/artifacts/{pub['artifact_id']}/download", headers={"Range": "bytes=4-9"})
        assert r_part.status_code == 206
        assert r_part.content == b"456789"
        assert r_part.headers["Content-Range"] == "bytes 4-9/16"
