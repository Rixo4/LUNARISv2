"""PostGIS & Lunar Shapely Spatial Persistence Helpers (Task 03).

Strictly rejects Earth EPSG:4326 / EPSG:3857 coordinates on lunar spatial data and validates
bounding-region, polygon-intersection, nearby-obstacle, and paginated queries against Shapely.
"""
from __future__ import annotations

import math
from typing import Any

from shapely.geometry import Point, Polygon, box

from science.schemas.contracts import EARTH_CRS_PATTERNS, LOCKED_LUNAR_RADIUS_M

LUNAR_POSTGIS_SRID = 930100  # Registered in spatial_ref_sys for IAU_2015:30100 (R=1,737,400 m)


def assert_lunar_crs_valid(crs_id: str | None, coordinate_system_mode: str) -> None:
    """Block any accidental Earth WGS84 / Web Mercator CRS assignment on lunar records."""
    if crs_id:
        up = str(crs_id).upper()
        for pat in EARTH_CRS_PATTERNS:
            if pat in up:
                raise ValueError(f"Forbidden Earth CRS '{pat}' rejected on lunar geometry: '{crs_id}'.")
    if coordinate_system_mode not in ("lunar_georeferenced", "image_local"):
        raise ValueError(f"Unsupported coordinate_system_mode: {coordinate_system_mode}")


def ring_to_wkt(ring_xy: list[list[float]] | list[tuple[float, float]]) -> str | None:
    if len(ring_xy) < 3:
        return None
    pts = [(float(p[0]), float(p[1])) for p in ring_xy]
    if pts[0] != pts[-1]:
        pts.append(pts[0])
    coord_txt = ", ".join(f"{x:.8f} {y:.8f}" for x, y in pts)
    return f"POLYGON(({coord_txt}))"


def build_postgis_bbox_query_sql(
    *,
    bbox: tuple[float, float, float, float],
    use_lunar_lonlat: bool = True,
    limit: int = 100,
    offset: int = 0,
) -> tuple[str, dict[str, Any]]:
    """Build parameterized PostGIS bounding-region SQL preserving IAU_2015:30100 (930100)."""
    xmin, ymin, xmax, ymax = (float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3]))
    col = "geom_lunar_lonlat" if use_lunar_lonlat else "geom_projected_local"
    srid = LUNAR_POSTGIS_SRID if use_lunar_lonlat else 0
    sql = (
        f"SELECT analysis_id, revision_id, boulder_id, coordinate_system_mode, crs_id, "
        f"equivalent_diameter_m, feret_max_m, height_m, review_status "
        f"FROM boulders "
        f"WHERE analysis_id = %(analysis_id)s AND revision_id = %(revision_id)s "
        f"AND ST_Intersects({col}, ST_MakeEnvelope(%(xmin)s, %(ymin)s, %(xmax)s, %(ymax)s, %(srid)s)) "
        f"ORDER BY boulder_id ASC LIMIT %(limit)s OFFSET %(offset)s;"
    )
    return sql, {"xmin": xmin, "ymin": ymin, "xmax": xmax, "ymax": ymax, "srid": srid, "limit": limit, "offset": offset}


def query_boulder_spatial_shapely(
    records: list[dict[str, Any]],
    *,
    bbox: tuple[float, float, float, float] | None = None,
    intersect_polygon_xy: list[tuple[float, float]] | None = None,
    near_point_xy: tuple[float, float] | None = None,
    near_radius_m: float | None = None,
    coord_space: str = "projected_m",
    limit: int = 500,
    offset: int = 0,
) -> dict[str, Any]:
    """Execute region-local metric or lunar lon/lat spatial filtering using Shapely as reference."""
    query_poly = box(float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3])) if bbox is not None else None
    inter_poly = Polygon(intersect_polygon_xy) if intersect_polygon_xy is not None else None

    matched: list[tuple[float, dict[str, Any]]] = []
    for rec in records:
        if coord_space == "projected_m":
            ring = rec.get("polygon_projected_m")
            centroid = rec.get("projected_centroid_m")
        elif coord_space == "lunar_lonlat":
            ring = rec.get("polygon_lunar_lon_lat_deg")
            centroid = rec.get("lunar_lon_lat_deg")
        else:
            ring = rec.get("polygon_px")
            centroid = rec.get("pixel_centroid")

        if not ring or len(ring) < 3:
            continue
        geom = Polygon([(float(p[0]), float(p[1])) for p in ring])
        if not geom.is_valid:
            geom = geom.buffer(0)

        if query_poly is not None and not geom.intersects(query_poly):
            continue
        if inter_poly is not None and not geom.intersects(inter_poly):
            continue

        dist_val = 0.0
        if near_point_xy is not None and near_radius_m is not None:
            if coord_space == "lunar_lonlat":
                # Convert angular offset to local spherical arc metres using verified Moon radius 1,737,400 m
                if not centroid:
                    continue
                lon0, lat0 = math.radians(float(near_point_xy[0])), math.radians(float(near_point_xy[1]))
                lon1, lat1 = math.radians(float(centroid[0])), math.radians(float(centroid[1]))
                dlat = lat1 - lat0
                dlon = (lon1 - lon0) * math.cos(0.5 * (lat0 + lat1))
                dist_val = LOCKED_LUNAR_RADIUS_M * math.hypot(dlon, dlat)
            else:
                pt = Point(float(near_point_xy[0]), float(near_point_xy[1]))
                dist_val = float(geom.distance(pt))
            if dist_val > float(near_radius_m):
                continue

        matched.append((dist_val, rec))

    if near_point_xy is not None:
        matched.sort(key=lambda item: (item[0], str(item[1].get("boulder_id"))))
    total = len(matched)
    page = [m[1] for m in matched[offset : offset + limit]]
    return {
        "total_matched": total,
        "limit": limit,
        "offset": offset,
        "coord_space": coord_space,
        "lunar_radius_m": LOCKED_LUNAR_RADIUS_M,
        "records": page,
    }
