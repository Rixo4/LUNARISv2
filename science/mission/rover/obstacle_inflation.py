"""Rover circular-envelope obstacle inflation & exact STRtree index (Task 16)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
from shapely.geometry import Polygon
from shapely.strtree import STRtree

from science.hazards.clearance import _rasterize_polygons_to_grid
from science.mission.evidence import MissionEvidenceBundle
from science.mission.profiles import RoverProfile


@dataclass(frozen=True)
class InflatedObstacleField:
    """Exact inflated Shapely obstacle polygons plus grid-aligned rasterization."""

    inflation_radius_m: float
    inflated_polys_m: tuple[Polygon, ...]
    inflated_tree: STRtree | None
    inflated_mask: np.ndarray  # bool (H, W)
    distance_to_inflated_m: np.ndarray  # float32 (H, W)
    approximation_note: str = (
        "Conservative circumscribed circular rover envelope (unconstrained yaw): "
        "r_eff = 0.5 * hypot(rover_width, rover_length) + horizontal_clearance_m."
    )


def build_inflated_obstacles(
    profile: RoverProfile,
    evidence: MissionEvidenceBundle,
) -> InflatedObstacleField:
    """Inflate mapped obstacle polygons symmetrically by `(width/2) + clearance`."""
    from scipy.ndimage import distance_transform_edt

    r_eff = profile.effective_inflation_radius_m
    inflated: list[Polygon] = []
    for p in evidence.mapped_obstacle_polys_m:
        bp = p.buffer(r_eff, quad_segs=12) if r_eff > 0 else p
        if not bp.is_empty:
            inflated.append(bp)

    mask = _rasterize_polygons_to_grid(inflated, evidence.grid) & evidence.observed_mask
    # Expand discrete raster conservatively by cells whose centers intersect inflated polygons near boundary
    if inflated:
        tree = STRtree(inflated)
        # Also mark cell blocked if grid cell center lies inside exact inflated polygon (even if sliver missed PIL draw)
        from shapely.geometry import Point

        for idx, poly in enumerate(inflated):
            minx, miny, maxx, maxy = poly.bounds
            c0, r0 = evidence.grid.transform.inverse(minx, maxy, offset="corner")
            c1, r1 = evidence.grid.transform.inverse(maxx, miny, offset="corner")
            cs = max(0, min(int(np.floor(c0)), int(np.floor(c1))))
            ce = min(evidence.grid.width - 1, max(int(np.ceil(c0)), int(np.ceil(c1))))
            rs = max(0, min(int(np.floor(r0)), int(np.floor(r1))))
            re_ = min(evidence.grid.height - 1, max(int(np.ceil(r0)), int(np.ceil(r1))))
            for rr in range(rs, re_ + 1):
                for cc in range(cs, ce + 1):
                    if mask[rr, cc]:
                        continue
                    xm, ym = evidence.grid.transform.forward(cc + 0.5, rr + 0.5)
                    if poly.covers(Point(xm, ym)):
                        mask[rr, cc] = True
    else:
        tree = None

    if np.any(mask):
        dist = distance_transform_edt(
            ~mask, sampling=(abs(evidence.grid.cell_size_y_m), abs(evidence.grid.cell_size_x_m))
        ).astype(np.float32)
    else:
        dist = np.full((evidence.grid.height, evidence.grid.width), 1e6, dtype=np.float32)

    return InflatedObstacleField(
        inflation_radius_m=float(r_eff),
        inflated_polys_m=tuple(inflated),
        inflated_tree=tree,
        inflated_mask=mask,
        distance_to_inflated_m=dist,
    )
