"""Moving-window boulder centroid density using 2D integral images and exact reference check."""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any, Sequence

import numpy as np

from science.hazards.grid import MetricAnalysisGrid
from science.schemas.contracts import BoulderCatalogueRecord


@dataclass(frozen=True)
class MovingWindowDensityResult:
    """Outputs and coverage diagnostics of moving-window boulder density analysis."""

    window_width_m: float
    window_height_m: float
    window_cells_x: int
    window_cells_y: int
    nominal_window_area_m2: float
    min_valid_coverage_fraction: float
    accepted_boulder_count: int
    centroid_count_grid: np.ndarray  # int32 (H, W)
    window_boulder_count: np.ndarray  # float32 (H, W) NaN where insufficient coverage
    window_valid_area_m2: np.ndarray  # float64 (H, W)
    window_coverage_fraction: np.ndarray  # float32 (H, W)
    coverage_sufficient_mask: np.ndarray  # bool (H, W)
    density_per_m2: np.ndarray  # float32 (H, W) NaN where insufficient
    density_per_100m2: np.ndarray  # float32 (H, W) NaN where insufficient
    density_per_km2: np.ndarray  # float32 (H, W) NaN where insufficient
    runtime_ms: float
    summary: dict[str, Any] = field(default_factory=dict)


def filter_accepted_boulders(
    records: Sequence[BoulderCatalogueRecord],
    *,
    min_diameter_m: float | None = None,
    min_confidence: float | None = None,
    include_below_detectability_floor: bool = True,
    diameter_field: str = "feret_max_m",
) -> list[BoulderCatalogueRecord]:
    """Filter immutable Stage 03B boulder records without modifying originals."""
    accepted: list[BoulderCatalogueRecord] = []
    for rec in records:
        if not include_below_detectability_floor and rec.uncertainty.get("below_5px_provisional_floor"):
            continue
        if min_confidence is not None:
            is_human_added = "HUMAN_ADDED_NO_AI_CONFIDENCE" in rec.uncertainty_flags
            if not is_human_added and (rec.confidence_raw is None or rec.confidence_raw < min_confidence):
                continue
        d_val = getattr(rec, diameter_field, None) or rec.equivalent_diameter_m
        if min_diameter_m is not None and (d_val is None or d_val < min_diameter_m):
            continue
        accepted.append(rec)
    return accepted


def boulder_centroid_in_grid_xy(
    rec: BoulderCatalogueRecord,
    grid: MetricAnalysisGrid,
) -> tuple[float, float] | None:
    """Return boulder centroid coordinates in `grid`'s metric coordinate space."""
    if grid.coordinate_system_mode == "lunar_georeferenced":
        if rec.projected_centroid_m is None:
            return None
        return float(rec.projected_centroid_m[0]), float(rec.projected_centroid_m[1])
    if rec.gsd_m_per_px is None:
        return None
    return float(rec.pixel_centroid[0] * rec.gsd_m_per_px), float(-rec.pixel_centroid[1] * rec.gsd_m_per_px)


def window_dimensions_cells(
    grid: MetricAnalysisGrid,
    window_width_m: float,
    window_height_m: float,
) -> tuple[int, int]:
    """Convert metric window dimensions to odd positive integer grid cell extents."""
    kx = max(1, int(round(float(window_width_m) / grid.cell_size_x_m)))
    ky = max(1, int(round(float(window_height_m) / grid.cell_size_y_m)))
    return kx, ky


def integral_window_sum(arr: np.ndarray, kx: int, ky: int) -> np.ndarray:
    """Exact 2D moving-window sum over zero-padded `(H, W)` array in `O(H*W)` time.

    Window centered at `(r, c)` spans `kx` columns (`[c - rx_lo, c + rx_hi]`) and `ky` rows
    (`[r - ry_lo, r + ry_hi]`), where `rx_lo = (kx - 1) // 2`, `rx_hi = kx - 1 - rx_lo`.
    """
    h, w = arr.shape
    a64 = np.asarray(arr, dtype=np.float64)
    sat = np.zeros((h + 1, w + 1), dtype=np.float64)
    sat[1:, 1:] = np.cumsum(np.cumsum(a64, axis=0), axis=1)

    rx_lo = (kx - 1) // 2
    rx_hi = kx - 1 - rx_lo
    ry_lo = (ky - 1) // 2
    ry_hi = ky - 1 - ry_lo

    r_idx = np.arange(h, dtype=np.intp)
    c_idx = np.arange(w, dtype=np.intp)
    r0 = np.clip(r_idx - ry_lo, 0, h)[:, None]
    r1 = np.clip(r_idx + ry_hi + 1, 0, h)[:, None]
    c0 = np.clip(c_idx - rx_lo, 0, w)[None, :]
    c1 = np.clip(c_idx + rx_hi + 1, 0, w)[None, :]

    return sat[r1, c1] - sat[r0, c1] - sat[r1, c0] + sat[r0, c0]


def compute_moving_window_density(
    grid: MetricAnalysisGrid,
    records: Sequence[BoulderCatalogueRecord],
    *,
    window_width_m: float = 10.0,
    window_height_m: float = 10.0,
    min_valid_coverage_fraction: float = 0.80,
    min_diameter_m: float | None = None,
    min_confidence: float | None = None,
    include_below_detectability_floor: bool = True,
    diameter_field: str = "feret_max_m",
) -> MovingWindowDensityResult:
    """Compute moving-window boulder density normalized strictly by valid observed area."""
    t0 = time.perf_counter()
    if window_width_m <= 0 or window_height_m <= 0:
        raise ValueError("Moving window dimensions must be > 0.")
    if not (0.0 < min_valid_coverage_fraction <= 1.0):
        raise ValueError("min_valid_coverage_fraction must lie in (0, 1].")

    accepted = filter_accepted_boulders(
        records,
        min_diameter_m=min_diameter_m,
        min_confidence=min_confidence,
        include_below_detectability_floor=include_below_detectability_floor,
        diameter_field=diameter_field,
    )

    counts = np.zeros((grid.height, grid.width), dtype=np.int32)
    accepted_in_observed = 0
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
        counts[row, col] += 1
        accepted_in_observed += 1

    kx, ky = window_dimensions_cells(grid, window_width_m, window_height_m)
    nominal_area_m2 = float(kx * grid.cell_size_x_m * ky * grid.cell_size_y_m)

    valid_area_per_cell = np.where(grid.observed_mask, grid.cell_surface_area_m2, 0.0)
    win_valid_area = integral_window_sum(valid_area_per_cell, kx, ky)
    win_counts = integral_window_sum(counts, kx, ky)

    cov_frac64 = win_valid_area / nominal_area_m2
    cov_ok = grid.observed_mask & (cov_frac64 >= float(min_valid_coverage_fraction)) & (win_valid_area > 0.0)
    cov_frac = np.clip(cov_frac64, 0.0, 1.05).astype(np.float32)

    d_m2 = np.full((grid.height, grid.width), np.nan, dtype=np.float32)
    d_100m2 = np.full((grid.height, grid.width), np.nan, dtype=np.float32)
    d_km2 = np.full((grid.height, grid.width), np.nan, dtype=np.float32)
    win_counts_out = np.full((grid.height, grid.width), np.nan, dtype=np.float32)

    if np.any(cov_ok):
        valid_density = win_counts[cov_ok] / win_valid_area[cov_ok]
        d_m2[cov_ok] = valid_density.astype(np.float32)
        d_100m2[cov_ok] = (valid_density * 100.0).astype(np.float32)
        d_km2[cov_ok] = (valid_density * 1_000_000.0).astype(np.float32)
        win_counts_out[cov_ok] = win_counts[cov_ok].astype(np.float32)

    valid_d100 = d_100m2[cov_ok]
    summary = {
        "window_width_m": float(window_width_m),
        "window_height_m": float(window_height_m),
        "window_cells": [kx, ky],
        "nominal_window_area_m2": round(nominal_area_m2, 4),
        "min_valid_coverage_fraction": float(min_valid_coverage_fraction),
        "accepted_boulders_in_observed_area": accepted_in_observed,
        "sufficient_coverage_cells": int(cov_ok.sum()),
        "insufficient_coverage_cells": int((~cov_ok).sum()),
        "density_per_100m2_min": round(float(valid_d100.min()), 6) if valid_d100.size else None,
        "density_per_100m2_median": round(float(np.median(valid_d100)), 6) if valid_d100.size else None,
        "density_per_100m2_mean": round(float(valid_d100.mean()), 6) if valid_d100.size else None,
        "density_per_100m2_p95": round(float(np.percentile(valid_d100, 95)), 6) if valid_d100.size else None,
        "density_per_100m2_max": round(float(valid_d100.max()), 6) if valid_d100.size else None,
    }
    runtime_ms = (time.perf_counter() - t0) * 1000.0
    return MovingWindowDensityResult(
        window_width_m=float(window_width_m),
        window_height_m=float(window_height_m),
        window_cells_x=kx,
        window_cells_y=ky,
        nominal_window_area_m2=nominal_area_m2,
        min_valid_coverage_fraction=float(min_valid_coverage_fraction),
        accepted_boulder_count=accepted_in_observed,
        centroid_count_grid=counts,
        window_boulder_count=win_counts_out,
        window_valid_area_m2=win_valid_area,
        window_coverage_fraction=cov_frac,
        coverage_sufficient_mask=cov_ok,
        density_per_m2=d_m2,
        density_per_100m2=d_100m2,
        density_per_km2=d_km2,
        runtime_ms=round(runtime_ms, 3),
        summary=summary,
    )


def compute_density_reference_exact(
    grid: MetricAnalysisGrid,
    records: Sequence[BoulderCatalogueRecord],
    *,
    window_width_m: float = 10.0,
    window_height_m: float = 10.0,
    min_valid_coverage_fraction: float = 0.80,
) -> np.ndarray:
    """Exact cell-by-cell reference loop (for small synthetic benchmarks against integral image)."""
    kx, ky = window_dimensions_cells(grid, window_width_m, window_height_m)
    nominal_area_m2 = float(kx * grid.cell_size_x_m * ky * grid.cell_size_y_m)
    rx_lo = (kx - 1) // 2
    rx_hi = kx - 1 - rx_lo
    ry_lo = (ky - 1) // 2
    ry_hi = ky - 1 - ry_lo

    pts_rc: list[tuple[int, int]] = []
    for rec in records:
        xy = boulder_centroid_in_grid_xy(rec, grid)
        if xy is None:
            continue
        cell = grid.projected_to_cell(xy[0], xy[1])
        if cell is not None and bool(grid.observed_mask[cell[1], cell[0]]):
            pts_rc.append((cell[1], cell[0]))

    out = np.full((grid.height, grid.width), np.nan, dtype=np.float32)
    for r in range(grid.height):
        r0 = max(0, r - ry_lo)
        r1 = min(grid.height, r + ry_hi + 1)
        for c in range(grid.width):
            if not bool(grid.observed_mask[r, c]):
                continue
            c0 = max(0, c - rx_lo)
            c1 = min(grid.width, c + rx_hi + 1)
            sub_mask = grid.observed_mask[r0:r1, c0:c1]
            valid_area = float(grid.cell_surface_area_m2[r0:r1, c0:c1][sub_mask].sum())
            if valid_area <= 0.0 or (valid_area / nominal_area_m2) < min_valid_coverage_fraction:
                continue
            cnt = sum(1 for pr, pc in pts_rc if r0 <= pr < r1 and c0 <= pc < c1)
            out[r, c] = np.float32((cnt / valid_area) * 100.0)
    return out
