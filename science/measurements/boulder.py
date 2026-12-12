"""Checkpoint-agnostic Stage 02 + Stage 03A/03B boulder measurement fusion engine."""
from __future__ import annotations

import copy
import math
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from ml.inference.engine import LunarBoulderDetector
from science.geospatial.crs import LunarLocalAEQD
from science.geospatial.raster import RasterProduct
from science.geospatial.registration import (
    MultiLayerRegistrationResult,
    sample_layers_at_points,
)
from science.measurements.geometry import (
    compute_polygon_measurements,
    default_detectability_note,
)
from science.measurements.uncertainty import assess_boulder_uncertainty
from science.schemas.contracts import (
    BoulderCatalogueRecord,
    Stage02DetectionsInterchange,
    make_lunar_feature_collection,
)


@dataclass(frozen=True)
class BoulderAnalysisResult:
    """Complete immutable Stage 03A/03B output bundle for a raster & detection run."""

    source_raster: RasterProduct
    stage02: Stage02DetectionsInterchange
    records: tuple[BoulderCatalogueRecord, ...]
    lunar_feature_collection: dict[str, Any]
    registration: MultiLayerRegistrationResult | None
    runtime_sec: float
    summary: dict[str, Any] = field(default_factory=dict)


def _polygon_from_bbox(bbox_px: list[float] | tuple[float, ...]) -> list[list[float]]:
    x1, y1, x2, y2 = (float(v) for v in bbox_px[:4])
    return [[x1, y1], [x2, y1], [x2, y2], [x1, y2]]


class LunarBoulderMeasurementEngine:
    """Fuses checkpoint-agnostic Stage 02 perception with Lunar CRS, DEM & uncertainty."""

    def __init__(
        self,
        *,
        detector: LunarBoulderDetector | None = None,
        checkpoint_path: str | Path | None = None,
        device: str = "cpu",
        max_det: int = 1000,
        repo_root: str | Path | None = None,
        calibrator: Callable[[float], float] | None = None,
    ) -> None:
        self._repo_root = Path(repo_root) if repo_root else Path(__file__).resolve().parents[2]
        self._detector = detector
        self._checkpoint_path = Path(checkpoint_path) if checkpoint_path else None
        self._device = device
        self._max_det = int(max_det)
        self._calibrator = calibrator

    def _get_detector(self) -> LunarBoulderDetector:
        if self._detector is None:
            self._detector = LunarBoulderDetector(
                checkpoint_path=self._checkpoint_path,
                device=self._device,
                max_det=self._max_det,
                repo_root=self._repo_root,
            )
        return self._detector

    def analyze_raster(
        self,
        raster: RasterProduct,
        *,
        profile: str = "regional_scan",
        stage02_override: Stage02DetectionsInterchange | None = None,
        dem: RasterProduct | None = None,
        coverage: RasterProduct | None = None,
        registration: MultiLayerRegistrationResult | None = None,
        conf: float | None = None,
        extra_provenance: dict[str, Any] | None = None,
    ) -> BoulderAnalysisResult:
        """Run or ingest Stage 02 detections, measure on lunar surface, and build catalogues."""
        t0 = time.perf_counter()

        if stage02_override is not None:
            stage02 = stage02_override
        else:
            detector = self._get_detector()
            rgb = raster.to_rgb_uint8()
            out = detector.predict(
                rgb,
                profile=profile,
                gsd_m_per_px=raster.nominal_gsd_m_per_px,
                conf=conf,
            )
            stage02 = Stage02DetectionsInterchange.from_detector_output(
                out,
                source_image=str(raster.path.name),
                gsd_m_per_px=raster.nominal_gsd_m_per_px,
                g1_status="G1_PASSED" if out.get("scientifically_optimized") else "G1_NOT_PASSED_FALLBACK_ACTIVE",
            )

        # Immutable copy so raw detections cannot be mutated downstream
        raw_detections = [copy.deepcopy(d) for d in stage02.detections]

        # Precompute metric measurements per boulder using polygon centroid AEQD frame
        records_list: list[BoulderCatalogueRecord] = []
        measured_list: list[tuple[int, dict[str, Any], Any]] = []
        proj_centroids: list[tuple[float, float]] = []
        proj_indices: list[int] = []

        for idx, raw_det in enumerate(raw_detections):
            poly_px = raw_det.get("polygon") or []
            if len(poly_px) < 3 and raw_det.get("bbox"):
                poly_px = _polygon_from_bbox(raw_det["bbox"])
            if len(poly_px) < 3:
                continue

            meas = compute_polygon_measurements(
                poly_px,
                image_width=raster.width,
                image_height=raster.height,
                transform=raster.transform,
                crs=raster.crs,
                local_aeqd=None,  # per-boulder centroid AEQD eliminates latitude distortion everywhere
                assumed_gsd_m_per_px=raster.nominal_gsd_m_per_px if not raster.georeferenced else None,
            )
            measured_list.append((idx, raw_det, meas))
            if meas.projected_centroid_m is not None:
                proj_centroids.append((meas.projected_centroid_m[0], meas.projected_centroid_m[1]))
                proj_indices.append(len(measured_list) - 1)

        terrain_samples: dict[int, dict[str, Any]] = {}
        if registration is not None and dem is not None and proj_centroids:
            sampled = sample_layers_at_points(
                proj_centroids,
                dem=dem,
                reg_result=registration,
                coverage=coverage,
            )
            for list_idx, terr in zip(proj_indices, sampled):
                terrain_samples[list_idx] = terr

        reg_offset_m: float | None = None
        dem_gsd_m: float | None = None
        if registration is not None:
            dem_gsd_m = registration.dem_native_gsd_m
            if "dem" in registration.alignment_reports:
                reg_offset_m = registration.alignment_reports["dem"].origin_offset_m
        elif raster.gcp_rmse_m is not None:
            reg_offset_m = raster.gcp_rmse_m

        features: list[dict[str, Any]] = []
        crs_label = raster.crs.crs_id if raster.crs is not None else "image_local"
        base_prov = {
            "source_sha256": raster.sha256,
            "ingestion_tier": raster.tier,
            "coordinate_system_mode": raster.coordinate_system_mode,
            "model_id": stage02.model_id,
            "checkpoint_sha256": stage02.checkpoint_sha256,
            "profile_id": stage02.profile_id,
            "method": stage02.method,
            "g1_status": stage02.g1_status,
            "scientifically_optimized": stage02.scientifically_optimized,
            **(extra_provenance or {}),
        }

        for m_idx, (det_idx, raw_det, meas) in enumerate(measured_list):
            boulder_id = f"{raster.path.stem}_b{det_idx + 1:04d}"
            conf_raw = float(raw_det.get("detection_confidence_raw", raw_det.get("confidence", 0.0)))
            conf_cal = raw_det.get("confidence_calibrated")
            if conf_cal is None and self._calibrator is not None:
                conf_cal = round(float(self._calibrator(conf_raw)), 6)

            terr = terrain_samples.get(m_idx, {})
            elev_m = terr.get("dem_elevation_m")
            slope_deg = terr.get("dem_slope_deg")
            cov_valid = terr.get("coverage_valid")

            native_max_dim = float(raw_det.get("bbox_max_dim_px") or meas.bbox_max_dim_px)
            unc = assess_boulder_uncertainty(
                confidence_raw=conf_raw,
                confidence_calibrated=conf_cal,
                gsd_x_m=raster.gsd_x_m_per_px,
                gsd_y_m=raster.gsd_y_m_per_px,
                native_max_dim_px=native_max_dim,
                area_m2=meas.area_m2,
                perimeter_m=meas.perimeter_m,
                equivalent_diameter_m=meas.equivalent_diameter_m,
                geometry_valid_raw=meas.geometry_valid_raw,
                geometry_repaired=meas.geometry_repaired,
                boundary_clipped=meas.boundary_clipped,
                georeferenced=raster.georeferenced,
                rotated_affine=bool(raster.transform and raster.transform.is_rotated),
                dem_gsd_m=dem_gsd_m,
                registration_offset_m=reg_offset_m,
                coverage_valid=cov_valid,
                scientifically_optimized=stage02.scientifically_optimized,
            )

            det_note = default_detectability_note(raster.nominal_gsd_m_per_px, native_max_dim)
            rec = BoulderCatalogueRecord(
                boulder_id=boulder_id,
                source_image=str(raster.path.name),
                model_id=stage02.model_id,
                checkpoint_sha256=stage02.checkpoint_sha256,
                profile_id=stage02.profile_id,
                confidence_raw=round(conf_raw, 6),
                confidence_calibrated=conf_cal,
                bbox_px=[round(float(v), 3) for v in (raw_det.get("bbox") or meas.bbox_px)],
                polygon_px=meas.polygon_px,
                pixel_centroid=meas.pixel_centroid,
                projected_centroid_m=meas.projected_centroid_m,
                lunar_lon_lat_deg=meas.lunar_lon_lat_deg,
                crs=crs_label if raster.georeferenced else None,
                gsd_m_per_px=round(raster.nominal_gsd_m_per_px, 6) if raster.nominal_gsd_m_per_px else None,
                pixel_area=meas.pixel_area,
                area_m2=meas.area_m2,
                feret_max_px=meas.feret_max_px,
                feret_max_m=meas.feret_max_m,
                feret_min_px=meas.feret_min_px,
                feret_min_m=meas.feret_min_m,
                equivalent_diameter_px=meas.equivalent_diameter_px,
                equivalent_diameter_m=meas.equivalent_diameter_m,
                major_axis_m=meas.major_axis_m,
                minor_axis_m=meas.minor_axis_m,
                aspect_ratio=meas.aspect_ratio,
                perimeter_m=meas.perimeter_m,
                height_m=None,  # Strictly NEVER fabricated from mono/2.0 m DEM!
                dem_elevation_m=elev_m,
                dem_slope_deg=slope_deg,
                coverage_valid=cov_valid,
                uncertainty_flags=list(unc.flags),
                detectability_note=det_note,
                provenance={
                    **base_prov,
                    "dem_sha256": dem.sha256 if dem is not None else None,
                    "coverage_sha256": coverage.sha256 if coverage is not None else None,
                },
                polygon_projected_m=meas.polygon_projected_m,
                polygon_lunar_lon_lat_deg=meas.polygon_lunar_lon_lat_deg,
                uncertainty=unc.to_dict(),
                raw_detection_snapshot=raw_det,
            )
            records_list.append(rec)

            # Build spatial vector feature (strictly lunar-explicit coordinates or image-local null)
            if raster.georeferenced and meas.polygon_lunar_lon_lat_deg:
                ring = list(meas.polygon_lunar_lon_lat_deg)
                if ring[0] != ring[-1]:
                    ring.append(ring[0])
                geom_obj: dict[str, Any] = {"type": "Polygon", "coordinates": [ring]}
            else:
                ring = list(meas.polygon_px)
                if ring[0] != ring[-1]:
                    ring.append(ring[0])
                geom_obj = {"type": "ImageLocalPolygon", "coordinates": [ring]}

            features.append({
                "type": "LunarFeature",
                "id": boulder_id,
                "geometry": geom_obj,
                "properties": {
                    "boulder_id": boulder_id,
                    "confidence_raw": rec.confidence_raw,
                    "confidence_calibrated": rec.confidence_calibrated,
                    "equivalent_diameter_m": rec.equivalent_diameter_m,
                    "feret_max_m": rec.feret_max_m,
                    "feret_min_m": rec.feret_min_m,
                    "area_m2": rec.area_m2,
                    "aspect_ratio": rec.aspect_ratio,
                    "height_m": None,
                    "dem_elevation_m": rec.dem_elevation_m,
                    "dem_slope_deg": rec.dem_slope_deg,
                    "coverage_valid": rec.coverage_valid,
                    "uncertainty_flags": rec.uncertainty_flags,
                    "detectability_note": rec.detectability_note,
                },
            })

        crs_dict = (
            raster.crs.to_metadata_dict()
            if raster.crs is not None
            else {"crs_id": None, "body": "moon", "radius_m": 1_737_400.0, "projection": "image_local"}
        )
        lfc = make_lunar_feature_collection(
            features=features,
            crs_info=crs_dict,
            provenance=base_prov,
            coordinate_system_mode=raster.coordinate_system_mode,
        )

        # Compute summary metrics cleanly
        runtime_sec = time.perf_counter() - t0
        summary = _summarize_boulder_records(records_list, raster, stage02, runtime_sec)
        return BoulderAnalysisResult(
            source_raster=raster,
            stage02=stage02,
            records=tuple(records_list),
            lunar_feature_collection=lfc,
            registration=registration,
            runtime_sec=round(runtime_sec, 4),
            summary=summary,
        )


def _summarize_boulder_records(
    records: list[BoulderCatalogueRecord],
    raster: RasterProduct,
    stage02: Stage02DetectionsInterchange,
    runtime_sec: float,
) -> dict[str, Any]:
    diams = [r.equivalent_diameter_m for r in records if r.equivalent_diameter_m is not None]
    ferets = [r.feret_max_m for r in records if r.feret_max_m is not None]
    confs = [r.confidence_raw for r in records]
    elevs = [r.dem_elevation_m for r in records if r.dem_elevation_m is not None]
    slopes = [r.dem_slope_deg for r in records if r.dem_slope_deg is not None]
    below_5px = sum(1 for r in records if r.uncertainty.get("below_5px_provisional_floor"))
    clipped = sum(1 for r in records if "CLIPPED_BY_IMAGE_BOUNDARY" in r.uncertainty_flags)
    repaired = sum(1 for r in records if "GEOMETRY_SELF_INTERSECTION_REPAIRED" in r.uncertainty_flags)

    survey_area_m2: float | None = None
    if raster.georeferenced and raster.bounds_projected_m is not None and raster.crs is not None:
        # Compute true surface area via local AEQD over raster footprint corners
        from shapely.geometry import Polygon as ShapelyPoly
        from science.geospatial.crs import build_projection

        assert raster.transform is not None
        proj = build_projection(raster.crs)
        corners_px = [(0.0, 0.0), (float(raster.width), 0.0), (float(raster.width), float(raster.height)), (0.0, float(raster.height))]
        lonlats = [proj.xy_to_lonlat(*raster.transform.forward(c, r)) for c, r in corners_px]
        clon = sum(p[0] for p in lonlats) / 4.0
        clat = sum(p[1] for p in lonlats) / 4.0
        aeqd = LunarLocalAEQD(clon, clat, radius_m=raster.crs.radius_m)
        metric_corners = [aeqd.lonlat_to_xy(lon, lat) for lon, lat in lonlats]
        survey_area_m2 = round(float(ShapelyPoly(metric_corners).area), 3)
    elif raster.nominal_gsd_m_per_px is not None:
        survey_area_m2 = round(float(raster.width * raster.height) * (raster.nominal_gsd_m_per_px ** 2), 3)

    density_per_100m2 = round((len(records) / survey_area_m2) * 100.0, 6) if survey_area_m2 and survey_area_m2 > 0 else None

    def _stats(vals: list[float]) -> dict[str, float] | None:
        if not vals:
            return None
        s = sorted(vals)
        n = len(s)
        p90_idx = min(n - 1, int(math.floor(0.9 * (n - 1))))
        return {
            "count": n,
            "min": round(s[0], 4),
            "median": round(s[n // 2] if n % 2 == 1 else 0.5 * (s[n // 2 - 1] + s[n // 2]), 4),
            "mean": round(sum(s) / n, 4),
            "p90": round(s[p90_idx], 4),
            "max": round(s[-1], 4),
        }

    return {
        "source_image": raster.path.name,
        "model_id": stage02.model_id,
        "profile_id": stage02.profile_id,
        "g1_status": stage02.g1_status,
        "total_detections": len(records),
        "below_5px_provisional_floor_count": below_5px,
        "boundary_clipped_count": clipped,
        "geometry_repaired_count": repaired,
        "survey_area_m2": survey_area_m2,
        "density_per_100m2": density_per_100m2,
        "equivalent_diameter_m_stats": _stats(diams),
        "feret_max_m_stats": _stats(ferets),
        "confidence_raw_stats": _stats(confs),
        "dem_elevation_m_stats": _stats(elevs),
        "dem_slope_deg_stats": _stats(slopes),
        "height_m_populated_count": sum(1 for r in records if r.height_m is not None),
        "runtime_sec": round(runtime_sec, 4),
    }
