"""Physical shadow length measurement along anti-solar rays on lunar surface (Task 06)."""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from shapely.geometry import LineString, Polygon

from science.geospatial.coordinates import AffineTransform2D
from science.geospatial.crs import LunarCRSDefinition, LunarLocalAEQD, build_projection, lunar_geodesic_distance_m
from science.photometry.shadow_association import BoulderShadowAssociation, SceneShadowAssociationResult
from science.photometry.shadow_detection import CandidateShadowDetectionResult, ShadowCandidateComponent
from science.photometry.solar_geometry import SolarGeometrySpec, shadow_vectors_for_raster
from science.schemas.contracts import BoulderCatalogueRecord


@dataclass(frozen=True)
class ShadowLengthMeasurement:
    """Measured physical shadow geometry linking casting edge to shadow tip."""

    boulder_id: str
    valid: bool
    shadow_length_m: float | None
    shadow_length_px: float | None
    gsd_along_shadow_m_per_px: float | None
    casting_point_px: list[float] | None
    shadow_endpoint_px: list[float] | None
    casting_point_projected_m: list[float] | None
    shadow_endpoint_projected_m: list[float] | None
    rejection_reason: str | None
    flags: tuple[str, ...]


def _segment_along_antisolar(
    boulder_poly: Polygon,
    shadow_poly: Polygon,
    *,
    ux: float,
    uy: float,
    cx: float,
    cy: float,
) -> tuple[float, list[float], list[float]] | None:
    """Intersect core anti-solar rays with `boulder_poly` exit and `shadow_poly` endpoint."""
    px, py = -uy, ux
    # Span across lateral offsets near boulder center
    b_coords = list(boulder_poly.exterior.coords)
    lats = [(x - cx) * px + (y - cy) * py for x, y in b_coords]
    lat_lo, lat_hi = min(lats) * 0.5, max(lats) * 0.5
    samples = np.linspace(lat_lo, lat_hi, 7)

    # Also extend bounds amply in s
    all_coords = b_coords + list(shadow_poly.exterior.coords)
    s_vals = [(x - cx) * ux + (y - cy) * uy for x, y in all_coords]
    s_min, s_max = min(s_vals) - 2.0, max(s_vals) + 2.0

    best_len = -1.0
    best_cast: list[float] | None = None
    best_end: list[float] | None = None

    for w_off in samples:
        ox = cx + w_off * px
        oy = cy + w_off * py
        ray = LineString([
            (ox + s_min * ux, oy + s_min * uy),
            (ox + s_max * ux, oy + s_max * uy),
        ])
        inter_b = ray.intersection(boulder_poly)
        inter_s = ray.intersection(shadow_poly)
        if inter_b.is_empty or inter_s.is_empty:
            continue
        b_pts = _extract_points(inter_b)
        s_pts = _extract_points(inter_s)
        if not b_pts or not s_pts:
            continue
        # Casting exit = furthest point of boulder along anti-solar ray
        b_s = [((x - ox) * ux + (y - oy) * uy, x, y) for x, y in b_pts]
        s_s = [((x - ox) * ux + (y - oy) * uy, x, y) for x, y in s_pts]
        exit_s, bx, by = max(b_s, key=lambda t: t[0])
        tip_s, sx, sy = max(s_s, key=lambda t: t[0])
        length_px = tip_s - exit_s
        if length_px > best_len:
            best_len = length_px
            best_cast = [round(bx, 3), round(by, 3)]
            best_end = [round(sx, 3), round(sy, 3)]

    if best_len <= 0.0 or best_cast is None or best_end is None:
        return None
    return best_len, best_cast, best_end


def _extract_points(geom: Any) -> list[tuple[float, float]]:
    if geom.is_empty:
        return []
    gtype = geom.geom_type
    if gtype == "Point":
        return [(float(geom.x), float(geom.y))]
    if gtype == "LineString":
        return [(float(x), float(y)) for x, y in geom.coords]
    if hasattr(geom, "geoms"):
        pts: list[tuple[float, float]] = []
        for sub in geom.geoms:
            pts.extend(_extract_points(sub))
        return pts
    return []


def measure_associated_shadows(
    records: Sequence[BoulderCatalogueRecord],
    shadow_detection: CandidateShadowDetectionResult,
    association_result: SceneShadowAssociationResult,
    *,
    transform: AffineTransform2D | None,
    crs: LunarCRSDefinition | None,
    assumed_gsd_m_per_px: float | None = None,
    min_valid_shadow_px: float = 2.0,
) -> dict[str, ShadowLengthMeasurement]:
    """Measure horizontal shadow extent in metres using verified transform/CRS along anti-solar rays."""
    measurements: dict[str, ShadowLengthMeasurement] = {}
    solar = association_result.solar_geometry
    comp_map: dict[int, ShadowCandidateComponent] = {
        c.component_id: c for c in shadow_detection.candidates
    }

    if not solar.available or transform is None:
        reason = "SOLAR_GEOMETRY_UNAVAILABLE" if not solar.available else "AFFINE_TRANSFORM_MISSING"
        for rec in records:
            measurements[rec.boulder_id] = ShadowLengthMeasurement(
                boulder_id=rec.boulder_id,
                valid=False,
                shadow_length_m=None,
                shadow_length_px=None,
                gsd_along_shadow_m_per_px=None,
                casting_point_px=None,
                shadow_endpoint_px=None,
                casting_point_projected_m=None,
                shadow_endpoint_projected_m=None,
                rejection_reason=reason,
                flags=(reason,),
            )
        return measurements

    vecs = shadow_vectors_for_raster(solar, transform)
    ux, uy = float(vecs["shadow_unit_pixel_col_row"][0]), float(vecs["shadow_unit_pixel_col_row"][1])
    proj = build_projection(crs) if crs is not None else None

    for rec in records:
        assoc = association_result.associations.get(rec.boulder_id)
        if assoc is None or assoc.status != "DIRECTION_CONSISTENT" or assoc.matched_component_id is None:
            status_tag = assoc.status if assoc else "SHADOW_NOT_FOUND"
            measurements[rec.boulder_id] = ShadowLengthMeasurement(
                boulder_id=rec.boulder_id,
                valid=False,
                shadow_length_m=None,
                shadow_length_px=None,
                gsd_along_shadow_m_per_px=None,
                casting_point_px=None,
                shadow_endpoint_px=None,
                casting_point_projected_m=None,
                shadow_endpoint_projected_m=None,
                rejection_reason=status_tag,
                flags=(status_tag,),
            )
            continue

        cand = comp_map.get(assoc.matched_component_id)
        if cand is None:
            measurements[rec.boulder_id] = ShadowLengthMeasurement(
                boulder_id=rec.boulder_id,
                valid=False,
                shadow_length_m=None,
                shadow_length_px=None,
                gsd_along_shadow_m_per_px=None,
                casting_point_px=None,
                shadow_endpoint_px=None,
                casting_point_projected_m=None,
                shadow_endpoint_projected_m=None,
                rejection_reason="COMPONENT_MISSING",
                flags=("COMPONENT_MISSING",),
            )
            continue

        b_poly = Polygon(rec.polygon_px)
        seg = _segment_along_antisolar(
            b_poly,
            cand.polygon_px,
            ux=ux,
            uy=uy,
            cx=float(rec.pixel_centroid[0]),
            cy=float(rec.pixel_centroid[1]),
        )
        if seg is None:
            measurements[rec.boulder_id] = ShadowLengthMeasurement(
                boulder_id=rec.boulder_id,
                valid=False,
                shadow_length_m=None,
                shadow_length_px=None,
                gsd_along_shadow_m_per_px=None,
                casting_point_px=None,
                shadow_endpoint_px=None,
                casting_point_projected_m=None,
                shadow_endpoint_projected_m=None,
                rejection_reason="NO_VALID_RAY_INTERSECTION",
                flags=("NO_VALID_RAY_INTERSECTION",),
            )
            continue

        length_px, cast_px, end_px = seg
        if length_px < min_valid_shadow_px:
            measurements[rec.boulder_id] = ShadowLengthMeasurement(
                boulder_id=rec.boulder_id,
                valid=False,
                shadow_length_m=None,
                shadow_length_px=round(length_px, 4),
                gsd_along_shadow_m_per_px=None,
                casting_point_px=cast_px,
                shadow_endpoint_px=end_px,
                casting_point_projected_m=None,
                shadow_endpoint_projected_m=None,
                rejection_reason="SUBPIXEL_OR_TOO_SHORT_SHADOW",
                flags=("SUBPIXEL_SHADOW_LT_MIN_PX",),
            )
            continue

        # Convert casting_point_px and shadow_endpoint_px to lunar spherical geodesic metres!
        cast_xm, cast_ym = transform.forward(cast_px[0], cast_px[1], offset="corner")
        end_xm, end_ym = transform.forward(end_px[0], end_px[1], offset="corner")
        if proj is not None and crs is not None:
            lon1, lat1 = proj.xy_to_lonlat(cast_xm, cast_ym)
            lon2, lat2 = proj.xy_to_lonlat(end_xm, end_ym)
            length_m = lunar_geodesic_distance_m(lat1, lon1, lat2, lon2, radius_m=crs.radius_m)
        else:
            length_m = math.hypot(end_xm - cast_xm, end_ym - cast_ym)
            if assumed_gsd_m_per_px and transform is None:
                length_m = length_px * assumed_gsd_m_per_px

        gsd_along = length_m / length_px if length_px > 0 else None
        measurements[rec.boulder_id] = ShadowLengthMeasurement(
            boulder_id=rec.boulder_id,
            valid=True,
            shadow_length_m=round(length_m, 4),
            shadow_length_px=round(length_px, 4),
            gsd_along_shadow_m_per_px=round(gsd_along, 6) if gsd_along else None,
            casting_point_px=cast_px,
            shadow_endpoint_px=end_px,
            casting_point_projected_m=[round(cast_xm, 6), round(cast_ym, 6)],
            shadow_endpoint_projected_m=[round(end_xm, 6), round(end_ym, 6)],
            rejection_reason=None,
            flags=("CASTING_POINT_APPROXIMATION_DOWNSTREAM_RIM",),
        )

    return measurements
