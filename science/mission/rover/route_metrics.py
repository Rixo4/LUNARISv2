"""Rover elevation profile, obstacle clearance & route statistics (Task 20)."""
from __future__ import annotations

import math
from typing import Any, Sequence

import numpy as np
from shapely.geometry import LineString

from science.mission.evidence import MissionEvidenceBundle


def compute_route_metrics_and_profile(
    waypoints_xy: Sequence[tuple[float, float]],
    evidence: MissionEvidenceBundle,
) -> dict[str, Any]:
    """Compute route length, exact obstacle clearance, DEM slope/roughness, and elevation profile (preserving NaN)."""
    if len(waypoints_xy) < 2:
        return {
            "route_length_m": 0.0,
            "min_mapped_obstacle_clearance_m": None,
            "slope_mean_deg": None,
            "slope_max_deg": None,
            "roughness_max_m": None,
            "unknown_exposure_fraction": 0.0,
            "observed_coverage_fraction": 1.0,
            "elevation_profile_m": [],
        }

    line = LineString(list(waypoints_xy))
    total_len = float(line.length)

    min_clear: float | None = None
    if evidence.obstacle_tree is not None and evidence.mapped_obstacle_polys_m:
        d_min = min(float(line.distance(p)) for p in evidence.mapped_obstacle_polys_m)
        min_clear = round(d_min, 4)

    n_pts = max(len(waypoints_xy), int(math.ceil(total_len / max(0.5, evidence.grid.cell_size_x_m))) + 1)
    slopes: list[float] = []
    roughs: list[float] = []
    unk_hits = 0
    obs_hits = 0
    for i in range(n_pts):
        pt = line.interpolate(total_len * (i / float(max(1, n_pts - 1))))
        cell = evidence.grid.projected_to_cell(float(pt.x), float(pt.y))
        if cell is None:
            continue
        c, r = cell
        if evidence.observed_mask[r, c]:
            obs_hits += 1
        if evidence.unknown_evidence_mask[r, c]:
            unk_hits += 1
        if evidence.terrain_available and evidence.terrain_valid_mask[r, c]:
            s = float(evidence.slope_deg[r, c])
            rg = float(evidence.roughness_m[r, c])
            if math.isfinite(s):
                slopes.append(s)
            if math.isfinite(rg):
                roughs.append(rg)

    elev_profile: list[float | None] = []
    for x, y in waypoints_xy:
        cell = evidence.grid.projected_to_cell(x, y)
        if cell is not None and evidence.terrain_available and evidence.terrain_valid_mask[cell[1], cell[0]]:
            e = float(evidence.elevation_m[cell[1], cell[0]])
            elev_profile.append(round(e, 3) if math.isfinite(e) else None)
        else:
            elev_profile.append(None)

    return {
        "route_length_m": round(total_len, 4),
        "min_mapped_obstacle_clearance_m": min_clear,
        "slope_mean_deg": round(float(np.mean(slopes)), 3) if slopes else None,
        "slope_max_deg": round(max(slopes), 3) if slopes else None,
        "roughness_max_m": round(max(roughs), 3) if roughs else None,
        "unknown_exposure_fraction": round(unk_hits / float(max(1, n_pts)), 4),
        "observed_coverage_fraction": round(obs_hits / float(max(1, n_pts)), 4),
        "elevation_profile_m": elev_profile,
    }
