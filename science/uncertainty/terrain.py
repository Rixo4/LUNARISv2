"""Stage 03D terrain evidence availability and coarse-scale quality layer (Tasks 02 & 07)."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from science.geospatial.raster import RasterProduct
from science.hazards.grid import MetricAnalysisGrid
from science.hazards.terrain import TerrainEvidenceResult

TERRAIN_QUALITY_CODES: dict[str, int] = {
    "UNAVAILABLE_MISSING": 0,
    "COARSE_TERRAIN_CONTEXT_VALID": 1,  # e.g. DEM GSD >= 2.0 m/px (supports macro slope, NOT boulder height)
    "FINE_TERRAIN_VALID": 2,            # DEM GSD < 2.0 m/px
    "OUTSIDE_GRID": 255,
}


@dataclass(frozen=True)
class TerrainUncertaintyResult:
    """Explicit DEM/slope availability, coarse resolution status, and zero height-fabrication."""

    terrain_evidence_quality: np.ndarray  # uint8 (H, W)
    elevation_available_mask: np.ndarray  # bool (H, W)
    slope_available_mask: np.ndarray  # bool (H, W)
    dem_native_gsd_m: float | None
    boulder_height_available: bool
    valid_slope_fraction: float
    runtime_ms: float
    notes: tuple[str, ...] = field(default_factory=tuple)
    summary: dict[str, Any] = field(default_factory=dict)


def assess_terrain_evidence_quality(
    grid: MetricAnalysisGrid,
    terrain: TerrainEvidenceResult,
    *,
    dem: RasterProduct | None = None,
) -> TerrainUncertaintyResult:
    """Evaluate DEM & numeric slope availability without fabricating heights or zero slopes."""
    t0 = time.perf_counter()
    h, w = grid.height, grid.width
    qual = np.full((h, w), TERRAIN_QUALITY_CODES["OUTSIDE_GRID"], dtype=np.uint8)

    elev_ok = grid.observed_mask & np.isfinite(terrain.elevation_m)
    slope_ok = grid.observed_mask & np.isfinite(terrain.slope_deg)
    obs_cnt = max(1, int(grid.observed_mask.sum()))
    slope_frac = float(slope_ok.sum() / obs_cnt)

    if not terrain.terrain_available or terrain.dem_native_gsd_m is None:
        qual[grid.observed_mask] = TERRAIN_QUALITY_CODES["UNAVAILABLE_MISSING"]
        notes = (
            "DEM elevation & numeric slope unavailable: missing terrain NEVER substituted with 0 deg slope.",
            "Individual boulder height remains unavailable (null).",
        )
    else:
        code = (
            TERRAIN_QUALITY_CODES["COARSE_TERRAIN_CONTEXT_VALID"]
            if terrain.dem_native_gsd_m >= 1.5
            else TERRAIN_QUALITY_CODES["FINE_TERRAIN_VALID"]
        )
        qual[grid.observed_mask & (~slope_ok)] = TERRAIN_QUALITY_CODES["UNAVAILABLE_MISSING"]
        qual[slope_ok] = code
        notes = (
            f"DEM native GSD = {terrain.dem_native_gsd_m:.2f} m/px ({'coarse regional context' if terrain.dem_native_gsd_m >= 1.5 else 'fine DEM'}); does NOT resolve individual boulder heights.",
            "3-band RGB color slope browse imagery explicitly excluded from numeric terrain checks.",
        )

    return TerrainUncertaintyResult(
        terrain_evidence_quality=qual,
        elevation_available_mask=elev_ok,
        slope_available_mask=slope_ok,
        dem_native_gsd_m=terrain.dem_native_gsd_m,
        boulder_height_available=False,
        valid_slope_fraction=round(slope_frac, 6),
        runtime_ms=round((time.perf_counter() - t0) * 1000.0, 3),
        notes=notes,
        summary={
            "terrain_available": terrain.terrain_available,
            "dem_native_gsd_m": terrain.dem_native_gsd_m,
            "valid_slope_cells": int(slope_ok.sum()),
            "valid_slope_fraction": round(slope_frac, 6),
            "boulder_height_available": False,
        },
    )
