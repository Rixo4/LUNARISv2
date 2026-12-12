"""Catalogue exporters (CSV, JSON, LunarFeatureCollection) and geospatial plots."""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any

import numpy as np

from science.measurements.boulder import BoulderAnalysisResult
from science.schemas.contracts import (
    STAGE03_SCHEMA_VERSION,
    validate_boulder_catalogue_record,
    validate_lunar_feature_collection,
)


def _export_csv(result: BoulderAnalysisResult, out_csv: Path) -> None:
    fieldnames = [
        "boulder_id",
        "source_image",
        "model_id",
        "profile_id",
        "confidence_raw",
        "confidence_calibrated",
        "pixel_centroid_x",
        "pixel_centroid_y",
        "projected_x_m",
        "projected_y_m",
        "lon_east_deg",
        "lat_planetocentric_deg",
        "crs",
        "gsd_m_per_px",
        "pixel_area",
        "area_m2",
        "feret_max_px",
        "feret_max_m",
        "feret_min_px",
        "feret_min_m",
        "equivalent_diameter_px",
        "equivalent_diameter_m",
        "half_pixel_diameter_uncertainty_m",
        "major_axis_m",
        "minor_axis_m",
        "aspect_ratio",
        "perimeter_m",
        "height_m",
        "dem_elevation_m",
        "dem_slope_deg",
        "coverage_valid",
        "below_5px_provisional_floor",
        "uncertainty_flags",
        "detectability_note",
    ]
    with out_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for rec in result.records:
            writer.writerow({
                "boulder_id": rec.boulder_id,
                "source_image": rec.source_image,
                "model_id": rec.model_id,
                "profile_id": rec.profile_id,
                "confidence_raw": rec.confidence_raw,
                "confidence_calibrated": rec.confidence_calibrated,
                "pixel_centroid_x": rec.pixel_centroid[0],
                "pixel_centroid_y": rec.pixel_centroid[1],
                "projected_x_m": rec.projected_centroid_m[0] if rec.projected_centroid_m else None,
                "projected_y_m": rec.projected_centroid_m[1] if rec.projected_centroid_m else None,
                "lon_east_deg": rec.lunar_lon_lat_deg[0] if rec.lunar_lon_lat_deg else None,
                "lat_planetocentric_deg": rec.lunar_lon_lat_deg[1] if rec.lunar_lon_lat_deg else None,
                "crs": rec.crs,
                "gsd_m_per_px": rec.gsd_m_per_px,
                "pixel_area": rec.pixel_area,
                "area_m2": rec.area_m2,
                "feret_max_px": rec.feret_max_px,
                "feret_max_m": rec.feret_max_m,
                "feret_min_px": rec.feret_min_px,
                "feret_min_m": rec.feret_min_m,
                "equivalent_diameter_px": rec.equivalent_diameter_px,
                "equivalent_diameter_m": rec.equivalent_diameter_m,
                "half_pixel_diameter_uncertainty_m": rec.uncertainty.get("half_pixel_diameter_uncertainty_m"),
                "major_axis_m": rec.major_axis_m,
                "minor_axis_m": rec.minor_axis_m,
                "aspect_ratio": rec.aspect_ratio,
                "perimeter_m": rec.perimeter_m,
                "height_m": rec.height_m,
                "dem_elevation_m": rec.dem_elevation_m,
                "dem_slope_deg": rec.dem_slope_deg,
                "coverage_valid": rec.coverage_valid,
                "below_5px_provisional_floor": rec.uncertainty.get("below_5px_provisional_floor"),
                "uncertainty_flags": ";".join(rec.uncertainty_flags),
                "detectability_note": rec.detectability_note,
            })


def _render_visualizations(result: BoulderAnalysisResult, out_dir: Path) -> dict[str, str]:
    """Generate pixel overlay, georeferenced coordinate plot, and statistical charts."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon as MplPolygon

    raster = result.source_raster
    img = raster.to_rgb_uint8()

    # 1. Orthomosaic + boulder polygon overlay in pixel coordinates
    overlay_path = out_dir / "apollo17_detection_overlay.png"
    fig, ax = plt.subplots(figsize=(9, 9), dpi=160)
    ax.imshow(img, cmap="gray")
    for rec in result.records:
        below = bool(rec.uncertainty.get("below_5px_provisional_floor"))
        color = "#ffb703" if below else "#00f5d4"
        patch = MplPolygon(rec.polygon_px, closed=True, facecolor=color, edgecolor=color, alpha=0.28, linewidth=1.0)
        ax.add_patch(patch)
        ax.plot([p[0] for p in rec.polygon_px] + [rec.polygon_px[0][0]], [p[1] for p in rec.polygon_px] + [rec.polygon_px[0][1]], color=color, linewidth=1.0)
    ax.set_title(
        f"LUNARIS Stage 03 — {raster.path.name} ({result.stage02.model_id}, {result.stage02.profile_id})\n"
        f"Detections: {len(result.records)} (cyan >= 5 px, amber < 5 px provisional floor; NOT G1 approved)",
        fontsize=10,
    )
    ax.set_xlabel("Pixel X (0.6 m/px)")
    ax.set_ylabel("Pixel Y (0.6 m/px)")
    fig.tight_layout()
    fig.savefig(overlay_path, dpi=160)
    plt.close(fig)

    # 2. Georeferenced Moon map + DEM hillshade / slope context
    georef_path = out_dir / "apollo17_georeferenced_map.png"
    fig, axes = plt.subplots(1, 2, figsize=(13, 6), dpi=160)
    if raster.bounds_projected_m is not None:
        minx, miny, maxx, maxy = raster.bounds_projected_m
        extent = [minx, maxx, miny, maxy]
        axes[0].imshow(img, extent=extent, origin="upper")
        for rec in result.records:
            if rec.polygon_projected_m:
                pts = rec.polygon_projected_m
                color = "#ffb703" if rec.uncertainty.get("below_5px_provisional_floor") else "#ff006e"
                axes[0].plot([p[0] for p in pts] + [pts[0][0]], [p[1] for p in pts] + [pts[0][1]], color=color, linewidth=0.9)
        axes[0].set_title("Equirectangular Moon (IAU_2015:30100, lat_ts=20 deg)", fontsize=10)
        axes[0].set_xlabel("Easting (m)")
        axes[0].set_ylabel("Northing (m)")
        axes[0].ticklabel_format(style="plain", useOffset=True)
    else:
        axes[0].imshow(img)
        axes[0].set_title("Image-Local Coordinates", fontsize=10)

    if result.registration is not None:
        slope_native = result.registration.dem_slope_deg_native
        slope_extent = (
            [
                raster.bounds_projected_m[0],
                raster.bounds_projected_m[2],
                raster.bounds_projected_m[1],
                raster.bounds_projected_m[3],
            ]
            if raster.bounds_projected_m is not None
            else None
        )
        im_s = axes[1].imshow(
            slope_native,
            extent=slope_extent,
            origin="upper",
            cmap="inferno",
        )
        axes[1].ticklabel_format(style="plain", useOffset=True)
        for rec in result.records:
            if rec.projected_centroid_m:
                axes[1].scatter([rec.projected_centroid_m[0]], [rec.projected_centroid_m[1]], s=14, c="#00f5d4", edgecolors="black", linewidths=0.4)
        fig.colorbar(im_s, ax=axes[1], label="DEM-Derived Slope (deg, 2.0 m/px)")
        axes[1].set_title("Numeric Slope from 2.0 m/px DEM + Boulder Centroids", fontsize=10)
        axes[1].set_xlabel("Easting (m)")
        axes[1].set_ylabel("Northing (m)")
    else:
        axes[1].text(0.5, 0.5, "No DEM terrain registered", ha="center", va="center")
    fig.tight_layout()
    fig.savefig(georef_path, dpi=160)
    plt.close(fig)

    # 3. Statistical distributions & uncertainty panel
    stats_path = out_dir / "apollo17_distributions_uncertainty.png"
    fig, axes = plt.subplots(2, 2, figsize=(11, 8.5), dpi=160)
    diams = [r.equivalent_diameter_m for r in result.records if r.equivalent_diameter_m is not None]
    confs = [r.confidence_raw for r in result.records]
    errs = [r.uncertainty.get("half_pixel_diameter_uncertainty_m") for r in result.records if r.uncertainty.get("half_pixel_diameter_uncertainty_m") is not None]
    slopes = [r.dem_slope_deg for r in result.records if r.dem_slope_deg is not None]

    if diams:
        axes[0, 0].hist(diams, bins=min(20, max(5, len(diams) // 3)), color="#219ebc", edgecolor="#023047")
        floor_m = 5.0 * (raster.nominal_gsd_m_per_px or 0.6)
        axes[0, 0].axvline(floor_m, color="#d62828", linestyle="--", linewidth=1.3, label=f"5 px floor ({floor_m:.1f} m)")
        axes[0, 0].legend(fontsize=8)
    axes[0, 0].set_title("Equivalent Diameter Distribution (m)")
    axes[0, 0].set_xlabel("Equivalent Diameter (m)")
    axes[0, 0].set_ylabel("Count")

    if confs:
        axes[0, 1].hist(confs, bins=15, range=(0, 1), color="#8ecae6", edgecolor="#023047")
    axes[0, 1].set_title("Raw Detection Confidence (NOT physical prob)")
    axes[0, 1].set_xlabel("Confidence Score")
    axes[0, 1].set_ylabel("Count")

    if diams and errs and len(diams) == len(errs):
        axes[1, 0].scatter(diams, errs, alpha=0.75, s=18, color="#fb8500", edgecolors="#023047", linewidths=0.4)
    axes[1, 0].set_title("+/-0.5 px Boundary Diameter Sensitivity")
    axes[1, 0].set_xlabel("Equivalent Diameter (m)")
    axes[1, 0].set_ylabel("Half-Pixel Sensitivity (+/- m)")

    if slopes:
        axes[1, 1].hist(slopes, bins=min(15, max(5, len(slopes) // 3)), color="#ffb703", edgecolor="#023047")
    axes[1, 1].set_title("Boulder-Location Terrain Slope (2.0 m DEM)")
    axes[1, 1].set_xlabel("DEM Slope (deg)")
    axes[1, 1].set_ylabel("Count")

    fig.suptitle(f"Apollo 17 Boulder Physical Measurements & Uncertainty Summary (n={len(result.records)})", fontsize=11)
    fig.tight_layout()
    fig.savefig(stats_path, dpi=160)
    plt.close(fig)

    return {
        "overlay_png": str(overlay_path),
        "georeferenced_map_png": str(georef_path),
        "distributions_png": str(stats_path),
    }


def export_boulder_catalogue_bundle(
    result: BoulderAnalysisResult,
    output_dir: str | Path,
    *,
    render_plots: bool = True,
) -> dict[str, Any]:
    """Write validated JSON catalogue, CSV table, `LunarFeatureCollection`, quality report, and PNGs."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    record_dicts = [r.to_dict() for r in result.records]
    schema_errors: list[str] = []
    for rec_dict in record_dicts:
        schema_errors.extend(validate_boulder_catalogue_record(rec_dict))
    schema_errors.extend(validate_lunar_feature_collection(result.lunar_feature_collection))
    if schema_errors:
        raise ValueError(f"Catalogue schema validation failed: {schema_errors[:5]}")

    json_path = out_dir / "boulder_catalogue.json"
    csv_path = out_dir / "boulder_catalogue.csv"
    spatial_path = out_dir / "boulder_features.lunar.geojson"
    quality_path = out_dir / "metadata_and_quality_report.json"

    catalogue_payload = {
        "schema_version": STAGE03_SCHEMA_VERSION,
        "summary": result.summary,
        "provenance": result.lunar_feature_collection["provenance"],
        "records": record_dicts,
    }
    json_path.write_text(json.dumps(catalogue_payload, indent=2), encoding="utf-8")
    spatial_path.write_text(json.dumps(result.lunar_feature_collection, indent=2), encoding="utf-8")
    _export_csv(result, csv_path)

    reg_reports = (
        {k: v.to_dict() for k, v in result.registration.alignment_reports.items()}
        if result.registration is not None
        else {}
    )
    quality_payload = {
        "schema_version": STAGE03_SCHEMA_VERSION,
        "source_raster": {
            "path": str(result.source_raster.path),
            "sha256": result.source_raster.sha256,
            "tier": result.source_raster.tier,
            "coordinate_system_mode": result.source_raster.coordinate_system_mode,
            "width": result.source_raster.width,
            "height": result.source_raster.height,
            "gsd_x_m_per_px": result.source_raster.gsd_x_m_per_px,
            "gsd_y_m_per_px": result.source_raster.gsd_y_m_per_px,
            "bounds_projected_m": list(result.source_raster.bounds_projected_m) if result.source_raster.bounds_projected_m else None,
            "crs": result.source_raster.crs.to_metadata_dict() if result.source_raster.crs else None,
            "roundtrip_report": result.source_raster.roundtrip_report,
            "warnings": list(result.source_raster.warnings),
        },
        "stage02": {
            "model_id": result.stage02.model_id,
            "checkpoint_path": result.stage02.checkpoint_path,
            "checkpoint_sha256": result.stage02.checkpoint_sha256,
            "profile_id": result.stage02.profile_id,
            "method": result.stage02.method,
            "g1_status": result.stage02.g1_status,
            "scientifically_optimized": result.stage02.scientifically_optimized,
            "latency_ms": result.stage02.latency_ms,
            "dedup_stats": result.stage02.dedup_stats,
        },
        "registration": {
            "alignment_reports": reg_reports,
            "slope_source_note": result.registration.slope_source_note if result.registration else None,
            "terrain_supports_boulder_height": False,
            "upsampling_adds_terrain_resolution": False,
            "notes": list(result.registration.notes) if result.registration else [],
        },
        "summary": result.summary,
    }
    quality_path.write_text(json.dumps(quality_payload, indent=2), encoding="utf-8")

    outputs: dict[str, Any] = {
        "boulder_catalogue_json": str(json_path),
        "boulder_catalogue_csv": str(csv_path),
        "lunar_feature_collection": str(spatial_path),
        "metadata_and_quality_report_json": str(quality_path),
    }
    if render_plots:
        outputs["visualizations"] = _render_visualizations(result, out_dir)
    return outputs
