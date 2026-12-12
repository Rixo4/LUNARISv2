"""Live Apollo 17 Taurus-Littrow Stage 03A & 03B geospatial demonstration pipeline.

Executes real EXP-C YOLO26s-seg (`regional_scan` profile by default) on the locked
Apollo 17 504 x 504 m orthomosaic (`0.6 m/px`), registers `terrain/dem.tif` (`2.0 m/px`),
`masks/coverage.tif` (`2.0 m/px`), and verifies `terrain/slope.tif` (color RGB browse),
and exports all versioned boulder catalogues, lunar feature vectors, quality reports,
and PNG visualizations under `science/reports/apollo17_exp_c_regional_v1/`.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from science.geospatial.registration import register_terrain_layers
from science.geospatial.validation import validate_apollo17_bundle
from science.measurements.boulder import LunarBoulderMeasurementEngine
from science.measurements.catalogue import export_boulder_catalogue_bundle


def run_apollo17_demonstration(
    *,
    repo_root: str | Path | None = None,
    region_dir: str | Path | None = None,
    output_dir: str | Path | None = None,
    checkpoint_path: str | Path | None = None,
    profile: str = "regional_scan",
    conf: float | None = None,
    device: str = "cpu",
    render_plots: bool = True,
) -> dict[str, Any]:
    """Run live Stage 02 + Stage 03A/03B pipeline on Apollo 17 Taurus-Littrow sample."""
    root = Path(repo_root) if repo_root else Path(__file__).resolve().parents[2]
    reg_dir = Path(region_dir) if region_dir else root / "scientific_data" / "sample_regions" / "apollo17"
    out_dir = Path(output_dir) if output_dir else root / "science" / "reports" / "apollo17_exp_c_regional_v1"

    bundle = validate_apollo17_bundle(reg_dir, repo_root=root)
    if not bundle["valid"]:
        raise RuntimeError(f"Apollo 17 dataset bundle validation failed: {bundle['reports']}")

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
        resample_to_reference_grid=True,
        repo_root=root,
    )

    engine = LunarBoulderMeasurementEngine(
        checkpoint_path=checkpoint_path,
        device=device,
        repo_root=root,
    )
    analysis = engine.analyze_raster(
        ortho,
        profile=profile,
        dem=dem,
        coverage=coverage,
        registration=reg_result,
        conf=conf,
        extra_provenance={
            "region_id": "apollo17_taurus_littrow_504m",
            "disjoint_from_bouldering2024_training": True,
            "slope_browse_excluded_from_numeric_degrees": True,
        },
    )

    exported = export_boulder_catalogue_bundle(
        analysis,
        out_dir,
        render_plots=render_plots,
    )
    manifest = {
        "bundle_validation": bundle["reports"],
        "summary": analysis.summary,
        "exported_files": exported,
    }
    (out_dir / "apollo17_run_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="LUNARIS V3.1 Stage 03 Apollo 17 Geospatial Demo")
    parser.add_argument("--profile", default="regional_scan", choices=["quick_scan", "regional_scan", "precision_scan"])
    parser.add_argument("--checkpoint", default=None, help="Optional alternate Stage 02 checkpoint .pt path")
    parser.add_argument("--conf", type=float, default=None, help="Optional detection confidence threshold override")
    parser.add_argument("--device", default="cpu")
    parser.add_argument("--output-dir", default=None)
    parser.add_argument("--no-plots", action="store_true")
    args = parser.parse_args()

    res = run_apollo17_demonstration(
        profile=args.profile,
        checkpoint_path=args.checkpoint,
        conf=args.conf,
        device=args.device,
        output_dir=args.output_dir,
        render_plots=not args.no_plots,
    )
    print(json.dumps(res["summary"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
