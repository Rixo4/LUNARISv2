"""U07: Resolution-aware physical boulder measurement and mission compatibility.

Implements docs/TECHNICAL_LOCK.md section 3 & U07:
- Preserves native GSD (m/px) and native pixel measurements throughout inference.
- Computes maximum Feret diameter and equivalent circular diameter from visible
  projected polygon outlines.
- Never infers height, buried extent, or volume.
- Never presents image upscaling as recovery of missing physical information.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np
from shapely.geometry import Polygon


PROVISIONAL_MIN_DETECTABLE_PX = 5.0


@dataclass(frozen=True)
class BoulderMeasurement:
    """Physical and pixel-space measurements for a single detected boulder outline."""

    pixel_area: float
    bbox_width_px: float
    bbox_height_px: float
    bbox_max_dim_px: float
    feret_max_px: float
    equivalent_diameter_px: float
    gsd_m_per_px: float | None
    area_m2: float | None
    feret_max_m: float | None
    equivalent_diameter_m: float | None
    above_provisional_5px_band: bool
    native_upscaled: bool = False
    warning: str | None = None


def max_feret_diameter_px(coords_px: np.ndarray) -> float:
    """Compute exact maximum pairwise Euclidean distance among polygon hull vertices (in pixels)."""
    if coords_px.ndim != 2 or len(coords_px) < 2:
        return 0.0
    try:
        poly = Polygon(coords_px)
        hull = poly.convex_hull
        pts = np.asarray(hull.exterior.coords, dtype=np.float64) if hasattr(hull, "exterior") else coords_px
    except Exception:
        pts = np.asarray(coords_px, dtype=np.float64)

    if len(pts) < 2:
        return 0.0
    diff = pts[:, None, :] - pts[None, :, :]
    dist_sq = np.sum(diff * diff, axis=-1)
    return float(math.sqrt(float(np.max(dist_sq))))


def measure_boulder_polygon(
    polygon_px: np.ndarray | list[tuple[float, float]],
    gsd_m_per_px: float | None = None,
    upscale_factor: float = 1.0,
) -> BoulderMeasurement:
    """Measure a single boulder polygon in native pixels and (if isotropic GSD given) metres.

    If ``upscale_factor > 1.0``, coordinates are normalized back to native pixels before
    evaluating the 5-pixel detectability band so upscaling never masquerades as extra
    spatial detail.
    """
    pts = np.asarray(polygon_px, dtype=np.float64)
    if pts.ndim != 2 or pts.shape[0] < 3 or pts.shape[1] != 2:
        raise ValueError("polygon_px must have shape (N, 2) with N >= 3.")
    if not np.all(np.isfinite(pts)):
        raise ValueError("polygon_px contains non-finite coordinates.")
    if upscale_factor <= 0 or not math.isfinite(upscale_factor):
        raise ValueError(f"Invalid upscale_factor: {upscale_factor}")

    # Convert to native pixel space if image was rescaled for inference
    native_pts = pts / upscale_factor if upscale_factor != 1.0 else pts
    poly = Polygon(native_pts)
    if not poly.is_valid:
        poly = poly.buffer(0)
    pixel_area = float(poly.area)
    minx, miny, maxx, maxy = poly.bounds if pixel_area > 0 else (
        float(native_pts[:, 0].min()),
        float(native_pts[:, 1].min()),
        float(native_pts[:, 0].max()),
        float(native_pts[:, 1].max()),
    )
    bbox_w = float(max(0.0, maxx - minx))
    bbox_h = float(max(0.0, maxy - miny))
    bbox_max = max(bbox_w, bbox_h)
    feret_px = max_feret_diameter_px(native_pts)
    eq_diam_px = 2.0 * math.sqrt(pixel_area / math.pi) if pixel_area > 0 else 0.0

    warning: str | None = None
    area_m2: float | None = None
    feret_m: float | None = None
    eq_diam_m: float | None = None

    if gsd_m_per_px is not None:
        if not math.isfinite(gsd_m_per_px) or gsd_m_per_px <= 0:
            raise ValueError(f"Invalid gsd_m_per_px: {gsd_m_per_px}")
        area_m2 = pixel_area * (gsd_m_per_px**2)
        feret_m = feret_px * gsd_m_per_px
        eq_diam_m = 2.0 * math.sqrt(area_m2 / math.pi) if area_m2 > 0 else 0.0
    else:
        warning = "Missing GSD metadata: physical metre measurements unavailable (image-local pixel units only)."

    return BoulderMeasurement(
        pixel_area=round(pixel_area, 4),
        bbox_width_px=round(bbox_w, 4),
        bbox_height_px=round(bbox_h, 4),
        bbox_max_dim_px=round(bbox_max, 4),
        feret_max_px=round(feret_px, 4),
        equivalent_diameter_px=round(eq_diam_px, 4),
        gsd_m_per_px=round(float(gsd_m_per_px), 6) if gsd_m_per_px is not None else None,
        area_m2=round(area_m2, 6) if area_m2 is not None else None,
        feret_max_m=round(feret_m, 4) if feret_m is not None else None,
        equivalent_diameter_m=round(eq_diam_m, 4) if eq_diam_m is not None else None,
        above_provisional_5px_band=bool(max(bbox_max, feret_px) >= PROVISIONAL_MIN_DETECTABLE_PX),
        native_upscaled=upscale_factor > 1.0,
        warning=warning,
    )


def summarize_detectability_by_gsd(
    gsd_m_per_px: float | None,
    min_detectable_px: float = PROVISIONAL_MIN_DETECTABLE_PX,
) -> dict[str, Any]:
    """Report provisional physical detectability limit for a given native GSD."""
    if gsd_m_per_px is None or not math.isfinite(gsd_m_per_px) or gsd_m_per_px <= 0:
        return {
            "gsd_m_per_px": None,
            "min_detectable_px": min_detectable_px,
            "min_detectable_diameter_m": None,
            "status": "missing_gsd_metadata",
        }
    return {
        "gsd_m_per_px": float(gsd_m_per_px),
        "min_detectable_px": float(min_detectable_px),
        "min_detectable_diameter_m": round(float(gsd_m_per_px) * float(min_detectable_px), 4),
        "status": "provisional_band_only",
    }
