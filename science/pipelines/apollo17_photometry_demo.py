"""Apollo 17 + Analytical Synthetic Stage 03E Photometry Validation & Visualization Pipeline."""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path
from typing import Any

import numpy as np

from science.geospatial.registration import register_terrain_layers
from science.geospatial.validation import validate_apollo17_bundle
from science.measurements.boulder import LunarBoulderMeasurementEngine
from science.photometry.metadata import inspect_apollo17_illumination_provenance
from science.photometry.pipeline import Stage03EPhotometryPipeline
from science.photometry.validation import (
    evaluate_synthetic_suite,
    generate_synthetic_boulder_shadow_scene,
)
from science.photometry.shadow_association import associate_boulders_with_shadows
from science.photometry.shadow_detection import detect_candidate_shadows
from science.photometry.shadow_measurement import measure_associated_shadows
from science.photometry.solar_geometry import shadow_vectors_for_raster
from science.hazards.grid import build_metric_analysis_grid
from science.schemas.contracts import Stage02DetectionsInterchange
from science.uncertainty.compatibility import MissionRequirements


def _render_apollo17_photometry_visuals(
    ortho: Any,
    photo_res: Any,
    syn_suite: list[dict[str, Any]],
    out_dir: Path,
) -> dict[str, str]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch, Polygon as MplPolygon

    # 1. Real Apollo 17 candidate dark-region overlay (no solar arrows since SOLAR_GEOMETRY_UNAVAILABLE!)
    dark_png = out_dir / "apollo17_candidate_dark_regions.png"
    fig, ax = plt.subplots(figsize=(9, 8.8), dpi=160)
    ax.imshow(ortho.to_rgb_uint8())
    lbl_map = photo_res.shadow_detection.candidate_label_map_native
    # Tint compact candidate dark regions amber-purple vs crater/terrain-scale dark crimson
    overlay = np.zeros((ortho.height, ortho.width, 4), dtype=np.float32)
    for c in photo_res.shadow_detection.candidates:
        m = lbl_map == c.component_id
        if c.classification == "CRATER_OR_TERRAIN_SCALE_DARK":
            overlay[m] = [0.85, 0.15, 0.25, 0.55]
        elif c.classification == "AMBIGUOUS_LOW_CONTRAST":
            overlay[m] = [0.60, 0.60, 0.65, 0.50]
        else:
            overlay[m] = [0.45, 0.10, 0.85, 0.60]
    ax.imshow(overlay)
    for r in photo_res.enriched_records:
        pts = r["polygon_px"]
        ax.plot([p[0] for p in pts] + [pts[0][0]], [p[1] for p in pts] + [pts[0][1]], color="#00f5d4", linewidth=0.8)
    ax.legend(
        handles=[
            Patch(facecolor="#731ad9", alpha=0.75, label="Candidate Compact Dark Region (NOT verified shadow)"),
            Patch(facecolor="#d92640", alpha=0.75, label="Crater / Terrain-Scale Dark Region"),
            Patch(facecolor="#00f5d4", label=f"Mapped Boulders ({len(photo_res.enriched_records)}, height_m = null)"),
        ],
        loc="upper right",
        fontsize=8,
        framealpha=0.9,
    )
    ax.set_title(
        "Apollo 17 Candidate Dark Components (Solar Arrows Omitted: SOLAR_GEOMETRY_UNAVAILABLE)\n"
        f"Total Components: {photo_res.shadow_detection.summary['total_dark_components']} | "
        "Multi-acquisition mosaic lacks pixel seam backplane",
        fontsize=9.5,
    )
    ax.set_xlabel("Pixel X (0.6 m/px)")
    ax.set_ylabel("Pixel Y (0.6 m/px)")
    fig.tight_layout()
    fig.savefig(dark_png, dpi=160)
    plt.close(fig)

    # 2. Unavailable-height explanation & constituent mosaic solar provenance chart
    expl_png = out_dir / "apollo17_unavailable_height_explanation.png"
    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.2), dpi=160)
    strips = photo_res.provenance.constituent_acquisitions
    names = ["#" + s["strip"].split("_")[3] + " " + s["strip"].split("_")[4] + "\n" + s["start_time_utc"][:10] for s in strips]
    incs = [float(s["left_incidence_deg"]) for s in strips]
    mults = [float(s["if_multiplier"]) for s in strips]
    x_pos = np.arange(len(names))
    bars = axes[0].bar(x_pos, incs, color="#457b9d", edgecolor="#1d3557")
    axes[0].set_xticks(x_pos)
    axes[0].set_xticklabels(names, fontsize=7.5, rotation=15, ha="right")
    axes[0].set_ylabel("LROC CDR Incidence Angle (deg)")
    axes[0].set_title("Constituent Mosaic Strips (`NAC_DTM_APOLLO17_2M_README.TXT`)\n6 Stereo Pairs (Mixed Morning/Afternoon Lighting, 2010–2011)", fontsize=9.5)
    for bar, mult in zip(bars, mults):
        axes[0].text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 1.0, f"I/F x{mult:.2f}", ha="center", fontsize=7.5)
    axes[0].set_ylim(0, 78)

    status_counts = photo_res.illumination_observation["height_status_counts"]
    axes[1].barh(["UNAVAILABLE\n(All 237 Boulders)", "Height-Aware\nAbstained"], [status_counts["UNAVAILABLE"], photo_res.height_screening_summary["boulder_height_screening_counts"]["ABSTAINED_HEIGHT_UNAVAILABLE"]], color="#6c757d", edgecolor="black")
    axes[1].set_title(
        "Apollo 17 Photometric Height & Screening Status\nZero Fabricated / Zero-Clamped Heights (`height_m = null`)",
        fontsize=9.5,
    )
    axes[1].set_xlabel("Boulder Count (Out of 237)")
    fig.tight_layout()
    fig.savefig(expl_png, dpi=160)
    plt.close(fig)

    # 3. Synthetic analytical validation & uncertainty visualization (WITH verified solar arrow!)
    syn_png = out_dir / "synthetic_photometry_validation.png"
    scene = generate_synthetic_boulder_shadow_scene(
        solar_incidence_deg=65.0, solar_azimuth_deg=110.0, rotation_deg=20.0, true_height_m=5.0
    )
    grid_s = build_metric_analysis_grid(scene.raster, cell_size_m=0.5)
    det_s = detect_candidate_shadows(grid_s, scene.raster, solar_geometry=scene.solar_geometry)
    assoc_s = associate_boulders_with_shadows(
        scene.boulders, det_s, solar_geometry=scene.solar_geometry, transform=scene.raster.transform
    )
    meas_s = measure_associated_shadows(
        scene.boulders, det_s, assoc_s, transform=scene.raster.transform, crs=scene.raster.crs
    )
    vecs_s = shadow_vectors_for_raster(scene.solar_geometry, scene.raster.transform)

    fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.5), dpi=160)
    axes[0].imshow(scene.raster.to_rgb_uint8())
    m_obj = meas_s["syn_b0001"]
    if m_obj.casting_point_px and m_obj.shadow_endpoint_px:
        axes[0].plot(
            [m_obj.casting_point_px[0], m_obj.shadow_endpoint_px[0]],
            [m_obj.casting_point_px[1], m_obj.shadow_endpoint_px[1]],
            color="#00f5d4",
            linewidth=2.2,
            label=f"Measured L={m_obj.shadow_length_m:.2f} m",
        )
        axes[0].scatter([m_obj.casting_point_px[0]], [m_obj.casting_point_px[1]], c="#ffbe0b", s=40, zorder=4, label="Casting Edge")
        axes[0].scatter([m_obj.shadow_endpoint_px[0]], [m_obj.shadow_endpoint_px[1]], c="#ff006e", s=40, zorder=4, label="Shadow Tip")
    dx_p, dy_p = vecs_s["shadow_unit_pixel_col_row"]
    axes[0].arrow(25, 32, dx_p * 20, dy_p * 20, head_width=4, color="#ffd166", linewidth=2, length_includes_head=True)
    axes[0].text(12, 14, f"Anti-Solar Vector\n(rot=20 deg, az=110 deg)", color="#ffd166", fontsize=8, fontweight="bold")
    axes[0].legend(loc="lower right", fontsize=8)
    axes[0].set_title("Labeled Synthetic Scene (Rotated 20 deg, Verified Solar Geom)", fontsize=9.5)

    case_names = [s["case"].replace("_", "\n") for s in syn_suite]
    trues = [s["true_height_m"] for s in syn_suite]
    ests = [s["estimated_height_m"] for s in syn_suite]
    errs_lo = [s["estimated_height_m"] - s["height_bounds_m"][0] for s in syn_suite]
    errs_hi = [s["height_bounds_m"][1] - s["estimated_height_m"] for s in syn_suite]
    xp = np.arange(len(case_names))
    axes[1].bar(xp - 0.18, trues, width=0.35, label="Analytical True H (m)", color="#8ecae6", edgecolor="#023047")
    axes[1].bar(xp + 0.18, ests, width=0.35, yerr=[errs_lo, errs_hi], capsize=3, label="Estimated H +/- Sensitivity (m)", color="#2a9d8f", edgecolor="#023047")
    axes[1].set_xticks(xp)
    axes[1].set_xticklabels(case_names, fontsize=7.5)
    axes[1].set_ylabel("Boulder Height (m)")
    axes[1].set_title("Mathematical Validation Across Rotated/Slope/Non-Square Cases", fontsize=9.5)
    axes[1].legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(syn_png, dpi=160)
    plt.close(fig)

    return {
        "apollo17_candidate_dark_regions_png": str(dark_png),
        "apollo17_unavailable_height_explanation_png": str(expl_png),
        "synthetic_photometry_validation_png": str(syn_png),
    }


def run_apollo17_photometry_demo(
    *,
    repo_root: str | Path | None = None,
    region_dir: str | Path | None = None,
    output_dir: str | Path | None = None,
    render_plots: bool = True,
) -> dict[str, Any]:
    """Run honest Apollo 17 photometry audit + analytical synthetic validation suite."""
    root = Path(repo_root) if repo_root else Path(__file__).resolve().parents[2]
    reg_dir = Path(region_dir) if region_dir else root / "scientific_data" / "sample_regions" / "apollo17"
    out_dir = Path(output_dir) if output_dir else root / "science" / "reports" / "apollo17_photometry_v1"
    out_dir.mkdir(parents=True, exist_ok=True)

    bundle = validate_apollo17_bundle(reg_dir, repo_root=root)
    if not bundle["valid"]:
        raise RuntimeError(f"Apollo 17 dataset bundle invalid: {bundle['reports']}")
    ortho = bundle["products"]["orthomosaic"]
    dem = bundle["products"]["dem"]
    cov = bundle["products"]["coverage"]
    reg = register_terrain_layers(
        ortho, dem=dem, coverage=cov, color_slope_browse=bundle["products"]["slope"], resample_to_reference_grid=False, repo_root=root
    )

    # Reuse cached Stage 03A/03B boulder catalogue (ZERO AI re-inference)
    cat_path = root / "science" / "reports" / "apollo17_exp_c_regional_v1" / "boulder_catalogue.json"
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
    analysis = LunarBoulderMeasurementEngine(repo_root=root).analyze_raster(
        ortho, stage02_override=s02, dem=dem, coverage=cov, registration=reg
    )

    prov = inspect_apollo17_illumination_provenance(reg_dir)
    mission = MissionRequirements(
        mission_id="apollo17_vertical_clearance_check",
        display_name="Apollo 17 Height-Aware Screening (Illustrative)",
        min_hazardous_diameter_m=2.0,
        max_acceptable_slope_deg=10.0,
        require_obstacle_height=True,
        max_allowable_height_m=0.5,
        required_vertical_clearance_m=0.5,
    )
    pipe = Stage03EPhotometryPipeline()
    photo_res = pipe.run(analysis, provenance=prov, dem=dem, registration=reg, mission=mission)

    syn_suite = evaluate_synthetic_suite()
    cat_out = out_dir / "boulder_catalogue_stage03e.json"
    cat_out.write_text(json.dumps({
        "schema_version": "3.1.0-stage03e",
        "illumination_observation": photo_res.illumination_observation,
        "height_screening_summary": photo_res.height_screening_summary,
        "records": list(photo_res.enriched_records),
    }, indent=2), encoding="utf-8")

    vis_files = _render_apollo17_photometry_visuals(ortho, photo_res, syn_suite, out_dir) if render_plots else {}
    report_summary = {
        "provenance": prov.to_dict(),
        "shadow_detection_summary": photo_res.shadow_detection.summary,
        "association_counts": photo_res.associations.status_counts,
        "height_status_counts": photo_res.illumination_observation["height_status_counts"],
        "height_screening_summary": photo_res.height_screening_summary,
        "ai_inference_reexecuted": photo_res.ai_inference_reexecuted,
        "runtime_ms": photo_res.runtime_ms,
        "synthetic_validation_suite": syn_suite,
        "enriched_catalogue_path": str(cat_out),
        "visualizations": vis_files,
        "scientific_distinction": (
            "Synthetic suite verifies mathematical height equations & affine/slope transformations; "
            "Apollo 17 orthomosaic returns SOLAR_GEOMETRY_UNAVAILABLE and preserves all 237 heights as null."
        ),
    }
    (out_dir / "apollo17_photometry_summary.json").write_text(json.dumps(report_summary, indent=2), encoding="utf-8")
    return report_summary


def main() -> int:
    parser = argparse.ArgumentParser(description="LUNARIS Stage 03E Photometry Demo")
    parser.add_argument("--no-plots", action="store_true")
    args = parser.parse_args()
    out = run_apollo17_photometry_demo(render_plots=not args.no_plots)
    print(json.dumps({
        "solar_status": out["provenance"]["solar_geometry"]["status"],
        "shadow_detection": out["shadow_detection_summary"],
        "association_counts": out["association_counts"],
        "height_status_counts": out["height_status_counts"],
        "height_screening": out["height_screening_summary"],
        "runtime_ms": out["runtime_ms"],
        "synthetic_max_err_m": max(s["height_error_m"] for s in out["synthetic_validation_suite"]),
    }, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
