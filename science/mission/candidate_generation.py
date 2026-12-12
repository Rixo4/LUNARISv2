"""Coarse candidate generation with inscribed-bound EDT screening (Task 05)."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np

from science.mission.evidence import MissionEvidenceBundle
from science.mission.profiles import SpacecraftProfile


@dataclass(frozen=True)
class CandidateSearchConfig:
    """Bounded coarse-to-fine landing search parameters (Task 05 & Task 10)."""

    position_step_m: float = 1.0
    orientation_step_deg: float = 15.0
    refinement_position_step_m: float = 0.5
    refinement_orientation_step_deg: float = 5.0
    top_k: int = 5
    min_separation_m: float = 6.0
    max_coarse_orient_candidates: int = 3500
    max_exact_checks: int = 6000
    roi_bounds_projected_m: tuple[float, float, float, float] | None = None

    def __post_init__(self) -> None:
        if not (0.25 <= self.position_step_m <= 20.0):
            raise ValueError(f"position_step_m must be in [0.25, 20.0]: {self.position_step_m}")
        if not (1.0 <= self.orientation_step_deg <= 90.0):
            raise ValueError(f"orientation_step_deg must be in [1.0, 90.0]: {self.orientation_step_deg}")
        if not (1 <= self.top_k <= 25):
            raise ValueError(f"top_k must be in [1, 25]: {self.top_k}")


def build_candidate_search_config(
    raw: dict[str, Any] | None = None,
    *,
    default_max_exact_checks: int = 2400,
) -> CandidateSearchConfig:
    """Construct `CandidateSearchConfig` defaulting to locked 1.0 m / 15.0 deg starter spacing."""
    s = raw or {}
    return CandidateSearchConfig(
        position_step_m=float(s.get("position_step_m", 1.0)),
        orientation_step_deg=float(s.get("orientation_step_deg", 15.0)),
        refinement_position_step_m=float(s.get("refinement_position_step_m", 0.5)),
        refinement_orientation_step_deg=float(s.get("refinement_orientation_step_deg", 5.0)),
        top_k=int(s.get("top_k", 5)),
        min_separation_m=float(s.get("min_separation_m", 6.0)),
        max_exact_checks=int(s.get("max_exact_checks", default_max_exact_checks)),
    )


@dataclass(frozen=True)
class CoarseCandidateGridResult:
    """Candidate `(x_m, y_m)` centers & exact rejection telemetry from coarse raster screening."""

    surviving_xy_m: list[tuple[float, float]]
    orientations_deg: list[float]
    centers_generated: int
    centers_rejected_coarse: int
    rejection_breakdown: dict[str, int]


def generate_coarse_candidates(
    profile: SpacecraftProfile,
    evidence: MissionEvidenceBundle,
    search_cfg: CandidateSearchConfig,
) -> CoarseCandidateGridResult:
    """Generate candidate grid centers, rejecting strictly via inscribed radius (safe lower bound) + boundary/terrain."""
    grid = evidence.grid
    minx, miny, maxx, maxy = grid.bounds_projected_m
    if search_cfg.roi_bounds_projected_m is not None:
        rminx, rminy, rmaxx, rmaxy = search_cfg.roi_bounds_projected_m
        minx, miny = max(minx, rminx), max(miny, rminy)
        maxx, maxy = min(maxx, rmaxx), min(maxy, rmaxy)

    step = float(search_cfg.position_step_m)
    xs = np.arange(minx + 0.5 * step, maxx - 1e-6, step, dtype=np.float64)
    ys = np.arange(maxy - 0.5 * step, miny + 1e-6, -step, dtype=np.float64)

    # Safe lower-bound inscribed clearance + grid half-diagonal slack so non-circular rotated footprints are NEVER falsely rejected!
    grid_diag_slack = 0.75 * math.hypot(grid.cell_size_x_m, grid.cell_size_y_m)
    effective_margin = profile.horizontal_clearance_margin_m if profile.max_mapped_exposure_fraction == 0.0 else 0.0
    safe_min_obs_dist = max(0.0, profile.nominal_inscribed_radius_m + effective_margin - grid_diag_slack)
    safe_min_edge_dist = max(0.0, profile.nominal_inscribed_radius_m + profile.horizontal_clearance_margin_m - grid_diag_slack)

    # Build angle sweep; circular hulls without asymmetric feet need only 1 orientation unless asymmetric legs exist
    is_rotationally_invariant = (
        profile.body_shape == "circle" and len(profile.landing_feet) == 0
    )
    if is_rotationally_invariant:
        angles = [0.0]
    else:
        n_ang = max(1, int(round(360.0 / search_cfg.orientation_step_deg)))
        angles = [round((i * 360.0) / n_ang, 3) for i in range(n_ang)]

    tx = evidence.grid.transform
    det = tx.determinant
    xx_flat = np.repeat(xs[None, :], ys.size, axis=0).ravel()
    yy_flat = np.repeat(ys[:, None], xs.size, axis=1).ravel()
    generated = int(xx_flat.size)

    dx_t = xx_flat - tx.c
    dy_t = yy_flat - tx.f
    cols = np.floor((tx.e * dx_t - tx.b * dy_t) / det).astype(np.int64)
    rows = np.floor((-tx.d * dx_t + tx.a * dy_t) / det).astype(np.int64)

    in_bounds = (cols >= 0) & (cols < grid.width) & (rows >= 0) & (rows < grid.height)
    obs_ok = np.zeros(generated, dtype=bool)
    obs_ok[in_bounds] = evidence.observed_mask[rows[in_bounds], cols[in_bounds]]
    if evidence.distance_to_observed_edge_m is not None and safe_min_edge_dist > 0.0:
        edge_ok = evidence.distance_to_observed_edge_m[rows[in_bounds], cols[in_bounds]] >= (safe_min_edge_dist - 1e-6)
        obs_ok[in_bounds] &= edge_ok
    n_outside = int(generated - np.count_nonzero(obs_ok))

    unk_bad = np.zeros(generated, dtype=bool)
    if profile.max_unknown_exposure_fraction == 0.0:
        unk_bad[obs_ok] = evidence.unknown_evidence_mask[rows[obs_ok], cols[obs_ok]]
    n_unk = int(np.count_nonzero(unk_bad))

    rem = obs_ok & (~unk_bad)
    obs_bad = np.zeros(generated, dtype=bool)
    obs_bad[rem] = evidence.distance_to_obstacle_m[rows[rem], cols[rem]] < (safe_min_obs_dist - 1e-6)
    n_obs = int(np.count_nonzero(obs_bad))

    rem2 = rem & (~obs_bad)
    slope_bad = np.zeros(generated, dtype=bool)
    if profile.require_terrain_evidence and evidence.terrain_available and np.any(rem2):
        r_idx = rows[rem2]
        c_idx = cols[rem2]
        t_val = evidence.terrain_valid_mask[r_idx, c_idx]
        s_vals = evidence.slope_deg[r_idx, c_idx]
        bad_s = t_val & np.isfinite(s_vals) & (s_vals > (profile.max_slope_deg + 1.5))
        slope_bad[rem2] = bad_s
    n_slope = int(np.count_nonzero(slope_bad))

    surv_mask = rem2 & (~slope_bad)
    survivors = list(zip(xx_flat[surv_mask].tolist(), yy_flat[surv_mask].tolist()))
    rejected = {
        "outside_observed_region": n_outside,
        "inscribed_obstacle_clearance": n_obs,
        "unknown_terrain_center": n_unk,
        "terrain_slope_center": n_slope,
    }

    return CoarseCandidateGridResult(
        surviving_xy_m=survivors,
        orientations_deg=angles,
        centers_generated=generated,
        centers_rejected_coarse=sum(rejected.values()),
        rejection_breakdown=rejected,
    )
