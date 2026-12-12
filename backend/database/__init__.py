"""Stage 04C Database Connection, Models, Spatial Adapter & Migrations (`backend.database`)."""
from __future__ import annotations

from backend.database.connection import PostgresDatabase, SQLiteDatabase
from backend.database.migrations.runner import apply_postgres_migrations, apply_sqlite_migrations
from backend.database.models import REQUIRED_VAULT_TABLES, vault_metadata
from backend.database.spatial import (
    LUNAR_POSTGIS_SRID,
    assert_lunar_crs_valid,
    build_postgis_bbox_query_sql,
    query_boulder_spatial_shapely,
)

__all__ = [
    "LUNAR_POSTGIS_SRID",
    "PostgresDatabase",
    "REQUIRED_VAULT_TABLES",
    "SQLiteDatabase",
    "apply_postgres_migrations",
    "apply_sqlite_migrations",
    "assert_lunar_crs_valid",
    "build_postgis_bbox_query_sql",
    "query_boulder_spatial_shapely",
    "vault_metadata",
]
