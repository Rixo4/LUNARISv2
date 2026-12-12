"""Nonnegative metric cost-per-metre surface preserving admissible A* heuristic (Task 17)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from science.mission.evidence import MissionEvidenceBundle
from science.mission.profiles import RoverProfile
from science.mission.rover.obstacle_inflation import InflatedObstacleField
from science.mission.rover.traversability import TRAV_UNKNOWN_EXPLORATORY, RoverTraversabilityGrid


@dataclass(frozen=True)
class RoverCostSurface:
    """Explicit dimensionless multiplier `>= 1.0` per metre (never overriding hard constraints)."""

    cost_per_meter: np.ndarray  # float64 (H, W), inf on blocked cells, >= 1.0 on traversable
    min_traversable_multiplier: float = 1.0


def build_rover_cost_surface(
    profile: RoverProfile,
    evidence: MissionEvidenceBundle,
    inflated: InflatedObstacleField,
    trav: RoverTraversabilityGrid,
) -> RoverCostSurface:
    """Build explicit nonnegative cost multiplier `>= 1.0` per metre of travel."""
    h, w = evidence.grid.height, evidence.grid.width
    mult = np.ones((h, w), dtype=np.float64)

    # Normalized slope penalty [0..slope_penalty_weight * (slope/max_slope)]
    if evidence.terrain_available and profile.slope_penalty_weight > 0:
        valid_s = evidence.terrain_valid_mask & np.isfinite(evidence.slope_deg)
        s_norm = np.zeros((h, w), dtype=np.float64)
        s_norm[valid_s] = np.clip(evidence.slope_deg[valid_s] / max(1e-3, profile.max_slope_deg), 0.0, 1.0)
        mult += float(profile.slope_penalty_weight) * s_norm

    # Normalized local roughness penalty
    if evidence.terrain_available and profile.roughness_penalty_weight > 0 and profile.max_roughness_m:
        valid_r = np.isfinite(evidence.roughness_m)
        r_norm = np.zeros((h, w), dtype=np.float64)
        r_norm[valid_r] = np.clip(evidence.roughness_m[valid_r] / max(1e-3, profile.max_roughness_m), 0.0, 1.0)
        mult += float(profile.roughness_penalty_weight) * r_norm

    # Proximity-to-inflated-obstacle exponential penalty within decay envelope
    if profile.obstacle_proximity_penalty_weight > 0:
        decay = max(0.25, float(profile.obstacle_proximity_decay_m))
        d = np.clip(inflated.distance_to_inflated_m.astype(np.float64), 0.0, decay * 4.0)
        mult += float(profile.obstacle_proximity_penalty_weight) * np.exp(-d / decay)

    # Explicit uncertainty penalty ONLY when caller intentionally selected PENALIZED_EXPLORATORY policy
    if profile.unknown_terrain_policy == "PENALIZED_EXPLORATORY":
        exp_unk = trav.state_code_grid == TRAV_UNKNOWN_EXPLORATORY
        mult[exp_unk] += float(profile.unknown_penalty_weight)

    mult[~trav.traversable_mask] = np.inf
    return RoverCostSurface(cost_per_meter=mult, min_traversable_multiplier=1.0)
