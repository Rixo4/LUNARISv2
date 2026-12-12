"""Stage 03D independent observation coverage vs imagery availability layer (Task 02)."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from science.geospatial.raster import RasterProduct
from science.hazards.grid import MetricAnalysisGrid


@dataclass(frozen=True)
class CoverageAvailabilityResult:
    """Separates finite raster coverage from illuminated/observable terrain."""

    imagery_available: bool
    observation_coverage: np.ndarray  # uint8 (H, W): 0=missing/unobserved, 1=valid raster observation
    valid_raster_fraction: float
    observed_area_m2: float
    total_grid_area_m2: float
    missing_cell_count: int
    runtime_ms: float
    note: str = (
        "100% valid raster coverage indicates finite non-NoData pixels only; "
        "actual terrain observability depends separately on visibility/shadow & resolution."
    )
    summary: dict[str, Any] = field(default_factory=dict)


def assess_observation_coverage(
    grid: MetricAnalysisGrid,
    source_raster: RasterProduct | None,
) -> CoverageAvailabilityResult:
    """Assess raster observation coverage cleanly without conflating finite pixels with clear visibility."""
    t0 = time.perf_counter()
    total_cells = int(grid.width * grid.height)
    total_area = float(grid.cell_surface_area_m2.sum())

    if source_raster is None or int(source_raster.valid_mask.sum()) == 0:
        obs_cov = np.zeros((grid.height, grid.width), dtype=np.uint8)
        return CoverageAvailabilityResult(
            imagery_available=False,
            observation_coverage=obs_cov,
            valid_raster_fraction=0.0,
            observed_area_m2=0.0,
            total_grid_area_m2=round(total_area, 3),
            missing_cell_count=total_cells,
            runtime_ms=round((time.perf_counter() - t0) * 1000.0, 3),
            summary={
                "imagery_available": False,
                "valid_raster_fraction": 0.0,
                "observed_area_m2": 0.0,
                "missing_cell_count": total_cells,
            },
        )

    obs_mask = grid.observed_mask
    obs_cov = obs_mask.astype(np.uint8)
    obs_area = float(grid.cell_surface_area_m2[obs_mask].sum())
    missing_cnt = int((~obs_mask).sum())
    valid_frac = (obs_area / total_area) if total_area > 0 else 0.0

    return CoverageAvailabilityResult(
        imagery_available=True,
        observation_coverage=obs_cov,
        valid_raster_fraction=round(valid_frac, 6),
        observed_area_m2=round(obs_area, 3),
        total_grid_area_m2=round(total_area, 3),
        missing_cell_count=missing_cnt,
        runtime_ms=round((time.perf_counter() - t0) * 1000.0, 3),
        summary={
            "imagery_available": True,
            "valid_raster_fraction": round(valid_frac, 6),
            "observed_area_m2": round(obs_area, 3),
            "total_grid_area_m2": round(total_area, 3),
            "missing_cell_count": missing_cnt,
        },
    )
