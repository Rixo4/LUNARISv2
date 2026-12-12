"""Exact spacecraft footprint & landing-foot Shapely geometry engine (Task 08)."""
from __future__ import annotations

import math
from dataclasses import dataclass

from shapely import affinity
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

from science.mission.evidence import MissionEvidenceBundle
from science.mission.profiles import LandingFootSpec, SpacecraftProfile


@dataclass(frozen=True)
class SpacecraftPoseGeometry:
    """Exact rotated and translated Shapely polygons for one pose `(x_m, y_m, theta_deg)`."""

    x_m: float
    y_m: float
    theta_deg: float
    body_polygon_m: Polygon
    foot_polygons_m: tuple[tuple[str, Polygon], ...]
    nominal_union_m: Polygon
    buffered_envelope_m: Polygon


def _local_body_polygon(profile: SpacecraftProfile) -> Polygon:
    if profile.body_shape == "circle":
        # Approximate circular hull tightly (64-segment disk with radius = width / 2)
        return Point(0.0, 0.0).buffer(0.5 * profile.body_width_m, quad_segs=16)
    if profile.body_shape == "polygon" and profile.body_polygon_local_m:
        p = Polygon([(float(x), float(y)) for x, y in profile.body_polygon_local_m])
        if not p.is_valid:
            p = p.buffer(0)
        return p
    hw = 0.5 * profile.body_width_m
    hl = 0.5 * profile.body_length_m
    return box(-hw, -hl, hw, hl)


def _local_foot_polygon(foot: LandingFootSpec) -> Polygon:
    if foot.shape == "circle":
        return Point(foot.offset_x_m, foot.offset_y_m).buffer(foot.radius_m, quad_segs=12)
    hw = 0.5 * foot.width_m
    hl = 0.5 * foot.length_m
    return box(foot.offset_x_m - hw, foot.offset_y_m - hl, foot.offset_x_m + hw, foot.offset_y_m + hl)


def build_spacecraft_geometry(
    profile: SpacecraftProfile,
    x_m: float,
    y_m: float,
    theta_deg: float,
) -> SpacecraftPoseGeometry:
    """Rotate around origin `(0, 0)` by `theta_deg` CCW then translate by `(x_m, y_m)`, preserving dimensions."""
    if not (math.isfinite(x_m) and math.isfinite(y_m) and math.isfinite(theta_deg)):
        raise ValueError(f"Non-finite pose parameters: x={x_m}, y={y_m}, theta={theta_deg}")

    ang = float(theta_deg % 360.0)
    local_body = _local_body_polygon(profile)
    rot_body = affinity.rotate(local_body, ang, origin=(0.0, 0.0), use_radians=False)
    body_world = affinity.translate(rot_body, xoff=x_m, yoff=y_m)

    feet_world: list[tuple[str, Polygon]] = []
    for foot in profile.landing_feet:
        lf = _local_foot_polygon(foot)
        rf = affinity.rotate(lf, ang, origin=(0.0, 0.0), use_radians=False)
        wf = affinity.translate(rf, xoff=x_m, yoff=y_m)
        feet_world.append((foot.foot_id, wf))

    union_geom = unary_union([body_world] + [fp for _, fp in feet_world])
    if profile.horizontal_clearance_margin_m > 0:
        buf_geom = union_geom.buffer(profile.horizontal_clearance_margin_m, quad_segs=12)
    else:
        buf_geom = union_geom

    return SpacecraftPoseGeometry(
        x_m=float(x_m),
        y_m=float(y_m),
        theta_deg=ang,
        body_polygon_m=body_world,
        foot_polygons_m=tuple(feet_world),
        nominal_union_m=union_geom,
        buffered_envelope_m=buf_geom,
    )


def polygon_rings_to_outputs(
    poly: Polygon,
    evidence: MissionEvidenceBundle,
) -> tuple[list[list[float]], list[list[float]], list[list[float]] | None]:
    """Convert Shapely Polygon exterior ring into projected_m, image pixel_px, and optional lunar lon/lat rings."""
    ext = poly.exterior if poly.geom_type == "Polygon" else max(poly.geoms, key=lambda g: g.area).exterior
    proj_pts = [[round(float(x), 4), round(float(y), 4)] for x, y in ext.coords]
    px_pts = [list(round(v, 3) for v in evidence.metric_to_pixel(float(x), float(y))) for x, y in ext.coords]
    lonlat_pts: list[list[float]] | None = None
    if evidence.grid.coordinate_system_mode == "lunar_georeferenced":
        lonlat_pts = []
        for x, y in ext.coords:
            ll = evidence.metric_to_lonlat(float(x), float(y))
            lonlat_pts.append([ll[0], ll[1]] if ll is not None else [0.0, 0.0])
    return proj_pts, px_pts, lonlat_pts
