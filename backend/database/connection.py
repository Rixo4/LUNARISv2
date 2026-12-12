"""Database Connection Managers for Offline SQLite WAL & PostgreSQL/PostGIS (Tasks 01-03)."""
from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Iterator

from backend.infrastructure.database import SQLiteDatabase


class PostgresDatabase:
    """PostgreSQL + PostGIS connection wrapper via psycopg3 (never assumes Earth geometry)."""

    def __init__(self, database_url: str) -> None:
        if not database_url:
            raise ValueError("PostgresDatabase requires a non-empty LUNARIS_DATABASE_URL.")
        self._dsn = database_url

    @property
    def dsn_masked(self) -> str:
        from backend.core.logging import redact_secrets

        return redact_secrets(self._dsn)

    @contextmanager
    def transaction(self) -> Iterator[Any]:
        import psycopg
        from psycopg.rows import dict_row

        with psycopg.connect(self._dsn, row_factory=dict_row, connect_timeout=5) as conn:
            with conn.transaction():
                yield conn

    @contextmanager
    def read_cursor(self) -> Iterator[Any]:
        import psycopg
        from psycopg.rows import dict_row

        with psycopg.connect(self._dsn, row_factory=dict_row, connect_timeout=5) as conn:
            with conn.cursor() as cur:
                yield cur

    def ping(self) -> bool:
        try:
            with self.read_cursor() as cur:
                cur.execute("SELECT 1;")
                return cur.fetchone() is not None
        except Exception:
            return False

    def verify_postgis_lunar_srid(self) -> bool:
        """Verify PostGIS is active and custom lunar SRID 930100 (IAU_2015:30100) is installed."""
        with self.read_cursor() as cur:
            cur.execute("SELECT srtext, proj4text FROM spatial_ref_sys WHERE srid = 930100;")
            row = cur.fetchone()
            return bool(row and "1737400" in str(row.get("srtext", "")))

    def close(self) -> None:
        return None
