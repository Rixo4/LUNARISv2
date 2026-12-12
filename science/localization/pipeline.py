"""End-to-end AI-assisted localization & manual spatial registration pipeline."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from science.localization.matcher import match_local_features
from science.localization.pds_lroc import (
    extract_lroc_observation_id,
    fetch_pds_lroc_observation,
    match_crop_in_pds_browse,
)
from science.localization.reference_index import (
    DEFAULT_INDEX_DIR,
    LUNAR_RADIUS_M,
    LunarReferenceIndex,
    ReferenceTileRecord,
    build_default_reference_index,
)
from science.localization.verifier import RansacVerificationOutput, verify_geometric_match


@dataclass
class LocalizationResult:
    status: str  # "REGISTERED" | "REJECTED"
    method: str
    region_id: str | None
    region_name: str | None
    matched_tile_id: str | None
    matcher_backend: str
    candidates_evaluated: int
    inlier_count: int
    inlier_ratio: float
    reprojection_rmse_px: float
    spatial_distribution: float
    candidate_ambiguity_ratio: float | None
    confidence: float
    estimated_orientation_deg: float
    estimated_gsd_m_per_px: float | None
    bounds_lonlat_deg: list[float] | None
    footprint_polygon: list[list[float]] | None
    center_lon_deg: float | None
    center_lat_deg: float | None
    crs_id: str
    rejection_reason: str | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class LunarLocalizationPipeline:
    """FAISS candidate retrieval + local feature matching + RANSAC geometric verification."""

    def __init__(self, index_dir: Path = DEFAULT_INDEX_DIR) -> None:
        self.index_dir = Path(index_dir)
        self.index = LunarReferenceIndex(index_dir=self.index_dir)

    def ensure_loaded(self, fetch_remote_trek: bool = True) -> LunarReferenceIndex:
        if self.index.faiss_index is not None:
            return self.index
        if not self.index.load():
            self.index = build_default_reference_index(
                index_dir=self.index_dir,
                fetch_remote_trek=fetch_remote_trek,
            )
        return self.index

    def localize_image(
        self,
        image_path: Path | str,
        top_k: int = 30,
        dataset_name: str | None = None,
    ) -> LocalizationResult:
        idx = self.ensure_loaded()
        img = cv2.imread(str(image_path), cv2.IMREAD_GRAYSCALE)
        if img is None:
            return LocalizationResult(
                status="REJECTED",
                method="ai_faiss_sift_ransac",
                region_id=None,
                region_name=None,
                matched_tile_id=None,
                matcher_backend="none",
                candidates_evaluated=0,
                inlier_count=0,
                inlier_ratio=0.0,
                reprojection_rmse_px=999.0,
                spatial_distribution=0.0,
                candidate_ambiguity_ratio=None,
                confidence=0.0,
                estimated_orientation_deg=0.0,
                estimated_gsd_m_per_px=None,
                bounds_lonlat_deg=None,
                footprint_polygon=None,
                center_lon_deg=None,
                center_lat_deg=None,
                crs_id="IAU_2015:30100",
                rejection_reason="Unable to decode query image.",
            )

        candidates = idx.search(img, top_k=top_k)
        if not candidates:
            return LocalizationResult(
                status="REJECTED",
                method="ai_faiss_sift_ransac",
                region_id=None,
                region_name=None,
                matched_tile_id=None,
                matcher_backend="opencv_sift",
                candidates_evaluated=0,
                inlier_count=0,
                inlier_ratio=0.0,
                reprojection_rmse_px=999.0,
                spatial_distribution=0.0,
                candidate_ambiguity_ratio=None,
                confidence=0.0,
                estimated_orientation_deg=0.0,
                estimated_gsd_m_per_px=None,
                bounds_lonlat_deg=None,
                footprint_polygon=None,
                center_lon_deg=None,
                center_lat_deg=None,
                crs_id="IAU_2015:30100",
                rejection_reason="Reference index is empty.",
            )

        best_pair: tuple[ReferenceTileRecord, RansacVerificationOutput, str] | None = None
        second_region_inliers = 0
        best_any_inliers = 0
        best_rejection = "No candidate passed geometric verification."
        matcher_backend = "opencv_sift"

        qh, qw = img.shape[:2]
        evaluated = 0
        for tile, _score in candidates:
            ref_img = idx.get_tile_image(tile)
            if ref_img is None:
                continue
            evaluated += 1
            m_out = match_local_features(img, ref_img)
            matcher_backend = m_out.matcher_backend
            v_out = verify_geometric_match((qh, qw), m_out, tile)
            if v_out.inlier_count > best_any_inliers:
                best_any_inliers = v_out.inlier_count
                if v_out.rejection_reason:
                    best_rejection = v_out.rejection_reason

            if v_out.accepted:
                if best_pair is None or v_out.inlier_count > best_pair[1].inlier_count:
                    if best_pair is not None and best_pair[0].region_id != tile.region_id:
                        second_region_inliers = max(second_region_inliers, best_pair[1].inlier_count)
                    best_pair = (tile, v_out, m_out.matcher_backend)
                elif tile.region_id != best_pair[0].region_id:
                    second_region_inliers = max(second_region_inliers, v_out.inlier_count)

        if best_pair is None:
            # Tier 3: Official LROC observation ID lookup via NASA PDS ODE
            obs_id = extract_lroc_observation_id(dataset_name) or extract_lroc_observation_id(str(image_path))
            if obs_id:
                pds = fetch_pds_lroc_observation(obs_id)
                if pds is not None:
                    crop_match = match_crop_in_pds_browse(image_path, pds)
                    if crop_match is not None:
                        return LocalizationResult(
                            status="REGISTERED",
                            method="pds_lroc_crop_match",
                            region_id=f"pds_{obs_id}",
                            region_name=f"LROC NAC {obs_id} ({crop_match.get('product_name') or pds['product_name']})",
                            matched_tile_id=str(crop_match.get("product_name") or pds["product_name"]),
                            matcher_backend="pds_pyr_sift_ransac",
                            candidates_evaluated=evaluated + 1,
                            inlier_count=int(crop_match["inlier_count"]),
                            inlier_ratio=float(crop_match["inlier_ratio"]),
                            reprojection_rmse_px=0.0,
                            spatial_distribution=1.0,
                            candidate_ambiguity_ratio=0.0,
                            confidence=float(crop_match["confidence"]),
                            estimated_orientation_deg=float(crop_match["estimated_orientation_deg"]),
                            estimated_gsd_m_per_px=crop_match.get("estimated_gsd_m_per_px"),
                            bounds_lonlat_deg=crop_match["bounds_lonlat_deg"],
                            footprint_polygon=crop_match["footprint_polygon"],
                            center_lon_deg=crop_match["center_lon_deg"],
                            center_lat_deg=crop_match["center_lat_deg"],
                            crs_id="IAU_2015:30100",
                            rejection_reason=None,
                        )
                    return LocalizationResult(
                        status="REJECTED",
                        method="pds_lroc_parent_hint",
                        region_id=f"pds_{obs_id}",
                        region_name=f"LROC NAC {obs_id} ({pds['product_name']})",
                        matched_tile_id=str(pds["product_name"]),
                        matcher_backend="pds_pyr_sift_ransac",
                        candidates_evaluated=evaluated + 1,
                        inlier_count=best_any_inliers,
                        inlier_ratio=0.0,
                        reprojection_rmse_px=0.0,
                        spatial_distribution=1.0,
                        candidate_ambiguity_ratio=0.0,
                        confidence=0.0,
                        estimated_orientation_deg=0.0,
                        estimated_gsd_m_per_px=pds.get("map_resolution_m"),
                        bounds_lonlat_deg=None,
                        footprint_polygon=None,
                        center_lon_deg=None,
                        center_lat_deg=None,
                        crs_id="IAU_2015:30100",
                        rejection_reason=(
                            f"Identified parent LROC observation {obs_id}, but crop could not be geometrically matched "
                            "to a sub-strip footprint; refusing to stretch across full parent strip."
                        ),
                    )

            return LocalizationResult(
                status="REJECTED",
                method="ai_faiss_sift_ransac",
                region_id=None,
                region_name=None,
                matched_tile_id=None,
                matcher_backend=matcher_backend,
                candidates_evaluated=evaluated,
                inlier_count=best_any_inliers,
                inlier_ratio=0.0,
                reprojection_rmse_px=999.0,
                spatial_distribution=0.0,
                candidate_ambiguity_ratio=None,
                confidence=0.0,
                estimated_orientation_deg=0.0,
                estimated_gsd_m_per_px=None,
                bounds_lonlat_deg=None,
                footprint_polygon=None,
                center_lon_deg=None,
                center_lat_deg=None,
                crs_id="IAU_2015:30100",
                rejection_reason=best_rejection,
            )

        best_tile, best_ver, best_backend = best_pair
        ambiguity_ratio = (
            round(float(second_region_inliers) / max(1, best_ver.inlier_count), 4)
            if second_region_inliers > 0
            else 0.0
        )

        # Reject ambiguous cross-region matches
        if second_region_inliers >= 10 and ambiguity_ratio > 0.75:
            return LocalizationResult(
                status="REJECTED",
                method=f"ai_faiss_{best_backend}_ransac",
                region_id=best_tile.region_id,
                region_name=best_tile.region_name,
                matched_tile_id=best_tile.tile_id,
                matcher_backend=best_backend,
                candidates_evaluated=evaluated,
                inlier_count=best_ver.inlier_count,
                inlier_ratio=best_ver.inlier_ratio,
                reprojection_rmse_px=best_ver.reprojection_rmse_px,
                spatial_distribution=best_ver.spatial_distribution,
                candidate_ambiguity_ratio=ambiguity_ratio,
                confidence=0.0,
                estimated_orientation_deg=best_ver.estimated_orientation_deg,
                estimated_gsd_m_per_px=None,
                bounds_lonlat_deg=None,
                footprint_polygon=None,
                center_lon_deg=None,
                center_lat_deg=None,
                crs_id="IAU_2015:30100",
                rejection_reason=f"Ambiguous match across multiple regions (ambiguity ratio {ambiguity_ratio:.2f}).",
            )

        return LocalizationResult(
            status="REGISTERED",
            method=f"ai_faiss_{best_backend}_ransac",
            region_id=best_tile.region_id,
            region_name=best_tile.region_name,
            matched_tile_id=best_tile.tile_id,
            matcher_backend=best_backend,
            candidates_evaluated=evaluated,
            inlier_count=best_ver.inlier_count,
            inlier_ratio=best_ver.inlier_ratio,
            reprojection_rmse_px=best_ver.reprojection_rmse_px,
            spatial_distribution=best_ver.spatial_distribution,
            candidate_ambiguity_ratio=ambiguity_ratio,
            confidence=best_ver.confidence,
            estimated_orientation_deg=best_ver.estimated_orientation_deg,
            estimated_gsd_m_per_px=best_ver.estimated_gsd_m_per_px,
            bounds_lonlat_deg=best_ver.bounds_lonlat_deg,
            footprint_polygon=best_ver.footprint_polygon,
            center_lon_deg=best_ver.center_lon_deg,
            center_lat_deg=best_ver.center_lat_deg,
            crs_id="IAU_2015:30100",
            rejection_reason=None,
        )


def compute_manual_registration(
    region: dict[str, Any],
    query_width_px: int,
    query_height_px: int,
    control_points: list[dict[str, float]] | None = None,
    transform: dict[str, float] | None = None,
) -> dict[str, Any]:
    """Compute and validate manual registration via control points or affine transform."""
    w_deg, s_deg, e_deg, n_deg = [float(x) for x in region["bounds_lonlat_deg"]]
    qw = max(1.0, float(query_width_px))
    qh = max(1.0, float(query_height_px))

    if control_points and len(control_points) >= 3:
        src = np.array([[float(p["query_x"]), float(p["query_y"])] for p in control_points], dtype=np.float64)
        dst = np.array([[float(p["ref_lon"]), float(p["ref_lat"])] for p in control_points], dtype=np.float64)

        # Fit 2D affine mapping (query_x, query_y) -> (lon, lat)
        A = np.hstack([src, np.ones((len(src), 1), dtype=np.float64)])
        coef_lon, _, rank_l, _ = np.linalg.lstsq(A, dst[:, 0], rcond=None)
        coef_lat, _, rank_a, _ = np.linalg.lstsq(A, dst[:, 1], rcond=None)
        if rank_l < 3 or rank_a < 3:
            raise ValueError("Control points are collinear; select at least 3 non-collinear tie points.")

        pred_lon = A @ coef_lon
        pred_lat = A @ coef_lat
        mid_lat_rad = math.radians(float(np.mean(dst[:, 1])))
        dlon_m = (pred_lon - dst[:, 0]) * (math.pi / 180.0) * LUNAR_RADIUS_M * max(0.05, math.cos(mid_lat_rad))
        dlat_m = (pred_lat - dst[:, 1]) * (math.pi / 180.0) * LUNAR_RADIUS_M
        rmse_m = float(np.sqrt(np.mean(dlon_m**2 + dlat_m**2)))

        corners = np.array([[0.0, 0.0, 1.0], [qw, 0.0, 1.0], [qw, qh, 1.0], [0.0, qh, 1.0]], dtype=np.float64)
        c_lons = (corners @ coef_lon).tolist()
        c_lats = (corners @ coef_lat).tolist()
        poly = [[round(c_lons[i], 7), round(c_lats[i], 7)] for i in range(4)]
        poly.append(poly[0])
        bounds = [round(min(c_lons), 7), round(min(c_lats), 7), round(max(c_lons), 7), round(max(c_lats), 7)]

        rot_deg = round(math.degrees(math.atan2(float(coef_lat[0]), float(coef_lon[0]))), 2)
        span_m = abs(bounds[2] - bounds[0]) * (math.pi / 180.0) * LUNAR_RADIUS_M * max(0.05, math.cos(mid_lat_rad))
        est_gsd = round(span_m / qw, 3)
        confidence = round(max(0.35, min(0.95, 0.90 - rmse_m / 250.0)), 4)

        return {
            "status": "REGISTERED",
            "method": "manual_control_points",
            "region_id": region["region_id"],
            "region_name": region["name"],
            "control_point_count": len(control_points),
            "rmse_meters": round(rmse_m, 3),
            "confidence": confidence,
            "estimated_orientation_deg": rot_deg,
            "estimated_gsd_m_per_px": est_gsd,
            "bounds_lonlat_deg": bounds,
            "footprint_polygon": poly,
            "center_lon_deg": round((bounds[0] + bounds[2]) / 2.0, 7),
            "center_lat_deg": round((bounds[1] + bounds[3]) / 2.0, 7),
            "crs_id": "IAU_2015:30100",
        }

    # Mode B: Manual translation, scale, and rotation inside reference region
    tf = transform or {}
    offset_x = max(-0.5, min(0.5, float(tf.get("offset_x_frac", 0.0))))
    offset_y = max(-0.5, min(0.5, float(tf.get("offset_y_frac", 0.0))))
    scale = max(0.05, min(2.0, float(tf.get("scale", 0.35))))
    rotation_deg = float(tf.get("rotation_deg", 0.0))

    reg_w = e_deg - w_deg
    reg_h = n_deg - s_deg
    cx = (w_deg + e_deg) / 2.0 + offset_x * reg_w
    cy = (s_deg + n_deg) / 2.0 - offset_y * reg_h

    aspect = qh / qw
    half_w = (reg_w * scale) / 2.0
    half_h = (reg_h * scale * aspect) / 2.0
    rad = math.radians(rotation_deg)
    cos_r, sin_r = math.cos(rad), math.sin(rad)

    local_corners = [(-half_w, half_h), (half_w, half_h), (half_w, -half_h), (-half_w, -half_h)]
    poly = []
    lons = []
    lats = []
    for dx, dy in local_corners:
        lon = cx + dx * cos_r - dy * sin_r
        lat = cy + dx * sin_r + dy * cos_r
        poly.append([round(lon, 7), round(lat, 7)])
        lons.append(lon)
        lats.append(lat)
    poly.append(poly[0])
    bounds = [round(min(lons), 7), round(min(lats), 7), round(max(lons), 7), round(max(lats), 7)]

    mid_lat_rad = math.radians(cy)
    span_m = abs(bounds[2] - bounds[0]) * (math.pi / 180.0) * LUNAR_RADIUS_M * max(0.05, math.cos(mid_lat_rad))
    est_gsd = round(span_m / qw, 3)

    return {
        "status": "REGISTERED",
        "method": "manual_transform",
        "region_id": region["region_id"],
        "region_name": region["name"],
        "control_point_count": 0,
        "rmse_meters": None,
        "confidence": 0.65,
        "estimated_orientation_deg": round(rotation_deg, 2),
        "estimated_gsd_m_per_px": est_gsd,
        "bounds_lonlat_deg": bounds,
        "footprint_polygon": poly,
        "center_lon_deg": round(cx, 7),
        "center_lat_deg": round(cy, 7),
        "crs_id": "IAU_2015:30100",
    }
