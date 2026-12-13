"""Deterministic multi-objective ranking & Pareto trade-offs (Task 11)."""
from __future__ import annotations

import math
from typing import Callable, Sequence

from science.mission.contracts import CandidateConstraintEvaluation

EXPOSURE_TOL = 1e-4
CLEARANCE_BAND_M = 0.25
DENSITY_BAND = 0.02


def candidate_sort_key(
    ev: CandidateConstraintEvaluation,
    *,
    local_density_fn: Callable[[float, float], float] | None = None,
) -> tuple:
    """Deterministic ordering after hard constraints (never universal weighted safety %).

    Priority:
    1. Strictly feasible first (`not ev.feasible`)
    2. Lower combined exposure (`mapped + unknown`, quantized to `1e-4` tolerance)
    3. Lower mapped obstacle exposure (`mapped`, quantized)
    4. Higher nominal clearance (`-round(clearance / 0.25)`)
    5. Lower local boulder density (`round(density / 0.02)`) when density map is provided
    6. Lower terrain max slope (when available, else finite sentinel `999.0` below NaN-free numeric slopes)
    7. Lower terrain roughness
    8. Stable deterministic `candidate_id`
    """
    combined_exp = round((ev.mapped_obstacle_exposure_fraction + ev.unknown_exposure_fraction) / EXPOSURE_TOL)
    mapped_exp = round(ev.mapped_obstacle_exposure_fraction / EXPOSURE_TOL)
    clear_band = -round(min(ev.nominal_clearance_m, 9999.0) / CLEARANCE_BAND_M)
    density_band = round(local_density_fn(ev.x_m, ev.y_m) / DENSITY_BAND) if local_density_fn is not None else 0
    slope_val = ev.terrain_stats.slope_max_deg if ev.terrain_stats.slope_max_deg is not None else 999.0
    rough_val = ev.terrain_stats.roughness_max_m if ev.terrain_stats.roughness_max_m is not None else 999.0
    return (
        0 if ev.feasible else 1,
        combined_exp,
        mapped_exp,
        clear_band,
        density_band,
        round(slope_val, 3),
        round(rough_val, 3),
        ev.candidate_id,
    )


def select_spatially_distinct_top_k(
    evaluations: Sequence[CandidateConstraintEvaluation],
    *,
    top_k: int = 5,
    min_separation_m: float = 6.0,
    local_density_fn: Callable[[float, float], float] | None = None,
) -> list[CandidateConstraintEvaluation]:
    """Select up to `top_k` strictly feasible spatially distinct alternatives via spatial NMS."""
    feasible_only = [e for e in evaluations if e.feasible]
    ordered = sorted(feasible_only, key=lambda e: candidate_sort_key(e, local_density_fn=local_density_fn))

    selected: list[CandidateConstraintEvaluation] = []
    min_sep2 = float(min_separation_m) ** 2
    for cand in ordered:
        if any(((cand.x_m - s.x_m) ** 2 + (cand.y_m - s.y_m) ** 2) < min_sep2 for s in selected):
            continue
        selected.append(cand)
        if len(selected) >= top_k:
            break
    return selected


def compute_pareto_flags(evaluations: Sequence[CandidateConstraintEvaluation]) -> set[str]:
    """Identify candidate_ids lying on non-dominated frontier: (low combined exposure, high clearance, low slope)."""
    feas = [e for e in evaluations if e.feasible]
    frontier: set[str] = set()
    for a in feas:
        a_exp = a.mapped_obstacle_exposure_fraction + a.unknown_exposure_fraction
        a_clr = a.nominal_clearance_m
        a_slp = a.terrain_stats.slope_max_deg if a.terrain_stats.slope_max_deg is not None else 0.0
        dominated = False
        for b in feas:
            if b.candidate_id == a.candidate_id:
                continue
            b_exp = b.mapped_obstacle_exposure_fraction + b.unknown_exposure_fraction
            b_clr = b.nominal_clearance_m
            b_slp = b.terrain_stats.slope_max_deg if b.terrain_stats.slope_max_deg is not None else 0.0
            no_worse = (b_exp <= a_exp + 1e-6) and (b_clr >= a_clr - 1e-6) and (b_slp <= a_slp + 1e-6)
            strictly_better = (b_exp < a_exp - 1e-6) or (b_clr > a_clr + 1e-6) or (b_slp < a_slp - 1e-6)
            if no_worse and strictly_better:
                dominated = True
                break
        if not dominated:
            frontier.add(a.candidate_id)
    return frontier
