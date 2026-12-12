"""Exact Stage 03B polygonal & metric boulder geometry with rotating calipers.

Handles:
- Pixel-space and local AEQD true-surface metric polygon geometry.
- Full 6-parameter affine rotation, reflection, shear, and non-square GSD.
- Exact Convex Hull Rotating Calipers for `feret_min` and `feret_max`.
- Rotated minimum bounding rectangle (`major_axis`, `minor_axis`, `aspect_ratio`).
- Self-intersection validation / deterministic repair and boundary-clipping flags.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Sequence

import numpy as np
from shapely.geometry import GeometryCollection, MultiPolygon, Polygon
from shapely.validation import make_valid

from ml.inference.measurement import PROVISIONAL_MIN_DETECTABLE_PX
from science.geospatial.coordinates import (
    AffineTransform2D,
    transform_pixel_ring_to_local_metric,
)
from science.geospatial.crs import LunarCRSDefinition, LunarLocalAEQD


@dataclass(frozen=True)
class PolygonMeasurements:
    """Comprehensive pixel and physical-metre measurements for a boulder polygon."""

    polygon_px: list[list[float]]
    pixel_centroid: list[float]
    bbox_px: list[float]
    bbox_max_dim_px: float
    pixel_area: float
    pixel_perimeter: float
    feret_max_px: float
    feret_min_px: float
    equivalent_diameter_px: float
    major_axis_px: float
    minor_axis_px: float
    aspect_ratio: float
    projected_centroid_m: list[float] | None
    lunar_lon_lat_deg: list[float] | None
    polygon_projected_m: list[list[float]] | None
    polygon_lunar_lon_lat_deg: list[list[float]] | None
    area_m2: float | None
    perimeter_m: float | None
    feret_max_m: float | None
    feret_min_m: float | None
    equivalent_diameter_m: float | None
    major_axis_m: float | None
    minor_axis_m: float | None
    geometry_valid_raw: bool
    geometry_repaired: bool
    boundary_clipped: bool


def _coerce_polygon_from_geom(geom: Any) -> Polygon:
    if isinstance(geom, Polygon):
        return geom
    if isinstance(geom, (MultiPolygon, GeometryCollection)):
        polys = [g for g in geom.geoms if isinstance(g, Polygon) and g.area > 0]
        if polys:
            return max(polys, key=lambda p: p.area)
    raise ValueError(f"Cannot extract valid non-empty Polygon from geometry of type {type(geom).__name__}")


def repair_polygon(coords: Sequence[Sequence[float]]) -> tuple[Polygon, bool, bool]:
    """Validate polygon geometry and repair self-intersections if needed.

    Returns `(valid_polygon, raw_was_valid, was_repaired)`.
    """
    pts = [(float(p[0]), float(p[1])) for p in coords]
    if len(pts) < 3:
        raise ValueError(f"Polygon requires >= 3 vertices; got {len(pts)}")
    poly = Polygon(pts)
    raw_valid = bool(poly.is_valid and not poly.is_empty and poly.area > 0)
    if raw_valid:
        return poly, True, False

    repaired = make_valid(poly)
    try:
        clean = _coerce_polygon_from_geom(repaired)
    except ValueError:
        clean = _coerce_polygon_from_geom(poly.buffer(0))
    if not clean.is_valid or clean.is_empty or clean.area <= 0:
        raise ValueError("Polygon geometry remained empty/invalid after repair.")
    return clean, False, True


def compute_feret_diameters(points: Sequence[tuple[float, float]]) -> tuple[float, float]:
    """Compute exact `(feret_min, feret_max)` across convex hull vertices."""
    if len(points) < 2:
        return 0.0, 0.0
    hull_geom = Polygon(points).convex_hull
    if hull_geom.geom_type == "Point":
        return 0.0, 0.0
    if hull_geom.geom_type == "LineString":
        coords = list(hull_geom.coords)
        length = math.hypot(coords[-1][0] - coords[0][0], coords[-1][1] - coords[0][1])
        return 0.0, float(length)

    hull = np.asarray(hull_geom.exterior.coords[:-1], dtype=np.float64)
    n = len(hull)
    if n < 3:
        return 0.0, 0.0

    # Max Feret: exact maximum pairwise Euclidean distance among convex hull vertices
    diff = hull[:, None, :] - hull[None, :, :]
    sq_dists = np.sum(diff * diff, axis=-1)
    feret_max = float(math.sqrt(float(np.max(sq_dists))))

    # Min Feret: minimum width perpendicular to each convex hull edge (rotating calipers theorem)
    edges = np.roll(hull, -1, axis=0) - hull
    lengths = np.hypot(edges[:, 0], edges[:, 1])
    min_width = float("inf")
    for idx in range(n):
        L = float(lengths[idx])
        if L <= 1e-12:
            continue
        nx = -edges[idx, 1] / L
        ny = edges[idx, 0] / L
        proj = hull[:, 0] * nx + hull[:, 1] * ny
        width = float(np.max(proj) - np.min(proj))
        if width < min_width:
            min_width = width
    if not math.isfinite(min_width):
        min_width = 0.0
    return min_width, feret_max


def _rotated_rect_axes(poly: Polygon) -> tuple[float, float]:
    """Return `(major_axis, minor_axis)` from minimum rotated bounding rectangle."""
    rect = poly.minimum_rotated_rectangle
    if rect.geom_type != "Polygon":
        minx, miny, maxx, maxy = poly.bounds
        s1 = maxx - minx
        s2 = maxy - miny
        return max(s1, s2), min(s1, s2)
    coords = list(rect.exterior.coords)
    if len(coords) < 4:
        return 0.0, 0.0
    e1 = math.hypot(coords[1][0] - coords[0][0], coords[1][1] - coords[0][1])
    e2 = math.hypot(coords[2][0] - coords[1][0], coords[2][1] - coords[1][1])
    return max(e1, e2), min(e1, e2)


def compute_polygon_measurements(
    polygon_px: Sequence[Sequence[float]],
    *,
    image_width: int,
    image_height: int,
    transform: AffineTransform2D | None = None,
    crs: LunarCRSDefinition | None = None,
    local_aeqd: LunarLocalAEQD | None = None,
    assumed_gsd_m_per_px: float | None = None,
    edge_clip_tol_px: float = 0.5,
) -> PolygonMeasurements:
    """Compute exact Stage 03B pixel and lunar-metric boulder geometry."""
    poly_px, raw_valid, repaired = repair_polygon(polygon_px)
    px_ring = [[float(x), float(y)] for x, y in list(poly_px.exterior.coords)[:-1]]

    minx, miny, maxx, maxy = poly_px.bounds
    bbox_w = maxx - minx
    bbox_h = maxy - miny
    bbox_max = max(bbox_w, bbox_h)
    boundary_clipped = (
        minx <= edge_clip_tol_px
        or miny <= edge_clip_tol_px
        or maxx >= (image_width - edge_clip_tol_px)
        or maxy >= (image_height - edge_clip_tol_px)
    )

    px_area = float(poly_px.area)
    px_perim = float(poly_px.length)
    px_cent = poly_px.centroid
    feret_min_px, feret_max_px = compute_feret_diameters(list(poly_px.exterior.coords)[:-1])
    major_px, minor_px = _rotated_rect_axes(poly_px)
    eq_diam_px = 2.0 * math.sqrt(px_area / math.pi) if px_area > 0 else 0.0
    aspect_px = (major_px / minor_px) if minor_px > 1e-9 else None

    metric_possible = (transform is not None and crs is not None) or (
        assumed_gsd_m_per_px is not None and math.isfinite(assumed_gsd_m_per_px) and assumed_gsd_m_per_px > 0
    )

    proj_cent_m: list[float] | None = None
    lonlat_cent: list[float] | None = None
    poly_proj_m: list[list[float]] | None = None
    poly_lonlat: list[list[float]] | None = None
    area_m2: float | None = None
    perim_m: float | None = None
    feret_max_m: float | None = None
    feret_min_m: float | None = None
    eq_diam_m: float | None = None
    major_m: float | None = None
    minor_m: float | None = None
    aspect_m: float | None = aspect_px

    if metric_possible:
        metric_ring, used_aeqd, raw_proj_ring, raw_lonlat_ring = transform_pixel_ring_to_local_metric(
            px_ring,
            transform=transform,
            crs=crs,
            local_aeqd=local_aeqd,
            assumed_gsd_m_per_px=assumed_gsd_m_per_px,
        )
        poly_m = Polygon(metric_ring)
        if not poly_m.is_valid:
            poly_m = _coerce_polygon_from_geom(make_valid(poly_m))
        area_m2 = float(poly_m.area)
        perim_m = float(poly_m.length)
        feret_min_m, feret_max_m = compute_feret_diameters(metric_ring)
        major_m, minor_m = _rotated_rect_axes(poly_m)
        eq_diam_m = 2.0 * math.sqrt(area_m2 / math.pi) if area_m2 > 0 else 0.0
        if minor_m > 1e-9:
            aspect_m = major_m / minor_m

        if transform is not None and crs is not None:
            from science.geospatial.crs import build_projection

            proj = build_projection(crs)
            cx_m, cy_m = transform.forward(float(px_cent.x), float(px_cent.y), offset="corner")
            clon, clat = proj.xy_to_lonlat(cx_m, cy_m)
            proj_cent_m = [round(cx_m, 6), round(cy_m, 6)]
            lonlat_cent = [round(clon, 8), round(clat, 8)]
            if raw_proj_ring is not None:
                poly_proj_m = [[round(x, 6), round(y, 6)] for x, y in raw_proj_ring]
            if raw_lonlat_ring is not None:
                poly_lonlat = [[round(lon, 8), round(lat, 8)] for lon, lat in raw_lonlat_ring]

    return PolygonMeasurements(
        polygon_px=[[round(x, 3), round(y, 3)] for x, y in px_ring],
        pixel_centroid=[round(float(px_cent.x), 4), round(float(px_cent.y), 4)],
        bbox_px=[round(minx, 3), round(miny, 3), round(maxx, 3), round(maxy, 3)],
        bbox_max_dim_px=round(bbox_max, 4),
        pixel_area=round(px_area, 4),
        pixel_perimeter=round(px_perim, 4),
        feret_max_px=round(feret_max_px, 4),
        feret_min_px=round(feret_min_px, 4),
        equivalent_diameter_px=round(eq_diam_px, 4),
        major_axis_px=round(major_px, 4),
        minor_axis_px=round(minor_px, 4),
        aspect_ratio=round(aspect_m, 4) if aspect_m is not None else 1.0,
        projected_centroid_m=proj_cent_m,
        lunar_lon_lat_deg=lonlat_cent,
        polygon_projected_m=poly_proj_m,
        polygon_lunar_lon_lat_deg=poly_lonlat,
        area_m2=round(area_m2, 6) if area_m2 is not None else None,
        perimeter_m=round(perim_m, 4) if perim_m is not None else None,
        feret_max_m=round(feret_max_m, 4) if feret_max_m is not None else None,
        feret_min_m=round(feret_min_m, 4) if feret_min_m is not None else None,
        equivalent_diameter_m=round(eq_diam_m, 4) if eq_diam_m is not None else None,
        major_axis_m=round(major_m, 4) if major_m is not None else None,
        minor_axis_m=round(minor_m, 4) if minor_m is not None else None,
        geometry_valid_raw=raw_valid,
        geometry_repaired=repaired,
        boundary_clipped=boundary_clipped,
    )


def default_detectability_note(gsd_m_per_px: float | None, max_dim_px: float) -> str:
    """Explicit physical detectability floor message avoiding unverified safety guarantees."""
    if gsd_m_per_px is None or gsd_m_per_px <= 0:
        return "Missing GSD metadata: image-local pixel units only; physical detectability floor undetermined."
    floor_m = PROVISIONAL_MIN_DETECTABLE_PX * float(gsd_m_per_px)
    if max_dim_px < PROVISIONAL_MIN_DETECTABLE_PX:
        return (
            f"BELOW_5PX_PROVISIONAL_FLOOR ({max_dim_px:.2f} px < {PROVISIONAL_MIN_DETECTABLE_PX:.0f} px = "
            f"{floor_m:.2f} m at {gsd_m_per_px:.2f} m/px): high false-positive/missed-boulder uncertainty."
        )
    return (
        f"Above provisional {PROVISIONAL_MIN_DETECTABLE_PX:.0f} px ({floor_m:.2f} m at {gsd_m_per_px:.2f} m/px) "
        "detectability floor; sub-floor boulders remain unresolvable."
    )
