"""Obstacle occupancy, SciPy EDT clearance screening, and exact Shapely clearance validation."""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any, Sequence

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt
from shapely.geometry import Point, Polygon
from shapely.ops import unary_union
from shapely.strtree import STRtree

from science.hazards.abundance import boulder_metric_polygon
from science.hazards.density import filter_accepted_boulders
from science.hazards.grid import MetricAnalysisGrid
from science.schemas.contracts import BoulderCatalogueRecord


@dataclass(frozen=True)
class ClearanceAnalysisResult:
    """Rasterized obstacle occupancy, screening distances, and exact Shapely validation."""

    obstacle_occupancy: np.ndarray  # uint8 (H, W): 0=clear_of_mapped_obstacles, 1=mapped_obstacle, 2=forbidden_zone, 255=unobserved
    distance_to_obstacle_m: np.ndarray  # float32 (H, W) NaN where unobserved
    distance_to_unknown_m: np.ndarray  # float32 (H, W) distance to nearest unobserved boundary (0 at boundary)
    available_clearance_m: np.ndarray  # float32 (H, W) min(distance_to_obstacle_m, distance_to_unknown_m)
    obstacle_buffer_m: float
    proven_obstacle_free_terrain: bool
    validation_vs_exact: dict[str, Any]
    runtime_ms: float
    note: str = (
        "Clearance is distance to MAPPED obstacles and unknown boundaries ONLY; "
        "does NOT verify terrain is free of unmapped sub-detectability boulders."
    )


def _rasterize_polygons_to_grid(
    polys: Sequence[Polygon],
    grid: MetricAnalysisGrid,
) -> np.ndarray:
    """Rasterize Shapely polygons cleanly onto `grid` pixel coordinates."""
    if not polys:
        return np.zeros((grid.height, grid.width), dtype=bool)
    img = Image.new("L", (grid.width, grid.height), 0)
    draw = ImageDraw.Draw(img)
    det = grid.transform.determinant
    for poly in polys:
        pts_px: list[tuple[float, float]] = []
        for x_m, y_m in poly.exterior.coords:
            dx = x_m - grid.transform.c
            dy = y_m - grid.transform.f
            col = (grid.transform.e * dx - grid.transform.b * dy) / det
            row = (-grid.transform.d * dx + grid.transform.a * dy) / det
            pts_px.append((col, row))
        if len(pts_px) >= 3:
            draw.polygon(pts_px, outline=1, fill=1)
    return np.asarray(img, dtype=bool)


def compute_exact_clearance_shapely(
    points_m: Sequence[tuple[float, float]],
    obstacle_polys_m: Sequence[Polygon],
    *,
    obstacle_buffer_m: float = 0.0,
    forbidden_polys_m: Sequence[Polygon] = (),
) -> np.ndarray:
    """Compute exact Euclidean distance from `(x_m, y_m)` points to buffered obstacle & forbidden polygons."""
    all_obs: list[Polygon] = []
    for p in obstacle_polys_m:
        bp = p.buffer(obstacle_buffer_m) if obstacle_buffer_m > 0 else p
        if not bp.is_empty:
            all_obs.append(bp)
    for fp in forbidden_polys_m:
        if not fp.is_empty:
            all_obs.append(fp)

    if not all_obs:
        return np.full(len(points_m), float("inf"), dtype=np.float64)

    tree = STRtree(all_obs)
    out = np.empty(len(points_m), dtype=np.float64)
    for idx, (px, py) in enumerate(points_m):
        pt = Point(px, py)
        nearest_idx = tree.nearest(pt)
        nearest_geom = all_obs[int(nearest_idx)]
        out[idx] = float(pt.distance(nearest_geom))
    return out


def compare_raster_vs_exact_clearance(
    grid: MetricAnalysisGrid,
    raster_dist_m: np.ndarray,
    obstacle_polys_m: Sequence[Polygon],
    *,
    obstacle_buffer_m: float = 0.0,
    forbidden_polys_m: Sequence[Polygon] = (),
    sample_limit: int = 250,
    seed: int = 42,
) -> dict[str, Any]:
    """Benchmark raster EDT clearance error against exact Shapely STRtree distances."""
    obs_coords = np.argwhere(grid.observed_mask)
    if obs_coords.size == 0 or (not obstacle_polys_m and not forbidden_polys_m):
        return {
            "sample_count": 0,
            "mae_m": 0.0,
            "rmse_m": 0.0,
            "p95_abs_error_m": 0.0,
            "max_abs_error_m": 0.0,
            "theoretical_half_diag_m": round(0.5 * math.hypot(grid.cell_size_x_m, grid.cell_size_y_m), 4),
        }

    rng = np.random.default_rng(seed)
    n_pick = min(sample_limit, len(obs_coords))
    chosen = obs_coords[rng.choice(len(obs_coords), size=n_pick, replace=False)]

    pts_m: list[tuple[float, float]] = []
    r_vals: list[float] = []
    for r, c in chosen:
        xm, ym = grid.transform.forward(float(c), float(r), offset="center")
        pts_m.append((xm, ym))
        r_vals.append(float(raster_dist_m[r, c]))

    exact_vals = compute_exact_clearance_shapely(
        pts_m,
        obstacle_polys_m,
        obstacle_buffer_m=obstacle_buffer_m,
        forbidden_polys_m=forbidden_polys_m,
    )
    errs = np.abs(np.asarray(r_vals, dtype=np.float64) - exact_vals)
    finite_errs = errs[np.isfinite(errs)]
    return {
        "sample_count": int(finite_errs.size),
        "mae_m": round(float(finite_errs.mean()), 4) if finite_errs.size else 0.0,
        "rmse_m": round(float(np.sqrt(np.mean(finite_errs**2))), 4) if finite_errs.size else 0.0,
        "p95_abs_error_m": round(float(np.percentile(finite_errs, 95)), 4) if finite_errs.size else 0.0,
        "max_abs_error_m": round(float(finite_errs.max()), 4) if finite_errs.size else 0.0,
        "theoretical_half_diag_m": round(0.5 * math.hypot(grid.cell_size_x_m, grid.cell_size_y_m), 4),
    }


def compute_obstacle_and_clearance(
    grid: MetricAnalysisGrid,
    records: Sequence[BoulderCatalogueRecord],
    *,
    obstacle_buffer_m: float = 0.0,
    forbidden_polygons_m: Sequence[Polygon] = (),
    min_diameter_m: float | None = None,
    min_confidence: float | None = None,
    include_below_detectability_floor: bool = True,
    diameter_field: str = "feret_max_m",
    detector_scientifically_optimized: bool = False,
) -> ClearanceAnalysisResult:
    """Generate rasterized occupancy, EDT distance-to-obstacle, unknown boundary distance, and validation."""
    t0 = time.perf_counter()
    if obstacle_buffer_m < 0.0 or not math.isfinite(obstacle_buffer_m):
        raise ValueError(f"Invalid obstacle_buffer_m: {obstacle_buffer_m}")

    accepted = filter_accepted_boulders(
        records,
        min_diameter_m=min_diameter_m,
        min_confidence=min_confidence,
        include_below_detectability_floor=include_below_detectability_floor,
        diameter_field=diameter_field,
    )
    raw_polys: list[Polygon] = []
    buffered_polys: list[Polygon] = []
    for rec in accepted:
        p = boulder_metric_polygon(rec, grid)
        if p is not None:
            raw_polys.append(p)
            bp = p.buffer(obstacle_buffer_m) if obstacle_buffer_m > 0 else p
            if isinstance(bp, Polygon) and not bp.is_empty:
                buffered_polys.append(bp)

    obs_mask_grid = _rasterize_polygons_to_grid(buffered_polys, grid) & grid.observed_mask
    forb_mask_grid = _rasterize_polygons_to_grid(forbidden_polygons_m, grid) & grid.observed_mask

    occupancy = np.zeros((grid.height, grid.width), dtype=np.uint8)
    occupancy[obs_mask_grid] = 1
    occupancy[forb_mask_grid] = 2
    occupancy[~grid.observed_mask] = 255

    any_obstacle = obs_mask_grid | forb_mask_grid
    if np.any(any_obstacle):
        dist_obs = distance_transform_edt(
            ~any_obstacle,
            sampling=(grid.cell_size_y_m, grid.cell_size_x_m),
        ).astype(np.float32)
    else:
        max_diag = math.hypot(grid.width * grid.cell_size_x_m, grid.height * grid.cell_size_y_m)
        dist_obs = np.full((grid.height, grid.width), float("inf"), dtype=np.float32)

    # Compute distance to unobserved terrain or raster exterior boundary separately (pad by 1 unobserved cell!)
    padded_obs = np.pad(grid.observed_mask, pad_width=1, mode="constant", constant_values=False)
    dist_unk_padded = distance_transform_edt(
        padded_obs,
        sampling=(grid.cell_size_y_m, grid.cell_size_x_m),
    )
    dist_unk = dist_unk_padded[1:-1, 1:-1].astype(np.float32)

    dist_obs = np.where(grid.observed_mask, dist_obs, np.nan).astype(np.float32)
    dist_unk = np.where(grid.observed_mask, dist_unk, np.nan).astype(np.float32)
    avail_clearance = np.where(grid.observed_mask, np.minimum(dist_obs, dist_unk), np.nan).astype(np.float32)

    val_stats = compare_raster_vs_exact_clearance(
        grid,
        dist_obs,
        raw_polys,
        obstacle_buffer_m=obstacle_buffer_m,
        forbidden_polys_m=forbidden_polygons_m,
    )
    runtime_ms = (time.perf_counter() - t0) * 1000.0
    return ClearanceAnalysisResult(
        obstacle_occupancy=occupancy,
        distance_to_obstacle_m=dist_obs,
        distance_to_unknown_m=dist_unk,
        available_clearance_m=avail_clearance,
        obstacle_buffer_m=float(obstacle_buffer_m),
        proven_obstacle_free_terrain=bool(detector_scientifically_optimized),
        validation_vs_exact=val_stats,
        runtime_ms=round(runtime_ms, 3),
    )
