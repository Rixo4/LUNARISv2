"""Deterministic explanation generator & mission abstention narratives (Tasks 07 & 13)."""
from __future__ import annotations

from science.mission.contracts import CandidateConstraintEvaluation, LandingGateAssessment


def format_candidate_explanation(
    ev: CandidateConstraintEvaluation,
    *,
    is_exploratory_mapped_only: bool,
) -> str:
    """Build deterministic explanation strictly from computed metrics and reason codes (no LLM invention)."""
    prefix = (
        "[EXPLORATORY MAPPED-ONLY SCREENING] "
        if is_exploratory_mapped_only
        else "[DETERMINISTIC SCREENING] "
    )
    slope_str = f"{ev.terrain_stats.slope_max_deg:.2f} deg" if ev.terrain_stats.slope_max_deg is not None else "unavailable"
    obs_str = (
        f"nearest mapped obstacle {ev.nearest_obstacle_id} at {ev.nominal_clearance_m:.2f} m nominal clearance"
        if ev.nearest_obstacle_id
        else "no mapped obstacles within search envelope"
    )
    if ev.feasible:
        return (
            f"{prefix}Pose ({ev.x_m:.1f} m, {ev.y_m:.1f} m, {ev.theta_deg:.0f} deg) passed exact 2D footprint, "
            f"landing-foot, coverage ({ev.observed_coverage_fraction*100:.1f}%), and local spatial unknown overlap "
            f"({ev.unknown_exposure_fraction*100:.1f}%) constraints with {obs_str}; max footprint slope {slope_str}. "
            "(Zero local unknown overlap does NOT resolve scene-wide G1/height limitations.)"
        )
    return (
        f"{prefix}Pose ({ev.x_m:.1f} m, {ev.y_m:.1f} m, {ev.theta_deg:.0f} deg) rejected by constraints "
        f"[{', '.join(ev.reason_codes)}]; {obs_str}; mapped overlap {ev.mapped_obstacle_intersection_m2:.2f} m^2; "
        f"unknown overlap {ev.unknown_exposure_fraction*100:.1f}%; max slope {slope_str}."
    )


def summarize_no_candidate_reason_histogram(
    evaluations: list[CandidateConstraintEvaluation],
    gate: LandingGateAssessment,
) -> tuple[dict[str, int], str]:
    counts: dict[str, int] = {}
    for ev in evaluations:
        for rc in ev.reason_codes:
            counts[rc] = counts.get(rc, 0) + 1
    top_reasons = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:4]
    top_str = ", ".join(f"{k} ({v})" for k, v in top_reasons) if top_reasons else ", ".join(gate.blocking_reasons)
    msg = (
        f"ABSTENTION: Zero strictly feasible landing poses exist under current profile constraints. "
        f"Dominant rejection/blocking causes: {top_str}."
    )
    return counts, msg
