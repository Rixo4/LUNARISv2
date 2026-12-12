"""End-to-end Stage 03E shadow photometry, catalogue enrichment & visualization pipeline."""
from __future__ import annotations

import copy
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from science.geospatial.raster import RasterProduct
from science.geospatial.registration import MultiLayerRegistrationResult
from science.hazards.grid import MetricAnalysisGrid, build_metric_analysis_grid
from science.measurements.boulder import BoulderAnalysisResult
from science.photometry.height_estimation import BoulderHeightEstimate, estimate_boulder_height
from science.photometry.metadata import (
    IlluminationProvenance,
    build_illumination_observation_record,
)
from science.photometry.shadow_association import SceneShadowAssociationResult, associate_boulders_with_shadows
from science.photometry.shadow_detection import CandidateShadowDetectionResult, detect_candidate_shadows
from science.photometry.shadow_measurement import ShadowLengthMeasurement, measure_associated_shadows
from science.photometry.solar_geometry import SolarGeometrySpec
from science.photometry.uncertainty import HeightUncertaintyAssessment, propagate_height_uncertainty_deterministic
from science.uncertainty.compatibility import MissionRequirements
from science.uncertainty.visibility import VisibilityAssessmentResult, VisibilityConfig


@dataclass(frozen=True)
class PhotometryPipelineResult:
    """Complete immutable Stage 03E photometry output + backward-compatible enriched catalogue."""

    provenance: IlluminationProvenance
    shadow_detection: CandidateShadowDetectionResult
    associations: SceneShadowAssociationResult
    shadow_measurements: dict[str, ShadowLengthMeasurement]
    height_estimates: dict[str, BoulderHeightEstimate]
    height_uncertainties: dict[str, HeightUncertaintyAssessment]
    enriched_records: tuple[dict[str, Any], ...]
    illumination_observation: dict[str, Any]
    height_screening_summary: dict[str, Any]
    ai_inference_reexecuted: bool
    runtime_ms: float


def evaluate_height_aware_mission_screening(
    enriched_records: list[dict[str, Any]],
    mission: MissionRequirements,
) -> dict[str, Any]:
    """Screen boulders horizontally + vertically, strictly abstaining when height is unavailable (Task 09)."""
    allowable_h = mission.max_allowable_height_m
    if allowable_h is None and mission.required_vertical_clearance_m is not None:
        allowable_h = mission.required_vertical_clearance_m

    counts = {
        "WITHIN_ALLOWABLE_HEIGHT": 0,
        "EXCEEDS_ALLOWABLE_HEIGHT": 0,
        "UNCERTAINTY_EXCEEDS_LIMIT": 0,
        "ABSTAINED_HEIGHT_UNAVAILABLE": 0,
    }
    for rec in enriched_records:
        h = rec.get("height_m")
        h_lo = rec.get("height_lower_m")
        h_hi = rec.get("height_upper_m")
        if h is None:
            counts["ABSTAINED_HEIGHT_UNAVAILABLE"] += 1
            continue
        unc_half = 0.5 * (float(h_hi) - float(h_lo)) if (h_lo is not None and h_hi is not None) else 0.0
        if mission.max_height_uncertainty_m is not None and unc_half > mission.max_height_uncertainty_m:
            counts["UNCERTAINTY_EXCEEDS_LIMIT"] += 1
        elif allowable_h is not None and (float(h) > allowable_h or (h_hi is not None and float(h_hi) > allowable_h)):
            counts["EXCEEDS_ALLOWABLE_HEIGHT"] += 1
        else:
            counts["WITHIN_ALLOWABLE_HEIGHT"] += 1

    if counts["WITHIN_ALLOWABLE_HEIGHT"] == 0 and len(enriched_records) > 0 and counts["ABSTAINED_HEIGHT_UNAVAILABLE"] == len(enriched_records):
        status = "ABSTAINED_HEIGHT_UNAVAILABLE"
    elif counts["EXCEEDS_ALLOWABLE_HEIGHT"] > 0:
        status = "HAZARD_DETECTED_WITH_UNMEASURED_GAPS" if counts["ABSTAINED_HEIGHT_UNAVAILABLE"] > 0 else "HAZARD_DETECTED"
    elif counts["ABSTAINED_HEIGHT_UNAVAILABLE"] > 0:
        status = "INCOMPLETE_HEIGHT_COVERAGE"
    else:
        status = "ALL_CHECKED"

    return {
        "mission_id": mission.mission_id,
        "max_allowable_height_m": allowable_h,
        "required_vertical_clearance_m": mission.required_vertical_clearance_m,
        "max_height_uncertainty_m": mission.max_height_uncertainty_m,
        "screening_status": status,
        "boulder_height_screening_counts": counts,
        "note": "Unmeasured boulder heights NEVER classified as safe / within allowable height.",
    }


class Stage03EPhotometryPipeline:
    """Executes shadow extraction, association, measurement, conditional height & catalogue enrichment."""

    def run(
        self,
        analysis: BoulderAnalysisResult,
        *,
        provenance: IlluminationProvenance,
        dem: RasterProduct | None = None,
        registration: MultiLayerRegistrationResult | None = None,
        visibility_result: VisibilityAssessmentResult | None = None,
        visibility_config: VisibilityConfig | None = None,
        mission: MissionRequirements | None = None,
        grid: MetricAnalysisGrid | None = None,
    ) -> PhotometryPipelineResult:
        """Run Stage 03E strictly without re-executing Stage 02 AI inference."""
        t0 = time.perf_counter()
        raster = analysis.source_raster
        reg_eff = registration or analysis.registration
        solar = provenance.solar_geometry
        grid_eff = grid or build_metric_analysis_grid(
            raster,
            cell_size_m=1.0,
            dem_native_gsd_m=reg_eff.dem_native_gsd_m if reg_eff else None,
        )

        # 1. Extract native candidate dark components reusing Stage 03D visibility proxy
        shad_det = detect_candidate_shadows(
            grid_eff,
            raster,
            visibility_result=visibility_result,
            visibility_config=visibility_config,
            solar_geometry=solar,
        )

        # 2. Spatial STRtree anti-solar association
        if raster.transform is None:
            from science.geospatial.coordinates import AffineTransform2D
            gsd = float(raster.nominal_gsd_m_per_px or 1.0)
            tr_eff = AffineTransform2D(gsd, 0.0, 0.0, 0.0, -gsd, float(raster.height * gsd))
        else:
            tr_eff = raster.transform

        assoc_res = associate_boulders_with_shadows(
            analysis.records,
            shad_det,
            solar_geometry=solar,
            transform=tr_eff,
        )

        # 3. Physical shadow lengths & conditional heights & uncertainty
        meas_transform = (
            raster.transform
            if raster.transform is not None
            else (
                tr_eff
                if raster.nominal_gsd_m_per_px is not None and float(raster.nominal_gsd_m_per_px) > 0
                else None
            )
        )
        shad_meas = measure_associated_shadows(
            analysis.records,
            shad_det,
            assoc_res,
            transform=meas_transform,
            crs=raster.crs,
            assumed_gsd_m_per_px=raster.nominal_gsd_m_per_px,
        )

        heights: dict[str, BoulderHeightEstimate] = {}
        uncertainties: dict[str, HeightUncertaintyAssessment] = {}
        enriched_list: list[dict[str, Any]] = []
        height_status_counts = {
            "FLAT_TERRAIN_CONDITIONAL": 0,
            "TERRAIN_CORRECTED_CONDITIONAL": 0,
            "INSUFFICIENT_GEOMETRY": 0,
            "UNAVAILABLE": 0,
        }

        prov_dict = {
            "product_id": provenance.product_id,
            "solar_geometry_status": solar.status,
            "is_controlled_mosaic": provenance.is_controlled_mosaic,
            "has_pixel_seam_backplane": provenance.has_pixel_seam_backplane,
            "acquisition_time_window_utc": list(provenance.acquisition_time_window_utc),
        }

        for rec in analysis.records:
            bid = rec.boulder_id
            m = shad_meas[bid]
            est = estimate_boulder_height(
                m,
                solar,
                dem=dem,
                registration=reg_eff,
                prefer_terrain_correction=(dem is not None),
            )
            unc = propagate_height_uncertainty_deterministic(est, m, solar)
            heights[bid] = est
            uncertainties[bid] = unc
            height_status_counts[est.height_status] += 1

            # Copy Stage 03B dictionary immutably and extend with Task 11 exact fields
            enr = copy.deepcopy(rec.to_dict())
            assoc = assoc_res.associations[bid]
            photo_flags = list(dict.fromkeys([*assoc.flags, *est.flags]))
            enr.update({
                "height_m": est.height_m,
                "height_lower_m": unc.height_lower_m,
                "height_upper_m": unc.height_upper_m,
                "height_method": est.height_method,
                "height_status": est.height_status,
                "shadow_length_m": est.shadow_length_m,
                "shadow_length_px": est.shadow_length_px,
                "solar_incidence_deg": est.solar_incidence_deg,
                "solar_elevation_deg": est.solar_elevation_deg,
                "solar_azimuth_deg": est.solar_azimuth_deg,
                "shadow_association_status": assoc.status,
                "terrain_correction_m": est.terrain_correction_m,
                "height_uncertainty_type": unc.uncertainty_type,
                "photometry_quality_flags": photo_flags,
                "illumination_provenance": prov_dict,
            })
            enriched_list.append(enr)

        obs_rec = build_illumination_observation_record(
            image_id=raster.path.name,
            sha256=raster.sha256,
            provenance=provenance,
            crs_id=raster.crs.crs_id if raster.crs else None,
            gsd_m_per_px=raster.nominal_gsd_m_per_px,
            shadow_count=shad_det.summary["total_dark_components"],
            association_counts=assoc_res.status_counts,
            height_counts=height_status_counts,
        )

        mission_eff = mission or MissionRequirements(
            mission_id="default_height_check",
            display_name="Default Height-Aware Screening",
            min_hazardous_diameter_m=2.0,
            max_acceptable_slope_deg=10.0,
            require_obstacle_height=True,
            max_allowable_height_m=0.5,
        )
        screen_summary = evaluate_height_aware_mission_screening(enriched_list, mission_eff)
        runtime_ms = (time.perf_counter() - t0) * 1000.0

        return PhotometryPipelineResult(
            provenance=provenance,
            shadow_detection=shad_det,
            associations=assoc_res,
            shadow_measurements=shad_meas,
            height_estimates=heights,
            height_uncertainties=uncertainties,
            enriched_records=tuple(enriched_list),
            illumination_observation=obs_rec,
            height_screening_summary=screen_summary,
            ai_inference_reexecuted=False,
            runtime_ms=round(runtime_ms, 3),
        )


def merge_photometry_into_records(
    records: tuple[Any, ...] | list[Any],
    phot_res: PhotometryPipelineResult,
) -> tuple[Any, ...]:
    """Attach verified Stage 03E photometry heights & uncertainty metadata onto BoulderCatalogueRecords."""
    from dataclasses import replace as dc_replace

    by_id = {str(r["boulder_id"]): r for r in phot_res.enriched_records}
    updated = []
    for rec in records:
        enr = by_id.get(rec.boulder_id)
        if not enr:
            updated.append(rec)
            continue
        est = phot_res.height_estimates.get(rec.boulder_id)
        new_unc = dict(rec.uncertainty or {})
        new_unc["photometry"] = {
            "height_lower_m": enr.get("height_lower_m"),
            "height_upper_m": enr.get("height_upper_m"),
            "height_method": enr.get("height_method"),
            "height_status": enr.get("height_status"),
            "shadow_length_m": enr.get("shadow_length_m"),
            "shadow_length_px": enr.get("shadow_length_px"),
            "solar_incidence_deg": enr.get("solar_incidence_deg"),
            "solar_elevation_deg": enr.get("solar_elevation_deg"),
            "solar_azimuth_deg": enr.get("solar_azimuth_deg"),
            "shadow_association_status": enr.get("shadow_association_status"),
            "terrain_correction_m": enr.get("terrain_correction_m"),
            "height_uncertainty_type": enr.get("height_uncertainty_type"),
            "photometry_quality_flags": enr.get("photometry_quality_flags") or [],
            "illumination_provenance": enr.get("illumination_provenance") or {},
            "rejection_reason": est.rejection_reason if est else None,
        }
        updated.append(
            dc_replace(
                rec,
                height_m=enr.get("height_m"),
                uncertainty=new_unc,
            )
        )
    return tuple(updated)
