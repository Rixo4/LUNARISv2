"""Paired Monte Carlo & scramble-level difference estimator on shared realizations (Task 17)."""
from __future__ import annotations

import math
from typing import Any

import numpy as np
from scipy.stats import norm

from science.mission.simulation.contracts import SamplingMethod
from science.mission.simulation.geometry_evaluation import ExactTouchdownArrayResult


def compute_paired_exposure_difference(
    method_a_label: str,
    res_a: ExactTouchdownArrayResult | None,
    method_b_label: str,
    res_b: ExactTouchdownArrayResult | None,
    *,
    sampling_method: SamplingMethod,
    confidence_level: float = 0.95,
    scramble_res_a: list[ExactTouchdownArrayResult] | None = None,
    scramble_res_b: list[ExactTouchdownArrayResult] | None = None,
) -> dict[str, Any]:
    """Compute paired exposure difference `(Method A - Method B)` strictly on shared samples."""
    if res_a is None or res_b is None:
        return {
            "method_a": method_a_label,
            "method_b": method_b_label,
            "comparable": False,
            "reason": "METHOD_ABSTAINED_NO_CANDIDATES: One or both methods yielded zero eligible candidates; null exposure cannot be compared or scored as zero.",
            "delta_p_h": None,
            "delta_p_u": None,
            "delta_p_h_or_u": None,
            "paired_interval_h_or_u": None,
        }

    n = int(res_a.event_h.shape[0])
    if n != int(res_b.event_h.shape[0]) or n == 0:
        raise ValueError("Paired evaluation requires identical non-zero sample batch sizes.")

    def _paired_stat(a_arr: np.ndarray, b_arr: np.ndarray, label: str) -> dict[str, Any]:
        diff = a_arr.astype(np.float64) - b_arr.astype(np.float64)
        mean_d = float(np.mean(diff))
        n_a_only = int(np.count_nonzero(a_arr & (~b_arr)))
        n_b_only = int(np.count_nonzero((~a_arr) & b_arr))
        out: dict[str, Any] = {
            "metric": label,
            "mean_diff_a_minus_b": round(mean_d, 8),
            "a_only_discordant": n_a_only,
            "b_only_discordant": n_b_only,
            "sample_count": n,
        }
        if sampling_method == "monte_carlo":
            sd = float(np.std(diff, ddof=1)) if n > 1 else 0.0
            se = sd / math.sqrt(float(n))
            z = float(norm.ppf(0.5 + 0.5 * confidence_level))
            out["paired_ci_lower"] = round(mean_d - z * se, 8)
            out["paired_ci_upper"] = round(mean_d + z * se, 8)
            out["confidence_level"] = confidence_level
            out["interval_method"] = "paired_sample_difference_t_normal_approx"
        else:
            out["interval_method"] = "sobol_paired_scramble_variability"
        return out

    s_h = _paired_stat(res_a.event_h, res_b.event_h, "delta_p_h")
    s_u = _paired_stat(res_a.event_u, res_b.event_u, "delta_p_u")
    s_hu = _paired_stat(res_a.event_h | res_a.event_u, res_b.event_h | res_b.event_u, "delta_p_h_or_u")

    scramble_summary: dict[str, Any] | None = None
    if sampling_method == "sobol" and scramble_res_a and scramble_res_b:
        rep_d_hu = [
            float(np.mean((ra.event_h | ra.event_u).astype(np.float64) - (rb.event_h | rb.event_u).astype(np.float64)))
            for ra, rb in zip(scramble_res_a, scramble_res_b)
        ]
        scramble_summary = {
            "replicate_count": len(rep_d_hu),
            "delta_p_h_or_u_mean": round(float(np.mean(rep_d_hu)), 8),
            "delta_p_h_or_u_std": round(float(np.std(rep_d_hu, ddof=1 if len(rep_d_hu) > 1 else 0)), 8),
        }

    return {
        "method_a": method_a_label,
        "method_b": method_b_label,
        "comparable": True,
        "reason": None,
        "delta_p_h": s_h["mean_diff_a_minus_b"],
        "delta_p_u": s_u["mean_diff_a_minus_b"],
        "delta_p_h_or_u": s_hu["mean_diff_a_minus_b"],
        "paired_details": {
            "p_h": s_h,
            "p_u": s_u,
            "p_h_or_u": s_hu,
        },
        "sobol_paired_scramble": scramble_summary,
        "paired_independence_note": "Computed on paired shared touchdown offsets (NOT independent un-paired variance).",
    }
