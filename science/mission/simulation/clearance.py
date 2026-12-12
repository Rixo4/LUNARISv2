"""Mapped horizontal clearance distribution quantiles across touchdown poses (Task 09)."""
from __future__ import annotations

import numpy as np

from science.mission.simulation.contracts import ClearanceQuantiles


def summarize_clearance_distribution(
    clearances_m: np.ndarray,
    h_events: np.ndarray,
) -> ClearanceQuantiles:
    """Summarize exact unbuffered footprint-to-obstacle clearance quantiles (`0.0` does NOT measure depth)."""
    if clearances_m.size == 0:
        return ClearanceQuantiles(
            min_m=0.0,
            p05_m=0.0,
            median_m=0.0,
            p95_m=0.0,
            max_m=0.0,
            collision_frequency=0.0,
        )
    arr = np.asarray(clearances_m, dtype=np.float64)
    return ClearanceQuantiles(
        min_m=round(float(np.min(arr)), 4),
        p05_m=round(float(np.percentile(arr, 5.0)), 4),
        median_m=round(float(np.median(arr)), 4),
        p95_m=round(float(np.percentile(arr, 95.0)), 4),
        max_m=round(float(np.max(arr)), 4),
        collision_frequency=round(float(np.mean(np.asarray(h_events, dtype=np.float64))), 6),
    )
