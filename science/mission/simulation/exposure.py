"""Conditional H / U exposure accounting, identity verification & interval assembly (Tasks 07 & 08)."""
from __future__ import annotations

import numpy as np

from science.mission.simulation.clearance import summarize_clearance_distribution
from science.mission.simulation.contracts import (
    ExposureMetricsSummary,
    SamplingMethod,
    SobolScrambleVariability,
    WilsonInterval,
)
from science.mission.simulation.geometry_evaluation import ExactTouchdownArrayResult
from science.mission.simulation.intervals import (
    compute_sobol_scramble_variability,
    compute_wilson_interval,
)


def summarize_exposure_metrics(
    res: ExactTouchdownArrayResult,
    *,
    sampling_method: SamplingMethod,
    confidence_level: float = 0.95,
    sobol_replicates: list[ExactTouchdownArrayResult] | None = None,
) -> ExposureMetricsSummary:
    """Summarize mapped/unknown event counts, identities, Wilson intervals (IID only) & clearance."""
    n = int(res.event_h.shape[0])
    if n == 0:
        raise ValueError("Cannot summarize zero touchdown samples.")

    h = res.event_h
    u = res.event_u
    h_only = int(np.count_nonzero(h & (~u)))
    u_only = int(np.count_nonzero((~h) & u))
    h_and_u = int(np.count_nonzero(h & u))
    neither = int(np.count_nonzero((~h) & (~u)))
    h_cnt = int(np.count_nonzero(h))
    u_cnt = int(np.count_nonzero(u))
    h_or_u = int(np.count_nonzero(h | u))

    # Strict combinatorial identity guard (Task 07)
    if (h_only + u_only + h_and_u + neither) != n:
        raise RuntimeError("Partition sum mismatch in touchdown event counts.")
    if h_or_u != (h_cnt + u_cnt - h_and_u):
        raise RuntimeError("Inclusion-exclusion mismatch: P(H ∪ U) != P(H) + P(U) - P(H ∩ U).")

    p_h = round(h_cnt / float(n), 8)
    p_u = round(u_cnt / float(n), 8)
    p_h_and_u = round(h_and_u / float(n), 8)
    p_h_or_u = round(h_or_u / float(n), 8)
    p_h_given_u = round(h_and_u / float(u_cnt), 8) if u_cnt > 0 else None
    comp = round(neither / float(n), 8)

    cause_counts = {
        "body_collision": int(np.count_nonzero(res.body_collision)),
        "foot_collision": int(np.count_nonzero(res.foot_collision)),
        "clearance_violation": int(np.count_nonzero(res.clearance_violation)),
        "unknown_intersection": int(np.count_nonzero(res.unknown_intersection)),
        "outside_observed": int(np.count_nonzero(res.outside_observed)),
        "slope_exceeded": int(np.count_nonzero(res.slope_exceeded)),
        "roughness_exceeded": int(np.count_nonzero(res.roughness_exceeded)),
    }

    intervals: dict[str, WilsonInterval] | None = None
    sobol_var: dict[str, SobolScrambleVariability] | None = None

    if sampling_method == "monte_carlo":
        intervals = {
            "p_h": compute_wilson_interval(h_cnt, n, confidence_level=confidence_level),
            "p_u": compute_wilson_interval(u_cnt, n, confidence_level=confidence_level),
            "p_h_or_u": compute_wilson_interval(h_or_u, n, confidence_level=confidence_level),
        }
        intervals_applicable = True
    else:
        intervals_applicable = False
        if sobol_replicates:
            rep_ph = [float(np.mean(r.event_h)) for r in sobol_replicates]
            rep_pu = [float(np.mean(r.event_u)) for r in sobol_replicates]
            rep_phu = [float(np.mean(r.event_h | r.event_u)) for r in sobol_replicates]
            sobol_var = {
                "p_h": compute_sobol_scramble_variability(rep_ph, n),
                "p_u": compute_sobol_scramble_variability(rep_pu, n),
                "p_h_or_u": compute_sobol_scramble_variability(rep_phu, n),
            }

    clr_q = summarize_clearance_distribution(res.nominal_clearance_m, res.event_h)

    return ExposureMetricsSummary(
        sample_count=n,
        h_count=h_cnt,
        u_count=u_cnt,
        h_only_count=h_only,
        u_only_count=u_only,
        h_and_u_count=h_and_u,
        neither_count=neither,
        h_or_u_count=h_or_u,
        p_h=p_h,
        p_u=p_u,
        p_h_and_u=p_h_and_u,
        p_h_or_u=p_h_or_u,
        p_h_given_u=p_h_given_u,
        complement_neither_fraction=comp,
        slope_violation_count=cause_counts["slope_exceeded"],
        roughness_violation_count=cause_counts["roughness_exceeded"],
        cause_counts=cause_counts,
        intervals_applicable=intervals_applicable,
        intervals=intervals,
        sobol_variability=sobol_var,
        clearance_quantiles=clr_q,
    )
