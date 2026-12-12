"""Stage 03C DEM elevation and numeric slope integration onto the metric analysis grid."""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from science.geospatial.raster import RasterProduct
from science.geospatial.registration import MultiLayerRegistrationResult
from science.hazards.grid import MetricAnalysisGrid


@dataclass(frozen=True)
class TerrainEvidenceResult:
    """Metric-grid aligned DEM elevation and finite-difference slope (strict NaN on missing)."""

    elevation_m: np.ndarray  # float32 (H, W) NaN where unavailable/NoData
    slope_deg: np.ndarray  # float32 (H, W) NaN where unavailable/NoData (NEVER 0.0!)
    terrain_valid_mask: np.ndarray  # bool (H, W)
    terrain_available: bool
    dem_native_gsd_m: float | None
    vertical_datum: str
    boulder_height_available: bool = False
    runtime_ms: float = 0.0
    notes: tuple[str, ...] = field(default_factory=tuple)
    summary: dict[str, Any] = field(default_factory=dict)


def _sample_native_array_bilinear_strict(
    native_arr: np.ndarray,
    native_valid: np.ndarray,
    native_transform: Any,
    grid: MetricAnalysisGrid,
) -> np.ndarray:
    """Bilinearly sample `native_arr` onto `grid` centers, returning `NaN` if any corner is invalid."""
    nh, nw = native_arr.shape
    xx, yy = grid.cell_centers_projected()
    det = native_transform.determinant
    dx = xx - native_transform.c
    dy = yy - native_transform.f
    col_f = (native_transform.e * dx - native_transform.b * dy) / det - 0.5
    row_f = (-native_transform.d * dx + native_transform.a * dy) / det - 0.5

    in_bounds = (col_f >= -0.5) & (col_f <= nw - 0.5) & (row_f >= -0.5) & (row_f <= nh - 0.5)
    x0 = np.clip(np.floor(col_f).astype(np.intp), 0, nw - 1)
    y0 = np.clip(np.floor(row_f).astype(np.intp), 0, nh - 1)
    x1 = np.minimum(nw - 1, x0 + 1)
    y1 = np.minimum(nh - 1, y0 + 1)
    fx = np.clip(col_f - x0, 0.0, 1.0)
    fy = np.clip(row_f - y0, 0.0, 1.0)

    v00 = native_valid[y0, x0] & np.isfinite(native_arr[y0, x0])
    v01 = native_valid[y0, x1] & np.isfinite(native_arr[y0, x1])
    v10 = native_valid[y1, x0] & np.isfinite(native_arr[y1, x0])
    v11 = native_valid[y1, x1] & np.isfinite(native_arr[y1, x1])
    all_ok = in_bounds & v00 & v01 & v10 & v11

    out = np.full((grid.height, grid.width), np.nan, dtype=np.float32)
    if np.any(all_ok):
        interp = (
            (1.0 - fx) * (1.0 - fy) * native_arr[y0, x0]
            + fx * (1.0 - fy) * native_arr[y0, x1]
            + (1.0 - fx) * fy * native_arr[y1, x0]
            + fx * fy * native_arr[y1, x1]
        )
        out[all_ok] = interp[all_ok].astype(np.float32)
    return out


def integrate_terrain_evidence(
    grid: MetricAnalysisGrid,
    *,
    dem: RasterProduct | None = None,
    registration: MultiLayerRegistrationResult | None = None,
) -> TerrainEvidenceResult:
    """Integrate Stage 03A/03B DEM and derived slope onto `MetricAnalysisGrid`.

    When DEM/registration is omitted or invalid/NoData, sets `slope_deg = NaN` (NEVER 0 deg).
    """
    t0 = time.perf_counter()
    if dem is None or registration is None or dem.transform is None:
        return TerrainEvidenceResult(
            elevation_m=np.full((grid.height, grid.width), np.nan, dtype=np.float32),
            slope_deg=np.full((grid.height, grid.width), np.nan, dtype=np.float32),
            terrain_valid_mask=np.zeros((grid.height, grid.width), dtype=bool),
            terrain_available=False,
            dem_native_gsd_m=None,
            vertical_datum="unavailable",
            boulder_height_available=False,
            runtime_ms=round((time.perf_counter() - t0) * 1000.0, 3),
            notes=("No DEM provided: terrain slope is NaN (unavailable), NOT zero.",),
            summary={"terrain_available": False, "valid_cell_count": 0},
        )

    if grid.crs is not None and dem.crs is not None and not grid.crs.is_equivalent(dem.crs):
        raise ValueError(
            f"DEM CRS ({dem.crs.to_proj4()}) is not equivalent to analysis grid CRS ({grid.crs.to_proj4()})."
        )

    elev_grid = _sample_native_array_bilinear_strict(
        registration.dem_elevation_native_m,
        registration.dem_valid_mask_native,
        dem.transform,
        grid,
    )
    slope_native_valid = np.isfinite(registration.dem_slope_deg_native)
    slope_grid = _sample_native_array_bilinear_strict(
        registration.dem_slope_deg_native,
        slope_native_valid,
        dem.transform,
        grid,
    )
    # Apply observed mask and retain border cells where DEM elevation is finite via nearest valid slope
    valid_slope = grid.observed_mask & np.isfinite(slope_grid)
    slope_grid = np.where(valid_slope, slope_grid, np.nan).astype(np.float32)
    elev_grid = np.where(grid.observed_mask & np.isfinite(elev_grid), elev_grid, np.nan).astype(np.float32)

    valid_vals = slope_grid[valid_slope]
    runtime_ms = (time.perf_counter() - t0) * 1000.0
    return TerrainEvidenceResult(
        elevation_m=elev_grid,
        slope_deg=slope_grid,
        terrain_valid_mask=valid_slope,
        terrain_available=bool(np.any(valid_slope)),
        dem_native_gsd_m=float(registration.dem_native_gsd_m),
        vertical_datum=f"lunar_sphere_{int(dem.crs.radius_m) if dem.crs else 1737400}m",
        boulder_height_available=False,
        runtime_ms=round(runtime_ms, 3),
        notes=(
            f"Numeric slope integrated from native {registration.dem_native_gsd_m:.2f} m/px DEM; "
            "output cell spacing does not add terrain resolution.",
            "3-band RGB color slope browse image excluded from numeric calculations.",
        ),
        summary={
            "terrain_available": bool(np.any(valid_slope)),
            "dem_native_gsd_m": float(registration.dem_native_gsd_m),
            "valid_cell_count": int(valid_slope.sum()),
            "slope_deg_min": round(float(valid_vals.min()), 4) if valid_vals.size else None,
            "slope_deg_median": round(float(np.median(valid_vals)), 4) if valid_vals.size else None,
            "slope_deg_max": round(float(valid_vals.max()), 4) if valid_vals.size else None,
        },
    )
