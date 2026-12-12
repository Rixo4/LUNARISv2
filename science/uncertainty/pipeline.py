"""Dependency-aware Stage 03D quantitative uncertainty pipeline & GeoTIFF/PNG exporter."""
from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Sequence

import numpy as np
from shapely.geometry import Polygon

from science.geospatial.raster import RasterProduct
from science.hazards.pipeline import FLOAT_NODATA, HazardPipelineResult, Stage03HazardPipeline, _write_array_geotiff
from science.hazards.thresholds import HazardThresholdConfig
from science.measurements.boulder import BoulderAnalysisResult
from science.uncertainty.compatibility import (
    COMPATIBILITY_CODES,
    MissionCompatibilityAssessment,
    MissionRequirements,
    assess_mission_compatibility,
)
from science.uncertainty.confidence import ConfidenceAssessment, DetectionConfidenceIntelligence
from science.uncertainty.coverage import CoverageAvailabilityResult, assess_observation_coverage
from science.uncertainty.detectability import DetectabilityEvaluation, DetectabilityRegistry
from science.uncertainty.evidence import EvidenceAvailabilityBundle, build_evidence_availability_bundle
from science.uncertainty.explanations import UNKNOWN_REASON_BITS, explain_uncertainty_cell
from science.uncertainty.measurement import (
    SceneMeasurementUncertaintyResult,
    analyze_scene_measurement_uncertainty,
)
from science.uncertainty.propagation import (
    DETECTABILITY_STATUS_CODES,
    UncertaintyPropagationResult,
    propagate_uncertainty_to_hazards,
)
from science.uncertainty.terrain import TERRAIN_QUALITY_CODES, TerrainUncertaintyResult, assess_terrain_evidence_quality
from science.uncertainty.visibility import VISIBILITY_CLASS_CODES, VisibilityAssessmentResult, VisibilityConfig, assess_visibility_proxy


@dataclass(frozen=True)
class UncertaintyPipelineResult:
    """Complete Stage 03D uncertainty, detectability, compatibility & propagated hazard result."""

    hazard_result: HazardPipelineResult
    coverage: CoverageAvailabilityResult
    visibility: VisibilityAssessmentResult
    detectability: DetectabilityEvaluation
    confidence_sample: ConfidenceAssessment | None
    measurement_uncertainty: SceneMeasurementUncertaintyResult
    terrain_uncertainty: TerrainUncertaintyResult
    compatibility: MissionCompatibilityAssessment
    propagation: UncertaintyPropagationResult
    evidence_availability: EvidenceAvailabilityBundle
    uncertainty_cache_hit: bool
    ai_inference_reexecuted: bool
    total_runtime_ms: float
    recalculation_runtime_ms: float
    population_model_status: str = "NOT_AVAILABLE"
    population_evidence: dict[str, Any] | None = None
    conditional_encounter_estimates: tuple[dict[str, Any], ...] = ()
    certified_landing_safety_score: None = None

    def explain_cell(self, row: int, col: int) -> dict[str, Any]:
        diam_arr = (
            self.hazard_result.evidence.obstacle_size.window_max_feret_m
            if self.hazard_result.classification.threshold_config.diameter_metric == "feret_max_m"
            else self.hazard_result.evidence.obstacle_size.window_max_equiv_diameter_m
        )
        return explain_uncertainty_cell(
            row=row,
            col=col,
            hazard_code=int(self.propagation.propagated_hazard_grid[row, col]),
            unknown_bitmask=int(self.propagation.unknown_reason_flags_grid[row, col]),
            visibility_code=int(self.visibility.visibility_proxy_grid[row, col]),
            visibility_quality=float(self.visibility.visibility_quality_grid[row, col]),
            compatibility_code=int(self.compatibility.compatibility_grid[row, col]),
            max_diameter_m=float(diam_arr[row, col]),
            density_per_100m2=float(self.hazard_result.evidence.density.density_per_100m2[row, col]),
            slope_deg=float(self.hazard_result.evidence.terrain.slope_deg[row, col]),
            clearance_m=float(self.hazard_result.evidence.clearance.available_clearance_m[row, col]),
            mission=self.compatibility.mission,
            detectability=self.detectability,
            confidence_assessment=self.confidence_sample,
            source_image=self.hazard_result.analysis.source_raster.path.name,
            model_id=self.hazard_result.analysis.stage02.model_id,
            checkpoint_sha256=self.hazard_result.analysis.stage02.checkpoint_sha256,
            profile_id=self.hazard_result.analysis.stage02.profile_id,
        )


class Stage03DUncertaintyPipeline:
    """Integrates cached Stage 03C hazard evidence with Stage 03D uncertainty & mission logic."""

    def __init__(
        self,
        *,
        detectability_registry: DetectabilityRegistry | None = None,
        confidence_intelligence: DetectionConfidenceIntelligence | None = None,
        repo_root: str | Path | None = None,
    ) -> None:
        self._repo_root = repo_root
        self._hazard_pipeline = Stage03HazardPipeline()
        self._detectability = detectability_registry or DetectabilityRegistry.from_workspace(repo_root=repo_root)
        self._confidence = confidence_intelligence or DetectionConfidenceIntelligence.from_workspace(repo_root=repo_root)
        self._visibility_cache: dict[str, VisibilityAssessmentResult] = {}
        self._measurement_cache: dict[str, SceneMeasurementUncertaintyResult] = {}

    def clear_cache(self) -> None:
        self._hazard_pipeline.clear_cache()
        self._visibility_cache.clear()
        self._measurement_cache.clear()

    def run(
        self,
        analysis: BoulderAnalysisResult,
        *,
        hazard_config: HazardThresholdConfig,
        mission: MissionRequirements,
        visibility_config: VisibilityConfig | None = None,
        dem: RasterProduct | None = None,
        coverage: RasterProduct | None = None,
        forbidden_polygons_m: Sequence[Polygon] = (),
        detection_revision: str | None = None,
        population_record: dict[str, Any] | None = None,
        conditional_encounter_estimates: Sequence[dict[str, Any]] = (),
    ) -> UncertaintyPipelineResult:
        """Compute Stage 03C cached evidence + Stage 03D uncertainty propagation (never re-runs AI)."""
        t0 = time.perf_counter()
        vis_cfg = visibility_config or VisibilityConfig()

        # 1. Reuse Stage 03C cached spatial evidence & hazard classification
        haz_res = self._hazard_pipeline.run(
            analysis,
            hazard_config,
            dem=dem,
            coverage=coverage,
            forbidden_polygons_m=forbidden_polygons_m,
            detection_revision=detection_revision,
        )
        grid = haz_res.evidence.grid

        # 2. Coverage & Native-Resolution Visibility Proxy (cached on source + visibility_config + grid)
        vis_key = hashlib.sha256(
            json.dumps({
                "src": analysis.source_raster.sha256,
                "cov": coverage.sha256 if coverage else None,
                "grid": f"{grid.width}x{grid.height}@{grid.cell_size_x_m}",
                "vis": vis_cfg.version,
                "win": vis_cfg.local_contrast_window_px,
                "dq": vis_cfg.dark_quantile,
                "solar": vis_cfg.has_validated_solar_geometry,
            }, sort_keys=True).encode("utf-8")
        ).hexdigest()[:20]

        vis_hit = vis_key in self._visibility_cache
        cov_avail = assess_observation_coverage(grid, analysis.source_raster)
        if vis_hit:
            vis_res = self._visibility_cache[vis_key]
        else:
            vis_res = assess_visibility_proxy(grid, analysis.source_raster, config=vis_cfg)
            self._visibility_cache[vis_key] = vis_res

        # 3. Empirical Stage 02 Detectability & Grouped Confidence Applicability
        s02 = analysis.stage02
        det_eval = self._detectability.evaluate(
            checkpoint_sha256=s02.checkpoint_sha256,
            profile_id=s02.profile_id,
            source_gsd_m_per_px=analysis.source_raster.nominal_gsd_m_per_px,
            required_diameter_m=mission.min_hazardous_diameter_m,
            min_required_recall=mission.min_required_recall,
            min_detectable_px=hazard_config.min_detectable_px,
            detector_g1_optimized=s02.scientifically_optimized,
            require_g1_validation=mission.require_g1_validated_detector,
        )
        first_conf = next((r.confidence_raw for r in analysis.records if r.confidence_raw is not None), 0.5)
        sample_conf = self._confidence.calibrate_score(
            first_conf,
            checkpoint_sha256=s02.checkpoint_sha256,
            profile_id=s02.profile_id,
            inference_method=s02.method,
        )

        # 4. Physical Measurement Sensitivity (cached cleanly on evidence + hazard cutoff, independent of mission!)
        meas_key = hashlib.sha256(
            json.dumps({
                "ev_key": haz_res.evidence.cache_key,
                "thresh_m": hazard_config.diameter_low_upper_m,
            }, sort_keys=True).encode("utf-8")
        ).hexdigest()[:20]
        meas_hit = meas_key in self._measurement_cache
        if meas_hit:
            meas_res = self._measurement_cache[meas_key]
        else:
            meas_res = analyze_scene_measurement_uncertainty(
                grid,
                analysis.records,
                threshold_m=hazard_config.diameter_low_upper_m,
                window_width_m=hazard_config.window_width_m,
                window_height_m=hazard_config.window_height_m,
                diameter_field=hazard_config.diameter_metric,
            )
            self._measurement_cache[meas_key] = meas_res

        # 5. Terrain Uncertainty & Compatibility & Propagation (always fast recomputation!)
        t_recalc0 = time.perf_counter()
        terr_unc = assess_terrain_evidence_quality(grid, haz_res.evidence.terrain, dem=dem)
        compat = assess_mission_compatibility(
            grid=grid,
            coverage=cov_avail,
            visibility=vis_res,
            detectability=det_eval,
            terrain=terr_unc,
            measurement=meas_res,
            confidence_sample=sample_conf,
            mission=mission,
            window_coverage_sufficient=haz_res.evidence.density.coverage_sufficient_mask,
        )
        prop = propagate_uncertainty_to_hazards(
            grid=grid,
            base_classification=haz_res.classification,
            visibility=vis_res,
            detectability=det_eval,
            terrain=terr_unc,
            measurement=meas_res,
            confidence_sample=sample_conf,
            mission=mission,
        )
        ev_bundle = build_evidence_availability_bundle(
            coverage=cov_avail,
            visibility=vis_res,
            detectability=det_eval,
            terrain=terr_unc,
            measurement=meas_res,
            confidence_sample=sample_conf,
        )
        recalc_ms = (time.perf_counter() - t_recalc0) * 1000.0
        total_ms = (time.perf_counter() - t0) * 1000.0
        overall_cache_hit = bool(haz_res.cache_hit and vis_hit and meas_hit)

        pop_status = str(population_record.get("validation_status", "NOT_AVAILABLE")) if population_record else "NOT_AVAILABLE"
        return UncertaintyPipelineResult(
            hazard_result=haz_res,
            coverage=cov_avail,
            visibility=vis_res,
            detectability=det_eval,
            confidence_sample=sample_conf,
            measurement_uncertainty=meas_res,
            terrain_uncertainty=terr_unc,
            compatibility=compat,
            propagation=prop,
            evidence_availability=ev_bundle,
            uncertainty_cache_hit=overall_cache_hit,
            ai_inference_reexecuted=False,
            total_runtime_ms=round(total_ms, 3),
            recalculation_runtime_ms=round(recalc_ms + haz_res.recalculation_runtime_ms, 3),
            population_model_status=pop_status,
            population_evidence=dict(population_record) if population_record else None,
            conditional_encounter_estimates=tuple(dict(e) for e in conditional_encounter_estimates),
            certified_landing_safety_score=None,
        )


def _render_uncertainty_visualizations(
    result: UncertaintyPipelineResult,
    out_dir: Path,
) -> dict[str, str]:
    """Generate accessible Task 13 scientific uncertainty & compatibility visualizations."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import BoundaryNorm, ListedColormap
    from matplotlib.patches import Patch

    grid = result.hazard_result.evidence.grid
    minx, miny, maxx, maxy = grid.bounds_projected_m
    extent = [minx, maxx, miny, maxy]
    mission = result.compatibility.mission

    # 1. Multi-layer Map: Visibility Proxy | Detectability Status | Mission Compatibility
    vis_det_comp_png = out_dir / "visibility_detectability_compatibility.png"
    fig, axes = plt.subplots(1, 3, figsize=(16, 5.4), dpi=160)

    vis_cmap = ListedColormap(["#1d1e22", "#e9ecea", "#3a0ca3", "#adb5bd"])
    vis_norm = BoundaryNorm([-0.5, 0.5, 1.5, 2.5, 3.5], vis_cmap.N)
    axes[0].imshow(result.visibility.visibility_proxy_grid, cmap=vis_cmap, norm=vis_norm, extent=extent, origin="upper", interpolation="nearest")
    axes[0].set_title(f"Visibility Proxy (Provisional)\nShadow-Suspect: {result.visibility.summary.get('candidate_shadow_pct', 0.0):.2f}%", fontsize=9)
    axes[0].legend(
        handles=[
            Patch(facecolor="#e9ecea", edgecolor="black", label="1: Clearly Observable"),
            Patch(facecolor="#3a0ca3", edgecolor="black", label="2: Candidate Dark/Shadow"),
            Patch(facecolor="#adb5bd", edgecolor="black", label="3: Low Contrast"),
            Patch(facecolor="#1d1e22", edgecolor="black", label="0: Outside Coverage"),
        ],
        loc="lower right",
        fontsize=7.5,
    )

    det_cmap = ListedColormap(["#b5179e", "#f77f00", "#8d99ae", "#2a9d8f"])
    det_norm = BoundaryNorm([-0.5, 0.5, 1.5, 2.5, 3.5], det_cmap.N)
    axes[1].imshow(result.propagation.detectability_status_grid, cmap=det_cmap, norm=det_norm, extent=extent, origin="upper", interpolation="nearest")
    axes[1].set_title(
        f"Detectability & Resolution Limit\nReq: {mission.min_hazardous_diameter_m:.2f} m | Floor: {result.detectability.provisional_5px_floor_m} m",
        fontsize=9,
    )
    axes[1].legend(
        handles=[
            Patch(facecolor="#b5179e", edgecolor="black", label="0: Unsupported Res"),
            Patch(facecolor="#f77f00", edgecolor="black", label="1: Unsupported Size (<5 px)"),
            Patch(facecolor="#8d99ae", edgecolor="black", label="2: Recall Insuff / G1 Pending"),
            Patch(facecolor="#2a9d8f", edgecolor="black", label="3: Supported"),
        ],
        loc="lower right",
        fontsize=7.5,
    )

    comp_cmap = ListedColormap(["#2a9d8f", "#e9c46a", "#b5179e", "#6c757d"])
    comp_norm = BoundaryNorm([-0.5, 0.5, 1.5, 2.5, 3.5], comp_cmap.N)
    axes[2].imshow(result.compatibility.compatibility_grid, cmap=comp_cmap, norm=comp_norm, extent=extent, origin="upper", interpolation="nearest")
    axes[2].set_title(f"Mission Compatibility\nOverall: {result.compatibility.overall_status}", fontsize=9)
    axes[2].legend(
        handles=[
            Patch(facecolor="#2a9d8f", edgecolor="black", label="0: SUPPORTED"),
            Patch(facecolor="#e9c46a", edgecolor="black", label="1: LIMITED"),
            Patch(facecolor="#b5179e", edgecolor="black", label="2: UNSUPPORTED"),
            Patch(facecolor="#6c757d", edgecolor="black", label="3: INSUFFICIENT_EVIDENCE"),
        ],
        loc="lower right",
        fontsize=7.5,
    )
    for ax in axes:
        ax.ticklabel_format(style="plain", useOffset=True)
        ax.set_xlabel("Easting (m)")
    axes[0].set_ylabel("Northing (m)")
    fig.suptitle(f"{mission.display_name} — Uncertainty & Compatibility (NOT smooth precision claims)", fontsize=10.5)
    fig.tight_layout()
    fig.savefig(vis_det_comp_png, dpi=160)
    plt.close(fig)

    # 2. Hazard vs Unknown Reasons + Boulder Sensitivity Chart
    diag_png = out_dir / "uncertainty_diagnostics_and_sensitivity.png"
    fig, axes = plt.subplots(1, 3, figsize=(16, 5.2), dpi=160)

    haz_cmap = ListedColormap(["#2a9d8f", "#e9c46a", "#d62828", "#6c757d"])
    haz_norm = BoundaryNorm([-0.5, 0.5, 1.5, 2.5, 3.5], haz_cmap.N)
    axes[0].imshow(result.propagation.propagated_hazard_grid, cmap=haz_cmap, norm=haz_norm, extent=extent, origin="upper", interpolation="nearest")
    ast = result.propagation.area_stats
    axes[0].set_title(
        f"Propagated Hazard Map\nHIGH: {ast['HIGH_MAPPED_HAZARD']['pct_of_observed']:.1f}% | "
        f"UNKNOWN: {ast['UNKNOWN']['pct_of_observed']:.1f}% | LOW: {ast['LOW_MAPPED_HAZARD']['pct_of_observed']:.1f}%",
        fontsize=9,
    )
    axes[0].ticklabel_format(style="plain", useOffset=True)

    rc = result.propagation.unknown_reason_counts
    if rc:
        labels = [k.replace("_", "\n") for k in list(rc.keys())[:7]]
        vals = [rc[k] for k in list(rc.keys())[:7]]
        axes[1].barh(labels[::-1], vals[::-1], color="#457b9d", edgecolor="#1d3557")
    axes[1].set_title("Top Unknown-Reason Flag Counts (Cells)", fontsize=9.5)
    axes[1].set_xlabel("Grid Cell Count")

    sens = result.measurement_uncertainty.per_boulder
    noms = [s.nominal_diameter_m for s in sens if s.nominal_diameter_m is not None]
    errs = [s.half_pixel_sensitivity_m or 0.0 for s in sens if s.nominal_diameter_m is not None]
    states = [s.threshold_state for s in sens if s.nominal_diameter_m is not None]
    state_colors = {
        "CLEARLY_BELOW_THRESHOLD": "#2a9d8f",
        "INTERSECTS_THRESHOLD_UNCERTAINTY": "#e9c46a",
        "CLEARLY_EXCEEDS_THRESHOLD": "#d62828",
        "UNRELIABLE_OR_UNAVAILABLE": "#6c757d",
    }
    cols_pt = [state_colors.get(st, "#6c757d") for st in states]
    if noms:
        axes[2].errorbar(noms, range(len(noms)), xerr=errs, fmt="none", ecolor="#adb5bd", alpha=0.5, linewidth=0.7)
        axes[2].scatter(noms, range(len(noms)), c=cols_pt, s=10, zorder=3)
        axes[2].axvline(result.hazard_result.classification.threshold_config.diameter_low_upper_m, color="black", linestyle="--", linewidth=1.2, label="Threshold")
        axes[2].legend(fontsize=8)
    axes[2].set_title("Per-Boulder Sensitivity vs Cutoff", fontsize=9.5)
    axes[2].set_xlabel("Diameter +/- Half-Pixel Sensitivity (m)")
    axes[2].set_ylabel("Boulder Index")

    fig.tight_layout()
    fig.savefig(diag_png, dpi=160)
    plt.close(fig)

    return {
        "visibility_detectability_compatibility_png": str(vis_det_comp_png),
        "uncertainty_diagnostics_sensitivity_png": str(diag_png),
    }


def export_uncertainty_artifacts(
    result: UncertaintyPipelineResult,
    output_dir: str | Path,
    *,
    render_plots: bool = True,
    repo_root: str | Path | None = None,
) -> dict[str, Any]:
    """Write all 9 Task 09 GeoTIFF layers + summary JSON + accessible PNGs."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    grid = result.hazard_result.evidence.grid

    raster_specs: list[tuple[str, np.ndarray, float | int | None, dict[str, str]]] = [
        ("observation_coverage.tif", result.coverage.observation_coverage, 255, {"CODES": "0=missing,1=valid_raster"}),
        ("visibility_proxy.tif", result.visibility.visibility_proxy_grid, 255, {"CODES": json.dumps(VISIBILITY_CLASS_CODES), "PROVISIONAL": str(result.visibility.is_provisional_proxy)}),
        ("visibility_quality.tif", result.visibility.visibility_quality_grid, FLOAT_NODATA, {"UNITS": "normalized_local_contrast_proxy_0_to_1"}),
        ("resolution_limit.tif", result.propagation.resolution_limit_grid, FLOAT_NODATA, {"UNITS": "metres_provisional_5px_floor"}),
        ("detectability_status.tif", result.propagation.detectability_status_grid, 255, {"CODES": json.dumps(DETECTABILITY_STATUS_CODES)}),
        ("measurement_quality.tif", result.measurement_uncertainty.measurement_quality_grid, FLOAT_NODATA, {"UNITS": "descriptive_geometric_precision_0_to_1"}),
        ("terrain_evidence_quality.tif", result.terrain_uncertainty.terrain_evidence_quality, 255, {"CODES": json.dumps(TERRAIN_QUALITY_CODES)}),
        ("mission_compatibility.tif", result.compatibility.compatibility_grid, 255, {"CODES": json.dumps(COMPATIBILITY_CODES)}),
        ("unknown_reason_flags.tif", result.propagation.unknown_reason_flags_grid, 0, {"BIT_FLAGS": json.dumps(UNKNOWN_REASON_BITS)}),
        ("hazard_classification.tif", result.propagation.propagated_hazard_grid, 255, {"CODES": "0=LOW,1=CAUTION,2=HIGH,3=UNKNOWN"}),
    ]

    raster_manifest: dict[str, Any] = {}
    for fname, arr, nodata_val, tags in raster_specs:
        meta = _write_array_geotiff(
            out_dir / fname,
            arr,
            grid=grid,
            nodata=nodata_val,
            tags=tags,
            repo_root=repo_root,
        )
        raster_manifest[fname] = {**meta, "dtype": str(np.asarray(arr).dtype), "nodata": nodata_val, **tags}

    summary_path = out_dir / "uncertainty_summary.json"
    summary_payload = {
        "mission": result.compatibility.mission.to_dict(),
        "evidence_availability": result.evidence_availability.to_summary_dict(),
        "coverage_summary": result.coverage.summary,
        "visibility_summary": result.visibility.summary,
        "visibility_caveat": result.visibility.caveat,
        "detectability": result.detectability.to_dict(),
        "confidence_intelligence": result.confidence_sample.to_dict() if result.confidence_sample else None,
        "measurement_state_counts": result.measurement_uncertainty.state_counts,
        "terrain_uncertainty": result.terrain_uncertainty.summary,
        "compatibility": result.compatibility.to_summary_dict(),
        "propagated_hazard_area_stats": result.propagation.area_stats,
        "unknown_reason_counts": result.propagation.unknown_reason_counts,
        "landing_risk_probability": None,
        "performance": {
            "uncertainty_cache_hit": result.uncertainty_cache_hit,
            "ai_inference_reexecuted": result.ai_inference_reexecuted,
            "recalculation_runtime_ms": result.recalculation_runtime_ms,
            "total_runtime_ms": result.total_runtime_ms,
        },
        "caveat": result.propagation.caveat,
    }
    summary_path.write_text(json.dumps(summary_payload, indent=2), encoding="utf-8")

    visuals = _render_uncertainty_visualizations(result, out_dir) if render_plots else {}
    manifest = {
        "output_dir": str(out_dir),
        "rasters": raster_manifest,
        "summary_json": str(summary_path),
        "visualizations": visuals,
        "note": "Large *.tif GeoTIFF outputs are excluded from ordinary Git history via .gitignore.",
    }
    (out_dir / "artifact_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest
