"""Candidate dark-region segmentation & shadow morphology extraction (Task 04)."""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from scipy.ndimage import label
from shapely.geometry import Polygon

from science.geospatial.raster import RasterProduct
from science.hazards.grid import MetricAnalysisGrid
from science.photometry.solar_geometry import SolarGeometrySpec
from science.uncertainty.visibility import (
    VISIBILITY_CLASS_CODES,
    VisibilityAssessmentResult,
    VisibilityConfig,
    assess_visibility_proxy,
)


@dataclass(frozen=True)
class ShadowCandidateComponent:
    """Extracted connected dark component with shape, clipping, and solar alignment descriptors."""

    component_id: int
    pixel_area: float
    bbox_px: tuple[float, float, float, float]
    centroid_px: tuple[float, float]
    major_axis_px: float
    minor_axis_px: float
    orientation_px_deg: float  # orientation of major principal axis in image pixel coords
    mean_intensity_dn: float
    boundary_contrast_dn: float
    touches_image_edge: bool
    classification: str  # "CANDIDATE_COMPACT_SHADOW" | "CRATER_OR_TERRAIN_SCALE_DARK" | "AMBIGUOUS_LOW_CONTRAST"
    polygon_px: Polygon
    quality_flags: tuple[str, ...]


@dataclass(frozen=True)
class CandidateShadowDetectionResult:
    """Collection of candidate dark components kept distinct from verified shadows."""

    visibility_result: VisibilityAssessmentResult
    candidates: tuple[ShadowCandidateComponent, ...]
    candidate_label_map_native: np.ndarray  # int32 (H, W) 0=background
    solar_geometry_verified: bool
    runtime_ms: float
    summary: dict[str, Any] = field(default_factory=dict)


def detect_candidate_shadows(
    grid: MetricAnalysisGrid,
    source_raster: RasterProduct,
    *,
    visibility_result: VisibilityAssessmentResult | None = None,
    visibility_config: VisibilityConfig | None = None,
    solar_geometry: SolarGeometrySpec | None = None,
    max_compact_boulder_shadow_area_px: float = 2500.0,
    min_component_area_px: int = 4,
) -> CandidateShadowDetectionResult:
    """Extract connected dark components from native imagery, separating terrain/crater darks."""
    t0 = time.perf_counter()
    vis = visibility_result or assess_visibility_proxy(grid, source_raster, config=visibility_config)
    vis_native = vis.visibility_proxy_native
    sh, sw = vis_native.shape

    img = (
        source_raster.data[0].astype(np.float64)
        if source_raster.count == 1
        else np.mean(source_raster.data[:3].astype(np.float64), axis=0)
    )
    dark_mask = vis_native == VISIBILITY_CLASS_CODES["CANDIDATE_SHADOW_OBSCURED"]
    labeled, n_comp = label(dark_mask)

    candidates: list[ShadowCandidateComponent] = []
    compact_cnt = 0
    terrain_cnt = 0
    lowc_cnt = 0

    for cid in range(1, n_comp + 1):
        ys, xs = np.where(labeled == cid)
        pix_cnt = int(ys.size)
        if pix_cnt < min_component_area_px:
            continue

        minx, maxx = float(xs.min()), float(xs.max() + 1)
        miny, maxy = float(ys.min()), float(ys.max() + 1)
        cx, cy = float(xs.mean() + 0.5), float(ys.mean() + 0.5)
        touches_edge = (xs.min() <= 1) or (ys.min() <= 1) or (xs.max() >= sw - 2) or (ys.max() >= sh - 2)

        # Principal axes via pixel coordinate covariance matrix
        if pix_cnt >= 3:
            coords = np.column_stack([xs.astype(np.float64) + 0.5 - cx, ys.astype(np.float64) + 0.5 - cy])
            cov = (coords.T @ coords) / max(1, pix_cnt)
            eigvals, eigvecs = np.linalg.eigh(cov)
            idx_order = np.argsort(eigvals)[::-1]
            l_maj = max(0.25, float(eigvals[idx_order[0]]))
            l_min = max(0.05, float(eigvals[idx_order[1]]))
            major_px = 4.0 * math.sqrt(l_maj)
            minor_px = 4.0 * math.sqrt(l_min)
            vec = eigvecs[:, idx_order[0]]
            orient_deg = math.degrees(math.atan2(vec[1], vec[0])) % 180.0
        else:
            major_px = max(maxx - minx, maxy - miny)
            minor_px = min(maxx - minx, maxy - miny)
            orient_deg = 0.0

        mean_dn = float(img[ys, xs].mean())
        # Surrounding 2 px ring contrast check
        r0 = max(0, int(miny) - 2)
        r1 = min(sh, int(maxy) + 2)
        c0 = max(0, int(minx) - 2)
        c1 = min(sw, int(maxx) + 2)
        patch_mask = labeled[r0:r1, c0:c1] != cid
        ring_vals = img[r0:r1, c0:c1][patch_mask & source_raster.valid_mask[r0:r1, c0:c1]]
        contrast_dn = float(ring_vals.mean() - mean_dn) if ring_vals.size > 0 else 0.0

        flags: list[str] = ["PROVISIONAL_DARK_REGION_ONLY"]
        if touches_edge:
            flags.append("CLIPPED_BY_IMAGE_EDGE")
        if contrast_dn < 5.0:
            flags.append("LOW_BOUNDARY_CONTRAST")

        fill_ratio = pix_cnt / max(1.0, (maxx - minx) * (maxy - miny))
        if pix_cnt > max_compact_boulder_shadow_area_px or (pix_cnt > 400 and fill_ratio < 0.30):
            comp_class = "CRATER_OR_TERRAIN_SCALE_DARK"
            flags.append("TERRAIN_OR_CRATER_SCALE_DARK")
            terrain_cnt += 1
        elif contrast_dn < 5.0:
            comp_class = "AMBIGUOUS_LOW_CONTRAST"
            lowc_cnt += 1
        else:
            comp_class = "CANDIDATE_COMPACT_SHADOW"
            compact_cnt += 1

        # Build bounding polygon from tight convex hull of foreground pixel centers
        from shapely.geometry import MultiPoint

        pts_xy = [(float(x) + 0.5, float(y) + 0.5) for x, y in zip(xs, ys)]
        hull = MultiPoint(pts_xy).convex_hull.buffer(0.5)
        poly_px = hull if isinstance(hull, Polygon) else MultiPoint(pts_xy).envelope.buffer(0.5)

        candidates.append(
            ShadowCandidateComponent(
                component_id=cid,
                pixel_area=float(pix_cnt),
                bbox_px=(minx, miny, maxx, maxy),
                centroid_px=(round(cx, 3), round(cy, 3)),
                major_axis_px=round(major_px, 3),
                minor_axis_px=round(minor_px, 3),
                orientation_px_deg=round(orient_deg, 3),
                mean_intensity_dn=round(mean_dn, 3),
                boundary_contrast_dn=round(contrast_dn, 3),
                touches_image_edge=touches_edge,
                classification=comp_class,
                polygon_px=poly_px,
                quality_flags=tuple(flags),
            )
        )

    solar_ok = bool(solar_geometry and solar_geometry.available)
    return CandidateShadowDetectionResult(
        visibility_result=vis,
        candidates=tuple(candidates),
        candidate_label_map_native=labeled.astype(np.int32),
        solar_geometry_verified=solar_ok,
        runtime_ms=round((time.perf_counter() - t0) * 1000.0, 3),
        summary={
            "total_dark_components": len(candidates),
            "compact_candidate_shadows": compact_cnt,
            "terrain_or_crater_scale_darks": terrain_cnt,
            "ambiguous_low_contrast_components": lowc_cnt,
            "solar_geometry_verified": solar_ok,
        },
    )
