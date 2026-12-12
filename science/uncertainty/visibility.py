"""Provisional image-based visibility and shadow-suspect proxy assessment (Task 03).

Operates on native-resolution source imagery BEFORE aligning to the Stage 03 metric
analysis grid:
- Intensity histogram percentiles & Otsu-like/quantile adaptive dark segmentation.
- Local contrast (rolling neighborhood standard deviation via O(H*W) integral images).
- Morphological smoothing + connected component cleanup for dark-region candidates.
- Explicitly distinguishes:
    0: OUTSIDE_VALID_COVERAGE
    1: CLEARLY_OBSERVABLE
    2: CANDIDATE_SHADOW_OBSCURED  (provisional proxy; NOT physical validated shadow without solar geometry)
    3: LOW_CONTRAST_AMBIGUOUS
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from scipy.ndimage import binary_closing, binary_opening, label

from science.geospatial.raster import RasterProduct
from science.hazards.density import integral_window_sum
from science.hazards.grid import MetricAnalysisGrid

VISIBILITY_CLASS_CODES: dict[str, int] = {
    "OUTSIDE_VALID_COVERAGE": 0,
    "CLEARLY_OBSERVABLE": 1,
    "CANDIDATE_SHADOW_OBSCURED": 2,
    "LOW_CONTRAST_AMBIGUOUS": 3,
}
VISIBILITY_CODE_TO_NAME: dict[int, str] = {v: k for k, v in VISIBILITY_CLASS_CODES.items()}


@dataclass(frozen=True)
class VisibilityConfig:
    """Configurable thresholds for provisional radiometric visibility segmentation."""

    version: str = "v3.1-visibility-proxy"
    local_contrast_window_px: int = 15
    dark_quantile: float = 0.08
    min_abs_dark_dn: float = 12.0
    max_abs_dark_dn: float = 30.0
    low_contrast_quantile: float = 0.08
    min_local_contrast_std: float = 3.5
    min_dark_component_px: int = 16
    has_validated_solar_geometry: bool = False
    solar_incidence_deg: float | None = None
    solar_azimuth_deg: float | None = None


@dataclass(frozen=True)
class VisibilityAssessmentResult:
    """Native-resolution and analysis-grid visibility proxy assessment."""

    is_provisional_proxy: bool
    visibility_proxy_native: np.ndarray  # uint8 (src_H, src_W)
    visibility_proxy_grid: np.ndarray  # uint8 (grid_H, grid_W)
    visibility_quality_grid: np.ndarray  # float32 [0, 1] descriptive radiometric quality; NaN outside
    local_contrast_grid: np.ndarray  # float32 local std; NaN outside
    candidate_shadow_component_count: int
    adaptive_dark_threshold_dn: float
    adaptive_contrast_threshold_std: float
    runtime_ms: float
    caveat: str
    summary: dict[str, Any] = field(default_factory=dict)


def _otsu_threshold(values: np.ndarray) -> float:
    """Pure NumPy 256-bin Otsu intensity threshold over valid uint8-scaled pixels."""
    if values.size == 0:
        return 0.0
    hist, bin_edges = np.histogram(values, bins=256, range=(0.0, 255.0))
    hist = hist.astype(np.float64)
    total = hist.sum()
    if total <= 0:
        return 0.0
    bin_centers = 0.5 * (bin_edges[:-1] + bin_edges[1:])
    weight1 = np.cumsum(hist)
    weight2 = total - weight1
    mean1 = np.cumsum(hist * bin_centers) / np.maximum(weight1, 1e-12)
    mean2 = (np.cumsum((hist * bin_centers)[::-1]) / np.maximum(weight2[::-1], 1e-12))[::-1]
    between_var = weight1[:-1] * weight2[:-1] * ((mean1[:-1] - mean2[1:]) ** 2)
    if between_var.size == 0:
        return 0.0
    return float(bin_centers[int(np.argmax(between_var))])


def _resample_nearest_grid(
    native_arr: np.ndarray,
    src_raster: RasterProduct,
    grid: MetricAnalysisGrid,
) -> np.ndarray:
    """Nearest-neighbor alignment from native imagery pixel space onto `MetricAnalysisGrid`."""
    sh, sw = native_arr.shape
    xx, yy = grid.cell_centers_projected()
    if src_raster.transform is not None and grid.coordinate_system_mode == "lunar_georeferenced":
        tr = src_raster.transform
        det = tr.determinant
        dx = xx - tr.c
        dy = yy - tr.f
        sc = np.floor((tr.e * dx - tr.b * dy) / det).astype(np.intp)
        sr = np.floor((-tr.d * dx + tr.a * dy) / det).astype(np.intp)
    else:
        gsd = float(src_raster.nominal_gsd_m_per_px or 1.0)
        sc = np.floor(xx / gsd).astype(np.intp)
        sr = np.floor(-yy / gsd).astype(np.intp)
    inside = (sc >= 0) & (sc < sw) & (sr >= 0) & (sr < sh)
    sc_safe = np.clip(sc, 0, sw - 1)
    sr_safe = np.clip(sr, 0, sh - 1)
    sampled = native_arr[sr_safe, sc_safe]
    if np.issubdtype(sampled.dtype, np.floating):
        return np.where(inside & grid.observed_mask, sampled, np.nan).astype(np.float32)
    return np.where(inside & grid.observed_mask, sampled, 0).astype(native_arr.dtype)


def assess_visibility_proxy(
    grid: MetricAnalysisGrid,
    source_raster: RasterProduct | None,
    *,
    config: VisibilityConfig | None = None,
) -> VisibilityAssessmentResult:
    """Classify imagery into observable, dark/shadow-suspect, low-contrast, or unobserved terrain."""
    t0 = time.perf_counter()
    cfg = config or VisibilityConfig()

    if source_raster is None or int(source_raster.valid_mask.sum()) == 0:
        empty_u8 = np.zeros((grid.height, grid.width), dtype=np.uint8)
        empty_f = np.full((grid.height, grid.width), np.nan, dtype=np.float32)
        return VisibilityAssessmentResult(
            is_provisional_proxy=True,
            visibility_proxy_native=np.zeros((1, 1), dtype=np.uint8),
            visibility_proxy_grid=empty_u8,
            visibility_quality_grid=empty_f,
            local_contrast_grid=empty_f,
            candidate_shadow_component_count=0,
            adaptive_dark_threshold_dn=0.0,
            adaptive_contrast_threshold_std=0.0,
            runtime_ms=round((time.perf_counter() - t0) * 1000.0, 3),
            caveat="Source imagery missing: visibility unavailable.",
            summary={"imagery_available": False},
        )

    # Extract 2D luminance at NATIVE source resolution
    if source_raster.count == 1:
        img = source_raster.data[0].astype(np.float64)
    else:
        img = np.mean(source_raster.data[:3].astype(np.float64), axis=0)
    valid = source_raster.valid_mask & np.isfinite(img)
    valid_vals = img[valid]

    # Histogram statistics & adaptive dark threshold (clamped combination of Otsu low lobe & quantile)
    otsu = _otsu_threshold(valid_vals)
    q_dark = float(np.percentile(valid_vals, cfg.dark_quantile * 100.0))
    # Shadow regions sit well below median luminance; keep threshold anchored strictly below p50
    p50 = float(np.percentile(valid_vals, 50.0))
    dark_thresh = max(cfg.min_abs_dark_dn, min(cfg.max_abs_dark_dn, min(q_dark, 0.55 * otsu, 0.55 * p50)))

    # Local contrast (exact moving-window standard deviation via O(H*W) integral images)
    win = max(3, int(cfg.local_contrast_window_px))
    img_clean = np.where(valid, img, 0.0)
    sum_val = integral_window_sum(img_clean, win, win)
    sum_sq = integral_window_sum(img_clean * img_clean, win, win)
    cnt = integral_window_sum(valid.astype(np.float64), win, win)
    mean_local = sum_val / np.maximum(cnt, 1.0)
    var_local = np.maximum(0.0, (sum_sq / np.maximum(cnt, 1.0)) - (mean_local * mean_local))
    std_local = np.sqrt(var_local)
    std_local = np.where(valid, std_local, np.nan)

    valid_stds = std_local[valid & np.isfinite(std_local)]
    q_contrast = float(np.percentile(valid_stds, cfg.low_contrast_quantile * 100.0)) if valid_stds.size else cfg.min_local_contrast_std
    contrast_thresh = min(cfg.min_local_contrast_std, max(1.0, q_contrast))

    # Segment candidate dark regions & smooth with morphological open/close + min area filter
    raw_dark = valid & (img <= dark_thresh)
    cleaned_dark = binary_opening(raw_dark, structure=np.ones((3, 3), dtype=bool))
    cleaned_dark = binary_closing(cleaned_dark, structure=np.ones((3, 3), dtype=bool)) & valid

    labeled, n_comp = label(cleaned_dark)
    shadow_mask = np.zeros_like(valid, dtype=bool)
    kept_components = 0
    if n_comp > 0:
        counts = np.bincount(labeled.ravel())
        keep_ids = np.where(counts[1:] >= cfg.min_dark_component_px)[0] + 1
        if keep_ids.size > 0:
            shadow_mask = np.isin(labeled, keep_ids)
            kept_components = int(keep_ids.size)

    low_contrast_mask = valid & (~shadow_mask) & (std_local < contrast_thresh)

    vis_native = np.zeros(img.shape, dtype=np.uint8)
    vis_native[valid] = VISIBILITY_CLASS_CODES["CLEARLY_OBSERVABLE"]
    vis_native[low_contrast_mask] = VISIBILITY_CLASS_CODES["LOW_CONTRAST_AMBIGUOUS"]
    vis_native[shadow_mask] = VISIBILITY_CLASS_CODES["CANDIDATE_SHADOW_OBSCURED"]

    # Descriptive visibility quality proxy [0, 1] scaled by p95 local contrast (NOT a probability!)
    p95_std = float(np.percentile(valid_stds, 95.0)) if valid_stds.size else 20.0
    qual_native = np.clip(std_local / max(p95_std, 1e-6), 0.0, 1.0)
    qual_native = np.where(shadow_mask, qual_native * 0.25, qual_native)
    qual_native = np.where(valid, qual_native, np.nan).astype(np.float32)

    # Align to analysis grid cleanly
    vis_grid = _resample_nearest_grid(vis_native, source_raster, grid).astype(np.uint8)
    vis_grid[~grid.observed_mask] = VISIBILITY_CLASS_CODES["OUTSIDE_VALID_COVERAGE"]
    qual_grid = _resample_nearest_grid(qual_native, source_raster, grid)
    contrast_grid = _resample_nearest_grid(std_local.astype(np.float32), source_raster, grid)

    obs_cnt = max(1, int(grid.observed_mask.sum()))
    clear_cnt = int((vis_grid == VISIBILITY_CLASS_CODES["CLEARLY_OBSERVABLE"]).sum())
    shad_cnt = int((vis_grid == VISIBILITY_CLASS_CODES["CANDIDATE_SHADOW_OBSCURED"]).sum())
    lowc_cnt = int((vis_grid == VISIBILITY_CLASS_CODES["LOW_CONTRAST_AMBIGUOUS"]).sum())

    caveat = (
        "Provisional image-based radiometric visibility proxy ONLY (dark pixels and low local contrast do NOT verify physical shadow geometry without solar incidence/azimuth & shadow truth)."
        if not cfg.has_validated_solar_geometry
        else "Solar-geometry-informed visibility mask."
    )
    return VisibilityAssessmentResult(
        is_provisional_proxy=not cfg.has_validated_solar_geometry,
        visibility_proxy_native=vis_native,
        visibility_proxy_grid=vis_grid,
        visibility_quality_grid=qual_grid,
        local_contrast_grid=contrast_grid,
        candidate_shadow_component_count=kept_components,
        adaptive_dark_threshold_dn=round(dark_thresh, 3),
        adaptive_contrast_threshold_std=round(contrast_thresh, 3),
        runtime_ms=round((time.perf_counter() - t0) * 1000.0, 3),
        caveat=caveat,
        summary={
            "is_provisional_proxy": not cfg.has_validated_solar_geometry,
            "adaptive_dark_threshold_dn": round(dark_thresh, 3),
            "adaptive_contrast_threshold_std": round(contrast_thresh, 3),
            "candidate_shadow_component_count": kept_components,
            "observed_cells": obs_cnt,
            "clearly_observable_cells": clear_cnt,
            "clearly_observable_pct": round(clear_cnt / obs_cnt * 100.0, 3),
            "candidate_shadow_cells": shad_cnt,
            "candidate_shadow_pct": round(shad_cnt / obs_cnt * 100.0, 3),
            "low_contrast_cells": lowc_cnt,
            "low_contrast_pct": round(lowc_cnt / obs_cnt * 100.0, 3),
        },
    )
