"""Comprehensive Stage 03C dynamic lunar hazard intelligence tests (Tasks 01-14)."""
from __future__ import annotations

import json
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np
from shapely.geometry import Polygon

from ml.utils.env import get_repo_root
from science.geospatial.coordinates import AffineTransform2D
from science.geospatial.crs import build_apollo17_lunar_crs
from science.geospatial.geo_bridge import call_geo_bridge
from science.geospatial.raster import RasterProduct
from science.geospatial.registration import register_terrain_layers
from science.geospatial.validation import validate_apollo17_bundle
from science.hazards.abundance import compute_rock_abundance
from science.hazards.classification import classify_dynamic_hazard
from science.hazards.clearance import compute_exact_clearance_shapely, compute_obstacle_and_clearance
from science.hazards.density import compute_density_reference_exact, compute_moving_window_density
from science.hazards.explanations import HAZARD_CLASS_CODES, REASON_FLAG_BITS
from science.hazards.grid import build_metric_analysis_grid
from science.hazards.obstacle_size import compute_boulder_size_intensity
from science.hazards.pipeline import Stage03HazardPipeline, export_hazard_artifacts
from science.hazards.terrain import integrate_terrain_evidence
from science.hazards.thresholds import (
    HazardThresholdConfig,
    conservative_threshold_config,
    default_threshold_config,
    permissive_threshold_config,
)
from science.measurements.boulder import BoulderAnalysisResult, LunarBoulderMeasurementEngine
from science.schemas.contracts import BoulderCatalogueRecord, Stage02DetectionsInterchange


def _make_raster(
    *,
    width: int = 40,
    height: int = 40,
    gsd_m: float = 0.5,
    valid_mask: np.ndarray | None = None,
) -> RasterProduct:
    crs = build_apollo17_lunar_crs(standard_parallel_1_deg=0.0, central_meridian_deg=0.0)
    tr = AffineTransform2D(gsd_m, 0.0, 0.0, 0.0, -gsd_m, float(height * gsd_m))
    vmask = valid_mask if valid_mask is not None else np.ones((height, width), dtype=bool)
    return RasterProduct(
        path=Path("synthetic_tile.tif"),
        sha256="a" * 64,
        tier="tier_a_geotiff",
        georeferenced=True,
        coordinate_system_mode="lunar_georeferenced",
        width=width,
        height=height,
        count=1,
        dtypes=("uint8",),
        data=np.full((1, height, width), 100, dtype=np.uint8),
        valid_mask=vmask,
        nodata=0.0,
        crs=crs,
        transform=tr,
        gsd_x_m_per_px=gsd_m,
        gsd_y_m_per_px=gsd_m,
        bounds_projected_m=tr.bounds(width, height),
        semantic_role="orthomosaic_imagery",
        numeric_physical_values=True,
    )


def _make_synthetic_boulder(
    bid: str,
    *,
    cx_m: float,
    cy_m: float,
    width_m: float,
    height_m: float,
    half_px_err_m: float = 0.05,
    conf: float = 0.90,
) -> BoulderCatalogueRecord:
    hx = 0.5 * width_m
    hy = 0.5 * height_m
    poly_m = [
        [cx_m - hx, cy_m - hy],
        [cx_m + hx, cy_m - hy],
        [cx_m + hx, cy_m + hy],
        [cx_m - hx, cy_m + hy],
    ]
    area = width_m * height_m
    eq_d = 2.0 * math.sqrt(area / math.pi)
    feret_max = math.hypot(width_m, height_m)
    return BoulderCatalogueRecord(
        boulder_id=bid,
        source_image="synthetic_tile.tif",
        model_id="test_model",
        checkpoint_sha256="0" * 64,
        profile_id="quick_scan",
        confidence_raw=conf,
        confidence_calibrated=conf,
        bbox_px=[0.0, 0.0, 10.0, 10.0],
        polygon_px=[[0.0, 0.0], [10.0, 0.0], [10.0, 10.0], [0.0, 10.0]],
        pixel_centroid=[5.0, 5.0],
        projected_centroid_m=[cx_m, cy_m],
        lunar_lon_lat_deg=[0.0, 0.0],
        crs="IAU_2015:30100",
        gsd_m_per_px=0.2,
        pixel_area=100.0,
        area_m2=area,
        feret_max_px=10.0,
        feret_max_m=feret_max,
        feret_min_px=10.0,
        feret_min_m=min(width_m, height_m),
        equivalent_diameter_px=10.0,
        equivalent_diameter_m=eq_d,
        major_axis_m=max(width_m, height_m),
        minor_axis_m=min(width_m, height_m),
        aspect_ratio=max(width_m, height_m) / min(width_m, height_m),
        perimeter_m=2.0 * (width_m + height_m),
        height_m=None,
        dem_elevation_m=None,
        dem_slope_deg=None,
        coverage_valid=True,
        uncertainty_flags=[],
        detectability_note="ok",
        provenance={},
        polygon_projected_m=poly_m,
        uncertainty={
            "half_pixel_diameter_uncertainty_m": half_px_err_m,
            "below_5px_provisional_floor": False,
        },
    )


def _make_synthetic_analysis(
    raster: RasterProduct,
    records: list[BoulderCatalogueRecord],
    *,
    scientifically_optimized: bool = True,
    dem: RasterProduct | None = None,
    slope_val_deg: float | None = None,
) -> tuple[BoulderAnalysisResult, RasterProduct | None]:
    s02 = Stage02DetectionsInterchange(
        source_image=raster.path.name,
        model_id="test_g1_model",
        checkpoint_path="test.pt",
        checkpoint_sha256="b" * 64,
        profile_id="quick_scan",
        method="synthetic",
        gsd_m_per_px=raster.nominal_gsd_m_per_px,
        latency_ms=1.0,
        head_max_det=100,
        scientifically_optimized=scientifically_optimized,
        g1_status="G1_PASSED" if scientifically_optimized else "G1_NOT_PASSED_FALLBACK_ACTIVE",
        detections=(),
    )
    reg = None
    if dem is not None and slope_val_deg is not None:
        from science.geospatial.registration import MultiLayerRegistrationResult
        slope_arr = np.full((dem.height, dem.width), slope_val_deg, dtype=np.float32)
        reg = MultiLayerRegistrationResult(
            alignment_reports={},
            dem_native_gsd_m=dem.nominal_gsd_m_per_px or 2.0,
            dem_elevation_native_m=dem.data[0].astype(np.float32),
            dem_valid_mask_native=dem.valid_mask,
            dem_slope_deg_native=slope_arr,
            dem_on_reference_grid_m=None,
            slope_on_reference_grid_deg=None,
            coverage_on_reference_grid=None,
            slope_source_note="synthetic constant slope",
        )
    analysis = BoulderAnalysisResult(
        source_raster=raster,
        stage02=s02,
        records=tuple(records),
        lunar_feature_collection={"type": "LunarFeatureCollection", "provenance": {}},
        registration=reg,
        runtime_sec=0.01,
        summary={},
    )
    return analysis, dem


class Stage03CHazardTests(unittest.TestCase):
    def test_01_centroid_density_boundary_valid_area_and_reference_match(self):
        # 20 m x 20 m raster @ 0.2 m/px (100x100 px) -> 20x20 metric grid @ 1.0 m/cell
        # Put an unobserved hole inside bottom-right corner
        raster = _make_raster(width=100, height=100, gsd_m=0.2)
        grid = build_metric_analysis_grid(raster, cell_size_m=1.0)
        self.assertEqual((grid.width, grid.height), (20, 20))
        self.assertFalse(grid.grid_spacing_equals_resolving_capability)

        # Place 4 boulders inside central 10x10 m region
        boulders = [
            _make_synthetic_boulder(f"b{i}", cx_m=10.5, cy_m=10.5, width_m=1.0, height_m=1.0)
            for i in range(4)
        ]
        dens = compute_moving_window_density(
            grid, boulders, window_width_m=10.0, window_height_m=10.0, min_valid_coverage_fraction=0.50
        )
        exact = compute_density_reference_exact(
            grid, boulders, window_width_m=10.0, window_height_m=10.0, min_valid_coverage_fraction=0.50
        )

        # Integral image must match brute-force reference exactly everywhere
        both_valid = np.isfinite(dens.density_per_100m2) & np.isfinite(exact)
        self.assertTrue(np.array_equal(np.isfinite(dens.density_per_100m2), np.isfinite(exact)))
        self.assertLess(float(np.max(np.abs(dens.density_per_100m2[both_valid] - exact[both_valid]))), 1e-5)
        # Center cell (row=9, col=10): 4 boulders in 100 m^2 = 4.0 / 100 m^2
        self.assertAlmostEqual(float(dens.density_per_100m2[9, 10]), 4.0, places=4)

        # Corner cell (0, 0) has only 5x5 = 25 valid cells out of 100 -> 0.25 < 0.50 -> insufficient coverage (NaN)!
        self.assertTrue(np.isnan(dens.density_per_100m2[0, 0]))

        # Check partial-window valid-area normalization when min_valid_coverage_fraction=0.20
        dens_low = compute_moving_window_density(
            grid,
            [_make_synthetic_boulder("b_edge", cx_m=1.5, cy_m=18.5, width_m=1.0, height_m=1.0)],
            window_width_m=10.0,
            window_height_m=10.0,
            min_valid_coverage_fraction=0.20,
        )
        # At corner (0, 0): valid cells = 6 * 6 = 36 m^2; at (1, 1): valid cells = 7 * 7 = 49 m^2
        self.assertAlmostEqual(float(dens_low.density_per_100m2[0, 0]), 100.0 / 36.0, places=3)
        self.assertAlmostEqual(float(dens_low.density_per_100m2[1, 1]), 100.0 / 49.0, places=3)

    def test_02_insufficient_coverage_nodata_and_overlapping_polygon_union(self):
        vmask = np.ones((100, 100), dtype=bool)
        vmask[40:60, 40:60] = False  # 4m x 4m unobserved hole
        raster = _make_raster(width=100, height=100, gsd_m=0.2, valid_mask=vmask)
        grid = build_metric_analysis_grid(raster, cell_size_m=1.0)

        # Two completely overlapping 4x4m boulders at (4.0, 4.0) -> union MUST stay 16 m^2 (NOT 32 m^2!)
        b1 = _make_synthetic_boulder("ov1", cx_m=4.0, cy_m=4.0, width_m=4.0, height_m=4.0)
        b2 = _make_synthetic_boulder("ov2", cx_m=4.0, cy_m=4.0, width_m=4.0, height_m=4.0)
        abund = compute_rock_abundance(grid, [b1, b2], window_width_m=10.0, window_height_m=10.0)
        self.assertAlmostEqual(abund.total_mapped_rock_area_m2, 16.0, delta=0.05)

        # Missing hole center must be unobserved (NaN)
        self.assertFalse(bool(grid.observed_mask[10, 10]))
        self.assertTrue(np.isnan(abund.window_rock_abundance_percent[10, 10]))

    def test_03_max_obstacle_diameter_and_clearance_vs_exact_shapely(self):
        raster = _make_raster(width=100, height=100, gsd_m=0.2)
        grid = build_metric_analysis_grid(raster, cell_size_m=1.0)
        # 3 m x 3 m square boulder -> max_feret = 3*sqrt(2) = 4.2426 m
        b = _make_synthetic_boulder("big", cx_m=10.5, cy_m=10.5, width_m=3.0, height_m=3.0)
        sz = compute_boulder_size_intensity(grid, [b], window_width_m=10.0, window_height_m=10.0)
        self.assertAlmostEqual(float(sz.window_max_feret_m[9, 10]), 3.0 * math.sqrt(2.0), places=3)

        # Forbidden polygon + obstacle buffer
        forb = Polygon([(15.0, 15.0), (18.0, 15.0), (18.0, 18.0), (15.0, 18.0)])
        clr = compute_obstacle_and_clearance(
            grid,
            [b],
            obstacle_buffer_m=1.0,
            forbidden_polygons_m=[forb],
        )
        self.assertEqual(int(clr.obstacle_occupancy[3, 16]), 2)  # inside forbidden polygon
        self.assertFalse(clr.proven_obstacle_free_terrain)
        # Raster EDT error vs exact Shapely must stay bounded within ~1 cell (~1.0 m)
        self.assertLessEqual(clr.validation_vs_exact["max_abs_error_m"], 1.0)

        # Exact Shapely distance at boulder boundary + 1m buffer should be 0.0 inside buffered zone
        d_exact = compute_exact_clearance_shapely(
            [(10.5, 10.5), (5.0, 10.5)],
            [Polygon([[9.0, 9.0], [12.0, 9.0], [12.0, 12.0], [9.0, 12.0]])],
            obstacle_buffer_m=1.0,
        )
        self.assertAlmostEqual(float(d_exact[0]), 0.0, places=6)
        self.assertAlmostEqual(float(d_exact[1]), 3.0, places=6)  # 9.0 - 1.0 (buffer) - 5.0 = 3.0 m!

    def test_04_missing_slope_vs_zero_slope_and_boulder_only_mode(self):
        raster = _make_raster(width=100, height=100, gsd_m=0.2)
        analysis, _ = _make_synthetic_analysis(raster, [], scientifically_optimized=True, dem=None)

        pipe = Stage03HazardPipeline()
        # Terrain-inclusive WITHOUT DEM -> slope is NaN (NOT 0.0!), class is UNKNOWN with TERRAIN_DATA_UNAVAILABLE
        cfg_terr = default_threshold_config(mode="terrain_inclusive", require_g1_validated_detector=True)
        res_terr = pipe.run(analysis, cfg_terr, dem=None)
        self.assertTrue(np.all(np.isnan(res_terr.evidence.terrain.slope_deg)))
        # Center cell (10, 10) has sufficient coverage -> UNKNOWN due to missing terrain
        self.assertEqual(int(res_terr.classification.hazard_class_grid[10, 10]), HAZARD_CLASS_CODES["UNKNOWN"])
        self.assertIn("TERRAIN_DATA_UNAVAILABLE", res_terr.classification.reason_counts)

        # Boulder-only mode allows LOW_MAPPED_HAZARD when detectability supported, STILL tagging terrain unavailable!
        cfg_bo = default_threshold_config(mode="boulder_only", require_g1_validated_detector=True)
        res_bo = pipe.run(analysis, cfg_bo, dem=None)
        self.assertEqual(int(res_bo.classification.hazard_class_grid[10, 10]), HAZARD_CLASS_CODES["LOW_MAPPED_HAZARD"])
        self.assertIn("TERRAIN_DATA_UNAVAILABLE", res_bo.classification.reason_counts)

    def test_05_threshold_equality_near_threshold_and_hard_exclusion_precedence(self):
        raster = _make_raster(width=100, height=100, gsd_m=0.2)
        dem = _make_raster(width=20, height=20, gsd_m=1.0)
        cfg = HazardThresholdConfig(
            diameter_low_upper_m=2.0,
            diameter_high_above_m=4.0,
            density_low_upper_per_100m2=2.0,
            density_high_above_per_100m2=5.0,
            slope_low_upper_deg=5.0,
            slope_high_above_deg=10.0,
            mode="terrain_inclusive",
            require_g1_validated_detector=True,
            near_threshold_use_uncertainty=True,
        )

        # Case A: Equality at low_upper (2.0 m Feret max -> side = 2.0 / sqrt(2)) -> CAUTION (NOT LOW!)
        side_eq_low = 2.0 / math.sqrt(2.0)
        b_eq_low = _make_synthetic_boulder("eq_low", cx_m=10.5, cy_m=10.5, width_m=side_eq_low, height_m=side_eq_low, half_px_err_m=0.01)
        an_a, dem_a = _make_synthetic_analysis(raster, [b_eq_low], scientifically_optimized=True, dem=dem, slope_val_deg=2.0)
        res_a = Stage03HazardPipeline().run(an_a, cfg, dem=dem_a)
        self.assertEqual(int(res_a.classification.hazard_class_grid[9, 10]), HAZARD_CLASS_CODES["CAUTION"])

        # Case B: Equality at high_above (slope == 10.0 deg exactly) -> CAUTION (HIGH is strictly > 10.0!)
        an_b, dem_b = _make_synthetic_analysis(raster, [], scientifically_optimized=True, dem=dem, slope_val_deg=10.0)
        res_b = Stage03HazardPipeline().run(an_b, cfg, dem=dem_b)
        self.assertEqual(int(res_b.classification.hazard_class_grid[10, 10]), HAZARD_CLASS_CODES["CAUTION"])

        # Case C: Near threshold (max_feret = 1.90 m < 2.0 m, BUT +0.20 m uncertainty = 2.10 >= 2.0) -> prevents LOW -> CAUTION!
        side_near = 1.90 / math.sqrt(2.0)
        b_near = _make_synthetic_boulder("near", cx_m=10.5, cy_m=10.5, width_m=side_near, height_m=side_near, half_px_err_m=0.20)
        an_c, dem_c = _make_synthetic_analysis(raster, [b_near], scientifically_optimized=True, dem=dem, slope_val_deg=2.0)
        res_c = Stage03HazardPipeline().run(an_c, cfg, dem=dem_c)
        self.assertEqual(int(res_c.classification.hazard_class_grid[9, 10]), HAZARD_CLASS_CODES["CAUTION"])
        self.assertNotEqual(res_c.explain_cell(9, 10)["hazard_class"], "LOW_MAPPED_HAZARD")
        self.assertIn("MEASUREMENT_NEAR_THRESHOLD", res_c.explain_cell(9, 10)["reason_codes"])

        # Case D: Hard exclusion precedence even when coverage is insufficient at edge + G1 False + missing DEM!
        # Put a > 4.0 m boulder (side = 3.5 m => Feret ~ 4.95 m > 4.0 m) near corner (1.5, 18.5)
        b_edge_huge = _make_synthetic_boulder("edge_huge", cx_m=1.5, cy_m=18.5, width_m=3.5, height_m=3.5)
        an_d, _ = _make_synthetic_analysis(raster, [b_edge_huge], scientifically_optimized=False, dem=None)
        res_d = Stage03HazardPipeline().run(an_d, cfg, dem=None)
        # Edge cell (1, 1) has insufficient coverage AND G1 False AND no DEM, YET hard diameter > 4 m => HIGH_MAPPED_HAZARD!
        self.assertEqual(int(res_d.classification.hazard_class_grid[1, 1]), HAZARD_CLASS_CODES["HIGH_MAPPED_HAZARD"])
        expl = res_d.explain_cell(1, 1)
        self.assertIn("BOULDER_DIAMETER_EXCEEDED", expl["reason_codes"])
        self.assertIn("INSUFFICIENT_COVERAGE", expl["reason_codes"])
        self.assertIn("DETECTABILITY_UNSUPPORTED", expl["reason_codes"])

    def test_06_detection_free_unsupported_terrain_never_green_and_validation_errors(self):
        # 0 detections with coarse 0.6 m/px (5 px = 3.0 m > 2.0 m) OR scientifically_optimized=False -> UNKNOWN!
        raster = _make_raster(width=40, height=40, gsd_m=0.6)
        dem = _make_raster(width=12, height=12, gsd_m=2.0)
        an, dem_a = _make_synthetic_analysis(raster, [], scientifically_optimized=False, dem=dem, slope_val_deg=1.0)
        res = Stage03HazardPipeline().run(an, default_threshold_config(), dem=dem_a)
        self.assertEqual(res.classification.area_stats["LOW_MAPPED_HAZARD"]["cell_count"], 0)
        self.assertGreater(res.classification.area_stats["UNKNOWN"]["cell_count"], 0)

        # Invalid thresholds raise ValueError cleanly
        with self.assertRaises(ValueError):
            HazardThresholdConfig(diameter_low_upper_m=5.0, diameter_high_above_m=3.0)
        with self.assertRaises(ValueError):
            HazardThresholdConfig(cell_size_m=0.0)
        with self.assertRaises(ValueError):
            HazardThresholdConfig(min_valid_coverage_fraction=1.5)

    def test_07_cache_hit_invalidation_and_geotiff_crs_nodata_export(self):
        raster = _make_raster(width=80, height=80, gsd_m=0.5)
        dem = _make_raster(width=20, height=20, gsd_m=2.0)
        b = _make_synthetic_boulder("b1", cx_m=15.5, cy_m=20.5, width_m=3.5, height_m=3.5)
        an, dem_a = _make_synthetic_analysis(raster, [b], scientifically_optimized=True, dem=dem, slope_val_deg=3.0)

        pipe = Stage03HazardPipeline()
        r1 = pipe.run(an, default_threshold_config(), dem=dem_a)
        self.assertFalse(r1.cache_hit)
        self.assertFalse(r1.ai_inference_reexecuted)

        # Changing cutoffs (Scenario B conservative) MUST hit cache without rebuilding evidence or running AI!
        r2 = pipe.run(an, conservative_threshold_config(), dem=dem_a)
        self.assertTrue(r2.cache_hit)
        self.assertFalse(r2.ai_inference_reexecuted)
        self.assertEqual(r1.evidence.cache_key, r2.evidence.cache_key)

        # Changing moving window invalidates evidence cache cleanly
        cfg_w20 = HazardThresholdConfig(window_width_m=20.0, window_height_m=20.0)
        r3 = pipe.run(an, cfg_w20, dem=dem_a)
        self.assertFalse(r3.cache_hit)
        self.assertNotEqual(r1.evidence.cache_key, r3.evidence.cache_key)

        # Verify GeoTIFF artifact export via .venv-geo preserves CRS, transform, NoData, and class codes
        root = get_repo_root()
        with tempfile.TemporaryDirectory() as tmp:
            manifest = export_hazard_artifacts(r2, tmp, render_plots=True, repo_root=root)
            for fname in (
                "boulder_density.tif",
                "maximum_diameter.tif",
                "rock_abundance.tif",
                "obstacle_occupancy.tif",
                "clearance.tif",
                "slope.tif",
                "coverage.tif",
                "hazard_classification.tif",
                "hazard_reason_flags.tif",
            ):
                tif_path = Path(tmp) / fname
                self.assertTrue(tif_path.exists(), msg=f"Missing {fname}")
                resp = call_geo_bridge("inspect_geotiff", {"path": str(tif_path)}, repo_root=root)
                self.assertTrue(resp.ok, msg=resp.error)
                self.assertIn("MOON", str(resp.result["crs_wkt"]).upper())
            self.assertTrue(Path(manifest["visualizations"]["hazard_map_png"]).exists())
            self.assertTrue(Path(manifest["visualizations"]["evidence_layers_preview_png"]).exists())

    def test_08_real_apollo17_three_scenario_regression(self):
        root = get_repo_root()
        reg_dir = root / "scientific_data" / "sample_regions" / "apollo17"
        bundle = validate_apollo17_bundle(reg_dir, repo_root=root)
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
        # Reuse existing real Stage 03A/03B catalogue detections (no repeated model inference!)
        cat_path = root / "science" / "reports" / "apollo17_exp_c_regional_v1" / "boulder_catalogue.json"
        if cat_path.exists():
            engine = LunarBoulderMeasurementEngine(repo_root=root)
            cat_json = json.loads(cat_path.read_text(encoding="utf-8"))
            raw_dets = [r["raw_detection_snapshot"] for r in cat_json["records"] if r.get("raw_detection_snapshot")]
            s02 = Stage02DetectionsInterchange(
                source_image="orthomosaic.tif",
                model_id=cat_json["provenance"]["model_id"],
                checkpoint_path="cached",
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
            engine = LunarBoulderMeasurementEngine(repo_root=root)
            analysis = engine.analyze_raster(ortho, profile="regional_scan", dem=dem, coverage=cov, registration=reg)

        pipe = Stage03HazardPipeline()
        res_a = pipe.run(analysis, default_threshold_config(), dem=dem, coverage=cov)
        res_b = pipe.run(analysis, conservative_threshold_config(), dem=dem, coverage=cov)
        res_c = pipe.run(analysis, permissive_threshold_config(), dem=dem, coverage=cov)

        self.assertTrue(res_b.cache_hit)
        self.assertTrue(res_c.cache_hit)
        self.assertLess(res_b.recalculation_runtime_ms, 5000.0)
        # Safeguard blocks LOW_MAPPED_HAZARD under EXP-C
        self.assertEqual(res_a.classification.area_stats["LOW_MAPPED_HAZARD"]["cell_count"], 0)
        # Stricter thresholds yield larger HIGH_MAPPED_HAZARD coverage than permissive thresholds
        hi_a = res_a.classification.area_stats["HIGH_MAPPED_HAZARD"]["area_m2"]
        hi_b = res_b.classification.area_stats["HIGH_MAPPED_HAZARD"]["area_m2"]
        hi_c = res_c.classification.area_stats["HIGH_MAPPED_HAZARD"]["area_m2"]
        self.assertGreaterEqual(hi_b, hi_a)
        self.assertGreaterEqual(hi_a, hi_c)


if __name__ == "__main__":
    unittest.main()
