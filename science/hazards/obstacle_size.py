"""Spatial boulder size intensity and obstacle band distributions."""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any, Literal, Sequence

import numpy as np
from scipy.ndimage import maximum_filter

from science.hazards.density import (
    boulder_centroid_in_grid_xy,
    filter_accepted_boulders,
    integral_window_sum,
    window_dimensions_cells,
)
from science.hazards.grid import MetricAnalysisGrid
from science.schemas.contracts import BoulderCatalogueRecord


@dataclass(frozen=True)
class ObstacleSizeIntensityResult:
    """Spatial boulder horizontal size layers (NOT vertical heights)."""

    cell_max_equiv_diameter_m: np.ndarray  # float32 (H, W) 0 where observed with no boulders, NaN if unobserved
    cell_max_feret_m: np.ndarray  # float32 (H, W)
    window_max_equiv_diameter_m: np.ndarray  # float32 (H, W) NaN if insufficient coverage
    window_max_feret_m: np.ndarray  # float32 (H, W) NaN if insufficient coverage
    observed_window_max_equiv_m: np.ndarray  # float32 (H, W) unmasked by coverage sufficiency (for hard HIGH checks)
    observed_window_max_feret_m: np.ndarray  # float32 (H, W) unmasked by coverage sufficiency (for hard HIGH checks)
    window_max_diameter_plus_uncertainty_m: np.ndarray  # float32 (H, W) conservative uncertainty upper bound
    window_mean_diameter_m: np.ndarray  # float32 (H, W) NaN if insufficient coverage or 0 boulders
    size_band_counts: dict[str, int]
    below_5px_accepted_count: int
    runtime_ms: float
    caveat: str = "Horizontal equivalent/Feret diameters ONLY; NOT vertical boulder height."
    summary: dict[str, Any] = field(default_factory=dict)


def _symmetric_window_max(arr: np.ndarray, kx: int, ky: int) -> np.ndarray:
    """Compute moving-window maximum matching exact `[r-ry_lo..r+ry_hi, c-rx_lo..c+rx_hi]` extents."""
    # scipy maximum_filter uses origin=0 which shifts even kernels identically for our slicing convention
    ox = -1 if kx % 2 == 0 else 0
    oy = -1 if ky % 2 == 0 else 0
    return maximum_filter(arr, size=(ky, kx), origin=(oy, ox), mode="constant", cval=0.0)


def compute_boulder_size_intensity(
    grid: MetricAnalysisGrid,
    records: Sequence[BoulderCatalogueRecord],
    *,
    window_width_m: float = 10.0,
    window_height_m: float = 10.0,
    coverage_sufficient_mask: np.ndarray | None = None,
    min_valid_coverage_fraction: float = 0.80,
    min_diameter_m: float | None = None,
    min_confidence: float | None = None,
    include_below_detectability_floor: bool = True,
    diameter_field: Literal["feret_max_m", "equivalent_diameter_m"] | str = "feret_max_m",
) -> ObstacleSizeIntensityResult:
    """Compute spatial maximum diameter, Feret max, mean diameter, and size-band counts."""
    t0 = time.perf_counter()
    accepted = filter_accepted_boulders(
        records,
        min_diameter_m=min_diameter_m,
        min_confidence=min_confidence,
        include_below_detectability_floor=include_below_detectability_floor,
        diameter_field=diameter_field,
    )

    cell_eq = np.zeros((grid.height, grid.width), dtype=np.float32)
    cell_feret = np.zeros((grid.height, grid.width), dtype=np.float32)
    cell_upper = np.zeros((grid.height, grid.width), dtype=np.float32)
    cell_sum_diam = np.zeros((grid.height, grid.width), dtype=np.float64)
    cell_cnt = np.zeros((grid.height, grid.width), dtype=np.float64)

    bands = {"lt_2m": 0, "2_to_4m": 0, "gt_4m": 0}
    below_5px = 0

    for rec in accepted:
        xy = boulder_centroid_in_grid_xy(rec, grid)
        if xy is None:
            continue
        cell = grid.projected_to_cell(xy[0], xy[1])
        if cell is None:
            continue
        col, row = cell
        if not bool(grid.observed_mask[row, col]):
            continue

        eq_d = float(rec.equivalent_diameter_m) if rec.equivalent_diameter_m is not None else 0.0
        feret_d = float(rec.feret_max_m) if rec.feret_max_m is not None else eq_d
        half_px_err = float(rec.uncertainty.get("half_pixel_diameter_uncertainty_m") or 0.0)
        primary_d = feret_d if diameter_field == "feret_max_m" else eq_d

        if eq_d > cell_eq[row, col]:
            cell_eq[row, col] = np.float32(eq_d)
        if feret_d > cell_feret[row, col]:
            cell_feret[row, col] = np.float32(feret_d)
        if primary_d + half_px_err > cell_upper[row, col]:
            cell_upper[row, col] = np.float32(primary_d + half_px_err)
        cell_sum_diam[row, col] += primary_d
        cell_cnt[row, col] += 1.0

        if primary_d < 2.0:
            bands["lt_2m"] += 1
        elif primary_d <= 4.0:
            bands["2_to_4m"] += 1
        else:
            bands["gt_4m"] += 1
        if rec.uncertainty.get("below_5px_provisional_floor"):
            below_5px += 1

    kx, ky = window_dimensions_cells(grid, window_width_m, window_height_m)
    if coverage_sufficient_mask is None:
        nominal_area = float(kx * grid.cell_size_x_m * ky * grid.cell_size_y_m)
        valid_area_cell = np.where(grid.observed_mask, grid.cell_surface_area_m2, 0.0)
        win_valid = integral_window_sum(valid_area_cell, kx, ky)
        cov_ok = grid.observed_mask & ((win_valid / nominal_area) >= min_valid_coverage_fraction)
    else:
        cov_ok = coverage_sufficient_mask

    win_eq_raw = _symmetric_window_max(cell_eq, kx, ky)
    win_feret_raw = _symmetric_window_max(cell_feret, kx, ky)
    win_upper_raw = _symmetric_window_max(cell_upper, kx, ky)

    win_sum = integral_window_sum(cell_sum_diam, kx, ky)
    win_cnt = integral_window_sum(cell_cnt, kx, ky)

    obs_win_eq = np.where(grid.observed_mask, win_eq_raw, np.nan).astype(np.float32)
    obs_win_feret = np.where(grid.observed_mask, win_feret_raw, np.nan).astype(np.float32)
    win_eq = np.where(cov_ok, win_eq_raw, np.nan).astype(np.float32)
    win_feret = np.where(cov_ok, win_feret_raw, np.nan).astype(np.float32)
    win_upper = np.where(cov_ok, win_upper_raw, np.nan).astype(np.float32)
    win_mean = np.full((grid.height, grid.width), np.nan, dtype=np.float32)
    has_boulders = cov_ok & (win_cnt > 0.0)
    win_mean[has_boulders] = (win_sum[has_boulders] / win_cnt[has_boulders]).astype(np.float32)

    cell_eq_out = np.where(grid.observed_mask, cell_eq, np.nan).astype(np.float32)
    cell_feret_out = np.where(grid.observed_mask, cell_feret, np.nan).astype(np.float32)

    runtime_ms = (time.perf_counter() - t0) * 1000.0
    valid_wf = win_feret[cov_ok]
    return ObstacleSizeIntensityResult(
        cell_max_equiv_diameter_m=cell_eq_out,
        cell_max_feret_m=cell_feret_out,
        window_max_equiv_diameter_m=win_eq,
        window_max_feret_m=win_feret,
        observed_window_max_equiv_m=obs_win_eq,
        observed_window_max_feret_m=obs_win_feret,
        window_max_diameter_plus_uncertainty_m=win_upper,
        window_mean_diameter_m=win_mean,
        size_band_counts=bands,
        below_5px_accepted_count=below_5px,
        runtime_ms=round(runtime_ms, 3),
        summary={
            "diameter_field_primary": diameter_field,
            "size_band_counts": bands,
            "below_5px_accepted_count": below_5px,
            "window_max_feret_m_max": round(float(valid_wf.max()), 4) if valid_wf.size else None,
            "window_max_feret_m_p95": round(float(np.percentile(valid_wf, 95)), 4) if valid_wf.size else None,
        },
    )
