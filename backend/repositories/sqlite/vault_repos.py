"""SQLite Vault Extensions: Project, Membership & Lunar Spatial Boulder Repositories (Task 01-04)."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from backend.database.spatial import assert_lunar_crs_valid, query_boulder_spatial_shapely, ring_to_wkt
from backend.infrastructure.database import SQLiteDatabase
from backend.repositories.base import BoulderSpatialRepository, ProjectRepository


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class SQLiteProjectRepository(ProjectRepository):
    def __init__(self, db: SQLiteDatabase) -> None:
        self._db = db

    def ensure_user(
        self,
        *,
        user_id: str,
        display_name: str,
        email: str | None = None,
        auth_provider: str = "local_demo",
    ) -> None:
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO users (user_id, email, display_name, auth_provider, created_utc)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET
                    email = COALESCE(excluded.email, users.email),
                    display_name = excluded.display_name
                """,
                (user_id, email, display_name, auth_provider, _utc_now()),
            )

    def create_project(
        self,
        *,
        project_id: str,
        name: str,
        owner_user_id: str,
        is_public_demo: bool = False,
    ) -> None:
        now = _utc_now()
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO projects (project_id, name, owner_user_id, is_public_demo, created_utc)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(project_id) DO NOTHING
                """,
                (project_id, name, owner_user_id, int(bool(is_public_demo)), now),
            )
            conn.execute(
                """
                INSERT INTO project_memberships (project_id, user_id, role, created_utc)
                VALUES (?, ?, 'OWNER', ?)
                ON CONFLICT(project_id, user_id) DO NOTHING
                """,
                (project_id, owner_user_id, now),
            )

    def get_project(self, project_id: str) -> dict[str, Any] | None:
        with self._db.read_cursor() as cur:
            row = cur.execute("SELECT * FROM projects WHERE project_id = ?", (project_id,)).fetchone()
            return dict(row) if row else None

    def set_membership(self, *, project_id: str, user_id: str, role: str) -> None:
        with self._db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO project_memberships (project_id, user_id, role, created_utc)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(project_id, user_id) DO UPDATE SET role = excluded.role
                """,
                (project_id, user_id, role.upper(), _utc_now()),
            )

    def get_user_memberships(self, user_id: str) -> dict[str, str]:
        with self._db.read_cursor() as cur:
            rows = cur.execute(
                "SELECT project_id, role FROM project_memberships WHERE user_id = ?", (user_id,)
            ).fetchall()
            return {str(r["project_id"]): str(r["role"]).upper() for r in rows}


class SQLiteBoulderSpatialRepository(BoulderSpatialRepository):
    """Stores authoritative lunar boulder geometries + strict null heights in SQLite & delegates Shapely queries."""

    def __init__(self, db: SQLiteDatabase) -> None:
        self._db = db

    def upsert_boulders_for_revision(
        self,
        *,
        analysis_id: str,
        revision_id: str,
        records: list[dict[str, Any]],
    ) -> int:
        with self._db.transaction() as conn:
            conn.execute("DELETE FROM boulders WHERE analysis_id = ? AND revision_id = ?", (analysis_id, revision_id))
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
                proj4 = crs_info.get("proj4_local_metric") if isinstance(crs_info, dict) else None
                flags = list(r.get("uncertainty_flags") or [])
                rev_status = "HUMAN_ADDED" if r.get("confidence_raw") is None else "AI_CANDIDATE"

                conn.execute(
                    """
                    INSERT INTO boulders (
                        analysis_id, revision_id, boulder_id, coordinate_system_mode, crs_id, proj4_local_metric,
                        pixel_centroid_x, pixel_centroid_y, projected_centroid_x_m, projected_centroid_y_m,
                        lunar_lon_deg, lunar_lat_deg, area_m2, equivalent_diameter_m, feret_max_m,
                        height_m, confidence_raw, confidence_calibrated, dem_slope_deg,
                        review_status, uncertainty_flags_json, polygon_px_json, polygon_lunar_wkt, polygon_projected_wkt
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        analysis_id,
                        revision_id,
                        r["boulder_id"],
                        coord_mode,
                        crs_id,
                        proj4,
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
                        rev_status,
                        json.dumps(flags),
                        json.dumps(r["polygon_px"]),
                        lon_wkt,
                        proj_wkt,
                    ),
                )
                count += 1
        return count

    @staticmethod
    def _wkt_to_ring(wkt: str | None) -> list[list[float]] | None:
        if not wkt or not wkt.startswith("POLYGON(("):
            return None
        inner = wkt[len("POLYGON((") : -2]
        out: list[list[float]] = []
        for pair in inner.split(","):
            parts = pair.strip().split()
            if len(parts) >= 2:
                out.append([float(parts[0]), float(parts[1])])
        return out

    def _hydrate_row(self, row: Any) -> dict[str, Any]:
        return {
            "boulder_id": row["boulder_id"],
            "coordinate_system_mode": row["coordinate_system_mode"],
            "crs_id": row["crs_id"],
            "pixel_centroid": [row["pixel_centroid_x"], row["pixel_centroid_y"]],
            "projected_centroid_m": (
                [row["projected_centroid_x_m"], row["projected_centroid_y_m"]]
                if row["projected_centroid_x_m"] is not None
                else None
            ),
            "lunar_lon_lat_deg": (
                [row["lunar_lon_deg"], row["lunar_lat_deg"]]
                if row["lunar_lon_deg"] is not None
                else None
            ),
            "area_m2": row["area_m2"],
            "equivalent_diameter_m": row["equivalent_diameter_m"],
            "feret_max_m": row["feret_max_m"],
            "height_m": row["height_m"],
            "confidence_raw": row["confidence_raw"],
            "confidence_calibrated": row["confidence_calibrated"],
            "dem_slope_deg": row["dem_slope_deg"],
            "review_status": row["review_status"],
            "uncertainty_flags": json.loads(row["uncertainty_flags_json"]),
            "polygon_px": json.loads(row["polygon_px_json"]),
            "polygon_lunar_lon_lat_deg": self._wkt_to_ring(row["polygon_lunar_wkt"]),
            "polygon_projected_m": self._wkt_to_ring(row["polygon_projected_wkt"]),
        }

    def list_for_revision(self, analysis_id: str, revision_id: str, *, limit: int = 500, offset: int = 0) -> list[dict[str, Any]]:
        with self._db.read_cursor() as cur:
            rows = cur.execute(
                "SELECT * FROM boulders WHERE analysis_id = ? AND revision_id = ? ORDER BY boulder_id ASC LIMIT ? OFFSET ?",
                (analysis_id, revision_id, int(limit), int(offset)),
            ).fetchall()
            return [self._hydrate_row(r) for r in rows]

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
        with self._db.read_cursor() as cur:
            rows = cur.execute(
                "SELECT * FROM boulders WHERE analysis_id = ? AND revision_id = ? ORDER BY boulder_id ASC",
                (analysis_id, revision_id),
            ).fetchall()
            hydrated = [self._hydrate_row(r) for r in rows]
        return query_boulder_spatial_shapely(
            hydrated,
            bbox=bbox,
            intersect_polygon_xy=intersect_polygon_xy,
            near_point_xy=near_point_xy,
            near_radius_m=near_radius_m,
            coord_space=coord_space,
            limit=limit,
            offset=offset,
        )
