"""Risk-aware lexicographic ranking & Pareto frontier detection (Task 12)."""
from __future__ import annotations

from typing import Sequence

from science.mission.simulation.contracts import CandidateSimulationRecord

# Practical tolerance so statistically tiny sampling jitter does not flip equivalent candidates
EXPOSURE_RANK_TOL = 1e-3
CLEARANCE_RANK_TOL_M = 0.05


def _quantize(val: float, tol: float) -> int:
    return int(round(val / tol))


def risk_rank_sort_key(rec: CandidateSimulationRecord) -> tuple:
    """Locked lexicographic order: lower P(H ∪ U) -> lower P(H) -> higher clearance -> terrain -> stable ID."""
    nom = rec.nominal_evaluation
    ts = nom.get("terrain_stats") or {}
    cov = float(nom.get("observed_coverage_fraction", 0.0))
    terrain_ok = 0 if ts.get("terrain_available") else 1
    slope_max = float(ts["slope_max_deg"]) if ts.get("slope_max_deg") is not None else 999.0
    p_hu = rec.exposure.p_h_or_u
    p_h = rec.exposure.p_h
    clr_med = rec.exposure.clearance_quantiles.median_m
    return (
        _quantize(p_hu, EXPOSURE_RANK_TOL),
        _quantize(p_h, EXPOSURE_RANK_TOL),
        -_quantize(clr_med, CLEARANCE_RANK_TOL_M),
        terrain_ok,
        round(slope_max, 2),
        -round(cov, 4),
        rec.candidate_id,
    )


def compute_pareto_frontier_ids(records: Sequence[CandidateSimulationRecord]) -> tuple[str, ...]:
    """Identify non-dominated candidates across (min P(H ∪ U), min P(U), max clearance, min slope, max coverage)."""
    if not records:
        return ()

    def _obj(rec: CandidateSimulationRecord) -> tuple[float, float, float, float, float]:
        nom = rec.nominal_evaluation
        ts = nom.get("terrain_stats") or {}
        slope = float(ts["slope_max_deg"]) if ts.get("slope_max_deg") is not None else 999.0
        cov = float(nom.get("observed_coverage_fraction", 0.0))
        return (
            rec.exposure.p_h_or_u,
            rec.exposure.p_u,
            -rec.exposure.clearance_quantiles.median_m,
            slope,
            -cov,
        )

    objs = {r.candidate_id: _obj(r) for r in records}
    frontier: list[str] = []
    for r in records:
        oi = objs[r.candidate_id]
        dominated = False
        for other in records:
            if other.candidate_id == r.candidate_id:
                continue
            oj = objs[other.candidate_id]
            # Strict Pareto dominance (oj <= oi on all objectives and < on at least one)
            if all(a <= b + 1e-9 for a, b in zip(oj, oi)) and any(a < b - 1e-9 for a, b in zip(oj, oi)):
                dominated = True
                break
        if not dominated:
            frontier.append(r.candidate_id)
    return tuple(frontier)


def rank_simulation_candidates(records: Sequence[CandidateSimulationRecord]) -> list[CandidateSimulationRecord]:
    ordered = sorted(records, key=risk_rank_sort_key)
    frontier_set = set(compute_pareto_frontier_ids(ordered))
    ranked: list[CandidateSimulationRecord] = []
    for idx, rec in enumerate(ordered, start=1):
        ranked.append(
            CandidateSimulationRecord(
                **{
                    **rec.__dict__,
                    "risk_rank": idx,
                    "pareto_optimal": rec.candidate_id in frontier_set,
                }
            )
        )
    return ranked
