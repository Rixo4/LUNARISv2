"""Mapped rock abundance engine using Shapely `unary_union` (zero double-counting)."""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any, Sequence

import numpy as np
from shapely.geometry import MultiPolygon, Polygon, box
from shapely.ops import unary_union
from shapely.strtree import STRtree

from science.hazards.density import (
    filter_accepted_boulders,
    integral_window_sum,
    window_dimensions_cells,
)
from science.hazards.grid import MetricAnalysisGrid
from science.schemas.contracts import BoulderCatalogueRecord


@dataclass(frozen=True)
class RockAbundanceResult:
    """Outputs separating mapped visible polygon union abundance from total true geological rocks."""

    cell_mapped_rock_area_m2: np.ndarray  # float64 (H, W) clipped union area within observed cells
    window_rock_abundance_fraction: np.ndarray  # float32 (H, W) NaN where insufficient coverage
    window_rock_abundance_percent: np.ndarray  # float32 (H, W)
    total_mapped_rock_area_m2: float
    total_unioned_polygon_count: int
    total_observed_area_m2: float
    global_mapped_rock_fraction: float
    global_mapped_rock_percent: float
    runtime_ms: float
    distinction_note: str = (
        "Mapped visible rock abundance from polygon unary_union ONLY; "
        "excludes sub-detectability-floor and unobserved/occluded geological rocks."
    )
    summary: dict[str, Any] = field(default_factory=dict)


def boulder_metric_polygon(
    rec: BoulderCatalogueRecord,
    grid: MetricAnalysisGrid,
) -> Polygon | None:
    """Return boulder footprint Shapely Polygon in `grid`'s planar CRS metres."""
    if grid.coordinate_system_mode == "lunar_georeferenced":
        pts = rec.polygon_projected_m
    else:
        if rec.gsd_m_per_px is None:
            return None
        pts = [[float(p[0]) * rec.gsd_m_per_px, float(-p[1]) * rec.gsd_m_per_px] for p in rec.polygon_px]
    if not pts or len(pts) < 3:
        return None
    poly = Polygon([(float(p[0]), float(p[1])) for p in pts])
    if not poly.is_valid:
        poly = poly.buffer(0)
    if poly.is_empty or poly.area <= 0:
        return None
    return poly


def _clip_to_grid_observed_footprint(grid: MetricAnalysisGrid, geom: Any) -> Any:
    minx, miny, maxx, maxy = grid.bounds_projected_m
    aoi = box(minx, miny, maxx, maxy)
    return geom.intersection(aoi)


def _extract_polygons(geom: Any) -> list[Polygon]:
    if geom is None or geom.is_empty:
        return []
    if isinstance(geom, Polygon):
        return [geom] if geom.area > 0 else []
    if isinstance(geom, MultiPolygon):
        return [g for g in geom.geoms if isinstance(g, Polygon) and g.area > 0]
    if hasattr(geom, "geoms"):
        out: list[Polygon] = []
        for g in geom.geoms:
            out.extend(_extract_polygons(g))
        return out
    return []


def compute_rock_abundance(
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
) -> RockAbundanceResult:
    """Compute non-overlapping union rock area fraction globally and per moving window."""
    t0 = time.perf_counter()
    accepted = filter_accepted_boulders(
        records,
        min_diameter_m=min_diameter_m,
        min_confidence=min_confidence,
        include_below_detectability_floor=include_below_detectability_floor,
        diameter_field=diameter_field,
    )

    polys: list[Polygon] = []
    for rec in accepted:
        poly = boulder_metric_polygon(rec, grid)
        if poly is not None:
            polys.append(poly)

    cell_rock_map_m2 = np.zeros((grid.height, grid.width), dtype=np.float64)
    if polys:
        unioned = _clip_to_grid_observed_footprint(grid, unary_union(polys))
        union_parts = _extract_polygons(unioned)
    else:
        union_parts = []

    # Exact sub-pixel cell intersection via STRtree over unioned boulder components
    if union_parts:
        tree = STRtree(union_parts)
        for comp in union_parts:
            bminx, bminy, bmaxx, bmaxy = comp.bounds
            c0 = max(0, int(math.floor((bminx - grid.transform.c) / grid.cell_size_x_m)))
            c1 = min(grid.width, int(math.ceil((bmaxx - grid.transform.c) / grid.cell_size_x_m)) + 1)
            r0 = max(0, int(math.floor((grid.transform.f - bmaxy) / grid.cell_size_y_m)))
            r1 = min(grid.height, int(math.ceil((grid.transform.f - bminy) / grid.cell_size_y_m)) + 1)
            for rr in range(r0, r1):
                y_top = grid.transform.f - rr * grid.cell_size_y_m
                y_bot = y_top - grid.cell_size_y_m
                for cc in range(c0, c1):
                    if not bool(grid.observed_mask[rr, cc]):
                        continue
                    x_left = grid.transform.c + cc * grid.cell_size_x_m
                    x_right = x_left + grid.cell_size_x_m
                    cell_box = box(x_left, y_bot, x_right, y_top)
                    if not comp.intersects(cell_box):
                        continue
                    inter = comp.intersection(cell_box)
                    if not inter.is_empty and inter.area > 0:
                        # Scale CRS planar intersection area into spherical surface m^2 cleanly
                        scale = grid.cell_surface_area_m2[rr, cc] / grid.nominal_cell_area_m2
                        cell_rock_map_m2[rr, cc] += float(inter.area) * scale
        # Guard floating rounding <= cell surface area
        cell_rock_map_m2 = np.minimum(cell_rock_map_m2, grid.cell_surface_area_m2)

    kx, ky = window_dimensions_cells(grid, window_width_m, window_height_m)
    nominal_area_m2 = float(kx * grid.cell_size_x_m * ky * grid.cell_size_y_m)
    valid_area_per_cell = np.where(grid.observed_mask, grid.cell_surface_area_m2, 0.0)
    win_valid_area = integral_window_sum(valid_area_per_cell, kx, ky)
    win_rock_area = integral_window_sum(cell_rock_map_m2, kx, ky)
    cov_frac = win_valid_area / nominal_area_m2
    cov_ok = grid.observed_mask & (cov_frac >= float(min_valid_coverage_fraction)) & (win_valid_area > 0.0)

    frac_grid = np.full((grid.height, grid.width), np.nan, dtype=np.float32)
    pct_grid = np.full((grid.height, grid.width), np.nan, dtype=np.float32)
    if np.any(cov_ok):
        frac_vals = np.clip(win_rock_area[cov_ok] / win_valid_area[cov_ok], 0.0, 1.0)
        frac_grid[cov_ok] = frac_vals.astype(np.float32)
        pct_grid[cov_ok] = (frac_vals * 100.0).astype(np.float32)

    total_rock_area = float(cell_rock_map_m2[grid.observed_mask].sum())
    total_obs_area = float(grid.observed_area_m2)
    global_frac = (total_rock_area / total_obs_area) if total_obs_area > 0 else 0.0
    valid_pcts = pct_grid[cov_ok]
    runtime_ms = (time.perf_counter() - t0) * 1000.0

    return RockAbundanceResult(
        cell_mapped_rock_area_m2=cell_rock_map_m2,
        window_rock_abundance_fraction=frac_grid,
        window_rock_abundance_percent=pct_grid,
        total_mapped_rock_area_m2=round(total_rock_area, 4),
        total_unioned_polygon_count=len(union_parts),
        total_observed_area_m2=round(total_obs_area, 4),
        global_mapped_rock_fraction=round(global_frac, 6),
        global_mapped_rock_percent=round(global_frac * 100.0, 4),
        runtime_ms=round(runtime_ms, 3),
        summary={
            "mapped_rock_area_m2": round(total_rock_area, 4),
            "observed_area_m2": round(total_obs_area, 4),
            "global_mapped_rock_fraction": round(global_frac, 6),
            "global_mapped_rock_percent": round(global_frac * 100.0, 4),
            "window_rock_percent_median": round(float(np.median(valid_pcts)), 4) if valid_pcts.size else None,
            "window_rock_percent_p95": round(float(np.percentile(valid_pcts, 95)), 4) if valid_pcts.size else None,
            "window_rock_percent_max": round(float(valid_pcts.max()), 4) if valid_pcts.size else None,
        },
    )
