"""Versioned Database Migration Runner for SQLite & PostgreSQL/PostGIS (Task 02)."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

MIGRATIONS_DIR = Path(__file__).resolve().parent


def apply_sqlite_migrations(db: Any) -> list[str]:
    """Apply Stage 04C SQLite parity migrations cleanly and idempotently."""
    sql_files = sorted(MIGRATIONS_DIR.glob("*_sqlite_*.sql"))
    applied: list[str] = []
    with db.transaction() as conn:
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            "version TEXT PRIMARY KEY, checksum TEXT NOT NULL, applied_utc TEXT NOT NULL);"
        )
        # Ensure Stage 04C ownership columns exist on older Stage 04A/04B tables cleanly
        for tbl, cols in (
            ("datasets", [("project_id", "TEXT NOT NULL DEFAULT 'proj_local_demo'"), ("owner_user_id", "TEXT NOT NULL DEFAULT 'local_demo'")]),
            ("analyses", [("project_id", "TEXT NOT NULL DEFAULT 'proj_local_demo'"), ("owner_user_id", "TEXT NOT NULL DEFAULT 'local_demo'")]),
            ("artifacts", [("project_id", "TEXT DEFAULT 'proj_local_demo'")]),
        ):
            existing = {r["name"] for r in conn.execute(f"PRAGMA table_info({tbl});").fetchall()}
            for col_name, col_def in cols:
                if col_name not in existing:
                    conn.execute(f"ALTER TABLE {tbl} ADD COLUMN {col_name} {col_def};")

        for fpath in sql_files:
            ver = fpath.stem
            sql_text = fpath.read_text(encoding="utf-8")
            checksum = hashlib.sha256(sql_text.encode("utf-8")).hexdigest()
            row = conn.execute("SELECT checksum FROM schema_migrations WHERE version = ?", (ver,)).fetchone()
            if row is not None:
                continue
            # executescript() auto-commits in Python sqlite3; execute statements individually to stay inside transaction
            for stmt in sql_text.split(";"):
                cleaned = "\n".join(line for line in stmt.splitlines() if not line.strip().startswith("--")).strip()
                if cleaned:
                    conn.execute(cleaned)
            conn.execute(
                "INSERT INTO schema_migrations (version, checksum, applied_utc) VALUES (?, ?, ?)",
                (ver, checksum, datetime.now(timezone.utc).isoformat()),
            )
            applied.append(ver)

        # Bootstrap default local demo user & project cleanly
        now = datetime.now(timezone.utc).isoformat()
        conn.execute(
            "INSERT OR IGNORE INTO users (user_id, email, display_name, auth_provider, created_utc) VALUES (?, ?, ?, ?, ?)",
            ("local_demo", None, "Local Demo Operator", "local_demo", now),
        )
        conn.execute(
            "INSERT OR IGNORE INTO projects (project_id, name, owner_user_id, is_public_demo, created_utc) VALUES (?, ?, ?, ?, ?)",
            ("proj_local_demo", "LUNARIS Local Apollo 17 Workspace", "local_demo", 1, now),
        )
        conn.execute(
            "INSERT OR IGNORE INTO project_memberships (project_id, user_id, role, created_utc) VALUES (?, ?, ?, ?)",
            ("proj_local_demo", "local_demo", "OWNER", now),
        )
    return applied


def apply_postgres_migrations(pg_db: Any) -> list[str]:
    """Apply numbered PostgreSQL+PostGIS migrations (`*_initial_vault.sql`, etc.) atomically."""
    sql_files = sorted(p for p in MIGRATIONS_DIR.glob("*.sql") if "_sqlite_" not in p.name)
    applied: list[str] = []
    with pg_db.transaction() as conn:
        for fpath in sql_files:
            ver = fpath.stem
            sql_text = fpath.read_text(encoding="utf-8")
            checksum = hashlib.sha256(sql_text.encode("utf-8")).hexdigest()
            conn.execute(sql_text)
            row = conn.execute("SELECT checksum FROM schema_migrations WHERE version = %s", (ver,)).fetchone()
            if row is None:
                conn.execute(
                    "INSERT INTO schema_migrations (version, checksum) VALUES (%s, %s)",
                    (ver, checksum),
                )
                applied.append(ver)
    return applied
