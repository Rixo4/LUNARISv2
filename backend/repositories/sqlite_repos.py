"""Durable SQLite repository implementations with atomic transactions (Task 12)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from backend.infrastructure.database import SQLiteDatabase
from backend.repositories.base import (
    AnalysisRepository,
    ArtifactRepository,
    DatasetRepository,
    HazardVersionRepository,
    JobRepository,
    ModelRepository,
    RevisionRepository,
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _jdump(obj: Any) -> str:
    return json.dumps(obj, allow_nan=False)


class SQLiteDatasetRepository(DatasetRepository):
    def __init__(self, db: SQLiteDatabase) -> None:
        self._db = db

    def upsert(self, record: dict[str, Any]) -> None:
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO datasets (
                    dataset_id, project_id, owner_user_id, name, tier, coordinate_system_mode, crs_id,
                    width_px, height_px, gsd_m_per_px, imagery_sha256,
                    imagery_storage_key, dem_storage_key, coverage_storage_key,
                    metadata_json, is_immutable, created_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(dataset_id) DO UPDATE SET
                    name=excluded.name,
                    metadata_json=excluded.metadata_json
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
                    _jdump(record.get("metadata") or {}),
                    1 if record.get("is_immutable", True) else 0,
                    record.get("created_utc") or _utc_now(),
                ),
            )

    def _row_to_dict(self, row: Any) -> dict[str, Any]:
        d = dict(row)
        d["metadata"] = json.loads(d.pop("metadata_json"))
        d["is_immutable"] = bool(d["is_immutable"])
        return d

    def get(self, dataset_id: str) -> dict[str, Any] | None:
        with self._db.read_cursor() as cur:
            cur.execute("SELECT * FROM datasets WHERE dataset_id = ?", (dataset_id,))
            row = cur.fetchone()
            return self._row_to_dict(row) if row else None

    def get_by_sha256(self, imagery_sha256: str) -> dict[str, Any] | None:
        with self._db.read_cursor() as cur:
            cur.execute("SELECT * FROM datasets WHERE imagery_sha256 = ? LIMIT 1", (imagery_sha256,))
            row = cur.fetchone()
            return self._row_to_dict(row) if row else None

    def list_all(self) -> list[dict[str, Any]]:
        with self._db.read_cursor() as cur:
            cur.execute("SELECT * FROM datasets ORDER BY created_utc ASC")
            return [self._row_to_dict(r) for r in cur.fetchall()]


class SQLiteModelRepository(ModelRepository):
    def __init__(self, db: SQLiteDatabase) -> None:
        self._db = db

    def upsert(self, record: dict[str, Any]) -> None:
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO models (
                    model_id, architecture, checkpoint_available, checkpoint_sha256,
                    g1_status, is_fallback, metadata_json, updated_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(model_id) DO UPDATE SET
                    architecture=excluded.architecture,
                    checkpoint_available=excluded.checkpoint_available,
                    checkpoint_sha256=excluded.checkpoint_sha256,
                    g1_status=excluded.g1_status,
                    is_fallback=excluded.is_fallback,
                    metadata_json=excluded.metadata_json,
                    updated_utc=excluded.updated_utc
                """,
                (
                    record["model_id"],
                    record["architecture"],
                    1 if record["checkpoint_available"] else 0,
                    record.get("checkpoint_sha256"),
                    record["g1_status"],
                    1 if record.get("is_fallback") else 0,
                    _jdump(record.get("metadata") or {}),
                    record.get("updated_utc") or _utc_now(),
                ),
            )

    def _row_to_dict(self, row: Any) -> dict[str, Any]:
        d = dict(row)
        d["checkpoint_available"] = bool(d["checkpoint_available"])
        d["is_fallback"] = bool(d["is_fallback"])
        d["metadata"] = json.loads(d.pop("metadata_json"))
        return d

    def get(self, model_id: str) -> dict[str, Any] | None:
        with self._db.read_cursor() as cur:
            cur.execute("SELECT * FROM models WHERE model_id = ?", (model_id,))
            row = cur.fetchone()
            return self._row_to_dict(row) if row else None

    def list_all(self) -> list[dict[str, Any]]:
        with self._db.read_cursor() as cur:
            cur.execute("SELECT * FROM models ORDER BY is_fallback DESC, model_id ASC")
            return [self._row_to_dict(r) for r in cur.fetchall()]


class SQLiteAnalysisRepository(AnalysisRepository):
    def __init__(self, db: SQLiteDatabase) -> None:
        self._db = db

    def create(self, record: dict[str, Any]) -> None:
        now = _utc_now()
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO analyses (
                    analysis_id, project_id, owner_user_id, dataset_id, model_id, inference_profile, execution_mode,
                    execution_state, idempotency_key, active_revision_id, hazard_version,
                    latest_job_id, baseline_snapshot_key, config_json, manifest_json,
                    evidence_json, is_demonstration, created_utc, updated_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                    record.get("active_revision_id", "rev_0000_ai_baseline"),
                    int(record.get("hazard_version", 1)),
                    record.get("latest_job_id"),
                    record.get("baseline_snapshot_key"),
                    _jdump(record["config"]),
                    _jdump(record["manifest"]) if record.get("manifest") is not None else None,
                    _jdump(record["evidence"]) if record.get("evidence") is not None else None,
                    1 if record.get("is_demonstration") else 0,
                    record.get("created_utc") or now,
                    record.get("updated_utc") or now,
                ),
            )

    def _row_to_dict(self, row: Any) -> dict[str, Any]:
        d = dict(row)
        d["config"] = json.loads(d.pop("config_json"))
        mj = d.pop("manifest_json")
        ej = d.pop("evidence_json")
        d["manifest"] = json.loads(mj) if mj else None
        d["evidence"] = json.loads(ej) if ej else None
        d["is_demonstration"] = bool(d["is_demonstration"])
        return d

    def get(self, analysis_id: str) -> dict[str, Any] | None:
        with self._db.read_cursor() as cur:
            cur.execute("SELECT * FROM analyses WHERE analysis_id = ?", (analysis_id,))
            row = cur.fetchone()
            return self._row_to_dict(row) if row else None

    def get_by_idempotency_key(self, idempotency_key: str) -> dict[str, Any] | None:
        with self._db.read_cursor() as cur:
            cur.execute("SELECT * FROM analyses WHERE idempotency_key = ?", (idempotency_key,))
            row = cur.fetchone()
            return self._row_to_dict(row) if row else None

    def list_all(self, *, limit: int = 50, offset: int = 0) -> list[dict[str, Any]]:
        with self._db.read_cursor() as cur:
            cur.execute(
                "SELECT * FROM analyses ORDER BY created_utc DESC LIMIT ? OFFSET ?",
                (int(limit), int(offset)),
            )
            return [self._row_to_dict(r) for r in cur.fetchall()]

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
        updates = ["execution_state = ?", "updated_utc = ?"]
        params: list[Any] = [execution_state, _utc_now()]
        if active_revision_id is not None:
            updates.append("active_revision_id = ?")
            params.append(active_revision_id)
        if hazard_version is not None:
            updates.append("hazard_version = ?")
            params.append(int(hazard_version))
        if latest_job_id is not None:
            updates.append("latest_job_id = ?")
            params.append(latest_job_id)
        if baseline_snapshot_key is not None:
            updates.append("baseline_snapshot_key = ?")
            params.append(baseline_snapshot_key)
        if config_json is not None:
            updates.append("config_json = ?")
            params.append(_jdump(config_json))
        if manifest_json is not None:
            updates.append("manifest_json = ?")
            params.append(_jdump(manifest_json))
        if evidence_json is not None:
            updates.append("evidence_json = ?")
            params.append(_jdump(evidence_json))
        params.append(analysis_id)
        with self._db.transaction() as conn:
            conn.execute(f"UPDATE analyses SET {', '.join(updates)} WHERE analysis_id = ?", params)


class SQLiteRevisionRepository(RevisionRepository):
    def __init__(self, db: SQLiteDatabase) -> None:
        self._db = db

    def save_revision(self, record: dict[str, Any]) -> None:
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO revisions (
                    analysis_id, revision_id, parent_revision_id, revision_number,
                    reviewer_id, catalogue_digest, records_storage_key,
                    summary_json, is_demonstration_only, created_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record["analysis_id"],
                    record["revision_id"],
                    record.get("parent_revision_id"),
                    int(record["revision_number"]),
                    record["reviewer_id"],
                    record["catalogue_digest"],
                    record["records_storage_key"],
                    _jdump(record["summary"]),
                    1 if record.get("is_demonstration_only") else 0,
                    record.get("created_utc") or _utc_now(),
                ),
            )

    def _row_to_dict(self, row: Any) -> dict[str, Any]:
        d = dict(row)
        d["summary"] = json.loads(d.pop("summary_json"))
        d["is_demonstration_only"] = bool(d["is_demonstration_only"])
        return d

    def list_for_analysis(self, analysis_id: str) -> list[dict[str, Any]]:
        with self._db.read_cursor() as cur:
            cur.execute(
                "SELECT * FROM revisions WHERE analysis_id = ? ORDER BY revision_number ASC",
                (analysis_id,),
            )
            return [self._row_to_dict(r) for r in cur.fetchall()]

    def get_revision(self, analysis_id: str, revision_id: str) -> dict[str, Any] | None:
        with self._db.read_cursor() as cur:
            cur.execute(
                "SELECT * FROM revisions WHERE analysis_id = ? AND revision_id = ?",
                (analysis_id, revision_id),
            )
            row = cur.fetchone()
            return self._row_to_dict(row) if row else None


class SQLiteHazardVersionRepository(HazardVersionRepository):
    def __init__(self, db: SQLiteDatabase) -> None:
        self._db = db

    def save_version(self, record: dict[str, Any]) -> None:
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO hazard_versions (
                    analysis_id, hazard_version, revision_id,
                    config_json, hazard_summary_json, created_utc
                ) VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    record["analysis_id"],
                    int(record["hazard_version"]),
                    record["revision_id"],
                    _jdump(record["config"]),
                    _jdump(record["hazard_summary"]),
                    record.get("created_utc") or _utc_now(),
                ),
            )

    def _row_to_dict(self, row: Any) -> dict[str, Any]:
        d = dict(row)
        d["config"] = json.loads(d.pop("config_json"))
        d["hazard_summary"] = json.loads(d.pop("hazard_summary_json"))
        return d

    def get_latest(self, analysis_id: str) -> dict[str, Any] | None:
        with self._db.read_cursor() as cur:
            cur.execute(
                "SELECT * FROM hazard_versions WHERE analysis_id = ? ORDER BY hazard_version DESC LIMIT 1",
                (analysis_id,),
            )
            row = cur.fetchone()
            return self._row_to_dict(row) if row else None

    def list_versions(self, analysis_id: str) -> list[dict[str, Any]]:
        with self._db.read_cursor() as cur:
            cur.execute(
                "SELECT * FROM hazard_versions WHERE analysis_id = ? ORDER BY hazard_version DESC",
                (analysis_id,),
            )
            return [self._row_to_dict(r) for r in cur.fetchall()]


class SQLiteJobRepository(JobRepository):
    def __init__(self, db: SQLiteDatabase) -> None:
        self._db = db

    def create(self, record: dict[str, Any]) -> None:
        now = _utc_now()
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO jobs (
                    job_id, analysis_id, job_type, queue_backend, status, phase,
                    progress_fraction, payload_json, result_json, error,
                    attempts, max_retries, cancel_requested, heartbeat_utc,
                    created_utc, updated_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    record["job_id"],
                    record["analysis_id"],
                    record["job_type"],
                    record["queue_backend"],
                    record.get("status", "PENDING"),
                    record.get("phase", "VALIDATING_INPUT"),
                    float(record.get("progress_fraction", 0.0)),
                    _jdump(record.get("payload") or {}),
                    None,
                    None,
                    0,
                    int(record.get("max_retries", 1)),
                    0,
                    now,
                    now,
                    now,
                ),
            )
            conn.execute(
                """
                INSERT INTO job_events (job_id, phase, status, progress_fraction, message, timestamp_utc)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    record["job_id"],
                    record.get("phase", "VALIDATING_INPUT"),
                    record.get("status", "PENDING"),
                    float(record.get("progress_fraction", 0.0)),
                    record.get("initial_message", f"Queued job {record['job_type']}"),
                    now,
                ),
            )

    def _row_to_dict(self, row: Any) -> dict[str, Any]:
        d = dict(row)
        d["payload"] = json.loads(d.pop("payload_json"))
        rj = d.pop("result_json")
        d["result"] = json.loads(rj) if rj else None
        d["cancel_requested"] = bool(d["cancel_requested"])
        return d

    def get(self, job_id: str) -> dict[str, Any] | None:
        with self._db.read_cursor() as cur:
            cur.execute("SELECT * FROM jobs WHERE job_id = ?", (job_id,))
            row = cur.fetchone()
            return self._row_to_dict(row) if row else None

    def find_active_for_analysis(self, analysis_id: str, job_type: str) -> dict[str, Any] | None:
        with self._db.read_cursor() as cur:
            cur.execute(
                """
                SELECT * FROM jobs
                WHERE analysis_id = ? AND job_type = ? AND status IN ('PENDING', 'RUNNING')
                ORDER BY created_utc DESC LIMIT 1
                """,
                (analysis_id, job_type),
            )
            row = cur.fetchone()
            return self._row_to_dict(row) if row else None

    def count_active_jobs(self, job_type: str | None = None) -> int:
        with self._db.read_cursor() as cur:
            if job_type:
                cur.execute(
                    "SELECT COUNT(*) FROM jobs WHERE job_type = ? AND status IN ('PENDING', 'RUNNING')",
                    (job_type,),
                )
            else:
                cur.execute("SELECT COUNT(*) FROM jobs WHERE status IN ('PENDING', 'RUNNING')")
            row = cur.fetchone()
            return int(row[0]) if row else 0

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
        now = _utc_now()
        with self._db.transaction() as conn:
            if heartbeat_only:
                conn.execute("UPDATE jobs SET heartbeat_utc = ?, updated_utc = ? WHERE job_id = ?", (now, now, job_id))
                return
            sets = [
                "status = ?",
                "phase = ?",
                "progress_fraction = ?",
                "heartbeat_utc = ?",
                "updated_utc = ?",
            ]
            params: list[Any] = [status, phase, float(progress_fraction), now, now]
            if result_json is not None:
                sets.append("result_json = ?")
                params.append(_jdump(result_json))
            if error is not None:
                sets.append("error = ?")
                params.append(error)
            if increment_attempts:
                sets.append("attempts = attempts + 1")
            params.append(job_id)
            conn.execute(f"UPDATE jobs SET {', '.join(sets)} WHERE job_id = ?", params)
            if message:
                conn.execute(
                    """
                    INSERT INTO job_events (job_id, phase, status, progress_fraction, message, timestamp_utc)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (job_id, phase, status, float(progress_fraction), message, now),
                )

    def request_cancel(self, job_id: str) -> dict[str, Any] | None:
        now = _utc_now()
        with self._db.transaction() as conn:
            conn.execute(
                "UPDATE jobs SET cancel_requested = 1, updated_utc = ? WHERE job_id = ?",
                (now, job_id),
            )
            cur = conn.execute("SELECT status, phase, progress_fraction FROM jobs WHERE job_id = ?", (job_id,))
            row = cur.fetchone()
            if row and row["status"] == "PENDING":
                conn.execute(
                    "UPDATE jobs SET status = 'CANCELLED', error = 'Cancelled before worker start.', updated_utc = ? WHERE job_id = ?",
                    (now, job_id),
                )
            if row:
                conn.execute(
                    """
                    INSERT INTO job_events (job_id, phase, status, progress_fraction, message, timestamp_utc)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        job_id,
                        row["phase"],
                        "CANCELLED" if row["status"] == "PENDING" else row["status"],
                        float(row["progress_fraction"]),
                        "Cancellation requested by API caller.",
                        now,
                    ),
                )
        return self.get(job_id)

    def mark_incomplete_running_failed_on_boot(self) -> int:
        """Mark interrupted active jobs as FAILED on clean process restart so stale locks don't linger."""
        now = _utc_now()
        with self._db.transaction() as conn:
            cur = conn.execute(
                """
                UPDATE jobs
                SET status = 'FAILED',
                    error = 'Worker interrupted before completion (process restart recovery).',
                    updated_utc = ?
                WHERE status IN ('PENDING', 'RUNNING')
                """,
                (now,),
            )
            return int(cur.rowcount)

    def list_events(self, job_id: str, *, after_seq: int = 0) -> list[dict[str, Any]]:
        with self._db.read_cursor() as cur:
            cur.execute(
                "SELECT * FROM job_events WHERE job_id = ? AND seq > ? ORDER BY seq ASC",
                (job_id, int(after_seq)),
            )
            return [dict(r) for r in cur.fetchall()]


class SQLiteArtifactRepository(ArtifactRepository):
    def __init__(self, db: SQLiteDatabase) -> None:
        self._db = db

    def save(self, record: dict[str, Any]) -> None:
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO artifacts (
                    artifact_id, project_id, analysis_id, revision_id, hazard_version,
                    kind, relative_name, media_type, size_bytes, sha256,
                    storage_key, created_utc
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(artifact_id) DO UPDATE SET
                    sha256=excluded.sha256,
                    size_bytes=excluded.size_bytes,
                    storage_key=excluded.storage_key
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
                    record.get("created_utc") or _utc_now(),
                ),
            )

    def get(self, artifact_id: str) -> dict[str, Any] | None:
        with self._db.read_cursor() as cur:
            cur.execute("SELECT * FROM artifacts WHERE artifact_id = ?", (artifact_id,))
            row = cur.fetchone()
            return dict(row) if row else None

    def list_for_analysis(self, analysis_id: str, *, kind: str | None = None) -> list[dict[str, Any]]:
        with self._db.read_cursor() as cur:
            if kind:
                cur.execute(
                    "SELECT * FROM artifacts WHERE analysis_id = ? AND kind = ? ORDER BY created_utc DESC, relative_name ASC",
                    (analysis_id, kind),
                )
            else:
                cur.execute(
                    "SELECT * FROM artifacts WHERE analysis_id = ? ORDER BY created_utc DESC, relative_name ASC",
                    (analysis_id,),
                )
            return [dict(r) for r in cur.fetchall()]
