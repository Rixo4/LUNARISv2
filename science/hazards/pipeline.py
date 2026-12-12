"""Dependency-aware cached Stage 03C hazard pipeline & GeoTIFF/PNG exporter (Tasks 11 & 12)."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

import numpy as np
from shapely.geometry import Polygon

from science.geospatial.geo_bridge import call_geo_bridge
from science.geospatial.raster import RasterProduct
from science.hazards.abundance import RockAbundanceResult, compute_rock_abundance
from science.hazards.classification import HazardClassificationResult, classify_dynamic_hazard
from science.hazards.clearance import ClearanceAnalysisResult, compute_obstacle_and_clearance
from science.hazards.density import MovingWindowDensityResult, compute_moving_window_density
from science.hazards.explanations import (
    HAZARD_CLASS_CODES,
    HAZARD_CODE_TO_NAME,
    REASON_FLAG_BITS,
    explain_analysis_cell,
)
from science.hazards.grid import MetricAnalysisGrid, build_metric_analysis_grid
from science.hazards.obstacle_size import ObstacleSizeIntensityResult, compute_boulder_size_intensity
from science.hazards.terrain import TerrainEvidenceResult, integrate_terrain_evidence
from science.hazards.thresholds import HazardThresholdConfig
from science.measurements.boulder import BoulderAnalysisResult

FLOAT_NODATA = -9999.0


@dataclass(frozen=True)
class CachedEvidenceLayers:
    """Cached spatial evidence rasters independent of cutoff thresholds (`HIGH/CAUTION/LOW`)."""

    cache_key: str
    detection_revision: str
    grid: MetricAnalysisGrid
    density: MovingWindowDensityResult
    abundance: RockAbundanceResult
    obstacle_size: ObstacleSizeIntensityResult
    clearance: ClearanceAnalysisResult
    terrain: TerrainEvidenceResult
    build_runtime_ms: float


@dataclass(frozen=True)
class HazardPipelineResult:
    """End-to-end Stage 03C hazard classification & cached provenance bundle."""

    analysis: BoulderAnalysisResult
    evidence: CachedEvidenceLayers
    classification: HazardClassificationResult
    cache_hit: bool
    ai_inference_reexecuted: bool
    total_runtime_ms: float
    recalculation_runtime_ms: float
    population_model_status: str = "NOT_AVAILABLE"
    population_evidence: dict[str, Any] | None = None

    def explain_cell(self, row: int, col: int) -> dict[str, Any]:
        """Return interactive explanation payload for metric grid cell `(row, col)`."""
        diam_raster = (
            self.evidence.obstacle_size.window_max_feret_m
            if self.classification.threshold_config.diameter_metric == "feret_max_m"
            else self.evidence.obstacle_size.window_max_equiv_diameter_m
        )
        return explain_analysis_cell(
            row=row,
            col=col,
            hazard_code=int(self.classification.hazard_class_grid[row, col]),
            reason_bitmask=int(self.classification.reason_flags_grid[row, col]),
            max_diameter_m=float(diam_raster[row, col]),
            density_per_100m2=float(self.evidence.density.density_per_100m2[row, col]),
            rock_abundance_pct=float(self.evidence.abundance.window_rock_abundance_percent[row, col]),
            slope_deg=float(self.evidence.terrain.slope_deg[row, col]),
            clearance_m=float(self.evidence.clearance.available_clearance_m[row, col]),
            coverage_fraction=float(self.evidence.density.window_coverage_fraction[row, col]),
            threshold_config=self.classification.threshold_config,
            source_image=self.analysis.source_raster.path.name,
            model_id=self.analysis.stage02.model_id,
        )


def _compute_detection_revision_hash(analysis: BoulderAnalysisResult) -> str:
    payload = [
        {
            "id": r.boulder_id,
            "cent": r.pixel_centroid,
            "area": r.area_m2,
            "feret": r.feret_max_m,
            "conf": r.confidence_raw,
        }
        for r in analysis.records
    ]
    raw = json.dumps(payload, sort_keys=True).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()[:16]


class Stage03HazardPipeline:
    """Dependency-aware caching pipeline separating AI/evidence build from threshold recalculation."""

    def __init__(self) -> None:
        self._grid_cache: dict[str, MetricAnalysisGrid] = {}
        self._evidence_cache: dict[str, CachedEvidenceLayers] = {}

    @property
    def cached_evidence_keys(self) -> tuple[str, ...]:
        return tuple(self._evidence_cache.keys())

    def clear_cache(self) -> None:
        self._grid_cache.clear()
        self._evidence_cache.clear()

    def build_evidence_cache_key(
        self,
        analysis: BoulderAnalysisResult,
        config: HazardThresholdConfig,
        *,
        dem: RasterProduct | None = None,
        coverage: RasterProduct | None = None,
        forbidden_polygons_m: Sequence[Polygon] = (),
        detection_revision: str | None = None,
    ) -> str:
        rev = detection_revision or _compute_detection_revision_hash(analysis)
        forb_sig = hashlib.sha256(
            json.dumps([p.wkt for p in forbidden_polygons_m], sort_keys=True).encode("utf-8")
        ).hexdigest()[:12]
        key_payload = {
            "source_sha256": analysis.source_raster.sha256,
            "detection_revision": rev,
            "model_id": analysis.stage02.model_id,
            "checkpoint_sha256": analysis.stage02.checkpoint_sha256,
            "profile_id": analysis.stage02.profile_id,
            "dem_sha256": dem.sha256 if dem is not None else None,
            "coverage_sha256": coverage.sha256 if coverage is not None else None,
            "forbidden_sig": forb_sig,
            "evidence_params": config.evidence_key_dict(),
        }
        return hashlib.sha256(json.dumps(key_payload, sort_keys=True).encode("utf-8")).hexdigest()[:24]

    def run(
        self,
        analysis: BoulderAnalysisResult,
        config: HazardThresholdConfig,
        *,
        dem: RasterProduct | None = None,
        coverage: RasterProduct | None = None,
        forbidden_polygons_m: Sequence[Polygon] = (),
        detection_revision: str | None = None,
        population_record: dict[str, Any] | None = None,
    ) -> HazardPipelineResult:
        """Compute or reuse cached evidence layers, then run instant dynamic hazard classification."""
        t0 = time.perf_counter()
        config.validate()
        rev = detection_revision or _compute_detection_revision_hash(analysis)
        ev_key = self.build_evidence_cache_key(
            analysis,
            config,
            dem=dem,
            coverage=coverage,
            forbidden_polygons_m=forbidden_polygons_m,
            detection_revision=rev,
        )

        cache_hit = ev_key in self._evidence_cache
        if cache_hit:
            evidence = self._evidence_cache[ev_key]
        else:
            t_ev0 = time.perf_counter()
            grid_key = f"{analysis.source_raster.sha256}_{config.cell_size_m}_{coverage.sha256 if coverage else 'none'}"
            if grid_key in self._grid_cache:
                grid = self._grid_cache[grid_key]
            else:
                dem_gsd = analysis.registration.dem_native_gsd_m if analysis.registration else (dem.nominal_gsd_m_per_px if dem else None)
                grid = build_metric_analysis_grid(
                    analysis.source_raster,
                    cell_size_m=config.cell_size_m,
                    dem_native_gsd_m=dem_gsd,
                    coverage_mask_product=coverage,
                )
                self._grid_cache[grid_key] = grid

            density = compute_moving_window_density(
                grid,
                analysis.records,
                window_width_m=config.window_width_m,
                window_height_m=config.window_height_m,
                min_valid_coverage_fraction=config.min_valid_coverage_fraction,
                min_diameter_m=config.min_boulder_diameter_m,
                min_confidence=config.min_confidence,
                include_below_detectability_floor=config.include_below_detectability_floor,
                diameter_field=config.diameter_metric,
            )
            abundance = compute_rock_abundance(
                grid,
                analysis.records,
                window_width_m=config.window_width_m,
                window_height_m=config.window_height_m,
                min_valid_coverage_fraction=config.min_valid_coverage_fraction,
                min_diameter_m=config.min_boulder_diameter_m,
                min_confidence=config.min_confidence,
                include_below_detectability_floor=config.include_below_detectability_floor,
                diameter_field=config.diameter_metric,
            )
            obstacle_size = compute_boulder_size_intensity(
                grid,
                analysis.records,
                window_width_m=config.window_width_m,
                window_height_m=config.window_height_m,
                coverage_sufficient_mask=density.coverage_sufficient_mask,
                min_valid_coverage_fraction=config.min_valid_coverage_fraction,
                min_diameter_m=config.min_boulder_diameter_m,
                min_confidence=config.min_confidence,
                include_below_detectability_floor=config.include_below_detectability_floor,
                diameter_field=config.diameter_metric,
            )
            clearance = compute_obstacle_and_clearance(
                grid,
                analysis.records,
                obstacle_buffer_m=config.obstacle_buffer_m,
                forbidden_polygons_m=forbidden_polygons_m,
                min_diameter_m=config.min_boulder_diameter_m,
                min_confidence=config.min_confidence,
                include_below_detectability_floor=config.include_below_detectability_floor,
                diameter_field=config.diameter_metric,
                detector_scientifically_optimized=analysis.stage02.scientifically_optimized,
            )
            terrain = integrate_terrain_evidence(
                grid,
                dem=dem,
                registration=analysis.registration,
            )
            ev_ms = (time.perf_counter() - t_ev0) * 1000.0
            evidence = CachedEvidenceLayers(
                cache_key=ev_key,
                detection_revision=rev,
                grid=grid,
                density=density,
                abundance=abundance,
                obstacle_size=obstacle_size,
                clearance=clearance,
                terrain=terrain,
                build_runtime_ms=round(ev_ms, 3),
            )
            self._evidence_cache[ev_key] = evidence

        t_cls0 = time.perf_counter()
        classification = classify_dynamic_hazard(
            grid=evidence.grid,
            density=evidence.density,
            obstacle_size=evidence.obstacle_size,
            clearance=evidence.clearance,
            terrain=evidence.terrain,
            config=config,
            detector_scientifically_optimized=analysis.stage02.scientifically_optimized,
        )
        cls_ms = (time.perf_counter() - t_cls0) * 1000.0
        total_ms = (time.perf_counter() - t0) * 1000.0
        pop_status = str(population_record.get("validation_status", "NOT_AVAILABLE")) if population_record else "NOT_AVAILABLE"
        # Hard invariant (Stage 03F Task 14): population statistics NEVER remove known hazards or override UNKNOWN -> LOW.
        return HazardPipelineResult(
            analysis=analysis,
            evidence=evidence,
            classification=classification,
            cache_hit=cache_hit,
            ai_inference_reexecuted=False,
            total_runtime_ms=round(total_ms, 3),
            recalculation_runtime_ms=round(cls_ms, 3),
            population_model_status=pop_status,
            population_evidence=dict(population_record) if population_record else None,
        )


def _write_array_geotiff(
    out_path: Path,
    arr: np.ndarray,
    *,
    grid: MetricAnalysisGrid,
    nodata: float | int | None,
    tags: dict[str, Any],
    repo_root: str | Path | None = None,
) -> dict[str, Any]:
    """Write a float32/uint8/uint32 array to georeferenced GeoTIFF via `.venv-geo`."""
    out_arr = np.asarray(arr)
    if np.issubdtype(out_arr.dtype, np.floating) and nodata is not None:
        out_arr = np.where(np.isfinite(out_arr), out_arr, float(nodata)).astype(np.float32)

    fd, tmp_npz = tempfile.mkstemp(prefix="lunaris_gtiff_", suffix=".npz")
    os.close(fd)
    try:
        np.savez(tmp_npz, array=out_arr)
        crs_wkt = (grid.crs.wkt or grid.crs.to_proj4()) if grid.crs is not None else None
        resp = call_geo_bridge(
            "write_geotiff",
            {
                "out_path": str(out_path),
                "array_npz_path": tmp_npz,
                "transform": grid.transform.to_list(),
                "crs_wkt": crs_wkt,
                "nodata": nodata,
                "tags": {**tags, "PLANETARY_BODY": "MOON", "CRS_ID": grid.crs.crs_id if grid.crs else "IMAGE_LOCAL"},
            },
            repo_root=repo_root,
        )
        if not resp.ok:
            raise RuntimeError(f"Failed writing GeoTIFF '{out_path.name}': {resp.error}")
        return resp.result
    finally:
        if os.path.exists(tmp_npz):
            os.remove(tmp_npz)


def _render_hazard_visualizations(
    result: HazardPipelineResult,
    out_dir: Path,
) -> dict[str, str]:
    """Render accessible color-coded hazard map with legend and 6-panel evidence preview PNGs."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import BoundaryNorm, ListedColormap
    from matplotlib.patches import Patch

    grid = result.evidence.grid
    minx, miny, maxx, maxy = grid.bounds_projected_m
    extent = [minx, maxx, miny, maxy]

    # 1. Color-coded hazard map with clear color-blind-safe legend + scientific caveat
    hazard_png = out_dir / "hazard_classification_map.png"
    cmap = ListedColormap(["#2a9d8f", "#e9c46a", "#d62828", "#6c757d"])
    norm = BoundaryNorm([-0.5, 0.5, 1.5, 2.5, 3.5], cmap.N)

    fig, ax = plt.subplots(figsize=(9, 8.5), dpi=160)
    ax.imshow(result.classification.hazard_class_grid, cmap=cmap, norm=norm, extent=extent, origin="upper", interpolation="nearest")
    ax.ticklabel_format(style="plain", useOffset=True)
    ax.set_xlabel("Easting (m)")
    ax.set_ylabel("Northing (m)")
    astats = result.classification.area_stats
    legend_handles = [
        Patch(facecolor="#2a9d8f", edgecolor="black", label=f"0: LOW_MAPPED_HAZARD ({astats['LOW_MAPPED_HAZARD']['pct_of_observed']:.1f}% obs)"),
        Patch(facecolor="#e9c46a", edgecolor="black", label=f"1: CAUTION ({astats['CAUTION']['pct_of_observed']:.1f}% obs)"),
        Patch(facecolor="#d62828", edgecolor="black", label=f"2: HIGH_MAPPED_HAZARD ({astats['HIGH_MAPPED_HAZARD']['pct_of_observed']:.1f}% obs)"),
        Patch(facecolor="#6c757d", edgecolor="black", label=f"3: UNKNOWN ({astats['UNKNOWN']['pct_of_observed']:.1f}% obs)"),
    ]
    ax.legend(handles=legend_handles, loc="upper right", fontsize=8.5, framealpha=0.92, title="Mapped Hazard Class")
    cfg = result.classification.threshold_config
    ax.set_title(
        f"LUNARIS Stage 03C — {cfg.scenario_name} ({cfg.mode})\n"
        f"CRS: {grid.crs.crs_id if grid.crs else 'image_local'} | Cell: {grid.cell_size_x_m:.1f} m | "
        f"Window: {cfg.window_width_m:.0f}x{cfg.window_height_m:.0f} m | NOT landing certification",
        fontsize=9.5,
    )
    fig.tight_layout()
    fig.savefig(hazard_png, dpi=160)
    plt.close(fig)

    # 2. Six-panel evidence layers preview
    preview_png = out_dir / "evidence_layers_preview.png"
    fig, axes = plt.subplots(2, 3, figsize=(15, 9), dpi=150)
    panels = [
        ("Boulder Density (/100 m^2)", result.evidence.density.density_per_100m2, "magma", None),
        ("Rock Abundance (% union area)", result.evidence.abundance.window_rock_abundance_percent, "viridis", None),
        ("Window Max Feret Diameter (m)", result.evidence.obstacle_size.window_max_feret_m, "plasma", None),
        ("Available Clearance (m)", result.evidence.clearance.available_clearance_m, "cividis", None),
        ("DEM-Derived Slope (deg, 2 m ref)", result.evidence.terrain.slope_deg, "inferno", None),
        ("Window Coverage Fraction", result.evidence.density.window_coverage_fraction, "YlGnBu", (0.0, 1.0)),
    ]
    for ax, (title, arr, cm_name, clim) in zip(axes.flat, panels):
        im = ax.imshow(
            arr,
            extent=extent,
            origin="upper",
            cmap=cm_name,
            vmin=clim[0] if clim else None,
            vmax=clim[1] if clim else None,
        )
        ax.set_title(title, fontsize=9.5)
        ax.ticklabel_format(style="plain", useOffset=True)
        fig.colorbar(im, ax=ax, fraction=0.046, pad=0.04)
    fig.suptitle(f"Stage 03C Evidence Layers — {result.analysis.source_raster.path.name}", fontsize=11)
    fig.tight_layout()
    fig.savefig(preview_png, dpi=150)
    plt.close(fig)

    return {
        "hazard_map_png": str(hazard_png),
        "evidence_layers_preview_png": str(preview_png),
    }


def export_hazard_artifacts(
    result: HazardPipelineResult,
    output_dir: str | Path,
    *,
    render_plots: bool = True,
    repo_root: str | Path | None = None,
) -> dict[str, Any]:
    """Export all Task 12 georeferenced GeoTIFFs, JSON summaries, and visualizations."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    ev = result.evidence
    grid = ev.grid
    cls = result.classification

    raster_specs: list[tuple[str, np.ndarray, float | int | None, dict[str, str]]] = [
        ("boulder_density.tif", ev.density.density_per_100m2, FLOAT_NODATA, {"UNITS": "boulders_per_100m2"}),
        ("maximum_diameter.tif", ev.obstacle_size.window_max_feret_m, FLOAT_NODATA, {"UNITS": "metres_horizontal_feret_max"}),
        ("rock_abundance.tif", ev.abundance.window_rock_abundance_percent, FLOAT_NODATA, {"UNITS": "percent_mapped_union_area"}),
        ("obstacle_occupancy.tif", ev.clearance.obstacle_occupancy, 255, {"CLASSES": "0=clear_of_mapped_obstacles,1=mapped_obstacle,2=forbidden,255=unobserved"}),
        ("clearance.tif", ev.clearance.available_clearance_m, FLOAT_NODATA, {"UNITS": "metres_to_nearest_mapped_obstacle_or_unknown"}),
        ("slope.tif", ev.terrain.slope_deg, FLOAT_NODATA, {"UNITS": "degrees_from_native_dem"}),
        ("coverage.tif", ev.density.window_coverage_fraction, FLOAT_NODATA, {"UNITS": "fraction_valid_observed_area"}),
        ("hazard_classification.tif", cls.hazard_class_grid, 255, {"CLASSES": json.dumps(HAZARD_CODE_TO_NAME)}),
        ("hazard_reason_flags.tif", cls.reason_flags_grid, 0, {"BIT_FLAGS": json.dumps(REASON_FLAG_BITS)}),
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
        raster_manifest[fname] = {
            **meta,
            "dtype": str(np.asarray(arr).dtype),
            "nodata": nodata_val,
            "width": grid.width,
            "height": grid.height,
            **tags,
        }

    cfg_path = out_dir / "hazard_configuration.json"
    cfg_payload = {
        "threshold_config": cls.threshold_config.to_dict(),
        "threshold_config_hash": cls.threshold_config.config_hash(),
        "evidence_cache_key": ev.cache_key,
        "detection_revision": ev.detection_revision,
        "class_codes": HAZARD_CLASS_CODES,
        "reason_flag_bits": REASON_FLAG_BITS,
    }
    cfg_path.write_text(json.dumps(cfg_payload, indent=2), encoding="utf-8")

    summary_path = out_dir / "hazard_summary.json"
    summary_payload = {
        "source_image": result.analysis.source_raster.path.name,
        "model_id": result.analysis.stage02.model_id,
        "checkpoint_sha256": result.analysis.stage02.checkpoint_sha256,
        "g1_status": result.analysis.stage02.g1_status,
        "analysis_grid": grid.to_metadata_dict(),
        "detectability_safeguard": {
            "low_hazard_supported": cls.detectability_safeguard.low_hazard_supported,
            "provisional_detectable_floor_m": cls.detectability_safeguard.provisional_detectable_floor_m,
            "mission_critical_diameter_m": cls.detectability_safeguard.mission_critical_diameter_m,
            "detector_g1_optimized": cls.detectability_safeguard.detector_g1_optimized,
            "reasons": list(cls.detectability_safeguard.reasons),
            "summary": cls.detectability_safeguard.summary,
        },
        "area_stats": cls.area_stats,
        "density_summary": ev.density.summary,
        "rock_abundance_summary": ev.abundance.summary,
        "rock_abundance_distinction": ev.abundance.distinction_note,
        "obstacle_size_summary": ev.obstacle_size.summary,
        "clearance_validation": ev.clearance.validation_vs_exact,
        "terrain_summary": ev.terrain.summary,
        "reason_counts": cls.reason_counts,
        "performance": {
            "cache_hit": result.cache_hit,
            "ai_inference_reexecuted": result.ai_inference_reexecuted,
            "evidence_build_runtime_ms": ev.build_runtime_ms,
            "recalculation_runtime_ms": result.recalculation_runtime_ms,
            "total_runtime_ms": result.total_runtime_ms,
        },
        "caveat": cls.caveat,
    }
    summary_path.write_text(json.dumps(summary_payload, indent=2), encoding="utf-8")

    visuals = _render_hazard_visualizations(result, out_dir) if render_plots else {}
    manifest = {
        "output_dir": str(out_dir),
        "rasters": raster_manifest,
        "json_reports": {
            "hazard_configuration": str(cfg_path),
            "hazard_summary": str(summary_path),
        },
        "visualizations": visuals,
        "note": "Large *.tif GeoTIFF outputs are excluded from ordinary Git history via .gitignore.",
    }
    manifest_path = out_dir / "artifact_manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest
