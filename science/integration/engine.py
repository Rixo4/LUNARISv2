"""Unified checkpoint-agnostic LUNARIS Stage 03 Science Engine (Tasks 02, 03, 05, 08, 12)."""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Sequence

from ml.inference.engine import LunarBoulderDetector
from science.exports.packager import export_analysis_bundle
from science.geospatial.raster import RasterProduct, load_raster_product
from science.geospatial.registration import (
    MultiLayerRegistrationResult,
    register_terrain_layers,
    verify_cross_layer_alignment,
)
from science.hazards.pipeline import HazardPipelineResult, Stage03HazardPipeline
from science.hazards.thresholds import HazardThresholdConfig
from science.integration.cache import (
    CancelledExecutionError,
    CancellationToken,
    ExecutionState,
    ExecutionStatusRecord,
    ProgressCallback,
    UnifiedScienceCache,
    build_dependency_key,
)
from science.integration.configuration import AnalysisRequest
from science.integration.contracts import (
    build_evidence_dashboard_summary,
    sanitize_strict_json,
)
from science.integration.manifest import build_unified_analysis_manifest
from science.measurements.boulder import BoulderAnalysisResult, LunarBoulderMeasurementEngine
from science.localization.pds_lroc import extract_lroc_observation_id, fetch_lroc_solar_geometry
from science.photometry.metadata import IlluminationProvenance, inspect_apollo17_illumination_provenance
from science.photometry.pipeline import Stage03EPhotometryPipeline, merge_photometry_into_records
from science.photometry.solar_geometry import SolarGeometrySpec
from science.population import Stage03FPopulationPipeline, load_population_catalogue
from science.schemas.contracts import BoulderCatalogueRecord, Stage02DetectionsInterchange
from science.uncertainty.compatibility import MissionRequirements
from science.uncertainty.pipeline import Stage03DUncertaintyPipeline, UncertaintyPipelineResult
from science.verification import (
    DetectionRevision,
    ReviewActionInput,
    VerificationRevisionHistory,
    apply_human_verification_revision,
    build_verification_audit_report,
)


def _compute_file_sha256_prefix(path: Path | None) -> str:
    if path is None or not path.exists():
        return "default_workspace_exp_c"
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _load_cached_boulder_analysis(
    *,
    catalogue_path: Path,
    source_raster: RasterProduct,
    dem: RasterProduct | None,
    coverage: RasterProduct | None,
    registration: MultiLayerRegistrationResult | None,
) -> BoulderAnalysisResult:
    """Reconstruct immutable Stage 02 + Stage 03B bundle from a cached catalogue JSON cleanly."""
    payload = json.loads(catalogue_path.read_text(encoding="utf-8"))
    raw_items = payload["records"] if isinstance(payload, dict) and "records" in payload else payload
    records: list[BoulderCatalogueRecord] = []
    for d in raw_items:
        records.append(
            BoulderCatalogueRecord(
                boulder_id=d["boulder_id"],
                source_image=d["source_image"],
                model_id=d["model_id"],
                checkpoint_sha256=d["checkpoint_sha256"],
                profile_id=d["profile_id"],
                confidence_raw=d.get("confidence_raw"),
                confidence_calibrated=d.get("confidence_calibrated"),
                bbox_px=d["bbox_px"],
                polygon_px=d["polygon_px"],
                pixel_centroid=d["pixel_centroid"],
                projected_centroid_m=d.get("projected_centroid_m"),
                lunar_lon_lat_deg=d.get("lunar_lon_lat_deg"),
                crs=d.get("crs"),
                gsd_m_per_px=d.get("gsd_m_per_px"),
                pixel_area=d["pixel_area"],
                area_m2=d.get("area_m2"),
                feret_max_px=d["feret_max_px"],
                feret_max_m=d.get("feret_max_m"),
                feret_min_px=d["feret_min_px"],
                feret_min_m=d.get("feret_min_m"),
                equivalent_diameter_px=d["equivalent_diameter_px"],
                equivalent_diameter_m=d.get("equivalent_diameter_m"),
                major_axis_m=d.get("major_axis_m"),
                minor_axis_m=d.get("minor_axis_m"),
                aspect_ratio=d.get("aspect_ratio"),
                perimeter_m=d.get("perimeter_m"),
                height_m=d.get("height_m"),
                dem_elevation_m=d.get("dem_elevation_m"),
                dem_slope_deg=d.get("dem_slope_deg"),
                coverage_valid=d.get("coverage_valid"),
                uncertainty_flags=list(d.get("uncertainty_flags") or []),
                detectability_note=d.get("detectability_note", ""),
                provenance=dict(d.get("provenance") or {}),
                polygon_projected_m=d.get("polygon_projected_m"),
                polygon_lunar_lon_lat_deg=d.get("polygon_lunar_lon_lat_deg"),
                uncertainty=dict(d.get("uncertainty") or {}),
                raw_detection_snapshot=dict(d.get("raw_detection_snapshot") or {}),
            )
        )

    if records:
        first = records[0]
        prov = first.provenance
        s02 = Stage02DetectionsInterchange(
            source_image=source_raster.path.name,
            model_id=first.model_id,
            checkpoint_path="",
            checkpoint_sha256=first.checkpoint_sha256,
            profile_id=first.profile_id,
            method=str(prov.get("method", "overlapping_tiled_native")),
            gsd_m_per_px=source_raster.nominal_gsd_m_per_px,
            latency_ms=None,
            head_max_det=1000,
            scientifically_optimized=bool(prov.get("scientifically_optimized", False)),
            g1_status=str(prov.get("g1_status", "G1_NOT_PASSED_FALLBACK_ACTIVE")),
            detections=tuple(r.raw_detection_snapshot for r in records),
        )
    else:
        s02 = Stage02DetectionsInterchange(
            source_image=source_raster.path.name,
            model_id="cached_empty",
            checkpoint_path="",
            checkpoint_sha256="0" * 64,
            profile_id="unknown",
            method="cached_empty",
            gsd_m_per_px=source_raster.nominal_gsd_m_per_px,
            latency_ms=None,
            head_max_det=None,
            scientifically_optimized=False,
            g1_status="G1_NOT_PASSED_FALLBACK_ACTIVE",
            detections=(),
        )
    return BoulderAnalysisResult(
        source_raster=source_raster,
        stage02=s02,
        records=tuple(records),
        lunar_feature_collection={},
        registration=registration,
        runtime_sec=0.0,
        summary={"reused_from": str(catalogue_path)},
    )


@dataclass
class AnalysisSession:
    """In-memory state of an executed Stage 03G region analysis across revisions and recalculations."""

    analysis_id: str
    request: AnalysisRequest
    source_raster: RasterProduct
    dem: RasterProduct | None
    coverage: RasterProduct | None
    registration: MultiLayerRegistrationResult | None
    revision_history: VerificationRevisionHistory
    hazard_result: HazardPipelineResult
    uncertainty_result: UncertaintyPipelineResult | None
    photometry_summary: dict[str, Any] | None
    population_summary: dict[str, Any] | None
    execution_status: ExecutionStatusRecord
    stage_runtimes_ms: dict[str, float] = field(default_factory=dict)
    manifest: dict[str, Any] = field(default_factory=dict)
    ai_inference_runs: int = 0


class LunarisScienceEngine:
    """Unified, checkpoint-agnostic orchestration engine for LUNARIS Stage 03 & Stage 04 handover."""

    def __init__(self, *, repo_root: str | Path | None = None) -> None:
        self._repo_root = Path(repo_root) if repo_root else Path(__file__).resolve().parents[2]
        self._cache = UnifiedScienceCache()
        self._hazard_pipeline = Stage03HazardPipeline()
        self._uncertainty_pipeline = Stage03DUncertaintyPipeline(repo_root=self._repo_root)
        self._photometry_pipeline = Stage03EPhotometryPipeline()
        self._population_pipeline = Stage03FPopulationPipeline(repo_root=self._repo_root)
        self._sessions: dict[str, AnalysisSession] = {}
        self._statuses: dict[str, ExecutionStatusRecord] = {}
        self._seq: int = 0

    @property
    def cache(self) -> UnifiedScienceCache:
        return self._cache

    def list_analyses(self) -> list[str]:
        return list(self._sessions.keys())

    def get_analysis(self, analysis_id: str) -> AnalysisSession:
        if analysis_id not in self._sessions:
            raise KeyError(f"Unknown analysis_id: {analysis_id}")
        return self._sessions[analysis_id]

    def get_status(self, analysis_id: str) -> ExecutionStatusRecord:
        if analysis_id not in self._statuses:
            raise KeyError(f"Unknown analysis_id: {analysis_id}")
        return self._statuses[analysis_id]

    def _emit_status(
        self,
        analysis_id: str,
        *,
        state: ExecutionState,
        step: str,
        progress: float,
        message: str,
        completed: list[str],
        callback: ProgressCallback | None,
        error: str | None = None,
    ) -> ExecutionStatusRecord:
        rec = ExecutionStatusRecord(
            analysis_id=analysis_id,
            state=state,
            current_step=step,
            progress_fraction=round(progress, 3),
            message=message,
            completed_steps=tuple(completed),
            stale_components=self._cache.get_stale_components(analysis_id),
            error=error,
        )
        self._statuses[analysis_id] = rec
        if callback is not None:
            callback(rec)
        return rec

    def analyze_region(
        self,
        request: AnalysisRequest,
        *,
        cached_analysis: BoulderAnalysisResult | None = None,
        cached_registration: MultiLayerRegistrationResult | None = None,
        cached_rasters: tuple[RasterProduct, RasterProduct | None, RasterProduct | None] | None = None,
        stage02_override: Stage02DetectionsInterchange | None = None,
        progress_callback: ProgressCallback | None = None,
        cancel_token: CancellationToken | None = None,
    ) -> AnalysisSession:
        """Execute full unified science pipeline cleanly honoring execution modes, caches & cancellation."""
        self._seq += 1
        aid = request.analysis_id or f"lunaris_a{self._seq:04d}_{request.config_hash()[:8]}"
        completed: list[str] = []
        runtimes: dict[str, float] = {}

        self._emit_status(
            aid, state="PENDING", step="init", progress=0.0,
            message=f"Initialized analysis '{aid}' (mode={request.mode}).",
            completed=completed, callback=progress_callback,
        )

        try:
            t_total0 = time.perf_counter()
            if cancel_token:
                cancel_token.check()

            # Step 1: Geospatial ingestion & registration
            t_geo0 = time.perf_counter()
            self._emit_status(
                aid, state="RUNNING", step="geospatial_ingestion", progress=0.15,
                message="Loading source imagery and validating planetary CRS / terrain products.",
                completed=completed, callback=progress_callback,
            )
            if cached_rasters is not None and (
                Path(request.source_imagery_path).resolve() == cached_rasters[0].path.resolve()
            ):
                src_raster, dem_raster, cov_raster = cached_rasters
            else:
                src_raster = load_raster_product(
                    request.source_imagery_path,
                    expected_role="orthomosaic_imagery",
                    assumed_gsd_m_per_px=request.assumed_gsd_m_per_px,
                )
                dem_raster = load_raster_product(request.dem_path, expected_role="dem_elevation_m") if request.dem_path else None
                cov_raster = load_raster_product(request.coverage_path, expected_role="discrete_coverage_mask") if request.coverage_path else None

            reg_res: MultiLayerRegistrationResult | None = None
            if dem_raster is not None and src_raster.georeferenced:
                if cached_registration is not None:
                    reg_res = cached_registration
                else:
                    reg_res = register_terrain_layers(
                        src_raster,
                        dem=dem_raster,
                        coverage=cov_raster,
                        repo_root=str(self._repo_root),
                    )
            elif cov_raster is not None and src_raster.georeferenced:
                cov_rep = verify_cross_layer_alignment(src_raster, cov_raster)
                if not cov_rep.overlaps:
                    raise ValueError("Coverage mask does not overlap source imagery.")
            runtimes["geospatial_ingestion_ms"] = (time.perf_counter() - t_geo0) * 1000.0
            completed.append("geospatial_ingestion")

            if cancel_token:
                cancel_token.check()

            # Step 2: AI perception / cache resolution (strict checkpoint mismatch guard!)
            t_ai0 = time.perf_counter()
            self._emit_status(
                aid, state="RUNNING", step="perception_and_measurements", progress=0.35,
                message="Resolving Stage 02 detections & Stage 03B local AEQD physical measurements.",
                completed=completed, callback=progress_callback,
            )
            req_ckpt_sha = _compute_file_sha256_prefix(Path(request.checkpoint_path)) if request.checkpoint_path else None
            ai_key = build_dependency_key({
                "src": src_raster.sha256,
                "dem": dem_raster.sha256 if dem_raster else None,
                "cov": cov_raster.sha256 if cov_raster else None,
                "ckpt": req_ckpt_sha,
                "prof": request.inference_profile,
                "conf": request.confidence_threshold,
                "override": stage02_override.checkpoint_sha256 if stage02_override else None,
                "cached_path": str(request.cached_catalogue_path) if request.cached_catalogue_path else None,
            })

            ai_runs = 0
            analysis_res: BoulderAnalysisResult | None = self._cache.get_baseline(ai_key)
            if analysis_res is None:
                if cached_analysis is not None:
                    # Model substitution guard: only reuse cached_analysis if source & checkpoint match
                    src_match = cached_analysis.source_raster.sha256 == src_raster.sha256
                    ckpt_match = (req_ckpt_sha is None) or (cached_analysis.stage02.checkpoint_sha256.lower() == req_ckpt_sha.lower())
                    if src_match and ckpt_match:
                        analysis_res = cached_analysis
                if analysis_res is None and request.cached_catalogue_path is not None and stage02_override is None:
                    loaded = _load_cached_boulder_analysis(
                        catalogue_path=Path(request.cached_catalogue_path),
                        source_raster=src_raster,
                        dem=dem_raster,
                        coverage=cov_raster,
                        registration=reg_res,
                    )
                    if req_ckpt_sha is None or loaded.stage02.checkpoint_sha256.lower() == req_ckpt_sha.lower():
                        analysis_res = loaded

                if analysis_res is None:
                    meas_engine = LunarBoulderMeasurementEngine(
                        checkpoint_path=request.checkpoint_path,
                        repo_root=self._repo_root,
                    )
                    analysis_res = meas_engine.analyze_raster(
                        src_raster,
                        profile=request.inference_profile,
                        stage02_override=stage02_override,
                        dem=dem_raster,
                        coverage=cov_raster,
                        registration=reg_res,
                        conf=request.confidence_threshold,
                    )
                    ai_runs = 1 if stage02_override is None else 0
                self._cache.put_baseline(ai_key, analysis_res)
            runtimes["perception_and_measurements_ms"] = (time.perf_counter() - t_ai0) * 1000.0
            completed.append("perception_and_measurements")

            rev_history = VerificationRevisionHistory(analysis_res)
            if cancel_token:
                cancel_token.check()

            # Step 3: Downstream scientific layers
            haz_res, unc_res, phot_sum, pop_sum = self._compute_downstream_layers(
                analysis_id=aid,
                request=request,
                working_analysis=analysis_res,
                dem=dem_raster,
                coverage=cov_raster,
                registration=reg_res,
                runtimes=runtimes,
                completed=completed,
                progress_callback=progress_callback,
                cancel_token=cancel_token,
                rev_history=rev_history,
            )

            runtimes["total_ms"] = (time.perf_counter() - t_total0) * 1000.0
            final_state: ExecutionState = (
                "COMPLETED"
                if (analysis_res.stage02.scientifically_optimized and (phot_sum is None or phot_sum.get("solar_geometry_available")))
                else "COMPLETED_WITH_LIMITATIONS"
            )
            status_rec = self._emit_status(
                aid, state=final_state, step="completed", progress=1.0,
                message=f"Analysis '{aid}' completed cleanly ({final_state}).",
                completed=completed, callback=progress_callback,
            )

            manifest = build_unified_analysis_manifest(
                analysis_id=aid,
                request=request,
                baseline_analysis=analysis_res,
                active_revision=rev_history.active_revision,
                hazard_result=haz_res,
                uncertainty_result=unc_res,
                photometry_result=phot_sum,
                population_result=pop_sum,
                dem_available=dem_raster is not None,
                coverage_available=cov_raster is not None,
                stage_runtimes_ms=runtimes,
                execution_state=final_state,
            )

            session = AnalysisSession(
                analysis_id=aid,
                request=request,
                source_raster=src_raster,
                dem=dem_raster,
                coverage=cov_raster,
                registration=reg_res,
                revision_history=rev_history,
                hazard_result=haz_res,
                uncertainty_result=unc_res,
                photometry_summary=phot_sum,
                population_summary=pop_sum,
                execution_status=status_rec,
                stage_runtimes_ms=runtimes,
                manifest=manifest,
                ai_inference_runs=ai_runs,
            )
            self._sessions[aid] = session
            return session

        except CancelledExecutionError as exc:
            self._emit_status(
                aid, state="CANCELLED", step="cancelled", progress=0.0,
                message="Cooperative cancellation triggered.", completed=completed,
                callback=progress_callback, error=str(exc),
            )
            raise
        except Exception as exc:
            self._emit_status(
                aid, state="FAILED", step="failed", progress=0.0,
                message=f"Execution failed: {exc}", completed=completed,
                callback=progress_callback, error=str(exc),
            )
            raise

    def _compute_downstream_layers(
        self,
        *,
        analysis_id: str,
        request: AnalysisRequest,
        working_analysis: BoulderAnalysisResult,
        dem: RasterProduct | None,
        coverage: RasterProduct | None,
        registration: MultiLayerRegistrationResult | None,
        runtimes: dict[str, float],
        completed: list[str],
        progress_callback: ProgressCallback | None,
        cancel_token: CancellationToken | None,
        revision_tag: str = "rev_0000_ai_baseline",
        rev_history: VerificationRevisionHistory | None = None,
    ) -> tuple[HazardPipelineResult, UncertaintyPipelineResult | None, dict[str, Any] | None, dict[str, Any] | None]:
        """Execute Stage 03C hazards + optional 03D uncertainty + optional 03E/03F research cleanly."""
        if cancel_token:
            cancel_token.check()

        # Essential: Dynamic Hazard Classification (Stage 03C)
        t_haz0 = time.perf_counter()
        self._emit_status(
            analysis_id, state="RUNNING", step="dynamic_hazards", progress=0.55,
            message="Computing metric evidence layers and 4-class dynamic hazards.",
            completed=completed, callback=progress_callback,
        )
        haz_res = self._hazard_pipeline.run(
            working_analysis,
            request.hazard_config,
            dem=dem,
            coverage=coverage,
            detection_revision=revision_tag,
        )
        runtimes["hazards_ms"] = (time.perf_counter() - t_haz0) * 1000.0
        completed.append("dynamic_hazards")
        self._cache.clear_stale_component(analysis_id, "hazards")

        unc_res: UncertaintyPipelineResult | None = None
        phot_sum: dict[str, Any] | None = None
        pop_sum: dict[str, Any] | None = None

        if request.mode in ("scientific", "research"):
            if cancel_token:
                cancel_token.check()
            t_unc0 = time.perf_counter()
            self._emit_status(
                analysis_id, state="RUNNING", step="uncertainty_intelligence", progress=0.72,
                message="Computing visibility proxy, detectability, calibration & mission compatibility.",
                completed=completed, callback=progress_callback,
            )
            unc_res = self._uncertainty_pipeline.run(
                working_analysis,
                hazard_config=request.hazard_config,
                mission=request.mission_requirements,
                visibility_config=request.visibility_config,
                dem=dem,
                coverage=coverage,
                detection_revision=revision_tag,
            )
            runtimes["uncertainty_ms"] = (time.perf_counter() - t_unc0) * 1000.0
            completed.append("uncertainty_intelligence")
            self._cache.clear_stale_component(analysis_id, "uncertainty")

        prov = self._resolve_illumination_provenance(working_analysis, request)
        if request.mode == "research" or prov.solar_geometry.available:
            if cancel_token:
                cancel_token.check()
            t_phot0 = time.perf_counter()
            if request.mode == "research":
                self._emit_status(
                    analysis_id, state="RUNNING", step="research_photometry_and_population", progress=0.88,
                    message="Running shadow photometry & boulder height estimation.",
                    completed=completed, callback=progress_callback,
                )
            phot_res = self._photometry_pipeline.run(
                working_analysis,
                provenance=prov,
                dem=dem,
                registration=registration,
                visibility_result=unc_res.visibility if unc_res else None,
                visibility_config=request.visibility_config,
                mission=request.mission_requirements,
                grid=haz_res.evidence.grid,
            )
            runtimes["photometry_ms"] = (time.perf_counter() - t_phot0) * 1000.0
            enriched_recs = merge_photometry_into_records(working_analysis.records, phot_res)
            working_analysis = replace(working_analysis, records=enriched_recs)
            if rev_history is not None:
                rev_history._baseline_analysis = replace(rev_history.baseline_analysis, records=enriched_recs)
                if hasattr(rev_history, "_revisions") and rev_history._revisions:
                    rev_history._revisions[-1] = replace(
                        rev_history._revisions[-1],
                        active_records=enriched_recs,
                    )
            phot_sum = {
                "executed": True,
                "product_id": prov.product_id,
                "solar_geometry_available": prov.solar_geometry.available,
                "solar_geometry_status": prov.solar_geometry.status,
                "solar_incidence_deg": prov.solar_geometry.solar_incidence_deg,
                "solar_elevation_deg": prov.solar_geometry.solar_elevation_deg,
                "solar_azimuth_deg": prov.solar_geometry.solar_azimuth_deg,
                "candidate_shadow_count": phot_res.illumination_observation["shadow_candidate_count"],
                "conditional_heights_computed": (
                    phot_res.illumination_observation["height_status_counts"]["FLAT_TERRAIN_CONDITIONAL"]
                    + phot_res.illumination_observation["height_status_counts"]["TERRAIN_CORRECTED_CONDITIONAL"]
                ),
                "heights_preserved_null": phot_res.illumination_observation["height_status_counts"]["UNAVAILABLE"],
                "height_screening_summary": phot_res.height_screening_summary,
                "runtime_ms": phot_res.runtime_ms,
            }
            self._cache.clear_stale_component(analysis_id, "photometry")

        if request.mode == "research":
            # Optional Stage 03F Population Modeling
            t_pop0 = time.perf_counter()
            cat_f = load_population_catalogue(
                working_analysis.records,
                survey_area_m2=haz_res.evidence.grid.observed_area_m2,
                source_id=working_analysis.source_raster.path.name,
                nominal_raster_area_m2=haz_res.evidence.grid.width * haz_res.evidence.grid.cell_size_x_m * haz_res.evidence.grid.height * haz_res.evidence.grid.cell_size_y_m,
                provenance={
                    "g1_status": working_analysis.stage02.g1_status,
                    "scientifically_optimized": working_analysis.stage02.scientifically_optimized,
                },
            )
            pop_res = self._population_pipeline.run(
                cat_f,
                diameter_definition=request.population_diameter_definition,
                d_min_fit_m=request.population_d_min_m,
                unresolved_interval_m=request.population_unresolved_interval_m,
                visibility_summary=dict(unc_res.visibility.summary) if unc_res else None,
                n_bootstrap=request.population_n_bootstrap,
                seed=request.seed,
                unioned_occupied_rock_area_m2=haz_res.evidence.abundance.total_mapped_rock_area_m2,
            )
            runtimes["population_ms"] = (time.perf_counter() - t_pop0) * 1000.0
            pop_sum = {
                "executed": True,
                "schema_record": pop_res.schema_record.to_dict(),
                "best_in_sample_aic_family": pop_res.model_comparison.best_in_sample_aic_family,
                "completeness_status": pop_res.completeness.completeness_status,
                "spatial_support_level": pop_res.spatial.spatial_support_level,
                "runtime_ms": pop_res.runtime_ms,
            }
            self._cache.clear_stale_component(analysis_id, "population")

            # Attach read-only research status onto Stage 03D result without modifying hazard classes!
            if unc_res is not None:
                unc_res = self._uncertainty_pipeline.run(
                    working_analysis,
                    hazard_config=request.hazard_config,
                    mission=request.mission_requirements,
                    visibility_config=request.visibility_config,
                    dem=dem,
                    coverage=coverage,
                    detection_revision=revision_tag,
                    population_record=pop_res.schema_record.to_dict(),
                    conditional_encounter_estimates=[e.to_dict() for e in pop_res.encounter_estimates],
                )
            completed.append("research_photometry_and_population")

        return haz_res, unc_res, phot_sum, pop_sum

    def _resolve_illumination_provenance(
        self,
        analysis: BoulderAnalysisResult,
        request: AnalysisRequest,
    ) -> IlluminationProvenance:
        if request.solar_geometry is not None:
            return IlluminationProvenance(
                image_id=analysis.source_raster.path.name,
                product_id=request.solar_product_id or analysis.source_raster.path.stem,
                solar_geometry=request.solar_geometry,
                source_urls=(),
                acquisition_time_window_utc=(request.solar_geometry.acquisition_timestamp_utc, request.solar_geometry.acquisition_timestamp_utc),
                is_controlled_mosaic=request.solar_geometry.is_multi_acquisition_mosaic,
                has_pixel_seam_backplane=request.solar_geometry.has_verified_pixel_seam_backplane,
                missing_fields=(),
            )
        parent = analysis.source_raster.path.parent.parent
        if (parent / "labels" / "NAC_DTM_APOLLO17_2M.LBL").exists():
            return inspect_apollo17_illumination_provenance(parent)

        prod_id = request.solar_product_id or analysis.source_raster.path.stem
        obs_id = extract_lroc_observation_id(prod_id) or extract_lroc_observation_id(analysis.source_raster.path.name)
        if obs_id:
            lroc_sg = fetch_lroc_solar_geometry(obs_id)
            if lroc_sg and lroc_sg.get("incidence_deg") is not None and lroc_sg.get("solar_azimuth_deg") is not None:
                solar = SolarGeometrySpec.from_incidence_and_azimuth(
                    solar_incidence_deg=float(lroc_sg["incidence_deg"]),
                    solar_azimuth_deg=float(lroc_sg["solar_azimuth_deg"]),
                    emission_angle_deg=lroc_sg.get("emission_angle_deg"),
                    phase_angle_deg=lroc_sg.get("phase_angle_deg"),
                    incidence_reference="reference_sphere",
                    solar_incidence_uncertainty_deg=0.5,
                    solar_azimuth_uncertainty_deg=2.0,
                    acquisition_timestamp_utc=lroc_sg.get("observation_time"),
                    source_product_id=str(lroc_sg.get("product_id") or obs_id),
                )
                ext_url = lroc_sg.get("external_url")
                return IlluminationProvenance(
                    image_id=analysis.source_raster.path.name,
                    product_id=str(lroc_sg.get("product_id") or obs_id),
                    solar_geometry=solar,
                    source_urls=(str(ext_url),) if ext_url else (),
                    acquisition_time_window_utc=(lroc_sg.get("observation_time"), lroc_sg.get("observation_time")),
                    is_controlled_mosaic=False,
                    has_pixel_seam_backplane=False,
                    missing_fields=(),
                    notes=("Resolved from official NASA/ASU LROC CDR observation metadata.",),
                )

        solar = SolarGeometrySpec.unavailable(
            status="SOLAR_GEOMETRY_UNAVAILABLE",
            source_product_id=prod_id,
            is_multi_acquisition_mosaic=False,
            reason="No verified solar incidence/azimuth metadata supplied in AnalysisRequest or identifiable LROC observation.",
        )
        return IlluminationProvenance(
            image_id=analysis.source_raster.path.name,
            product_id=prod_id,
            solar_geometry=solar,
            source_urls=(),
            acquisition_time_window_utc=(None, None),
            is_controlled_mosaic=False,
            has_pixel_seam_backplane=False,
            missing_fields=("solar_incidence_deg", "solar_azimuth_deg"),
        )

    def recalculate_hazards(
        self,
        analysis_id: str,
        hazard_config: HazardThresholdConfig,
    ) -> AnalysisSession:
        """Instantly recalculate dynamic hazards & uncertainty from cached spatial evidence (zero AI)."""
        session = self.get_analysis(analysis_id)
        t0 = time.perf_counter()
        active_rev = session.revision_history.active_revision
        working = replace(session.revision_history.baseline_analysis, records=active_rev.active_records)
        new_req = replace(session.request, hazard_config=hazard_config)

        haz_res = self._hazard_pipeline.run(
            working,
            hazard_config,
            dem=session.dem,
            coverage=session.coverage,
            detection_revision=active_rev.revision_id,
        )
        unc_res = session.uncertainty_result
        if new_req.mode in ("scientific", "research"):
            pop_rec = (session.population_summary or {}).get("schema_record")
            unc_res = self._uncertainty_pipeline.run(
                working,
                hazard_config=hazard_config,
                mission=new_req.mission_requirements,
                visibility_config=new_req.visibility_config,
                dem=session.dem,
                coverage=session.coverage,
                detection_revision=active_rev.revision_id,
                population_record=pop_rec,
            )

        recalc_ms = (time.perf_counter() - t0) * 1000.0
        runtimes = dict(session.stage_runtimes_ms)
        runtimes["last_hazard_recalculation_ms"] = round(recalc_ms, 3)
        manifest = build_unified_analysis_manifest(
            analysis_id=analysis_id,
            request=new_req,
            baseline_analysis=session.revision_history.baseline_analysis,
            active_revision=active_rev,
            hazard_result=haz_res,
            uncertainty_result=unc_res,
            photometry_result=session.photometry_summary,
            population_result=session.population_summary,
            dem_available=session.dem is not None,
            coverage_available=session.coverage is not None,
            stage_runtimes_ms=runtimes,
            execution_state=session.execution_status.state,
        )
        new_session = replace(
            session,
            request=new_req,
            hazard_result=haz_res,
            uncertainty_result=unc_res,
            stage_runtimes_ms=runtimes,
            manifest=manifest,
        )
        self._sessions[analysis_id] = new_session
        return new_session

    def assess_mission_compatibility(
        self,
        analysis_id: str,
        mission: MissionRequirements,
    ) -> AnalysisSession:
        """Evaluate new mission requirements cleanly using cached spatial layers (zero AI)."""
        session = self.get_analysis(analysis_id)
        t0 = time.perf_counter()
        active_rev = session.revision_history.active_revision
        working = replace(session.revision_history.baseline_analysis, records=active_rev.active_records)
        new_mode = "scientific" if session.request.mode == "essential" else session.request.mode
        new_req = replace(session.request, mode=new_mode, mission_requirements=mission)

        pop_rec = (session.population_summary or {}).get("schema_record")
        unc_res = self._uncertainty_pipeline.run(
            working,
            hazard_config=new_req.hazard_config,
            mission=mission,
            visibility_config=new_req.visibility_config,
            dem=session.dem,
            coverage=session.coverage,
            detection_revision=active_rev.revision_id,
            population_record=pop_rec,
        )
        runtimes = dict(session.stage_runtimes_ms)
        runtimes["last_mission_assessment_ms"] = round((time.perf_counter() - t0) * 1000.0, 3)
        manifest = build_unified_analysis_manifest(
            analysis_id=analysis_id,
            request=new_req,
            baseline_analysis=session.revision_history.baseline_analysis,
            active_revision=active_rev,
            hazard_result=session.hazard_result,
            uncertainty_result=unc_res,
            photometry_result=session.photometry_summary,
            population_result=session.population_summary,
            dem_available=session.dem is not None,
            coverage_available=session.coverage is not None,
            stage_runtimes_ms=runtimes,
            execution_state=session.execution_status.state,
        )
        new_session = replace(
            session,
            request=new_req,
            uncertainty_result=unc_res,
            stage_runtimes_ms=runtimes,
            manifest=manifest,
        )
        self._sessions[analysis_id] = new_session
        return new_session

    def inspect_boulder(self, analysis_id: str, boulder_id: str) -> dict[str, Any]:
        """Inspect single boulder physical measurements, sensitivity & revision verification status."""
        session = self.get_analysis(analysis_id)
        rev = session.revision_history.active_revision
        rec = next((r for r in rev.active_records if r.boulder_id == boulder_id), None)
        if rec is None:
            if boulder_id in rev.rejected_boulder_ids:
                return sanitize_strict_json({
                    "analysis_id": analysis_id,
                    "boulder_id": boulder_id,
                    "verification_status": "REJECTED_FALSE_POSITIVE",
                    "revision_id": rev.revision_id,
                    "record": None,
                })
            raise KeyError(f"Unknown boulder_id '{boulder_id}' in analysis '{analysis_id}'")

        meas_sens = None
        if session.uncertainty_result is not None:
            m = next((x for x in session.uncertainty_result.measurement_uncertainty.per_boulder if x.boulder_id == boulder_id), None)
            if m is not None:
                from dataclasses import asdict
                meas_sens = asdict(m)

        return sanitize_strict_json({
            "analysis_id": analysis_id,
            "boulder_id": boulder_id,
            "revision_id": rev.revision_id,
            "verification_flags": {
                "accepted": boulder_id in rev.accepted_boulder_ids,
                "uncertain": boulder_id in rev.uncertain_boulder_ids,
                "human_added": boulder_id in rev.human_added_boulder_ids,
                "edited_polygon": boulder_id in rev.edited_boulder_ids,
                "human_verified_not_ground_truth": True,
            },
            "record": rec.to_dict(),
            "measurement_sensitivity": meas_sens,
        })

    def inspect_cell(
        self,
        analysis_id: str,
        *,
        row: int | None = None,
        col: int | None = None,
        lon_deg: float | None = None,
        lat_deg: float | None = None,
    ) -> dict[str, Any]:
        """Inspect grid cell `(row, col)` or `(lon_deg, lat_deg)` hazard & uncertainty explanations."""
        session = self.get_analysis(analysis_id)
        grid = session.hazard_result.evidence.grid

        if (row is None or col is None) and (lon_deg is not None and lat_deg is not None):
            if grid.crs is None:
                raise ValueError("Cannot query lon/lat coordinates on an image-local non-georeferenced analysis.")
            px_m, py_m = grid.crs.transform_lonlat_to_projected(float(lon_deg), float(lat_deg))
            cell = grid.projected_to_cell(px_m, py_m)
            if cell is None:
                raise ValueError(f"Coordinates ({lon_deg}, {lat_deg}) lie outside analysis grid extent.")
            col, row = cell

        if row is None or col is None:
            raise ValueError("Provide either (row, col) or (lon_deg, lat_deg).")
        if not (0 <= row < grid.height and 0 <= col < grid.width):
            raise IndexError(f"Cell ({row}, {col}) outside grid bounds ({grid.height}, {grid.width}).")

        if session.uncertainty_result is not None:
            payload = session.uncertainty_result.explain_cell(row, col)
        else:
            payload = session.hazard_result.explain_cell(row, col)

        rev = session.revision_history.active_revision
        payload["analysis_id"] = analysis_id
        payload["revision_id"] = rev.revision_id
        payload["is_demonstration_only_revision"] = rev.is_demonstration_only
        return sanitize_strict_json(payload)

    def apply_review_revision(
        self,
        analysis_id: str,
        actions: Sequence[ReviewActionInput],
        *,
        reviewer_id: str,
        summary_reason: str = "Manual detection verification revision",
        is_demonstration_only: bool = False,
    ) -> AnalysisSession:
        """Apply human revision, invalidate dependent evidence caches & recalculate without AI."""
        session = self.get_analysis(analysis_id)
        t0 = time.perf_counter()

        new_rev = apply_human_verification_revision(
            session.revision_history,
            actions,
            reviewer_id=reviewer_id,
            summary_reason=summary_reason,
            dem=session.dem,
            coverage=session.coverage,
            registration=session.registration,
            is_demonstration_only=is_demonstration_only,
        )
        return self._recalculate_after_revision(session, new_rev, t0=t0)

    def restore_revision(
        self,
        analysis_id: str,
        target_revision_id: str,
        *,
        reviewer_id: str,
        reason: str = "Restore prior verified detection revision",
        is_demonstration_only: bool = False,
    ) -> AnalysisSession:
        """Restore earlier revision non-destructively and recalculate dependent scientific layers."""
        session = self.get_analysis(analysis_id)
        t0 = time.perf_counter()
        restored_rev = session.revision_history.restore_revision(
            target_revision_id,
            reviewer_id=reviewer_id,
            reason=reason,
            is_demonstration_only=is_demonstration_only,
        )
        return self._recalculate_after_revision(session, restored_rev, t0=t0)

    def _recalculate_after_revision(
        self,
        session: AnalysisSession,
        revision: DetectionRevision,
        *,
        t0: float,
    ) -> AnalysisSession:
        aid = session.analysis_id
        if revision.stale_modules:
            self._cache.mark_revision_stale(aid, revision.stale_modules)

        working = replace(session.revision_history.baseline_analysis, records=revision.active_records)
        completed: list[str] = []
        runtimes = dict(session.stage_runtimes_ms)

        haz_res, unc_res, phot_sum, pop_sum = self._compute_downstream_layers(
            analysis_id=aid,
            request=session.request,
            working_analysis=working,
            dem=session.dem,
            coverage=session.coverage,
            registration=session.registration,
            runtimes=runtimes,
            completed=completed,
            progress_callback=None,
            cancel_token=None,
            revision_tag=revision.revision_id,
        )
        runtimes["revision_recalculation_ms"] = (time.perf_counter() - t0) * 1000.0
        status_rec = self._emit_status(
            aid,
            state=session.execution_status.state,
            step="revision_recalculated",
            progress=1.0,
            message=f"Applied {revision.revision_id} and recalculated dependent layers without AI inference.",
            completed=completed,
            callback=None,
        )
        manifest = build_unified_analysis_manifest(
            analysis_id=aid,
            request=session.request,
            baseline_analysis=session.revision_history.baseline_analysis,
            active_revision=revision,
            hazard_result=haz_res,
            uncertainty_result=unc_res,
            photometry_result=phot_sum,
            population_result=pop_sum,
            dem_available=session.dem is not None,
            coverage_available=session.coverage is not None,
            stage_runtimes_ms=runtimes,
            execution_state=status_rec.state,
        )
        new_session = replace(
            session,
            hazard_result=haz_res,
            uncertainty_result=unc_res,
            photometry_summary=phot_sum,
            population_summary=pop_sum,
            stage_runtimes_ms=runtimes,
            execution_status=status_rec,
            manifest=manifest,
        )
        self._sessions[aid] = new_session
        return new_session

    def get_capabilities(self, analysis_id: str) -> dict[str, Any]:
        return self.get_analysis(analysis_id).manifest["capabilities"]

    def get_evidence_dashboard(self, analysis_id: str) -> dict[str, Any]:
        session = self.get_analysis(analysis_id)
        return build_evidence_dashboard_summary(manifest=session.manifest)

    def get_manifest(self, analysis_id: str) -> dict[str, Any]:
        return self.get_analysis(analysis_id).manifest

    def export_analysis(
        self,
        analysis_id: str,
        *,
        export_root: str | Path,
        visualization_paths: list[Path] | None = None,
        mission_exports: dict[str, Any] | None = None,
        create_zip: bool = True,
    ) -> dict[str, Any]:
        """Package full SHA-256 verified `LUNARIS_ANALYSIS/` bundle & optional ZIP archive."""
        session = self.get_analysis(analysis_id)
        dashboard = self.get_evidence_dashboard(analysis_id)
        audit = build_verification_audit_report(session.revision_history)

        extra_reports = {
            "verification_audit": audit,
            "photometry_report": session.photometry_summary,
            "population_report": session.population_summary,
        }
        crs_info = session.source_raster.crs.to_metadata_dict() if session.source_raster.crs else None
        return export_analysis_bundle(
            export_root=export_root,
            manifest=session.manifest,
            evidence_dashboard=dashboard,
            revision=session.revision_history.active_revision,
            hazard_result=session.hazard_result,
            uncertainty_result=session.uncertainty_result,
            crs_info=crs_info,
            coordinate_system_mode=session.source_raster.coordinate_system_mode,
            extra_reports=extra_reports,
            visualization_paths=visualization_paths,
            mission_exports=mission_exports,
            create_zip=create_zip,
            repo_root=self._repo_root,
        )
