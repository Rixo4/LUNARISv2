"""Exact continuous segment validation & obstacle-safe path smoothing (Task 19)."""
from __future__ import annotations

import math
from typing import Sequence

import numpy as np
from shapely.geometry import LineString

from science.mission.contracts import RoverRouteSegmentCheck
from science.mission.evidence import MissionEvidenceBundle
from science.mission.profiles import RoverProfile
from science.mission.rover.obstacle_inflation import InflatedObstacleField


def validate_single_segment(
    seg_idx: int,
    p0_xy: tuple[float, float],
    p1_xy: tuple[float, float],
    profile: RoverProfile,
    evidence: MissionEvidenceBundle,
    inflated: InflatedObstacleField,
) -> RoverRouteSegmentCheck:
    """Validate continuous line segment against exact inflated obstacles, boundary, unknown, and terrain."""
    line = LineString([p0_xy, p1_xy])
    seg_len = float(line.length)
    reasons: list[str] = []

    # 1. Exact inflated obstacle intersection check (not vertex-only!)
    hits_obs = False
    if inflated.inflated_tree is not None and inflated.inflated_polys_m:
        cand_indices = inflated.inflated_tree.query(line)
        for idx_raw in cand_indices:
            poly = inflated.inflated_polys_m[int(idx_raw)]
            if line.intersects(poly) and not line.touches(poly):
                hits_obs = True
                reasons.append("SEGMENT_OBSTACLE_CROSSING")
                break
            if float(line.distance(poly)) < 1e-6 and float(line.intersection(poly).length) > 1e-6:
                hits_obs = True
                reasons.append("SEGMENT_OBSTACLE_CROSSING")
                break

    # 2. Observed region containment check
    outside_obs = False
    if evidence.observed_region_poly_m.is_empty:
        outside_obs = True
        reasons.append("OUTSIDE_OBSERVED_REGION")
    else:
        covered_len = float(line.intersection(evidence.observed_region_poly_m).length)
        if seg_len > 1e-6 and covered_len < seg_len - 1e-3:
            outside_obs = True
            reasons.append("OUTSIDE_OBSERVED_REGION")

    # 3. Unknown region intersection check (STRtree query against pairwise-disjoint boxes)
    hits_unk = False
    if evidence.unknown_tree is not None and evidence.unknown_polys_m and profile.unknown_terrain_policy == "BLOCKED":
        u_hits = evidence.unknown_tree.query(line)
        inter_len = 0.0
        for uidx in u_hits:
            upoly = evidence.unknown_polys_m[int(uidx)]
            if line.intersects(upoly):
                inter_len += float(line.intersection(upoly).length)
                if inter_len > 1e-3:
                    hits_unk = True
                    reasons.append("SEGMENT_UNKNOWN_CROSSING")
                    break

    # 4. Dense terrain sampling along continuous segment (sub-cell resolution)
    n_samples = max(3, int(math.ceil(seg_len / max(0.25, 0.5 * evidence.grid.cell_size_x_m))) + 1)
    slopes: list[float] = []
    roughs: list[float] = []
    miss_cnt = 0
    for i in range(n_samples):
        t = i / float(max(1, n_samples - 1))
        xm = p0_xy[0] + t * (p1_xy[0] - p0_xy[0])
        ym = p0_xy[1] + t * (p1_xy[1] - p0_xy[1])
        cell = evidence.grid.projected_to_cell(xm, ym)
        if cell is None:
            miss_cnt += 1
            continue
        c, r = cell
        if evidence.terrain_available and evidence.terrain_valid_mask[r, c]:
            s = float(evidence.slope_deg[r, c])
            if math.isfinite(s):
                slopes.append(s)
            else:
                miss_cnt += 1
            rg = float(evidence.roughness_m[r, c])
            if math.isfinite(rg):
                roughs.append(rg)
        else:
            miss_cnt += 1

    miss_frac = miss_cnt / float(n_samples)
    max_s = round(max(slopes), 3) if slopes else None
    max_r = round(max(roughs), 3) if roughs else None

    if profile.require_terrain_evidence and miss_frac > 0.0:
        reasons.append("REQUIRED_TERRAIN_UNAVAILABLE")
    if max_s is not None and max_s > profile.max_slope_deg + 1e-9:
        reasons.append("SLOPE_LIMIT_EXCEEDED")
    if profile.max_roughness_m is not None and max_r is not None and max_r > profile.max_roughness_m + 1e-9:
        reasons.append("ROUGHNESS_LIMIT_EXCEEDED")

    return RoverRouteSegmentCheck(
        segment_index=seg_idx,
        start_xy_m=(round(p0_xy[0], 4), round(p0_xy[1], 4)),
        end_xy_m=(round(p1_xy[0], 4), round(p1_xy[1], 4)),
        length_m=round(seg_len, 4),
        intersects_inflated_obstacle=hits_obs,
        intersects_unknown=hits_unk,
        outside_observed_region=outside_obs,
        max_slope_deg=max_s,
        missing_terrain_fraction=round(miss_frac, 4),
        valid=(len(reasons) == 0),
        reason_codes=tuple(sorted(set(reasons))),
    )


def smooth_waypoints_safely(
    waypoints_xy: Sequence[tuple[float, float]],
    profile: RoverProfile,
    evidence: MissionEvidenceBundle,
    inflated: InflatedObstacleField,
) -> list[tuple[float, float]]:
    """String-pulling waypoint reduction ONLY permitting chords that pass exact continuous segment validation."""
    if len(waypoints_xy) <= 2 or not profile.allow_segment_smoothing:
        return list(waypoints_xy)

    smoothed: list[tuple[float, float]] = [waypoints_xy[0]]
    i = 0
    n = len(waypoints_xy)
    while i < n - 1:
        chosen_j = i + 1
        # Greedy farthest-reachable lookahead tested strictly against continuous geometry & terrain constraints
        for j in range(n - 1, i + 1, -1):
            chk = validate_single_segment(0, waypoints_xy[i], waypoints_xy[j], profile, evidence, inflated)
            if chk.valid:
                chosen_j = j
                break
        smoothed.append(waypoints_xy[chosen_j])
        i = chosen_j
    return smoothed


def validate_route_segments(
    waypoints_xy: Sequence[tuple[float, float]],
    profile: RoverProfile,
    evidence: MissionEvidenceBundle,
    inflated: InflatedObstacleField,
) -> tuple[list[RoverRouteSegmentCheck], bool]:
    checks: list[RoverRouteSegmentCheck] = []
    all_ok = True
    for idx in range(max(0, len(waypoints_xy) - 1)):
        chk = validate_single_segment(idx, waypoints_xy[idx], waypoints_xy[idx + 1], profile, evidence, inflated)
        checks.append(chk)
        if not chk.valid:
            all_ok = False
    return checks, all_ok
