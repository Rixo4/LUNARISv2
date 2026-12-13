"""Durable SQLite database manager with WAL transactions (Task 12; Stage 04C Postgres-compatible)."""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS models (
    model_id TEXT PRIMARY KEY,
    architecture TEXT NOT NULL,
    checkpoint_available INTEGER NOT NULL,
    checkpoint_sha256 TEXT,
    g1_status TEXT NOT NULL,
    is_fallback INTEGER NOT NULL,
    metadata_json TEXT NOT NULL,
    updated_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS datasets (
    dataset_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    tier TEXT NOT NULL,
    coordinate_system_mode TEXT NOT NULL,
    crs_id TEXT,
    width_px INTEGER NOT NULL,
    height_px INTEGER NOT NULL,
    gsd_m_per_px REAL,
    imagery_sha256 TEXT NOT NULL,
    imagery_storage_key TEXT NOT NULL,
    dem_storage_key TEXT,
    coverage_storage_key TEXT,
    metadata_json TEXT NOT NULL,
    is_immutable INTEGER NOT NULL DEFAULT 1,
    created_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS analyses (
    analysis_id TEXT PRIMARY KEY,
    dataset_id TEXT NOT NULL,
    model_id TEXT NOT NULL,
    inference_profile TEXT NOT NULL,
    execution_mode TEXT NOT NULL,
    execution_state TEXT NOT NULL,
    idempotency_key TEXT UNIQUE,
    active_revision_id TEXT NOT NULL,
    hazard_version INTEGER NOT NULL DEFAULT 1,
    latest_job_id TEXT,
    baseline_snapshot_key TEXT,
    config_json TEXT NOT NULL,
    manifest_json TEXT,
    evidence_json TEXT,
    is_demonstration INTEGER NOT NULL DEFAULT 0,
    created_utc TEXT NOT NULL,
    updated_utc TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS revisions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    analysis_id TEXT NOT NULL,
    revision_id TEXT NOT NULL,
    parent_revision_id TEXT,
    revision_number INTEGER NOT NULL,
    reviewer_id TEXT NOT NULL,
    catalogue_digest TEXT NOT NULL,
    records_storage_key TEXT NOT NULL,
    summary_json TEXT NOT NULL,
    is_demonstration_only INTEGER NOT NULL DEFAULT 0,
    created_utc TEXT NOT NULL,
    UNIQUE (analysis_id, revision_id),
    FOREIGN KEY (analysis_id) REFERENCES analyses (analysis_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS hazard_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    analysis_id TEXT NOT NULL,
    hazard_version INTEGER NOT NULL,
    revision_id TEXT NOT NULL,
    config_json TEXT NOT NULL,
    hazard_summary_json TEXT NOT NULL,
    created_utc TEXT NOT NULL,
    UNIQUE (analysis_id, hazard_version),
    FOREIGN KEY (analysis_id) REFERENCES analyses (analysis_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS jobs (
    job_id TEXT PRIMARY KEY,
    analysis_id TEXT NOT NULL,
    job_type TEXT NOT NULL,
    queue_backend TEXT NOT NULL,
    status TEXT NOT NULL,
    phase TEXT NOT NULL,
    progress_fraction REAL NOT NULL DEFAULT 0.0,
    payload_json TEXT NOT NULL,
    result_json TEXT,
    error TEXT,
    attempts INTEGER NOT NULL DEFAULT 0,
    max_retries INTEGER NOT NULL DEFAULT 1,
    cancel_requested INTEGER NOT NULL DEFAULT 0,
    heartbeat_utc TEXT,
    created_utc TEXT NOT NULL,
    updated_utc TEXT NOT NULL,
    FOREIGN KEY (analysis_id) REFERENCES analyses (analysis_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS job_events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    job_id TEXT NOT NULL,
    phase TEXT NOT NULL,
    status TEXT NOT NULL,
    progress_fraction REAL NOT NULL,
    message TEXT NOT NULL,
    timestamp_utc TEXT NOT NULL,
    FOREIGN KEY (job_id) REFERENCES jobs (job_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS artifacts (
    artifact_id TEXT PRIMARY KEY,
    analysis_id TEXT NOT NULL,
    revision_id TEXT NOT NULL,
    hazard_version INTEGER NOT NULL DEFAULT 1,
    kind TEXT NOT NULL,
    relative_name TEXT NOT NULL,
    media_type TEXT NOT NULL,
    size_bytes INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    storage_key TEXT NOT NULL,
    created_utc TEXT NOT NULL,
    FOREIGN KEY (analysis_id) REFERENCES analyses (analysis_id) ON DELETE CASCADE
);
"""


class SQLiteDatabase:
    """Thread-safe SQLite manager using WAL mode and explicit write transactions."""

    def __init__(self, db_path: str | Path) -> None:
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(str(self._path), check_same_thread=False, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA journal_mode = WAL;")
            self._conn.execute("PRAGMA synchronous = NORMAL;")
            self._conn.execute("PRAGMA cache_size = -65536;")
            self._conn.execute("PRAGMA temp_store = MEMORY;")
            self._conn.execute("PRAGMA mmap_size = 268435456;")
            self._conn.executescript(SCHEMA_SQL)

    @property
    def path(self) -> Path:
        return self._path

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Execute an atomic SQLite transaction serialized under an RLock."""
        with self._lock:
            self._conn.execute("BEGIN IMMEDIATE;")
            try:
                yield self._conn
            except Exception:
                self._conn.execute("ROLLBACK;")
                raise
            else:
                self._conn.execute("COMMIT;")

    @contextmanager
    def read_cursor(self) -> Iterator[sqlite3.Cursor]:
        with self._lock:
            cur = self._conn.cursor()
            try:
                yield cur
            finally:
                cur.close()

    def ping(self) -> bool:
        try:
            with self.read_cursor() as cur:
                cur.execute("SELECT 1;")
                return cur.fetchone() is not None
        except Exception:
            return False

    def close(self) -> None:
        with self._lock:
            self._conn.close()
