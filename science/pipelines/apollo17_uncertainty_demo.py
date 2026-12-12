"""Apollo 17 Stage 03D quantitative uncertainty, detectability & mission compatibility demo (Tasks 12 & 13)."""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from science.geospatial.registration import register_terrain_layers
from science.geospatial.validation import validate_apollo17_bundle
from science.hazards.thresholds import HazardThresholdConfig, default_threshold_config
from science.measurements.boulder import LunarBoulderMeasurementEngine
from science.schemas.contracts import Stage02DetectionsInterchange
from science.uncertainty.compatibility import (
    general_terrain_screening_mission,
    large_obstacle_lander_mission,
    small_obstacle_rover_mission,
)
from science.uncertainty.pipeline import Stage03DUncertaintyPipeline, export_uncertainty_artifacts


def _render_scenario_comparison_panel(
    items: list[tuple[str, Any]],
    out_png: Path,
) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import BoundaryNorm, ListedColormap
    from matplotlib.patches import Patch

    cmap_haz = ListedColormap(["#2a9d8f", "#e9c46a", "#d62828", "#6c757d"])
    norm_haz = BoundaryNorm([-0.5, 0.5, 1.5, 2.5, 3.5], cmap_haz.N)
    cmap_comp = ListedColormap(["#2a9d8f", "#e9c46a", "#b5179e", "#6c757d"])
    norm_comp = BoundaryNorm([-0.5, 0.5, 1.5, 2.5, 3.5], cmap_comp.N)

    fig, axes = plt.subplots(2, len(items), figsize=(16, 9.5), dpi=160)
    for col_idx, (label, res) in enumerate(items):
        minx, miny, maxx, maxy = res.hazard_result.evidence.grid.bounds_projected_m
        extent = [minx, maxx, miny, maxy]
        ast = res.propagation.area_stats
        axes[0, col_idx].imshow(
            res.propagation.propagated_hazard_grid,
            cmap=cmap_haz,
            norm=norm_haz,
            extent=extent,
            origin="upper",
            interpolation="nearest",
        )
        axes[0, col_idx].set_title(
            f"{label}\nHIGH: {ast['HIGH_MAPPED_HAZARD']['pct_of_observed']:.1f}% | "
            f"UNKNOWN: {ast['UNKNOWN']['pct_of_observed']:.1f}%",
            fontsize=9,
        )
        axes[1, col_idx].imshow(
            res.compatibility.compatibility_grid,
            cmap=cmap_comp,
            norm=norm_comp,
            extent=extent,
            origin="upper",
            interpolation="nearest",
        )
        axes[1, col_idx].set_title(
            f"Compatibility: {res.compatibility.overall_status}\n"
            f"Recalc: {res.recalculation_runtime_ms:.1f} ms | AI re-run: False",
            fontsize=9,
        )
        for row_idx in range(2):
            axes[row_idx, col_idx].ticklabel_format(style="plain", useOffset=True)
            axes[row_idx, col_idx].set_xlabel("Easting (m)")
    axes[0, 0].set_ylabel("Hazard Class\nNorthing (m)")
    axes[1, 0].set_ylabel("Mission Compatibility\nNorthing (m)")

    fig.legend(
        handles=[
            Patch(facecolor="#2a9d8f", edgecolor="black", label="LOW_HAZARD / SUPPORTED"),
            Patch(facecolor="#e9c46a", edgecolor="black", label="CAUTION / LIMITED"),
            Patch(facecolor="#d62828", edgecolor="black", label="HIGH_MAPPED_HAZARD"),
            Patch(facecolor="#b5179e", edgecolor="black", label="UNSUPPORTED_MISSION"),
            Patch(facecolor="#6c757d", edgecolor="black", label="UNKNOWN / INSUFFICIENT_EVIDENCE"),
        ],
        loc="lower center",
        ncol=5,
        fontsize=8.5,
    )
    fig.suptitle(
        "Apollo 17 Stage 03D Mission Scenarios (Cached EXP-C, Zero AI Re-inference; NOT G1/G2 Validated)",
        fontsize=11,
    )
    fig.tight_layout(rect=(0, 0.06, 1, 0.95))
    fig.savefig(out_png, dpi=160)
    plt.close(fig)


def run_apollo17_uncertainty_scenarios(
    *,
    repo_root: str | Path | None = None,
    region_dir: str | Path | None = None,
    output_dir: str | Path | None = None,
    render_plots: bool = True,
) -> dict[str, Any]:
    """Run Stage 03D across 3 illustrative missions using cached Apollo 17 EXP-C catalogue."""
    root = Path(repo_root) if repo_root else Path(__file__).resolve().parents[2]
    reg_dir = Path(region_dir) if region_dir else root / "scientific_data" / "sample_regions" / "apollo17"
    out_dir = Path(output_dir) if output_dir else root / "science" / "reports" / "apollo17_uncertainty_v1"
    out_dir.mkdir(parents=True, exist_ok=True)

    bundle = validate_apollo17_bundle(reg_dir, repo_root=root)
    if not bundle["valid"]:
        raise RuntimeError(f"Apollo 17 dataset validation failed: {bundle['reports']}")
    ortho = bundle["products"]["orthomosaic"]
    dem = bundle["products"]["dem"]
    cov = bundle["products"]["coverage"]
    reg = register_terrain_layers(
        ortho,
        dem=dem,
        coverage=cov,
        color_slope_browse=bundle["products"]["slope"],
        resample_to_reference_grid=False,
        repo_root=root,
    )

    cat_path = root / "science" / "reports" / "apollo17_exp_c_regional_v1" / "boulder_catalogue.json"
    t_load0 = time.perf_counter()
    engine = LunarBoulderMeasurementEngine(repo_root=root)
    if cat_path.exists():
        cat_json = json.loads(cat_path.read_text(encoding="utf-8"))
        raw_dets = [r["raw_detection_snapshot"] for r in cat_json["records"] if r.get("raw_detection_snapshot")]
        s02 = Stage02DetectionsInterchange(
            source_image="orthomosaic.tif",
            model_id=cat_json["provenance"]["model_id"],
            checkpoint_path="cached_stage03ab",
            checkpoint_sha256=cat_json["provenance"]["checkpoint_sha256"],
            profile_id=cat_json["provenance"]["profile_id"],
            method=cat_json["provenance"]["method"],
            gsd_m_per_px=0.6,
            latency_ms=0.0,
            head_max_det=None,
            scientifically_optimized=False,
            g1_status="G1_NOT_PASSED_FALLBACK_ACTIVE",
            detections=tuple(raw_dets),
        )
        analysis = engine.analyze_raster(ortho, stage02_override=s02, dem=dem, coverage=cov, registration=reg)
    else:
        analysis = engine.analyze_raster(ortho, profile="regional_scan", dem=dem, coverage=cov, registration=reg)
    catalogue_reuse_ms = round((time.perf_counter() - t_load0) * 1000.0, 3)

    pipeline = Stage03DUncertaintyPipeline(repo_root=root)
    scenarios = [
        (
            "scenario_a_general_screening",
            "Scenario A (General 2.0 m)",
            default_threshold_config(),
            general_terrain_screening_mission(),
        ),
        (
            "scenario_b_small_rover",
            "Scenario B (Small Rover 0.3 m)",
            HazardThresholdConfig(
                version="v3.1-rover-0.3m",
                scenario_name="Scenario B — Small Rover 0.3 m",
                diameter_low_upper_m=0.3,
                diameter_high_above_m=0.6,
                slope_low_upper_deg=4.0,
                slope_high_above_deg=8.0,
                mission_critical_diameter_m=0.3,
            ),
            small_obstacle_rover_mission(),
        ),
        (
            "scenario_c_large_lander",
            "Scenario C (Large Lander 4.0 m)",
            HazardThresholdConfig(
                version="v3.1-lander-4.0m",
                scenario_name="Scenario C — Large Lander 4.0 m",
                diameter_low_upper_m=2.0,
                diameter_high_above_m=4.0,
                slope_low_upper_deg=5.0,
                slope_high_above_deg=10.0,
                mission_critical_diameter_m=4.0,
            ),
            large_obstacle_lander_mission(),
        ),
    ]

    scenario_outputs: dict[str, Any] = {}
    panel_items: list[tuple[str, Any]] = []
    for slug, label, h_cfg, mission in scenarios:
        res = pipeline.run(analysis, hazard_config=h_cfg, mission=mission, dem=dem, coverage=cov)
        manifest = export_uncertainty_artifacts(res, out_dir / slug, render_plots=render_plots, repo_root=root)
        scenario_outputs[slug] = {
            "label": label,
            "mission_id": mission.mission_id,
            "min_hazardous_diameter_m": mission.min_hazardous_diameter_m,
            "cache_hit": res.uncertainty_cache_hit,
            "ai_inference_reexecuted": res.ai_inference_reexecuted,
            "recalculation_runtime_ms": res.recalculation_runtime_ms,
            "total_runtime_ms": res.total_runtime_ms,
            "coverage_summary": res.coverage.summary,
            "visibility_summary": res.visibility.summary,
            "detectability": {
                "nominal_pixel_extent": res.detectability.nominal_pixel_extent,
                "provisional_5px_floor_m": res.detectability.provisional_5px_floor_m,
                "pixel_band": res.detectability.pixel_band,
                "empirical_recall": res.detectability.empirical_recall,
                "wilson_ci_95": list(res.detectability.wilson_ci_95),
                "geometry_supported": res.detectability.geometry_supported,
                "empirical_recall_supported": res.detectability.empirical_recall_supported,
                "detectability_supported": res.detectability.detectability_supported,
                "reasons": list(res.detectability.reasons),
            },
            "confidence_applicability": res.confidence_sample.applicability_status if res.confidence_sample else None,
            "measurement_state_counts": res.measurement_uncertainty.state_counts,
            "terrain_uncertainty": res.terrain_uncertainty.summary,
            "compatibility": res.compatibility.to_summary_dict(),
            "propagated_hazard_area_stats": res.propagation.area_stats,
            "unknown_reason_counts": res.propagation.unknown_reason_counts,
            "summary_json": manifest["summary_json"],
        }
        panel_items.append((label, res))

    # Benchmark warm recalculation directly
    t_warm0 = time.perf_counter()
    warm_res = pipeline.run(
        analysis,
        hazard_config=scenarios[2][2],
        mission=scenarios[2][3],
        dem=dem,
        coverage=cov,
    )
    warm_ms = round((time.perf_counter() - t_warm0) * 1000.0, 3)

    comp_png = out_dir / "apollo17_uncertainty_comparison.png"
    if render_plots:
        _render_scenario_comparison_panel(panel_items, comp_png)

    summary = {
        "region_id": "apollo17_taurus_littrow_504m",
        "model_id": analysis.stage02.model_id,
        "checkpoint_sha256": analysis.stage02.checkpoint_sha256,
        "g1_status": analysis.stage02.g1_status,
        "boulder_count": len(analysis.records),
        "cached_catalogue_reuse_ms": catalogue_reuse_ms,
        "warm_cache_uncertainty_recalculation_ms": warm_ms,
        "warm_cache_hit": warm_res.uncertainty_cache_hit,
        "scenarios": scenario_outputs,
        "comparison_plot": str(comp_png) if render_plots else None,
        "disclaimer": (
            "Stage 03D uncertainty & compatibility demonstration using cached EXP-C detections (G1 NOT PASSED); "
            "NOT validated landing-safety maps or certified spacecraft specifications."
        ),
    }
    (out_dir / "apollo17_uncertainty_scenarios_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="LUNARIS Stage 03D Apollo 17 Uncertainty Demo")
    parser.add_argument("--no-plots", action="store_true")
    args = parser.parse_args()
    out = run_apollo17_uncertainty_scenarios(render_plots=not args.no_plots)
    print(json.dumps({
        "boulder_count": out["boulder_count"],
        "cached_catalogue_reuse_ms": out["cached_catalogue_reuse_ms"],
        "warm_cache_uncertainty_recalculation_ms": out["warm_cache_uncertainty_recalculation_ms"],
        "scenarios": {
            k: {
                "overall_compatibility": v["compatibility"]["overall_status"],
                "geometry_supported": v["detectability"]["geometry_supported"],
                "empirical_recall_supported": v["detectability"]["empirical_recall_supported"],
                "recalc_ms": v["recalculation_runtime_ms"],
                "hazard_area_stats": v["propagated_hazard_area_stats"],
            }
            for k, v in out["scenarios"].items()
        },
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
