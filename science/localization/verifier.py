"""RANSAC geometric verification & lunar footprint estimation."""
from __future__ import annotations

import math
from dataclasses import dataclass

import cv2
import numpy as np

from science.localization.matcher import FeatureMatchOutput
from science.localization.reference_index import ReferenceTileRecord


@dataclass
class RansacVerificationOutput:
    accepted: bool
    inlier_count: int
    inlier_ratio: float
    reprojection_rmse_px: float
    spatial_distribution: float
    estimated_scale: float
    estimated_orientation_deg: float
    estimated_gsd_m_per_px: float | None
    bounds_lonlat_deg: list[float] | None
    footprint_polygon: list[list[float]] | None
    center_lon_deg: float | None
    center_lat_deg: float | None
    confidence: float
    rejection_reason: str | None


def verify_geometric_match(
    query_shape: tuple[int, int],
    match: FeatureMatchOutput,
    ref_tile: ReferenceTileRecord,
    min_inliers: int = 12,
    max_rmse_px: float = 3.5,
    min_spatial_dist: float = 0.06,
) -> RansacVerificationOutput:
    """Estimate similarity/affine transform with RANSAC and validate geometric reliability."""
    qh, qw = query_shape
    if match.good_matches_count < 6:
        return RansacVerificationOutput(
            accepted=False,
            inlier_count=0,
            inlier_ratio=0.0,
            reprojection_rmse_px=999.0,
            spatial_distribution=0.0,
            estimated_scale=1.0,
            estimated_orientation_deg=0.0,
            estimated_gsd_m_per_px=None,
            bounds_lonlat_deg=None,
            footprint_polygon=None,
            center_lon_deg=None,
            center_lat_deg=None,
            confidence=0.0,
            rejection_reason=f"Insufficient local feature correspondences ({match.good_matches_count} < 6).",
        )

    M, inliers = cv2.estimateAffinePartial2D(
        match.src_pts,
        match.dst_pts,
        method=cv2.RANSAC,
        ransacReprojThreshold=max_rmse_px,
        maxIters=3000,
        confidence=0.995,
    )

    if M is None or inliers is None:
        return RansacVerificationOutput(
            accepted=False,
            inlier_count=0,
            inlier_ratio=0.0,
            reprojection_rmse_px=999.0,
            spatial_distribution=0.0,
            estimated_scale=1.0,
            estimated_orientation_deg=0.0,
            estimated_gsd_m_per_px=None,
            bounds_lonlat_deg=None,
            footprint_polygon=None,
            center_lon_deg=None,
            center_lat_deg=None,
            confidence=0.0,
            rejection_reason="RANSAC failed to converge on a consistent geometric transform.",
        )

    mask = inliers.ravel().astype(bool)
    inlier_count = int(mask.sum())
    inlier_ratio = float(inlier_count) / max(1, match.good_matches_count)

    if inlier_count < 4:
        return RansacVerificationOutput(
            accepted=False,
            inlier_count=inlier_count,
            inlier_ratio=inlier_ratio,
            reprojection_rmse_px=999.0,
            spatial_distribution=0.0,
            estimated_scale=1.0,
            estimated_orientation_deg=0.0,
            estimated_gsd_m_per_px=None,
            bounds_lonlat_deg=None,
            footprint_polygon=None,
            center_lon_deg=None,
            center_lat_deg=None,
            confidence=0.0,
            rejection_reason=f"Too few RANSAC inliers ({inlier_count}).",
        )

    src_in = match.src_pts[mask]
    dst_in = match.dst_pts[mask]
    ones = np.ones((len(src_in), 1), dtype=np.float32)
    proj = (M @ np.hstack([src_in, ones]).T).T
    errs = np.linalg.norm(proj - dst_in, axis=1)
    rmse_px = float(np.sqrt(np.mean(errs**2)))

    # Spatial spread of inliers across query image
    hull = cv2.convexHull(src_in.reshape(-1, 1, 2))
    hull_area = float(cv2.contourArea(hull))
    spatial_dist = hull_area / max(1.0, float(qw * qh))

    # Extract scale & rotation from similarity matrix [[a, -b, tx], [b, a, ty]]
    a, b = float(M[0, 0]), float(M[1, 0])
    scale = math.hypot(a, b)
    orientation_deg = math.degrees(math.atan2(b, a))

    # Strict acceptance gates
    effective_min_inliers = 10 if inlier_ratio >= 0.30 else min_inliers
    if inlier_count < effective_min_inliers:
        reason = f"Inlier count {inlier_count} below threshold ({effective_min_inliers})."
    elif rmse_px > max_rmse_px:
        reason = f"Reprojection RMSE {rmse_px:.2f} px exceeds limit ({max_rmse_px} px)."
    elif spatial_dist < min_spatial_dist:
        reason = f"Inliers spatially clustered (coverage {spatial_dist:.3f} < {min_spatial_dist})."
    elif scale < 0.2 or scale > 5.0:
        reason = f"Estimated scale {scale:.2f} outside valid range [0.2, 5.0]."
    else:
        reason = None

    if reason is not None:
        return RansacVerificationOutput(
            accepted=False,
            inlier_count=inlier_count,
            inlier_ratio=round(inlier_ratio, 4),
            reprojection_rmse_px=round(rmse_px, 3),
            spatial_distribution=round(spatial_dist, 4),
            estimated_scale=round(scale, 4),
            estimated_orientation_deg=round(orientation_deg, 2),
            estimated_gsd_m_per_px=None,
            bounds_lonlat_deg=None,
            footprint_polygon=None,
            center_lon_deg=None,
            center_lat_deg=None,
            confidence=0.0,
            rejection_reason=reason,
        )

    # Project query corners into reference tile pixel coords -> geographic lon/lat
    corners = np.array([[0.0, 0.0], [float(qw), 0.0], [float(qw), float(qh)], [0.0, float(qh)]], dtype=np.float32)
    c_ones = np.ones((4, 1), dtype=np.float32)
    ref_corners = (M @ np.hstack([corners, c_ones]).T).T

    w_deg, s_deg, e_deg, n_deg = ref_tile.bounds_lonlat_deg
    rw, rh = float(ref_tile.width_px), float(ref_tile.height_px)
    poly: list[list[float]] = []
    lons: list[float] = []
    lats: list[float] = []
    for rx, ry in ref_corners:
        lon = w_deg + (float(rx) / rw) * (e_deg - w_deg)
        lat = n_deg - (float(ry) / rh) * (n_deg - s_deg)
        poly.append([round(lon, 7), round(lat, 7)])
        lons.append(lon)
        lats.append(lat)
    poly.append(poly[0])

    bounds = [round(min(lons), 7), round(min(lats), 7), round(max(lons), 7), round(max(lats), 7)]
    center_lon = round((bounds[0] + bounds[2]) / 2.0, 7)
    center_lat = round((bounds[1] + bounds[3]) / 2.0, 7)
    est_gsd = round(ref_tile.resolution_m_per_px * scale, 3)

    conf = min(
        0.99,
        max(
            0.35,
            0.40 * min(1.0, inlier_count / 35.0)
            + 0.30 * min(1.0, inlier_ratio / 0.6)
            + 0.20 * max(0.0, 1.0 - rmse_px / max_rmse_px)
            + 0.10 * min(1.0, spatial_dist / 0.4),
        ),
    )

    return RansacVerificationOutput(
        accepted=True,
        inlier_count=inlier_count,
        inlier_ratio=round(inlier_ratio, 4),
        reprojection_rmse_px=round(rmse_px, 3),
        spatial_distribution=round(spatial_dist, 4),
        estimated_scale=round(scale, 4),
        estimated_orientation_deg=round(orientation_deg, 2),
        estimated_gsd_m_per_px=est_gsd,
        bounds_lonlat_deg=bounds,
        footprint_polygon=poly,
        center_lon_deg=center_lon,
        center_lat_deg=center_lat,
        confidence=round(conf, 4),
        rejection_reason=None,
    )
