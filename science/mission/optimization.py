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

    # Order coarse survivors by descending raster clearance using vectorized NumPy indexing.
    check_unknown = profile.max_unknown_exposure_fraction < 1.0
    dist_edge_grid = evidence.distance_to_observed_edge_m
    if coarse.surviving_xy_m:
        coords_all = np.asarray(coarse.surviving_xy_m, dtype=np.float64)
        tr = evidence.grid.transform
        det = tr.determinant
        dx_all = coords_all[:, 0] - tr.c
        dy_all = coords_all[:, 1] - tr.f
        cols_f = (tr.e * dx_all - tr.b * dy_all) / det
        rows_f = (-tr.d * dx_all + tr.a * dy_all) / det
        cols_i = np.floor(cols_f).astype(np.int64)
        rows_i = np.floor(rows_f).astype(np.int64)
        n_rows, n_cols = evidence.distance_to_obstacle_m.shape
        in_bounds = (
            (cols_i >= 0)
            & (cols_i < n_cols)
            & (rows_i >= 0)
            & (rows_i < n_rows)
        )
        priorities = np.full(coords_all.shape[0], -1.0, dtype=np.float64)
        if np.any(in_bounds):
            rc = rows_i[in_bounds]
            cc = cols_i[in_bounds]
            best = evidence.distance_to_obstacle_m[rc, cc].astype(np.float64, copy=True)
            if dist_edge_grid is not None:
                np.minimum(best, dist_edge_grid[rc, cc], out=best)
            if check_unknown:
                np.minimum(best, evidence.distance_to_unknown_m[rc, cc], out=best)
            priorities[in_bounds] = best
        order_idx = np.argsort(-priorities, kind="mergesort")
        prioritized_centers = [coarse.surviving_xy_m[int(i)] for i in order_idx]
    else:
        prioritized_centers = []

    # Collapse rotationally symmetric orientations (exact for symmetric footprints).
    orientations_to_check = coarse.orientations_deg
    if len(orientations_to_check) > 1:
        is_square_sym = (
            abs(profile.body_width_m - profile.body_length_m) < 1e-6
            and profile.body_shape in ("rectangle", "circle")
            and len(profile.landing_feet) in (0, 4)
        )
        if is_square_sym and all(
            abs(abs(f.offset_x_m) - abs(f.offset_y_m)) < 1e-6 for f in profile.landing_feet
        ):
            orientations_to_check = tuple(a for a in orientations_to_check if a < 90.0) or orientations_to_check
        elif profile.body_shape in ("rectangle", "circle") and len(profile.landing_feet) in (0, 2, 4):
            orientations_to_check = tuple(a for a in orientations_to_check if a < 180.0) or orientations_to_check

    # Respect coarse cap proportionally across centers, sampling spatially distinct basins first
    # so the search covers the entire valid image rather than clustering in a single pocket.
    max_centers_for_coarse = min(
        160,
        max(1, search_cfg.max_coarse_orient_candidates // max(1, len(orientations_to_check))),
    )
    n_rows_grid, n_cols_grid = evidence.distance_to_obstacle_m.shape
    image_span_m = min(
        float(n_cols_grid) * float(evidence.grid.cell_size_x_m),
        float(n_rows_grid) * float(evidence.grid.cell_size_y_m),
    )

    if len(prioritized_centers) <= max_centers_for_coarse:
        eval_centers = prioritized_centers
    else:
        basin_sep_m = max(search_cfg.min_separation_m, image_span_m * 0.06, profile.body_length_m * 2.0)
        basin_sep2 = basin_sep_m ** 2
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
        for th in orientations_to_check:
            if exact_coarse >= search_cfg.max_exact_checks:
                break
            ev = evaluate_footprint_constraints(profile, evidence, xm, ym, th)
            coarse_evals.append(ev)
            exact_coarse += 1
        if exact_coarse >= search_cfg.max_exact_checks:
            break

    # Pick distinct promising seeds across the entire image for local refinement
    ordered_coarse = sorted(coarse_evals, key=candidate_sort_key)
    refinement_seeds: list[CandidateConstraintEvaluation] = []
    seed_sep_m = max(search_cfg.min_separation_m, image_span_m * 0.10, profile.body_length_m * 2.5)
    seed_sep2 = seed_sep_m ** 2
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
