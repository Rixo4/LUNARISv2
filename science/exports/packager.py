"""Scientific export packager producing verified `LUNARIS_ANALYSIS/` folders & ZIP bundles (Task 10)."""
from __future__ import annotations

import csv
import hashlib
import shutil
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from science.hazards.pipeline import FLOAT_NODATA, HazardPipelineResult, _write_array_geotiff
from science.integration.contracts import dump_strict_json, sanitize_strict_json
from science.schemas.contracts import make_lunar_feature_collection
from science.uncertainty.pipeline import UncertaintyPipelineResult
from science.verification.revisions import DetectionRevision


@dataclass(frozen=True)
class ExportArtifactEntry:
    """Metadata + SHA-256 record for one exported scientific deliverable."""

    relative_path: str
    category: str
    size_bytes: int
    sha256: str
    available: bool = True


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _write_catalogue_exports(
    *,
    cat_dir: Path,
    manifest: dict[str, Any],
    revision: DetectionRevision,
    crs_info: dict[str, Any] | None,
    coordinate_system_mode: str,
) -> list[Path]:
    cat_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    recs = revision.active_records

    # 1. CSV Catalogue
    csv_path = cat_dir / "boulder_catalogue.csv"
    fieldnames = [
        "boulder_id",
        "source_image",
        "model_id",
        "checkpoint_sha256",
        "profile_id",
        "confidence_raw",
        "confidence_calibrated",
        "equivalent_diameter_m",
        "feret_max_m",
        "feret_min_m",
        "area_m2",
        "perimeter_m",
        "height_m",
        "dem_elevation_m",
        "dem_slope_deg",
        "coverage_valid",
        "lunar_lon_deg",
        "lunar_lat_deg",
        "uncertainty_flags",
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for r in recs:
            writer.writerow(
                {
                    "boulder_id": r.boulder_id,
                    "source_image": r.source_image,
                    "model_id": r.model_id,
                    "checkpoint_sha256": r.checkpoint_sha256,
                    "profile_id": r.profile_id,
                    "confidence_raw": r.confidence_raw,
                    "confidence_calibrated": r.confidence_calibrated,
                    "equivalent_diameter_m": r.equivalent_diameter_m,
                    "feret_max_m": r.feret_max_m,
                    "feret_min_m": r.feret_min_m,
                    "area_m2": r.area_m2,
                    "perimeter_m": r.perimeter_m,
                    "height_m": r.height_m,
                    "dem_elevation_m": r.dem_elevation_m,
                    "dem_slope_deg": r.dem_slope_deg,
                    "coverage_valid": r.coverage_valid,
                    "lunar_lon_deg": r.lunar_lon_lat_deg[0] if r.lunar_lon_lat_deg else None,
                    "lunar_lat_deg": r.lunar_lon_lat_deg[1] if r.lunar_lon_lat_deg else None,
                    "uncertainty_flags": ";".join(r.uncertainty_flags),
                }
            )
    written.append(csv_path)

    # 2. Strict JSON Catalogue
    json_path = cat_dir / "boulder_catalogue.json"
    json_payload = {
        "analysis_id": manifest.get("analysis_id"),
        "revision_id": revision.revision_id,
        "count": len(recs),
        "records": [r.to_dict() for r in recs],
    }
    json_path.write_text(dump_strict_json(json_payload), encoding="utf-8")
    written.append(json_path)

    # 3. LunarFeatureCollection spatial vector file (NOT Earth RFC 7946 GeoJSON)
    features: list[dict[str, Any]] = []
    for r in recs:
        if r.polygon_lunar_lon_lat_deg:
            ring = [list(pt) for pt in r.polygon_lunar_lon_lat_deg]
            if ring[0] != ring[-1]:
                ring.append(ring[0])
            geom: dict[str, Any] | None = {"type": "Polygon", "coordinates": [ring]}
        else:
            geom = None
        features.append(
            {
                "type": "Feature",
                "id": r.boulder_id,
                "geometry": geom,
                "properties": {
                    "boulder_id": r.boulder_id,
                    "equivalent_diameter_m": r.equivalent_diameter_m,
                    "feret_max_m": r.feret_max_m,
                    "area_m2": r.area_m2,
                    "height_m": r.height_m,
                    "confidence_raw": r.confidence_raw,
                    "uncertainty_flags": list(r.uncertainty_flags),
                },
            }
        )
    lfc = make_lunar_feature_collection(
        features=features,
        crs_info=crs_info or {"crs_id": "image_local", "radius_m": 1_737_400.0},
        provenance=manifest.get("provenance") or {},
        coordinate_system_mode=coordinate_system_mode,
    )
    geo_path = cat_dir / "boulder_features.lunar.geojson"
    geo_path.write_text(dump_strict_json(lfc), encoding="utf-8")
    written.append(geo_path)
    return written


def export_analysis_bundle(
    *,
    export_root: str | Path,
    manifest: dict[str, Any],
    evidence_dashboard: dict[str, Any],
    revision: DetectionRevision,
    hazard_result: HazardPipelineResult,
    uncertainty_result: UncertaintyPipelineResult | None,
    crs_info: dict[str, Any] | None,
    coordinate_system_mode: str,
    extra_reports: dict[str, Any] | None = None,
    visualization_paths: list[Path] | None = None,
    mission_exports: dict[str, Any] | None = None,
    create_zip: bool = True,
    repo_root: str | Path | None = None,
) -> dict[str, Any]:
    """Export complete versioned `LUNARIS_ANALYSIS/` scientific directory & optional ZIP archive."""
    root_out = Path(export_root)
    bundle_dir = root_out / "LUNARIS_ANALYSIS" if root_out.name != "LUNARIS_ANALYSIS" else root_out
    bundle_dir.mkdir(parents=True, exist_ok=True)

    cat_dir = bundle_dir / "catalogues"
    ras_dir = bundle_dir / "rasters"
    unc_ras_dir = ras_dir / "uncertainty_layers"
    rep_dir = bundle_dir / "reports"
    vis_dir = bundle_dir / "visualizations"
    for d in (cat_dir, ras_dir, unc_ras_dir, rep_dir, vis_dir):
        d.mkdir(parents=True, exist_ok=True)

    written_files: list[tuple[Path, str]] = []

    # 1. Catalogues
    for p in _write_catalogue_exports(
        cat_dir=cat_dir,
        manifest=manifest,
        revision=revision,
        crs_info=crs_info,
        coordinate_system_mode=coordinate_system_mode,
    ):
        written_files.append((p, "catalogue"))

    # 2. Available Rasters (skip unavailable optional layers rather than faking)
    grid = hazard_result.evidence.grid
    if grid.coordinate_system_mode == "lunar_georeferenced":
        cls_grid = (
            uncertainty_result.propagation.propagated_hazard_grid
            if uncertainty_result is not None
            else hazard_result.classification.hazard_class_grid
        )
        max_d_arr = (
            hazard_result.evidence.obstacle_size.window_max_feret_m
            if hazard_result.classification.threshold_config.diameter_metric == "feret_max_m"
            else hazard_result.evidence.obstacle_size.window_max_equiv_diameter_m
        )
        raster_specs = [
            (ras_dir / "hazard_classification.tif", cls_grid, 255, {"SEMANTIC": "hazard_class_0low_1caut_2high_3unknown"}),
            (ras_dir / "boulder_density.tif", hazard_result.evidence.density.density_per_100m2, FLOAT_NODATA, {"UNITS": "boulders_per_100m2"}),
            (ras_dir / "maximum_diameter.tif", max_d_arr, FLOAT_NODATA, {"UNITS": "metres"}),
            (ras_dir / "rock_abundance.tif", hazard_result.evidence.abundance.window_rock_abundance_percent, FLOAT_NODATA, {"UNITS": "percent"}),
            (ras_dir / "clearance.tif", hazard_result.evidence.clearance.available_clearance_m, FLOAT_NODATA, {"UNITS": "metres"}),
        ]
        import numpy as np
        if np.any(np.isfinite(hazard_result.evidence.terrain.slope_deg)):
            raster_specs.append((ras_dir / "slope.tif", hazard_result.evidence.terrain.slope_deg, FLOAT_NODATA, {"UNITS": "degrees"}))

        for path_out, arr, nodata, tags in raster_specs:
            _write_array_geotiff(path_out, arr, grid=grid, nodata=nodata, tags=tags, repo_root=repo_root)
            written_files.append((path_out, "raster_hazard"))

        if uncertainty_result is not None:
            unc_specs = [
                (unc_ras_dir / "visibility_proxy.tif", uncertainty_result.visibility.visibility_proxy_grid, 255, {"SEMANTIC": "visibility_proxy"}),
                (unc_ras_dir / "visibility_quality.tif", uncertainty_result.visibility.visibility_quality_grid, FLOAT_NODATA, {"UNITS": "0_to_1_score"}),
                (unc_ras_dir / "measurement_quality.tif", uncertainty_result.measurement_uncertainty.measurement_quality_grid, FLOAT_NODATA, {"UNITS": "0_to_1_score"}),
                (unc_ras_dir / "mission_compatibility.tif", uncertainty_result.compatibility.compatibility_grid, 255, {"SEMANTIC": "compatibility_code"}),
                (unc_ras_dir / "unknown_reason_flags.tif", uncertainty_result.propagation.unknown_reason_flags_grid, 0, {"SEMANTIC": "uint32_bitmask"}),
            ]
            for path_out, arr, nodata, tags in unc_specs:
                _write_array_geotiff(path_out, arr, grid=grid, nodata=nodata, tags=tags, repo_root=repo_root)
                written_files.append((path_out, "raster_uncertainty"))

    # 3. Reports & Visualizations
    for name, data in (extra_reports or {}).items():
        if data is not None:
            rp = rep_dir / f"{name}.json"
            rp.write_text(dump_strict_json(data), encoding="utf-8")
            written_files.append((rp, "report"))

    for vp in visualization_paths or []:
        if Path(vp).exists():
            dst = vis_dir / Path(vp).name
            shutil.copy2(vp, dst)
            written_files.append((dst, "visualization"))

    # 3b. Stage 06G Mission Intelligence Artifacts (Lunar CRS preserved, never Earth WGS84)
    if mission_exports:
        miss_dir = bundle_dir / "mission"
        miss_dir.mkdir(parents=True, exist_ok=True)
        for fname, content in mission_exports.items():
            if content is None:
                continue
            mp = miss_dir / fname
            if fname.lower().endswith(".md") or isinstance(content, str):
                mp.write_text(str(content), encoding="utf-8")
            else:
                mp.write_text(dump_strict_json(content), encoding="utf-8")
            written_files.append((mp, "mission_intelligence"))

    # 4. Summary, Provenance & README
    sum_path = bundle_dir / "scientific_summary.json"
    sum_path.write_text(dump_strict_json(evidence_dashboard), encoding="utf-8")
    written_files.append((sum_path, "summary"))

    prov_path = bundle_dir / "provenance.json"
    prov_path.write_text(dump_strict_json(manifest["provenance"]), encoding="utf-8")
    written_files.append((prov_path, "provenance"))

    readme_path = bundle_dir / "README.md"
    readme_text = "\n".join([
        "# LUNARIS V3.1 Scientific Analysis Export Bundle",
        "",
        f"- **Analysis ID:** `{manifest['analysis_id']}`",
        f"- **Model / Checkpoint:** `{manifest['model']['model_id']}` (`{manifest['model']['checkpoint_sha256']}`)",
        f"- **Execution Mode:** `{manifest['inference']['mode']}` | **Revision:** `{revision.revision_id}`",
        f"- **Planetary CRS:** `{manifest['geospatial']['crs_id']}` (Moon Sphere R=1,737,400 m; NOT Earth WGS84)",
        f"- **Gate G1 Passed:** `{manifest['scientific_validation']['g1_detector_optimization_passed']}` | **Gate G2 Passed:** `{manifest['scientific_validation']['g2_stage03_scientific_acceptance_passed']}`",
        "",
        "## Physical Units & Limitations",
        "- Diameters, perimeter, clearance: metres (`m`); Area: `m^2`; Density: `/100 m^2`; Slope: `degrees`.",
        "- Unavailable optional products (e.g. `height_m: null`, unestablished population extrapolation) are preserved cleanly without fabrication.",
        "- Human verification revisions preserve immutable AI predictions separately and do not constitute independent planetary ground truth.",
        "",
    ])
    readme_path.write_text(readme_text, encoding="utf-8")
    written_files.append((readme_path, "documentation"))

    # Record initial artifact entries + embed into final analysis_manifest.json before hashing
    manifest_copy = sanitize_strict_json(dict(manifest), allow_replace_nan=False)
    manifest_artifacts: list[dict[str, Any]] = []
    for fpath, cat in written_files:
        rel = str(fpath.relative_to(bundle_dir)).replace("\\", "/")
        manifest_artifacts.append(
            asdict(
                ExportArtifactEntry(
                    relative_path=rel,
                    category=cat,
                    size_bytes=fpath.stat().st_size,
                    sha256=_sha256_file(fpath),
                )
            )
        )
    manifest_copy["artifacts"] = manifest_artifacts
    man_path = bundle_dir / "analysis_manifest.json"
    man_path.write_text(dump_strict_json(manifest_copy), encoding="utf-8")
    written_files.append((man_path, "manifest"))

    # 5. checksums.sha256 covering every exported file (excluding checksums.sha256 itself)
    sha_lines: list[str] = []
    final_entries: list[dict[str, Any]] = []
    for fpath, cat in sorted(written_files, key=lambda x: str(x[0])):
        rel = str(fpath.relative_to(bundle_dir)).replace("\\", "/")
        digest = _sha256_file(fpath)
        sha_lines.append(f"{digest}  {rel}")
        final_entries.append({"relative_path": rel, "category": cat, "size_bytes": fpath.stat().st_size, "sha256": digest})
    chk_path = bundle_dir / "checksums.sha256"
    chk_path.write_text("\n".join(sha_lines) + "\n", encoding="utf-8")

    zip_path: Path | None = None
    if create_zip:
        zip_path = bundle_dir.parent / f"{bundle_dir.name}.zip"
        with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for item in sorted(bundle_dir.rglob("*")):
                if item.is_file():
                    zf.write(item, arcname=f"LUNARIS_ANALYSIS/{item.relative_to(bundle_dir).as_posix()}")

    return {
        "bundle_dir": str(bundle_dir),
        "zip_path": str(zip_path) if zip_path else None,
        "manifest_path": str(man_path),
        "checksums_path": str(chk_path),
        "artifact_count": len(final_entries) + 1,
        "artifacts": final_entries,
    }
