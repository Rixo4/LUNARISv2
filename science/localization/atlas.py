"""SQLite persistence, spatial footprint union, and scientific intelligence for Discovery Atlas."""
from __future__ import annotations

import json
import math
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from shapely.geometry import Polygon
from shapely.ops import unary_union

LUNAR_RADIUS_M = 1_737_400.0
LUNAR_SURFACE_AREA_M2 = 4.0 * math.pi * (LUNAR_RADIUS_M**2)


def ensure_discovery_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS discovery_registrations (
            dataset_id TEXT PRIMARY KEY,
            dataset_name TEXT NOT NULL,
            analysis_id TEXT,
            revision_id TEXT,
            method TEXT NOT NULL,
            status TEXT NOT NULL,
            confidence REAL NOT NULL,
            crs_id TEXT NOT NULL,
            region_id TEXT,
            region_name TEXT,
            width_px INTEGER,
            height_px INTEGER,
            estimated_orientation_deg REAL DEFAULT 0.0,
            estimated_gsd_m_per_px REAL,
            bounds_lonlat_json TEXT NOT NULL,
            footprint_polygon_json TEXT,
            center_lon_deg REAL NOT NULL,
            center_lat_deg REAL NOT NULL,
            preview_url TEXT,
            metadata_json TEXT,
            registered_utc TEXT NOT NULL,
            updated_utc TEXT NOT NULL
        )
        """
    )
    conn.commit()


def migrate_legacy_json_if_needed(db_path: Path, legacy_json_path: Path) -> None:
    if not legacy_json_path.is_file():
        return
    try:
        raw = json.loads(legacy_json_path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict) or not raw:
            return
        with sqlite3.connect(str(db_path)) as conn:
            ensure_discovery_table(conn)
            for ds_id, rec in raw.items():
                if isinstance(rec, dict) and rec.get("status") == "REGISTERED":
                    existing = conn.execute(
                        "SELECT 1 FROM discovery_registrations WHERE dataset_id = ?",
                        (ds_id,),
                    ).fetchone()
                    if existing is None:
                        upsert_discovery_registration(conn, rec)
    except Exception:
        pass


def upsert_discovery_registration(conn: sqlite3.Connection, rec: dict[str, Any]) -> None:
    ensure_discovery_table(conn)
    now_utc = datetime.now(timezone.utc).isoformat()
    meta = {
        k: rec.get(k)
        for k in (
            "inlier_count",
            "inlier_ratio",
            "reprojection_rmse_px",
            "spatial_distribution",
            "candidate_ambiguity_ratio",
            "rmse_meters",
            "control_point_count",
            "matched_tile_id",
            "matcher_backend",
            "rejection_reason",
            "candidates_evaluated",
        )
        if rec.get(k) is not None
    }
    conn.execute(
        """
        INSERT INTO discovery_registrations (
            dataset_id, dataset_name, analysis_id, revision_id, method, status, confidence,
            crs_id, region_id, region_name, width_px, height_px,
            estimated_orientation_deg, estimated_gsd_m_per_px,
            bounds_lonlat_json, footprint_polygon_json, center_lon_deg, center_lat_deg,
            preview_url, metadata_json, registered_utc, updated_utc
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(dataset_id) DO UPDATE SET
            dataset_name = excluded.dataset_name,
            analysis_id = COALESCE(excluded.analysis_id, discovery_registrations.analysis_id),
            revision_id = COALESCE(excluded.revision_id, discovery_registrations.revision_id),
            method = excluded.method,
            status = excluded.status,
            confidence = excluded.confidence,
            crs_id = excluded.crs_id,
            region_id = excluded.region_id,
            region_name = excluded.region_name,
            width_px = excluded.width_px,
            height_px = excluded.height_px,
            estimated_orientation_deg = excluded.estimated_orientation_deg,
            estimated_gsd_m_per_px = excluded.estimated_gsd_m_per_px,
            bounds_lonlat_json = excluded.bounds_lonlat_json,
            footprint_polygon_json = excluded.footprint_polygon_json,
            center_lon_deg = excluded.center_lon_deg,
            center_lat_deg = excluded.center_lat_deg,
            preview_url = excluded.preview_url,
            metadata_json = excluded.metadata_json,
            updated_utc = excluded.updated_utc
        """,
        (
            rec["dataset_id"],
            rec.get("dataset_name") or rec["dataset_id"],
            rec.get("analysis_id"),
            rec.get("revision_id"),
            rec.get("method", "unknown"),
            rec.get("status", "REGISTERED"),
            float(rec.get("confidence", 0.0)),
            rec.get("crs_id", "IAU_2015:30100"),
            rec.get("region_id"),
            rec.get("region_name"),
            rec.get("width_px"),
            rec.get("height_px"),
            float(rec.get("estimated_orientation_deg") or 0.0),
            rec.get("estimated_gsd_m_per_px"),
            json.dumps(rec.get("bounds_lonlat_deg")),
            json.dumps(rec.get("footprint_polygon")),
            float(rec["center_lon_deg"]),
            float(rec["center_lat_deg"]),
            rec.get("preview_url"),
            json.dumps(meta),
            rec.get("registered_utc") or now_utc,
            now_utc,
        ),
    )
    conn.commit()


def list_discovery_registrations_db(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    ensure_discovery_table(conn)
    rows = conn.execute(
        """
        SELECT dataset_id, dataset_name, analysis_id, revision_id, method, status, confidence,
               crs_id, region_id, region_name, width_px, height_px,
               estimated_orientation_deg, estimated_gsd_m_per_px,
               bounds_lonlat_json, footprint_polygon_json, center_lon_deg, center_lat_deg,
               preview_url, metadata_json, registered_utc, updated_utc
        FROM discovery_registrations
        ORDER BY updated_utc DESC, registered_utc DESC
        """
    ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        meta = json.loads(r[19]) if r[19] else {}
        out.append(
            {
                "dataset_id": r[0],
                "dataset_name": r[1],
                "analysis_id": r[2],
                "revision_id": r[3],
                "method": r[4],
                "status": r[5],
                "confidence": r[6],
                "crs_id": r[7],
                "region_id": r[8],
                "region_name": r[9],
                "width_px": r[10],
                "height_px": r[11],
                "estimated_orientation_deg": r[12],
                "estimated_gsd_m_per_px": r[13],
                "bounds_lonlat_deg": json.loads(r[14]) if r[14] else None,
                "footprint_polygon": json.loads(r[15]) if r[15] else None,
                "center_lon_deg": r[16],
                "center_lat_deg": r[17],
                "preview_url": r[18],
                "registered_utc": r[20],
                "updated_utc": r[21],
                **meta,
            }
        )
    return out


def delete_discovery_registration_db(conn: sqlite3.Connection, dataset_id: str) -> bool:
    ensure_discovery_table(conn)
    cur = conn.execute("DELETE FROM discovery_registrations WHERE dataset_id = ?", (dataset_id,))
    conn.commit()
    return cur.rowcount > 0


def compute_unique_mapped_area_m2(footprints: list[list[list[float]]]) -> float:
    """Compute exact non-overlapping lunar surface area (m^2) via Shapely polygon union."""
    if not footprints:
        return 0.0
    all_lats = [pt[1] for poly in footprints for pt in poly if len(pt) >= 2]
    if not all_lats:
        return 0.0
    mean_lat_rad = math.radians(sum(all_lats) / len(all_lats))
    m_per_deg_lon = (math.pi / 180.0) * LUNAR_RADIUS_M * max(0.05, math.cos(mean_lat_rad))
    m_per_deg_lat = (math.pi / 180.0) * LUNAR_RADIUS_M

    geoms: list[Polygon] = []
    for ring in footprints:
        if len(ring) < 3:
            continue
        pts_m = [(float(pt[0]) * m_per_deg_lon, float(pt[1]) * m_per_deg_lat) for pt in ring]
        poly = Polygon(pts_m)
        if not poly.is_valid:
            poly = poly.buffer(0)
        if not poly.is_empty and poly.area > 0:
            geoms.append(poly)
    if not geoms:
        return 0.0
    merged = unary_union(geoms)
    return float(merged.area)


def pixel_to_lonlat(
    px: float,
    py: float,
    width_px: int,
    height_px: int,
    bounds_lonlat_deg: list[float],
    orientation_deg: float = 0.0,
) -> tuple[float, float]:
    """Map image pixel (px, py) onto registered lunar footprint (lon, lat)."""
    w_deg, s_deg, e_deg, n_deg = bounds_lonlat_deg
    qw = max(1.0, float(width_px))
    qh = max(1.0, float(height_px))
    cx = (w_deg + e_deg) / 2.0
    cy = (s_deg + n_deg) / 2.0
    dx = ((px / qw) - 0.5) * (e_deg - w_deg)
    dy = (0.5 - (py / qh)) * (n_deg - s_deg)
    if abs(orientation_deg) > 1e-4:
        rad = math.radians(orientation_deg)
        c, s = math.cos(rad), math.sin(rad)
        rx = dx * c - dy * s
        ry = dx * s + dy * c
        dx, dy = rx, ry
    return round(cx + dx, 7), round(cy + dy, 7)


def auto_register_analysis_discovery(
    *,
    db_path: Path,
    dataset_id: str,
    dataset_name: str,
    analysis_id: str,
    revision_id: str,
    coordinate_system_mode: str,
    imagery_path: Path,
    width_px: int | None,
    height_px: int | None,
    gsd_m_per_px: float | None,
    crs_id: str | None,
    bounds_lonlat_deg: list[float] | tuple[float, float, float, float] | None,
    is_demonstration: bool = False,
) -> dict[str, Any] | None:
    """Automatically register a completed non-demo analysis onto the Discovery Atlas."""
    if is_demonstration or dataset_id == "apollo17":
        return None

    now_utc = datetime.now(timezone.utc).isoformat()
    if coordinate_system_mode == "lunar_georeferenced" and bounds_lonlat_deg and len(bounds_lonlat_deg) == 4:
        w, s, e, n = [float(x) for x in bounds_lonlat_deg]
        record: dict[str, Any] = {
            "dataset_id": dataset_id,
            "dataset_name": dataset_name,
            "analysis_id": analysis_id,
            "revision_id": revision_id,
            "method": "geotiff_orthomosaic",
            "status": "REGISTERED",
            "confidence": 1.0,
            "crs_id": crs_id or "IAU_2015:30100",
            "width_px": width_px,
            "height_px": height_px,
            "estimated_orientation_deg": 0.0,
            "estimated_gsd_m_per_px": gsd_m_per_px,
            "bounds_lonlat_deg": [w, s, e, n],
            "footprint_polygon": [[w, s], [e, s], [e, n], [w, n], [w, s]],
            "center_lon_deg": round((w + e) / 2.0, 7),
            "center_lat_deg": round((s + n) / 2.0, 7),
            "preview_url": f"/v1/analyses/{analysis_id}/layers/orthomosaic/preview",
            "registered_utc": now_utc,
        }
    else:
        # Fast-path: if this dataset_id already has a verified REGISTERED footprint, update analysis/revision without re-downloading PDS imagery
        with sqlite3.connect(str(db_path)) as conn:
            ensure_discovery_table(conn)
            existing = conn.execute(
                """
                SELECT dataset_id, dataset_name, analysis_id, revision_id, method, status, confidence,
                       crs_id, region_id, region_name, width_px, height_px,
                       estimated_orientation_deg, estimated_gsd_m_per_px,
                       bounds_lonlat_json, footprint_polygon_json, center_lon_deg, center_lat_deg,
                       preview_url, metadata_json, registered_utc
                FROM discovery_registrations
                WHERE dataset_id = ? AND status = 'REGISTERED' AND bounds_lonlat_json IS NOT NULL
                """,
                (dataset_id,),
            ).fetchone()
            if existing is not None:
                conn.execute(
                    """
                    UPDATE discovery_registrations
                    SET analysis_id = ?, revision_id = ?, dataset_name = ?, updated_utc = ?
                    WHERE dataset_id = ?
                    """,
                    (analysis_id, revision_id, dataset_name, now_utc, dataset_id),
                )
                conn.commit()
                meta = json.loads(existing[19]) if existing[19] else {}
                return {
                    "dataset_id": existing[0],
                    "dataset_name": dataset_name,
                    "analysis_id": analysis_id,
                    "revision_id": revision_id,
                    "method": existing[4],
                    "status": existing[5],
                    "confidence": existing[6],
                    "crs_id": existing[7],
                    "region_id": existing[8],
                    "region_name": existing[9],
                    "width_px": existing[10],
                    "height_px": existing[11],
                    "estimated_orientation_deg": existing[12],
                    "estimated_gsd_m_per_px": existing[13],
                    "bounds_lonlat_deg": json.loads(existing[14]),
                    "footprint_polygon": json.loads(existing[15]) if existing[15] else None,
                    "center_lon_deg": existing[16],
                    "center_lat_deg": existing[17],
                    "preview_url": existing[18],
                    "registered_utc": existing[20],
                    "updated_utc": now_utc,
                    **meta,
                }

        from science.localization.pipeline import LunarLocalizationPipeline

        res = LunarLocalizationPipeline().localize_image(imagery_path, dataset_name=dataset_name)
        record = {
            "dataset_id": dataset_id,
            "dataset_name": dataset_name,
            "analysis_id": analysis_id,
            "revision_id": revision_id,
            "width_px": width_px,
            "height_px": height_px,
            "preview_url": f"/v1/datasets/{dataset_id}/preview?max_dim=1024",
            "registered_utc": now_utc,
            **res.to_dict(),
        }
        if record.get("center_lon_deg") is None:
            record["center_lon_deg"] = 0.0
        if record.get("center_lat_deg") is None:
            record["center_lat_deg"] = 0.0

    with sqlite3.connect(str(db_path)) as conn:
        upsert_discovery_registration(conn, record)
    return record

