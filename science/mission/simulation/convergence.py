"""Empirical prefix convergence trace across increasing touchdown sample counts (Task 29)."""
from __future__ import annotations

from typing import Any

import numpy as np

from science.mission.simulation.contracts import SamplingMethod
from science.mission.simulation.geometry_evaluation import ExactTouchdownArrayResult
from science.mission.simulation.intervals import compute_wilson_interval


def build_convergence_trace(
    res: ExactTouchdownArrayResult,
    *,
    sampling_method: SamplingMethod,
) -> list[dict[str, Any]]:
    """Compute running exposure estimates at canonical sample prefixes without re-evaluating geometry."""
    n = int(res.event_h.shape[0])
    if n == 0:
        return []
    candidates_n = [64, 128, 250, 500, 1000, 1024, 2048, 4096, 5000, 8192, 10000, n]
    checkpoints = sorted({k for k in candidates_n if 1 <= k <= n})
    trace: list[dict[str, Any]] = []
    for k in checkpoints:
        h_k = int(np.count_nonzero(res.event_h[:k]))
        u_k = int(np.count_nonzero(res.event_u[:k]))
        hu_k = int(np.count_nonzero(res.event_h[:k] | res.event_u[:k]))
        entry: dict[str, Any] = {
            "sample_count": k,
            "p_h": round(h_k / float(k), 6),
            "p_u": round(u_k / float(k), 6),
            "p_h_or_u": round(hu_k / float(k), 6),
        }
        if sampling_method == "monte_carlo":
            wi = compute_wilson_interval(hu_k, k)
            entry["p_h_or_u_ci_lower"] = wi.lower
            entry["p_h_or_u_ci_upper"] = wi.upper
            entry["ci_width"] = round(wi.upper - wi.lower, 6)
        trace.append(entry)
    return trace
