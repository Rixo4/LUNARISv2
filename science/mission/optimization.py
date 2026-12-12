"""Deterministic coarse-to-fine landing pose optimization & exact refinement (Task 10)."""
from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Any

import numpy as np

from science.mission.candidate_generation import (
    CandidateSearchConfig,
    CoarseCandidateGridResult,
    generate_coarse_candidates,
)
from science.mission.contracts import CandidateConstraintEvaluation
from science.mission.evidence import MissionEvidenceBundle
from science.mission.footprint import evaluate_footprint_constraints
from science.mission.profiles import SpacecraftProfile
from science.mission.ranking import candidate_sort_key


@dataclass(frozen=True)
class OptimizationRunStats:
    """Telemetry separating heuristic coarse-to-fine runtime from exhaustive bounds."""

    search_strategy: str
    coarse_centers_generated: int
    coarse_centers_survived: int
    coarse_orientations_count: int
    exact_checks_coarse: int
    exact_checks_refinement: int
    total_exact_checks: int
    feasible_evaluations_count: int
    coarse_runtime_ms: float
    refinement_runtime_ms: float
    total_runtime_ms: float
    coarse_rejection_breakdown: dict[str, int]
    is_exhaustive_global_optimum: bool = False


def run_coarse_to_fine_landing_optimization(
    profile: SpacecraftProfile,
    evidence: MissionEvidenceBundle,
    search_cfg: CandidateSearchConfig,
    *,
    cancel_token: Any | None = None,
) -> tuple[list[CandidateConstraintEvaluation], OptimizationRunStats]:
    """Run bounded deterministic coarse screening -> exact Shapely evaluation -> local refinement."""
    t0 = time.perf_counter()
    coarse: CoarseCandidateGridResult = generate_coarse_candidates(profile, evidence, search_cfg)

    # Order coarse survivors by descending raster clearance to obstacles, observed-region border,
    # and (when unknown terrain is constrained) unknown boundaries.
    check_unknown = profile.max_unknown_exposure_fraction < 1.0
    dist_edge_grid = evidence.distance_to_observed_edge_m

    def _center_priority(xy: tuple[float, float]) -> float:
        cell = evidence.grid.projected_to_cell(xy[0], xy[1])
        if cell is None:
            return -1.0
        col, row = cell
        d_obs = float(evidence.distance_to_obstacle_m[row, col])
        d_edge = float(dist_edge_grid[row, col]) if dist_edge_grid is not None else d_obs
        best = min(d_obs, d_edge)
        if check_unknown:
            d_unk = float(evidence.distance_to_unknown_m[row, col])
            best = min(best, d_unk)
        return best

    prioritized_centers = sorted(coarse.surviving_xy_m, key=_center_priority, reverse=True)
    # Respect coarse cap proportionally across centers, sampling spatially distinct basins first
    # so the search covers the entire valid image rather than clustering in a single pocket.
    max_centers_for_coarse = max(1, search_cfg.max_coarse_orient_candidates // max(1, len(coarse.orientations_deg)))
    if len(prioritized_centers) <= max_centers_for_coarse:
        eval_centers = prioritized_centers
    else:
        basin_sep2 = (max(search_cfg.min_separation_m, profile.body_length_m * 1.5)) ** 2
        coords = np.asarray(prioritized_centers, dtype=np.float64)
        n_pts = coords.shape[0]
        min_d2 = np.full(n_pts, np.inf, dtype=np.float64)
        selected_idx: list[int] = []
        selected_set: set[int] = set()
        for idx in range(n_pts):
            if min_d2[idx] >= basin_sep2:
                selected_idx.append(idx)
                selected_set.add(idx)
                if len(selected_idx) >= max_centers_for_coarse:
                    break
                dx = coords[:, 0] - coords[idx, 0]
                dy = coords[:, 1] - coords[idx, 1]
                np.minimum(min_d2, dx * dx + dy * dy, out=min_d2)
        if len(selected_idx) < max_centers_for_coarse:
            for idx in range(n_pts):
                if idx not in selected_set:
                    selected_idx.append(idx)
                    if len(selected_idx) >= max_centers_for_coarse:
                        break
        eval_centers = [prioritized_centers[i] for i in selected_idx]

    t_coarse_end = time.perf_counter()
    coarse_evals: list[CandidateConstraintEvaluation] = []
    exact_coarse = 0

    for idx_c, (xm, ym) in enumerate(eval_centers):
        if cancel_token is not None and (idx_c % 25 == 0):
            cancel_token.check()
        for th in coarse.orientations_deg:
            if exact_coarse >= search_cfg.max_exact_checks:
                break
            ev = evaluate_footprint_constraints(profile, evidence, xm, ym, th)
            coarse_evals.append(ev)
            exact_coarse += 1
        if exact_coarse >= search_cfg.max_exact_checks:
            break

    # Pick distinct promising seeds (prefer feasible, else lowest violation / best clearance) for local refinement
    ordered_coarse = sorted(coarse_evals, key=candidate_sort_key)
    refinement_seeds: list[CandidateConstraintEvaluation] = []
    seed_sep2 = (0.5 * max(search_cfg.min_separation_m, profile.body_length_m)) ** 2
    for ev in ordered_coarse:
        if len(refinement_seeds) >= max(search_cfg.top_k * 3, 12):
            break
        if any(((ev.x_m - s.x_m) ** 2 + (ev.y_m - s.y_m) ** 2) < seed_sep2 for s in refinement_seeds):
            continue
        refinement_seeds.append(ev)

    t_ref0 = time.perf_counter()
    refined_evals: list[CandidateConstraintEvaluation] = []
    seen_keys: set[tuple[float, float, float]] = {(e.x_m, e.y_m, e.theta_deg) for e in coarse_evals}
    exact_ref = 0

    dp = float(search_cfg.refinement_position_step_m)
    da = float(search_cfg.refinement_orientation_step_deg)
    pos_offsets = (-dp, 0.0, dp)
    ang_offsets = (0.0,) if len(coarse.orientations_deg) == 1 else (-da, 0.0, da)

    for seed in refinement_seeds:
        if cancel_token is not None:
            cancel_token.check()
        for dx in pos_offsets:
            for dy in pos_offsets:
                for dth in ang_offsets:
                    if exact_coarse + exact_ref >= search_cfg.max_exact_checks:
                        break
                    nx = round(seed.x_m + dx, 4)
                    ny = round(seed.y_m + dy, 4)
                    nth = round((seed.theta_deg + dth) % 360.0, 3)
                    k = (nx, ny, nth)
                    if k in seen_keys:
                        continue
                    seen_keys.add(k)
                    ev = evaluate_footprint_constraints(profile, evidence, nx, ny, nth)
                    refined_evals.append(ev)
                    exact_ref += 1

    all_evals = coarse_evals + refined_evals
    feasible_cnt = sum(1 for e in all_evals if e.feasible)
    t_end = time.perf_counter()

    stats = OptimizationRunStats(
        search_strategy="coarse_edt_screening_to_exact_shapely_refinement",
        coarse_centers_generated=coarse.centers_generated,
        coarse_centers_survived=len(coarse.surviving_xy_m),
        coarse_orientations_count=len(coarse.orientations_deg),
        exact_checks_coarse=exact_coarse,
        exact_checks_refinement=exact_ref,
        total_exact_checks=exact_coarse + exact_ref,
        feasible_evaluations_count=feasible_cnt,
        coarse_runtime_ms=round((t_coarse_end - t0) * 1000.0, 3),
        refinement_runtime_ms=round((t_end - t_ref0) * 1000.0, 3),
        total_runtime_ms=round((t_end - t0) * 1000.0, 3),
        coarse_rejection_breakdown=coarse.rejection_breakdown,
        is_exhaustive_global_optimum=False,
    )
    return all_evals, stats
