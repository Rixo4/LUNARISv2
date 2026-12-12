"""Real Apollo 17 Stage 03C multi-scenario hazard intelligence demonstration."""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

from science.geospatial.registration import register_terrain_layers
from science.geospatial.validation import validate_apollo17_bundle
from science.hazards.pipeline import Stage03HazardPipeline, export_hazard_artifacts
from science.hazards.thresholds import (
    conservative_threshold_config,
    default_threshold_config,
    permissive_threshold_config,
)
from science.measurements.boulder import LunarBoulderMeasurementEngine


def _render_scenario_comparison_plot(
    scenario_results: list[tuple[str, Any]],
    out_png: Path,
) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import BoundaryNorm, ListedColormap
    from matplotlib.patches import Patch

    cmap = ListedColormap(["#2a9d8f", "#e9c46a", "#d62828", "#6c757d"])
    norm = BoundaryNorm([-0.5, 0.5, 1.5, 2.5, 3.5], cmap.N)

    fig, axes = plt.subplots(1, len(scenario_results), figsize=(16, 5.5), dpi=160)
    for ax, (label, res) in zip(axes, scenario_results):
        minx, miny, maxx, maxy = res.evidence.grid.bounds_projected_m
        ax.imshow(
            res.classification.hazard_class_grid,
            cmap=cmap,
            norm=norm,
            extent=[minx, maxx, miny, maxy],
            origin="upper",
            interpolation="nearest",
        )
        ast = res.classification.area_stats
        ax.set_title(
            f"{label}\nHIGH: {ast['HIGH_MAPPED_HAZARD']['pct_of_observed']:.1f}% | "
            f"UNKNOWN: {ast['UNKNOWN']['pct_of_observed']:.1f}% | "
            f"recalc: {res.recalculation_runtime_ms:.1f} ms",
            fontsize=9,
        )
        ax.ticklabel_format(style="plain", useOffset=True)
        ax.set_xlabel("Easting (m)")
    axes[0].set_ylabel("Northing (m)")
    legend_handles = [
        Patch(facecolor="#2a9d8f", edgecolor="black", label="LOW_MAPPED_HAZARD"),
        Patch(facecolor="#e9c46a", edgecolor="black", label="CAUTION"),
        Patch(facecolor="#d62828", edgecolor="black", label="HIGH_MAPPED_HAZARD"),
        Patch(facecolor="#6c757d", edgecolor="black", label="UNKNOWN (safeguard active)"),
    ]
    fig.legend(handles=legend_handles, loc="lower center", ncol=4, fontsize=9)
    fig.suptitle(
        "Apollo 17 Threshold Scenarios (Cached EXP-C Detections, Zero AI Re-inference; NOT G1 Approved)",
        fontsize=11,
    )
    fig.tight_layout(rect=(0, 0.08, 1, 0.94))
    fig.savefig(out_png, dpi=160)
    plt.close(fig)


def run_apollo17_hazard_scenarios(
    *,
    repo_root: str | Path | None = None,
    region_dir: str | Path | None = None,
    output_dir: str | Path | None = None,
    checkpoint_path: str | Path | None = None,
    profile: str = "regional_scan",
    render_plots: bool = True,
) -> dict[str, Any]:
    """Run Stage 03A/03B once, then compare Scenarios A/B/C cleanly from cached evidence."""
    root = Path(repo_root) if repo_root else Path(__file__).resolve().parents[2]
    reg_dir = Path(region_dir) if region_dir else root / "scientific_data" / "sample_regions" / "apollo17"
    out_dir = Path(output_dir) if output_dir else root / "science" / "reports" / "apollo17_hazard_v1"
    out_dir.mkdir(parents=True, exist_ok=True)

    bundle = validate_apollo17_bundle(reg_dir, repo_root=root)
    if not bundle["valid"]:
        raise RuntimeError(f"Apollo 17 dataset validation failed: {bundle['reports']}")
    ortho = bundle["products"]["orthomosaic"]
    dem = bundle["products"]["dem"]
    slope_browse = bundle["products"]["slope"]
    coverage = bundle["products"]["coverage"]

    reg_result = register_terrain_layers(
        ortho,
        dem=dem,
        coverage=coverage,
        color_slope_browse=slope_browse,
        dem_resampling="bilinear",
        resample_to_reference_grid=False,
        repo_root=root,
    )

    t_inf0 = time.perf_counter()
    engine = LunarBoulderMeasurementEngine(checkpoint_path=checkpoint_path, device="cpu", repo_root=root)
    analysis = engine.analyze_raster(
        ortho,
        profile=profile,
        dem=dem,
        coverage=coverage,
        registration=reg_result,
        extra_provenance={
            "region_id": "apollo17_taurus_littrow_504m",
            "disjoint_from_bouldering2024_training": True,
            "previously_inspected_demo_region": True,
        },
    )
    stage02_03ab_ms = round((time.perf_counter() - t_inf0) * 1000.0, 3)

    pipeline = Stage03HazardPipeline()
    scenarios = [
        ("scenario_a_default", "Scenario A (Default)", default_threshold_config()),
        ("scenario_b_conservative", "Scenario B (Conservative)", conservative_threshold_config()),
        ("scenario_c_permissive", "Scenario C (Permissive)", permissive_threshold_config()),
    ]

    scenario_outputs: dict[str, Any] = {}
    plot_items: list[tuple[str, Any]] = []
    for slug, label, cfg in scenarios:
        res = pipeline.run(analysis, cfg, dem=dem, coverage=coverage)
        manifest = export_hazard_artifacts(
            res,
            out_dir / slug,
            render_plots=render_plots,
            repo_root=root,
        )
        scenario_outputs[slug] = {
            "label": label,
            "config_version": cfg.version,
            "cache_hit": res.cache_hit,
            "ai_inference_reexecuted": res.ai_inference_reexecuted,
            "evidence_build_runtime_ms": res.evidence.build_runtime_ms,
            "recalculation_runtime_ms": res.recalculation_runtime_ms,
            "total_runtime_ms": res.total_runtime_ms,
            "area_stats": res.classification.area_stats,
            "reason_counts": res.classification.reason_counts,
            "density_summary": res.evidence.density.summary,
            "rock_abundance_summary": res.evidence.abundance.summary,
            "clearance_validation": res.evidence.clearance.validation_vs_exact,
            "safeguard": {
                "low_hazard_supported": res.classification.detectability_safeguard.low_hazard_supported,
                "reasons": list(res.classification.detectability_safeguard.reasons),
            },
            "artifact_manifest": manifest["json_reports"]["hazard_summary"],
        }
        plot_items.append((label, res))

    # Explicit cached recalculation benchmark cleanly switching thresholds after warm cache
    t_b0 = time.perf_counter()
    recalc_b = pipeline.run(analysis, conservative_threshold_config(), dem=dem, coverage=coverage)
    warm_recalc_ms = round((time.perf_counter() - t_b0) * 1000.0, 3)

    comparison_png = out_dir / "scenario_comparison.png"
    if render_plots:
        _render_scenario_comparison_plot(plot_items, comparison_png)

    summary = {
        "region_id": "apollo17_taurus_littrow_504m",
        "model_id": analysis.stage02.model_id,
        "g1_status": analysis.stage02.g1_status,
        "boulder_count": len(analysis.records),
        "stage02_plus_03ab_runtime_ms": stage02_03ab_ms,
        "warm_cache_threshold_recalculation_ms": warm_recalc_ms,
        "scenarios": scenario_outputs,
        "comparison_plot": str(comparison_png) if render_plots else None,
        "disclaimer": (
            "Demonstration outputs only using EXP-C fallback (G1 NOT PASSED); "
            "Apollo 17 imagery & predictions have been previously inspected and are NOT independently validated landing-safety maps."
        ),
    }
    (out_dir / "apollo17_scenarios_summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="LUNARIS Stage 03C Apollo 17 Hazard Demo")
    parser.add_argument("--profile", default="regional_scan")
    parser.add_argument("--no-plots", action="store_true")
    args = parser.parse_args()
    out = run_apollo17_hazard_scenarios(profile=args.profile, render_plots=not args.no_plots)
    print(json.dumps({
        "boulder_count": out["boulder_count"],
        "stage02_plus_03ab_runtime_ms": out["stage02_plus_03ab_runtime_ms"],
        "warm_cache_threshold_recalculation_ms": out["warm_cache_threshold_recalculation_ms"],
        "scenarios": {k: {"cache_hit": v["cache_hit"], "recalc_ms": v["recalculation_runtime_ms"], "area_stats": v["area_stats"]} for k, v in out["scenarios"].items()},
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
