"""PostgreSQL + PostGIS Repository Implementations achieving Stage 04C Parity with SQLite."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from backend.database.connection import PostgresDatabase
from backend.database.spatial import LUNAR_POSTGIS_SRID, assert_lunar_crs_valid, ring_to_wkt
from backend.repositories.base import (
    AnalysisRepository,
    ArtifactRepository,
    BoulderSpatialRepository,
    DatasetRepository,
    HazardVersionRepository,
    JobRepository,
    ModelRepository,
    ProjectRepository,
    RevisionRepository,
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _dumps(val: Any) -> str:
    return json.dumps(val, ensure_ascii=False, allow_nan=False)


class PostgresProjectRepository(ProjectRepository):
    def __init__(self, db: PostgresDatabase) -> None:
        self._db = db

    def ensure_user(self, *, user_id: str, display_name: str, email: str | None = None, auth_provider: str = "supabase") -> None:
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO users (user_id, email, display_name, auth_provider)
                VALUES (%s, %s, %s, %s)
                ON CONFLICT (user_id) DO UPDATE SET
                    email = COALESCE(EXCLUDED.email, users.email),
                    display_name = EXCLUDED.display_name
                """,
                (user_id, email, display_name, auth_provider),
            )

    def create_project(self, *, project_id: str, name: str, owner_user_id: str, is_public_demo: bool = False) -> None:
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO projects (project_id, name, owner_user_id, is_public_demo)
                VALUES (%s, %s, %s, %s) ON CONFLICT (project_id) DO NOTHING
                """,
                (project_id, name, owner_user_id, bool(is_public_demo)),
            )
            conn.execute(
                """
                INSERT INTO project_memberships (project_id, user_id, role)
                VALUES (%s, %s, 'OWNER') ON CONFLICT (project_id, user_id) DO NOTHING
                """,
                (project_id, owner_user_id),
            )

    def get_project(self, project_id: str) -> dict[str, Any] | None:
        with self._db.read_cursor() as cur:
            cur.execute("SELECT * FROM projects WHERE project_id = %s", (project_id,))
            row = cur.fetchone()
            return dict(row) if row else None

    def set_membership(self, *, project_id: str, user_id: str, role: str) -> None:
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO project_memberships (project_id, user_id, role)
                VALUES (%s, %s, %s)
                ON CONFLICT (project_id, user_id) DO UPDATE SET role = EXCLUDED.role
                """,
                (project_id, user_id, role.upper()),
            )

    def get_user_memberships(self, user_id: str) -> dict[str, str]:
        with self._db.read_cursor() as cur:
            cur.execute("SELECT project_id, role FROM project_memberships WHERE user_id = %s", (user_id,))
            return {str(r["project_id"]): str(r["role"]).upper() for r in cur.fetchall()}


class PostgresDatasetRepository(DatasetRepository):
    def __init__(self, db: PostgresDatabase) -> None:
        self._db = db

    def upsert(self, record: dict[str, Any]) -> None:
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO datasets (
                    dataset_id, project_id, owner_user_id, name, tier, coordinate_system_mode, crs_id,
                    width_px, height_px, gsd_m_per_px, imagery_sha256, imagery_storage_key,
                    dem_storage_key, coverage_storage_key, metadata_json, is_immutable
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s)
                ON CONFLICT (dataset_id) DO UPDATE SET
                    name = EXCLUDED.name,
                    metadata_json = EXCLUDED.metadata_json
                """,
                (
                    record["dataset_id"],
                    record.get("project_id", "proj_local_demo"),
                    record.get("owner_user_id", "local_demo"),
                    record["name"],
                    record["tier"],
                    record["coordinate_system_mode"],
                    record.get("crs_id"),
                    int(record["width_px"]),
                    int(record["height_px"]),
                    record.get("gsd_m_per_px"),
                    record["imagery_sha256"],
                    record["imagery_storage_key"],
                    record.get("dem_storage_key"),
                    record.get("coverage_storage_key"),
                    _dumps(record.get("metadata") or {}),
                    bool(record.get("is_immutable", True)),
                ),
            )

    @staticmethod
    def _row_to_dict(r: dict[str, Any]) -> dict[str, Any]:
        meta = r.get("metadata_json")
        r["metadata"] = meta if isinstance(meta, dict) else json.loads(meta or "{}")
        r["created_utc"] = str(r["created_utc"])
        return r

    def get(self, dataset_id: str) -> dict[str, Any] | None:
        with self._db.read_cursor() as cur:
            cur.execute("SELECT * FROM datasets WHERE dataset_id = %s", (dataset_id,))
            row = cur.fetchone()
            return self._row_to_dict(dict(row)) if row else None

    def get_by_sha256(self, imagery_sha256: str) -> dict[str, Any] | None:
        with self._db.read_cursor() as cur:
            cur.execute("SELECT * FROM datasets WHERE imagery_sha256 = %s LIMIT 1", (imagery_sha256,))
            row = cur.fetchone()
            return self._row_to_dict(dict(row)) if row else None

    def list_all(self) -> list[dict[str, Any]]:
        with self._db.read_cursor() as cur:
            cur.execute("SELECT * FROM datasets ORDER BY created_utc ASC")
            return [self._row_to_dict(dict(r)) for r in cur.fetchall()]


class PostgresModelRepository(ModelRepository):
    def __init__(self, db: PostgresDatabase) -> None:
        self._db = db

    def upsert(self, record: dict[str, Any]) -> None:
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO model_checkpoints (model_id, architecture, checkpoint_available, checkpoint_sha256, g1_status, is_fallback, metadata_json)
                VALUES (%s,%s,%s,%s,%s,%s,%s::jsonb)
                ON CONFLICT (model_id) DO UPDATE SET
                    checkpoint_available = EXCLUDED.checkpoint_available,
                    checkpoint_sha256 = EXCLUDED.checkpoint_sha256,
                    g1_status = EXCLUDED.g1_status,
                    metadata_json = EXCLUDED.metadata_json,
                    updated_utc = NOW()
                """,
                (
                    record["model_id"],
                    record["architecture"],
                    bool(record["checkpoint_available"]),
                    record.get("checkpoint_sha256"),
                    record["g1_status"],
                    bool(record["is_fallback"]),
                    _dumps(record.get("metadata") or {}),
                ),
            )

    def get(self, model_id: str) -> dict[str, Any] | None:
        with self._db.read_cursor() as cur:
            cur.execute("SELECT * FROM model_checkpoints WHERE model_id = %s", (model_id,))
            row = cur.fetchone()
            return dict(row) if row else None

    def list_all(self) -> list[dict[str, Any]]:
        with self._db.read_cursor() as cur:
            cur.execute("SELECT * FROM model_checkpoints ORDER BY is_fallback DESC, model_id ASC")
            return [dict(r) for r in cur.fetchall()]


class PostgresAnalysisRepository(AnalysisRepository):
    def __init__(self, db: PostgresDatabase) -> None:
        self._db = db

    def create(self, record: dict[str, Any]) -> None:
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO analyses (
                    analysis_id, project_id, owner_user_id, dataset_id, model_id, inference_profile,
                    execution_mode, execution_state, idempotency_key, active_revision_id, hazard_version,
                    latest_job_id, config_json, is_demonstration
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s)
                """,
                (
                    record["analysis_id"],
                    record.get("project_id", "proj_local_demo"),
                    record.get("owner_user_id", "local_demo"),
                    record["dataset_id"],
                    record["model_id"],
                    record["inference_profile"],
                    record["execution_mode"],
                    record["execution_state"],
                    record.get("idempotency_key"),
                    record["active_revision_id"],
                    int(record.get("hazard_version", 1)),
                    record.get("latest_job_id"),
                    _dumps(record.get("config") or {}),
                    bool(record.get("is_demonstration", False)),
                ),
            )

    @staticmethod
    def _hydrate(row: dict[str, Any]) -> dict[str, Any]:
        for k_src, k_dst in (("config_json", "config"), ("manifest_json", "manifest"), ("evidence_json", "evidence")):
            val = row.get(k_src)
            row[k_dst] = val if (isinstance(val, dict) or val is None) else json.loads(val)
        row["created_utc"] = str(row["created_utc"])
        row["updated_utc"] = str(row["updated_utc"])
        return row

    def get(self, analysis_id: str) -> dict[str, Any] | None:
        with self._db.read_cursor() as cur:
            cur.execute("SELECT * FROM analyses WHERE analysis_id = %s", (analysis_id,))
            row = cur.fetchone()
            return self._hydrate(dict(row)) if row else None

    def get_by_idempotency_key(self, idempotency_key: str) -> dict[str, Any] | None:
        with self._db.read_cursor() as cur:
            cur.execute("SELECT * FROM analyses WHERE idempotency_key = %s", (idempotency_key,))
            row = cur.fetchone()
            return self._hydrate(dict(row)) if row else None

    def list_all(self, *, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
        with self._db.read_cursor() as cur:
            cur.execute("SELECT * FROM analyses ORDER BY created_utc DESC LIMIT %s OFFSET %s", (int(limit), int(offset)))
            return [self._hydrate(dict(r)) for r in cur.fetchall()]

    def update_state(
        self,
        analysis_id: str,
        *,
        execution_state: str,
        active_revision_id: str | None = None,
        hazard_version: int | None = None,
        latest_job_id: str | None = None,
        baseline_snapshot_key: str | None = None,
        config_json: dict[str, Any] | None = None,
        manifest_json: dict[str, Any] | None = None,
        evidence_json: dict[str, Any] | None = None,
    ) -> None:
        sets = ["execution_state = %s", "updated_utc = NOW()"]
        params: list[Any] = [execution_state]
        for col, val, cast in (
            ("active_revision_id", active_revision_id, ""),
            ("hazard_version", hazard_version, ""),
            ("latest_job_id", latest_job_id, ""),
            ("baseline_snapshot_key", baseline_snapshot_key, ""),
            ("config_json", _dumps(config_json) if config_json is not None else None, "::jsonb"),
            ("manifest_json", _dumps(manifest_json) if manifest_json is not None else None, "::jsonb"),
            ("evidence_json", _dumps(evidence_json) if evidence_json is not None else None, "::jsonb"),
        ):
            if val is not None:
                sets.append(f"{col} = %s{cast}")
                params.append(val)
        params.append(analysis_id)
        with self._db.transaction() as conn:
            conn.execute(f"UPDATE analyses SET {', '.join(sets)} WHERE analysis_id = %s", tuple(params))


class PostgresRevisionRepository(RevisionRepository):
    def __init__(self, db: PostgresDatabase) -> None:
        self._db = db

    def save_revision(self, record: dict[str, Any]) -> None:
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO revisions (
                    analysis_id, revision_id, parent_revision_id, revision_number,
                    reviewer_id, catalogue_digest, records_storage_key, summary_json, is_demonstration_only
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s) ON CONFLICT (analysis_id, revision_id) DO NOTHING
                """,
                (
                    record["analysis_id"],
                    record["revision_id"],
                    record.get("parent_revision_id"),
                    int(record["revision_number"]),
                    record["reviewer_id"],
                    record["catalogue_digest"],
                    record["records_storage_key"],
                    _dumps(record["summary"]),
                    bool(record.get("is_demonstration_only", False)),
                ),
            )

    def list_for_analysis(self, analysis_id: str) -> list[dict[str, Any]]:
        with self._db.read_cursor() as cur:
            cur.execute("SELECT * FROM revisions WHERE analysis_id = %s ORDER BY revision_number ASC", (analysis_id,))
            rows = []
            for r in cur.fetchall():
                d = dict(r)
                d["summary"] = d["summary_json"] if isinstance(d["summary_json"], dict) else json.loads(d["summary_json"])
                d["created_utc"] = str(d["created_utc"])
                rows.append(d)
            return rows

    def get_revision(self, analysis_id: str, revision_id: str) -> dict[str, Any] | None:
        with self._db.read_cursor() as cur:
            cur.execute("SELECT * FROM revisions WHERE analysis_id = %s AND revision_id = %s", (analysis_id, revision_id))
            row = cur.fetchone()
            if not row:
                return None
            d = dict(row)
            d["summary"] = d["summary_json"] if isinstance(d["summary_json"], dict) else json.loads(d["summary_json"])
            d["created_utc"] = str(d["created_utc"])
            return d


class PostgresHazardVersionRepository(HazardVersionRepository):
    def __init__(self, db: PostgresDatabase) -> None:
        self._db = db

    def save_version(self, record: dict[str, Any]) -> None:
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO hazard_versions (analysis_id, hazard_version, revision_id, config_json, hazard_summary_json)
                VALUES (%s,%s,%s,%s::jsonb,%s::jsonb)
                ON CONFLICT (analysis_id, hazard_version) DO UPDATE SET
                    revision_id = EXCLUDED.revision_id,
                    config_json = EXCLUDED.config_json,
                    hazard_summary_json = EXCLUDED.hazard_summary_json
                """,
                (
                    record["analysis_id"],
                    int(record["hazard_version"]),
                    record["revision_id"],
                    _dumps(record["config"]),
                    _dumps(record["hazard_summary"]),
                ),
            )

    def get_latest(self, analysis_id: str) -> dict[str, Any] | None:
        with self._db.read_cursor() as cur:
            cur.execute(
                "SELECT * FROM hazard_versions WHERE analysis_id = %s ORDER BY hazard_version DESC LIMIT 1",
                (analysis_id,),
            )
            row = cur.fetchone()
            if not row:
                return None
            d = dict(row)
            d["config"] = d["config_json"] if isinstance(d["config_json"], dict) else json.loads(d["config_json"])
            d["hazard_summary"] = d["hazard_summary_json"] if isinstance(d["hazard_summary_json"], dict) else json.loads(d["hazard_summary_json"])
            return d

    def list_versions(self, analysis_id: str) -> list[dict[str, Any]]:
        with self._db.read_cursor() as cur:
            cur.execute("SELECT * FROM hazard_versions WHERE analysis_id = %s ORDER BY hazard_version ASC", (analysis_id,))
            return [dict(r) for r in cur.fetchall()]


class PostgresJobRepository(JobRepository):
    def __init__(self, db: PostgresDatabase) -> None:
        self._db = db

    def create(self, record: dict[str, Any]) -> None:
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO processing_jobs (
                    job_id, analysis_id, job_type, queue_backend, status, phase, progress_fraction,
                    attempts, max_retries, cancel_requested, payload_json
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb)
                """,
                (
                    record["job_id"],
                    record["analysis_id"],
                    record["job_type"],
                    record["queue_backend"],
                    record["status"],
                    record["phase"],
                    float(record.get("progress_fraction", 0.0)),
                    int(record.get("attempts", 0)),
                    int(record.get("max_retries", 1)),
                    bool(record.get("cancel_requested", False)),
                    _dumps(record.get("payload") or {}),
                ),
            )

    @staticmethod
    def _hydrate(row: dict[str, Any]) -> dict[str, Any]:
        for src, dst in (("payload_json", "payload"), ("result_json", "result")):
            val = row.get(src)
            row[dst] = val if (isinstance(val, dict) or val is None) else json.loads(val)
        row["created_utc"] = str(row["created_utc"])
        row["updated_utc"] = str(row["updated_utc"])
        row["heartbeat_utc"] = str(row["heartbeat_utc"]) if row.get("heartbeat_utc") else None
        return row

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._db.read_cursor() as cur:
            cur.execute("SELECT * FROM processing_jobs WHERE job_id = %s", (job_id,))
            row = cur.fetchone()
            return self._hydrate(dict(row)) if row else None

    def find_active_for_analysis(self, analysis_id: str, job_type: str) -> dict[str, Any] | None:
        with self._db.read_cursor() as cur:
            cur.execute(
                "SELECT * FROM processing_jobs WHERE analysis_id = %s AND job_type = %s AND status IN ('PENDING','RUNNING') LIMIT 1",
                (analysis_id, job_type),
            )
            row = cur.fetchone()
            return self._hydrate(dict(row)) if row else None

    def count_active_jobs(self, job_type: str | None = None) -> int:
        with self._db.read_cursor() as cur:
            if job_type:
                cur.execute(
                    "SELECT COUNT(*) AS cnt FROM processing_jobs WHERE job_type = %s AND status IN ('PENDING','RUNNING')",
                    (job_type,),
                )
            else:
                cur.execute("SELECT COUNT(*) AS cnt FROM processing_jobs WHERE status IN ('PENDING','RUNNING')")
            row = cur.fetchone()
            return int(row["cnt"]) if row else 0

    def update_progress(
        self,
        job_id: str,
        *,
        status: str,
        phase: str,
        progress_fraction: float,
        message: str | None = None,
        result_json: dict[str, Any] | None = None,
        error: str | None = None,
        increment_attempts: bool = False,
        heartbeat_only: bool = False,
    ) -> None:
        with self._db.transaction() as conn:
            if heartbeat_only:
                conn.execute("UPDATE processing_jobs SET heartbeat_utc = NOW(), updated_utc = NOW() WHERE job_id = %s", (job_id,))
                return
            sets = ["status = %s", "phase = %s", "progress_fraction = %s", "heartbeat_utc = NOW()", "updated_utc = NOW()"]
            params: list[Any] = [status, phase, float(progress_fraction)]
            if increment_attempts:
                sets.append("attempts = attempts + 1")
            if result_json is not None:
                sets.append("result_json = %s::jsonb")
                params.append(_dumps(result_json))
            if error is not None:
                sets.append("error = %s")
                params.append(error)
            params.append(job_id)
            conn.execute(f"UPDATE processing_jobs SET {', '.join(sets)} WHERE job_id = %s", tuple(params))
            if message:
                conn.execute(
                    "INSERT INTO job_events (job_id, phase, status, progress_fraction, message) VALUES (%s,%s,%s,%s,%s)",
                    (job_id, phase, status, float(progress_fraction), message),
                )

    def request_cancel(self, job_id: str) -> dict[str, Any] | None:
        with self._db.transaction() as conn:
            conn.execute("UPDATE processing_jobs SET cancel_requested = TRUE, updated_utc = NOW() WHERE job_id = %s", (job_id,))
        return self.get(job_id)

    def mark_incomplete_running_failed_on_boot(self) -> int:
        with self._db.transaction() as conn:
            res = conn.execute(
                "UPDATE processing_jobs SET status = 'FAILED', phase = 'FAILED', error = 'Interrupted by server/worker restart.', updated_utc = NOW() WHERE status IN ('PENDING','RUNNING')"
            )
            return int(res.rowcount or 0)

    def list_events(self, job_id: str, *, after_seq: int = 0) -> list[dict[str, Any]]:
        with self._db.read_cursor() as cur:
            cur.execute("SELECT * FROM job_events WHERE job_id = %s AND seq > %s ORDER BY seq ASC", (job_id, int(after_seq)))
            out = []
            for r in cur.fetchall():
                d = dict(r)
                d["timestamp_utc"] = str(d["timestamp_utc"])
                out.append(d)
            return out


class PostgresArtifactRepository(ArtifactRepository):
    def __init__(self, db: PostgresDatabase) -> None:
        self._db = db

    def save(self, record: dict[str, Any]) -> None:
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO artifacts (
                    artifact_id, project_id, analysis_id, revision_id, hazard_version,
                    kind, relative_name, media_type, size_bytes, sha256, storage_key
                ) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)
                ON CONFLICT (artifact_id) DO UPDATE SET
                    sha256 = EXCLUDED.sha256,
                    size_bytes = EXCLUDED.size_bytes
                """,
                (
                    record["artifact_id"],
                    record.get("project_id", "proj_local_demo"),
                    record["analysis_id"],
                    record["revision_id"],
                    int(record.get("hazard_version", 1)),
                    record["kind"],
                    record["relative_name"],
                    record["media_type"],
                    int(record["size_bytes"]),
                    record["sha256"],
                    record["storage_key"],
                ),
            )

    def get(self, artifact_id: str) -> dict[str, Any] | None:
        with self._db.read_cursor() as cur:
            cur.execute("SELECT * FROM artifacts WHERE artifact_id = %s", (artifact_id,))
            row = cur.fetchone()
            if not row:
                return None
            d = dict(row)
            d["created_utc"] = str(d["created_utc"])
            return d

    def list_for_analysis(self, analysis_id: str, *, kind: str | None = None) -> list[dict[str, Any]]:
        with self._db.read_cursor() as cur:
            if kind:
                cur.execute("SELECT * FROM artifacts WHERE analysis_id = %s AND kind = %s ORDER BY created_utc ASC", (analysis_id, kind))
            else:
                cur.execute("SELECT * FROM artifacts WHERE analysis_id = %s ORDER BY created_utc ASC", (analysis_id,))
            out = []
            for r in cur.fetchall():
                d = dict(r)
                d["created_utc"] = str(d["created_utc"])
                out.append(d)
            return out


class PostgresBoulderSpatialRepository(BoulderSpatialRepository):
    """PostGIS-backed lunar spatial boulder repository using custom SRID 930100 (IAU_2015:30100)."""

    def __init__(self, db: PostgresDatabase) -> None:
        self._db = db

    def upsert_boulders_for_revision(self, *, analysis_id: str, revision_id: str, records: list[dict[str, Any]]) -> int:
        with self._db.transaction() as conn:
            conn.execute("DELETE FROM boulders WHERE analysis_id = %s AND revision_id = %s", (analysis_id, revision_id))
            count = 0
            for r in records:
                crs_info = r.get("crs") or {}
                crs_id = crs_info.get("crs_id") if isinstance(crs_info, dict) else (str(crs_info) if crs_info else None)
                coord_mode = "lunar_georeferenced" if r.get("lunar_lon_lat_deg") is not None else "image_local"
                assert_lunar_crs_valid(crs_id, coord_mode)
                pc = r["pixel_centroid"]
                mc = r.get("projected_centroid_m") or [None, None]
                ll = r.get("lunar_lon_lat_deg") or [None, None]
                lon_wkt = ring_to_wkt(r.get("polygon_lunar_lon_lat_deg") or [])
                proj_wkt = ring_to_wkt(r.get("polygon_projected_m") or [])
                pt_wkt = f"POINT({ll[0]:.8f} {ll[1]:.8f})" if ll[0] is not None and ll[1] is not None else None
                conn.execute(
                    f"""
                    INSERT INTO boulders (
                        analysis_id, revision_id, boulder_id, coordinate_system_mode, crs_id,
                        pixel_centroid_x, pixel_centroid_y, projected_centroid_x_m, projected_centroid_y_m,
                        lunar_lon_deg, lunar_lat_deg, area_m2, equivalent_diameter_m, feret_max_m,
                        height_m, confidence_raw, confidence_calibrated, dem_slope_deg,
                        uncertainty_flags_json, polygon_px_json,
                        geom_lunar_lonlat, centroid_lunar_lonlat, geom_projected_local
                    ) VALUES (
                        %s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::jsonb,%s::jsonb,
                        ST_GeomFromText(%s, {LUNAR_POSTGIS_SRID}),
                        ST_GeomFromText(%s, {LUNAR_POSTGIS_SRID}),
                        ST_GeomFromText(%s, 0)
                    )
                    """,
                    (
                        analysis_id,
                        revision_id,
                        r["boulder_id"],
                        coord_mode,
                        crs_id,
                        float(pc[0]),
                        float(pc[1]),
                        mc[0],
                        mc[1],
                        ll[0],
                        ll[1],
                        r.get("area_m2"),
                        r.get("equivalent_diameter_m"),
                        r.get("feret_max_m"),
                        r.get("height_m"),
                        r.get("confidence_raw"),
                        r.get("confidence_calibrated"),
                        r.get("dem_slope_deg"),
                        _dumps(list(r.get("uncertainty_flags") or [])),
                        _dumps(r["polygon_px"]),
                        lon_wkt,
                        pt_wkt,
                        proj_wkt,
                    ),
                )
                count += 1
        return count

    def list_for_revision(self, analysis_id: str, revision_id: str, *, limit: int = 500, offset: int = 0) -> list[dict[str, Any]]:
        with self._db.read_cursor() as cur:
            cur.execute(
                "SELECT * FROM boulders WHERE analysis_id = %s AND revision_id = %s ORDER BY boulder_id ASC LIMIT %s OFFSET %s",
                (analysis_id, revision_id, int(limit), int(offset)),
            )
            return [dict(r) for r in cur.fetchall()]

    def query_spatial(
        self,
        analysis_id: str,
        revision_id: str,
        *,
        bbox: tuple[float, float, float, float] | None = None,
        intersect_polygon_xy: list[tuple[float, float]] | None = None,
        near_point_xy: tuple[float, float] | None = None,
        near_radius_m: float | None = None,
        coord_space: str = "projected_m",
        limit: int = 500,
        offset: int = 0,
    ) -> dict[str, Any]:
        col = "geom_lunar_lonlat" if coord_space == "lunar_lonlat" else "geom_projected_local"
        srid = LUNAR_POSTGIS_SRID if coord_space == "lunar_lonlat" else 0
        clauses = ["analysis_id = %s", "revision_id = %s"]
        params: list[Any] = [analysis_id, revision_id]
        if bbox is not None:
            clauses.append(f"ST_Intersects({col}, ST_MakeEnvelope(%s,%s,%s,%s,%s))")
            params.extend([float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3]), srid])
        if intersect_polygon_xy is not None:
            wkt = ring_to_wkt(intersect_polygon_xy)
            clauses.append(f"ST_Intersects({col}, ST_GeomFromText(%s, %s))")
            params.extend([wkt, srid])
        if near_point_xy is not None and near_radius_m is not None and coord_space == "projected_m":
            clauses.append("ST_DWithin(geom_projected_local, ST_SetSRID(ST_MakePoint(%s,%s), 0), %s)")
            params.extend([float(near_point_xy[0]), float(near_point_xy[1]), float(near_radius_m)])

        where_sql = " AND ".join(clauses)
        with self._db.read_cursor() as cur:
            cur.execute(f"SELECT * FROM boulders WHERE {where_sql} ORDER BY boulder_id ASC LIMIT %s OFFSET %s", (*params, int(limit), int(offset)))
            rows = [dict(r) for r in cur.fetchall()]
        return {"total_matched": len(rows), "limit": limit, "offset": offset, "coord_space": coord_space, "records": rows}
