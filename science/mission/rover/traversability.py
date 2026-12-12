"""Rover traversability evidence mask enforcing unknown & terrain blocks (Task 16)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from science.mission.evidence import MissionEvidenceBundle
from science.mission.profiles import RoverProfile
from science.mission.rover.obstacle_inflation import InflatedObstacleField

TRAV_CLEAR = 0
TRAV_OUTSIDE_OBSERVED = 1
TRAV_INFLATED_OBSTACLE = 2
TRAV_UNKNOWN_BLOCKED = 3
TRAV_SLOPE_EXCEEDED = 4
TRAV_ROUGHNESS_EXCEEDED = 5
TRAV_TERRAIN_MISSING = 6
TRAV_UNKNOWN_EXPLORATORY = 7

TRAV_CODE_NAMES: dict[int, str] = {
    TRAV_CLEAR: "TRAVERSABLE_MAPPED",
    TRAV_OUTSIDE_OBSERVED: "OUTSIDE_OBSERVED_REGION",
    TRAV_INFLATED_OBSTACLE: "INFLATED_MAPPED_OBSTACLE",
    TRAV_UNKNOWN_BLOCKED: "UNKNOWN_TERRAIN_BLOCKED",
    TRAV_SLOPE_EXCEEDED: "SLOPE_LIMIT_EXCEEDED",
    TRAV_ROUGHNESS_EXCEEDED: "ROUGHNESS_LIMIT_EXCEEDED",
    TRAV_TERRAIN_MISSING: "REQUIRED_TERRAIN_UNAVAILABLE",
    TRAV_UNKNOWN_EXPLORATORY: "UNKNOWN_EXPLORATORY_PENALIZED",
}


@dataclass(frozen=True)
class RoverTraversabilityGrid:
    """Metric rover traversability grid preserving explicit unknown & hard constraints."""

    traversable_mask: np.ndarray  # bool (H, W)
    state_code_grid: np.ndarray  # uint8 (H, W)
    traversable_fraction: float
    blocked_fraction: float
    unknown_blocked_cells: int
    obstacle_blocked_cells: int
    slope_blocked_cells: int


def build_rover_traversability(
    profile: RoverProfile,
    evidence: MissionEvidenceBundle,
    inflated: InflatedObstacleField,
) -> RoverTraversabilityGrid:
    """Construct hard-constraint traversability grid (unknown blocked by default)."""
    h, w = evidence.grid.height, evidence.grid.width
    codes = np.full((h, w), TRAV_CLEAR, dtype=np.uint8)
    trav = np.ones((h, w), dtype=bool)

    outside = ~evidence.observed_mask
    trav[outside] = False
    codes[outside] = TRAV_OUTSIDE_OBSERVED

    obs_blk = inflated.inflated_mask & evidence.observed_mask
    trav[obs_blk] = False
    codes[obs_blk] = TRAV_INFLATED_OBSTACLE

    unk_only = evidence.unknown_evidence_mask & evidence.observed_mask & (~obs_blk)
    if profile.unknown_terrain_policy == "BLOCKED":
        trav[unk_only] = False
        codes[unk_only] = TRAV_UNKNOWN_BLOCKED
    else:
        codes[unk_only] = TRAV_UNKNOWN_EXPLORATORY

    # Hard terrain constraints (missing DEM never treated as 0 slope!)
    if evidence.terrain_available:
        slp_bad = evidence.terrain_valid_mask & (evidence.slope_deg > profile.max_slope_deg + 1e-9)
        trav[slp_bad] = False
        codes[slp_bad & (codes == TRAV_CLEAR)] = TRAV_SLOPE_EXCEEDED

        if profile.max_roughness_m is not None:
            r_valid = np.isfinite(evidence.roughness_m)
            r_bad = r_valid & (evidence.roughness_m > profile.max_roughness_m + 1e-9)
            trav[r_bad] = False
            codes[r_bad & (codes == TRAV_CLEAR)] = TRAV_ROUGHNESS_EXCEEDED

        if profile.require_terrain_evidence:
            t_miss = evidence.observed_mask & (~evidence.terrain_valid_mask)
            trav[t_miss] = False
            codes[t_miss & (codes == TRAV_CLEAR)] = TRAV_TERRAIN_MISSING
    elif profile.require_terrain_evidence:
        trav[:, :] = False
        codes[codes == TRAV_CLEAR] = TRAV_TERRAIN_MISSING

    total = float(max(1, trav.size))
    return RoverTraversabilityGrid(
        traversable_mask=trav,
        state_code_grid=codes,
        traversable_fraction=round(float(trav.sum()) / total, 4),
        blocked_fraction=round(float((~trav).sum()) / total, 4),
        unknown_blocked_cells=int((codes == TRAV_UNKNOWN_BLOCKED).sum()),
        obstacle_blocked_cells=int((codes == TRAV_INFLATED_OBSTACLE).sum()),
        slope_blocked_cells=int((codes == TRAV_SLOPE_EXCEEDED).sum()),
    )
