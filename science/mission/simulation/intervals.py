"""Wilson score confidence intervals & Sobol scramble variability (Task 08)."""
from __future__ import annotations

import math

import numpy as np
from scipy.stats import norm

from science.mission.simulation.contracts import SobolScrambleVariability, WilsonInterval


def compute_wilson_interval(
    event_count: int,
    sample_count: int,
    *,
    confidence_level: float = 0.95,
) -> WilsonInterval:
    """Compute IID binomial Wilson score confidence interval (never claiming underlying 0 if k=0)."""
    if sample_count <= 0:
        raise ValueError(f"sample_count must be > 0, got {sample_count}")
    if event_count < 0 or event_count > sample_count:
        raise ValueError(f"event_count={event_count} out of range [0, {sample_count}]")
    if not (0.5 < confidence_level < 1.0):
        raise ValueError(f"confidence_level must be in (0.5, 1.0), got {confidence_level}")

    p = event_count / float(sample_count)
    z = float(norm.ppf(0.5 + 0.5 * confidence_level))
    z2 = z * z
    n = float(sample_count)
    denom = 1.0 + z2 / n
    center = (p + z2 / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p)) / n + z2 / (4.0 * n * n))) / denom
    lower = max(0.0, center - half)
    upper = min(1.0, center + half)

    return WilsonInterval(
        estimate=round(p, 8),
        lower=round(lower, 8),
        upper=round(upper, 8),
        confidence_level=round(confidence_level, 4),
        event_count=int(event_count),
        sample_count=int(sample_count),
    )


def compute_sobol_scramble_variability(
    replicate_estimates: list[float],
    sample_count_per_replicate: int,
) -> SobolScrambleVariability:
    """Summarize numerical dispersion across independent scrambled Sobol batches."""
    arr = np.asarray(replicate_estimates, dtype=np.float64)
    return SobolScrambleVariability(
        replicate_count=int(len(replicate_estimates)),
        sample_count_per_replicate=int(sample_count_per_replicate),
        mean_estimate=round(float(np.mean(arr)), 8),
        std_dev=round(float(np.std(arr, ddof=1 if len(arr) > 1 else 0)), 8),
        min_estimate=round(float(np.min(arr)), 8),
        max_estimate=round(float(np.max(arr)), 8),
    )
