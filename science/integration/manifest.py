"""Unified Stage 03G `schema_version: "1.0"` analysis manifest builder (Task 07)."""
from __future__ import annotations

from typing import Any

from science.hazards.pipeline import HazardPipelineResult
from science.integration.capabilities import discover_capabilities
from science.integration.configuration import AnalysisRequest
from science.integration.contracts import assert_no_earth_crs, sanitize_strict_json
from science.integration.provenance import build_provenance_bundle
from science.measurements.boulder import BoulderAnalysisResult
from science.population.size_frequency import summarize_array_stats
from science.uncertainty.pipeline import UncertaintyPipelineResult
from science.verification.revisions import DetectionRevision

MANIFEST_SCHEMA_VERSION = "1.0"


def build_unified_analysis_manifest(
    *,
    analysis_id: str,
    request: AnalysisRequest,
    baseline_analysis: BoulderAnalysisResult,
    active_revision: DetectionRevision,
    hazard_result: HazardPipelineResult,
    uncertainty_result: UncertaintyPipelineResult | None,
    photometry_result: dict[str, Any] | None,
    population_result: dict[str, Any] | None,
    dem_available: bool,
    coverage_available: bool,
    stage_runtimes_ms: dict[str, float],
    artifacts: list[dict[str, Any]] | None = None,
    execution_state: str = "COMPLETED_WITH_LIMITATIONS",
) -> dict[str, Any]:
    """Assemble strict versioned `1.0` unified scientific manifest solely from verified outputs."""
    import numpy as np

    src = baseline_analysis.source_raster
    s02 = baseline_analysis.stage02
    recs = active_revision.active_records
    grid = hazard_result.evidence.grid

    eq_vals = np.array([r.equivalent_diameter_m for r in recs if r.equivalent_diameter_m is not None], dtype=np.float64)
    fer_vals = np.array([r.feret_max_m for r in recs if r.feret_max_m is not None], dtype=np.float64)
    poly_sum_m2 = round(float(sum(r.area_m2 for r in recs if r.area_m2 is not None)), 4)
    heights_avail = sum(1 for r in recs if r.height_m is not None)

    solar_avail = bool(photometry_result and photometry_result.get("solar_geometry_available"))
    pop_record = (population_result or {}).get("schema_record") if population_result else None
    pop_val_status = pop_record.get("validation_status") if pop_record else None

    cal_app = uncertainty_result.confidence_sample.applicability_status if (uncertainty_result and uncertainty_result.confidence_sample) else "NOT_EVALUATED"
    det_sup = bool(uncertainty_result.detectability.detectability_supported) if uncertainty_result else False

    caps = discover_capabilities(
        mode=request.mode,
        georeferenced=src.georeferenced,
        dem_available=dem_available,
        coverage_available=coverage_available,
        g1_passed=s02.scientifically_optimized,
        calibration_applicable=(cal_app == "APPLICABLE"),
        detectability_supported=det_sup,
        uncertainty_executed=uncertainty_result is not None,
        photometry_executed=photometry_result is not None,
        solar_geometry_available=solar_avail,
        population_executed=population_result is not None,
        population_validation_status=pop_val_status,
        has_human_revisions=active_revision.revision_number > 0,
    )

    haz_area = (
        uncertainty_result.propagation.area_stats
        if uncertainty_result is not None
        else hazard_result.classification.area_stats
    )
    unc_block: dict[str, Any] = {}
    mission_block: dict[str, Any] = {}
    if uncertainty_result is not None:
        ev = uncertainty_result.evidence_availability
        missing_ev: list[str] = []
        if not ev.height_available:
            missing_ev.append("boulder_height_m")
        if not ev.slope_available:
            missing_ev.append("terrain_slope_deg")
        if not ev.calibration_applicable:
            missing_ev.append("confidence_calibration")
        if not ev.detectability_supported:
            missing_ev.append("empirical_detectability_target")
        unc_block = {
            "executed": True,
            "calibration_applicability": cal_app,
            "detectability_supported": det_sup,
            "detectability_reasons": list(uncertainty_result.detectability.reasons),
            "visibility_summary": dict(uncertainty_result.visibility.summary),
            "measurement_state_counts": dict(uncertainty_result.measurement_uncertainty.state_counts),
            "terrain_available": bool(ev.elevation_available),
            "valid_slope_fraction": uncertainty_result.terrain_uncertainty.valid_slope_fraction,
            "unknown_reason_counts": dict(uncertainty_result.propagation.unknown_reason_counts),
            "propagated_area_stats": uncertainty_result.propagation.area_stats,
            "missing_evidence": missing_ev,
            "landing_risk_probability": uncertainty_result.propagation.landing_risk_probability,
        }
        mission_block = uncertainty_result.compatibility.to_summary_dict()
    else:
        unc_block = {"executed": False, "reason": f"Not executed in mode='{request.mode}'."}
        mission_block = {"executed": False, "overall_status": "NOT_EVALUATED"}

    q_flags: list[str] = []
    if not s02.scientifically_optimized:
        q_flags.append("G1_NOT_PASSED_FALLBACK_ACTIVE")
    if not src.georeferenced:
        q_flags.append("IMAGE_LOCAL_NON_GEOREFERENCED")
    if heights_avail == 0:
        q_flags.append("BOULDER_HEIGHTS_UNAVAILABLE_NULL")
    if active_revision.is_demonstration_only:
        q_flags.append("DEMONSTRATION_ONLY_HUMAN_REVISION")
    if active_revision.revision_number > 0:
        q_flags.append("HUMAN_VERIFIED_REVISION_ACTIVE_NOT_GROUND_TRUTH")

    eval_fp = uncertainty_result.detectability.eval_fingerprint_sha256 if uncertainty_result else None
    dem_sha = baseline_analysis.records[0].provenance.get("dem_sha256") if baseline_analysis.records else None
    cov_sha = baseline_analysis.records[0].provenance.get("coverage_sha256") if baseline_analysis.records else None

    prov = build_provenance_bundle(
        source_sha256=src.sha256,
        dem_sha256=dem_sha,
        coverage_sha256=cov_sha,
        checkpoint_sha256=s02.checkpoint_sha256,
        config_hash=request.config_hash(),
        revision_id=active_revision.revision_id,
        catalogue_digest=active_revision.catalogue_digest,
        eval_fingerprint_sha256=eval_fp,
        stage_runtimes_ms=stage_runtimes_ms,
        created_utc=active_revision.created_utc,
    )

    manifest = {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "analysis_id": analysis_id,
        "execution_state": execution_state,
        "source": {
            "image_id": src.path.name,
            "source_sha256": src.sha256,
            "ingestion_tier": src.tier,
            "width_px": src.width,
            "height_px": src.height,
            "gsd_m_per_px": src.nominal_gsd_m_per_px,
            "dem_available": dem_available,
            "coverage_available": coverage_available,
            "acquisition_metadata": {"product_id": request.solar_product_id} if request.solar_product_id else {},
        },
        "model": {
            "model_id": s02.model_id,
            "checkpoint_path": s02.checkpoint_path,
            "checkpoint_sha256": s02.checkpoint_sha256,
            "g1_status": s02.g1_status,
            "scientifically_optimized": s02.scientifically_optimized,
        },
        "inference": {
            "mode": request.mode,
            "profile_id": s02.profile_id,
            "method": s02.method,
            "eval_fingerprint_sha256": eval_fp,
        },
        "geospatial": {
            "crs_id": src.crs.crs_id if src.crs else None,
            "coordinate_system_mode": src.coordinate_system_mode,
            "grid_dimensions": [grid.width, grid.height],
            "cell_size_m": [grid.cell_size_x_m, grid.cell_size_y_m],
            "bounds_projected_m": list(grid.bounds_projected_m),
        },
        "survey": {
            "observed_area_m2": round(grid.observed_area_m2, 3),
            "total_grid_area_m2": round(float(grid.cell_surface_area_m2.sum()), 3),
            "observed_cell_count": int(grid.observed_mask.sum()),
            "valid_coverage_fraction": round(float(grid.observed_mask.mean()), 6),
        },
        "boulder_catalogue": {
            "baseline_ai_count": len(baseline_analysis.records),
            "active_count": len(recs),
            "equivalent_diameter_summary_m": summarize_array_stats(eq_vals),
            "feret_max_summary_m": summarize_array_stats(fer_vals),
            "summed_polygon_area_m2": poly_sum_m2,
            "heights_available_count": heights_avail,
            "limitations": [
                "Boulder heights remain null without verified single-acquisition solar geometry or stereo.",
                "Equivalent circular and Feret max diameters reported separately without merging.",
            ],
        },
        "hazards": {
            "threshold_config": hazard_result.classification.threshold_config.to_dict(),
            "area_stats": haz_area,
            "density_summary": hazard_result.evidence.density.summary,
            "unioned_mapped_rock_area_m2": hazard_result.evidence.abundance.total_mapped_rock_area_m2,
            "unioned_mapped_rock_fraction": hazard_result.evidence.abundance.global_mapped_rock_fraction,
            "clearance_summary": {
                "obstacle_buffer_m": hazard_result.evidence.clearance.obstacle_buffer_m,
                "proven_obstacle_free_terrain": hazard_result.evidence.clearance.proven_obstacle_free_terrain,
                "median_available_clearance_m": (
                    round(float(np.nanmedian(hazard_result.evidence.clearance.available_clearance_m)), 4)
                    if np.any(np.isfinite(hazard_result.evidence.clearance.available_clearance_m))
                    else None
                ),
                "max_available_clearance_m": (
                    round(float(np.nanmax(hazard_result.evidence.clearance.available_clearance_m)), 4)
                    if np.any(np.isfinite(hazard_result.evidence.clearance.available_clearance_m))
                    else None
                ),
                "validation_vs_exact": hazard_result.evidence.clearance.validation_vs_exact,
            },
            "safeguard_low_hazard_supported": hazard_result.classification.detectability_safeguard.low_hazard_supported,
        },
        "uncertainty": unc_block,
        "photometry": photometry_result if photometry_result is not None else {"executed": False, "solar_geometry_status": "NOT_REQUESTED"},
        "population": pop_record if pop_record is not None else {"executed": False, "validation_status": "NOT_AVAILABLE"},
        "mission_compatibility": mission_block,
        "review_revision": active_revision.to_summary_dict(),
        "capabilities": caps,
        "artifacts": list(artifacts or []),
        "scientific_validation": {
            "g1_detector_optimization_passed": bool(s02.scientifically_optimized),
            "g2_stage03_scientific_acceptance_passed": False,
            "certified_landing_safety_score": None,
            "human_verified_not_independent_ground_truth": True,
        },
        "quality_flags": q_flags,
        "provenance": prov,
    }
    clean = sanitize_strict_json(manifest, allow_replace_nan=False)
    assert_no_earth_crs(clean)
    return clean
