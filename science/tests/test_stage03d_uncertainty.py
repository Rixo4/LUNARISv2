"""Comprehensive Stage 03D quantitative uncertainty, detectability & mission compatibility tests."""
from __future__ import annotations

import hashlib
import json
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np

from ml.utils.env import get_repo_root
from science.geospatial.coordinates import AffineTransform2D
from science.geospatial.crs import build_apollo17_lunar_crs
from science.geospatial.geo_bridge import call_geo_bridge
from science.geospatial.raster import RasterProduct
from science.geospatial.registration import register_terrain_layers
from science.geospatial.validation import validate_apollo17_bundle
from science.hazards.explanations import HAZARD_CLASS_CODES
from science.hazards.grid import build_metric_analysis_grid
from science.hazards.thresholds import HazardThresholdConfig, default_threshold_config
from science.measurements.boulder import BoulderAnalysisResult, LunarBoulderMeasurementEngine
from science.schemas.contracts import BoulderCatalogueRecord, Stage02DetectionsInterchange
from science.uncertainty.compatibility import (
    MissionRequirements,
    general_terrain_screening_mission,
    large_obstacle_lander_mission,
    small_obstacle_rover_mission,
)
from science.uncertainty.confidence import DetectionConfidenceIntelligence
from science.uncertainty.coverage import assess_observation_coverage
from science.uncertainty.detectability import DetectabilityRegistry
from science.uncertainty.measurement import evaluate_boulder_measurement_sensitivity
from science.uncertainty.pipeline import Stage03DUncertaintyPipeline, export_uncertainty_artifacts
from science.uncertainty.visibility import VISIBILITY_CLASS_CODES, VisibilityConfig, assess_visibility_proxy


def _make_synthetic_image_with_dark_patch(
    *,
    width: int = 80,
    height: int = 80,
    gsd_m: float = 0.25,
    with_dark_patch: bool = True,
) -> RasterProduct:
    crs = build_apollo17_lunar_crs(standard_parallel_1_deg=0.0, central_meridian_deg=0.0)
    tr = AffineTransform2D(gsd_m, 0.0, 0.0, 0.0, -gsd_m, float(height * gsd_m))
    rng = np.random.default_rng(7)
    arr = rng.normal(130.0, 12.0, size=(1, height, width)).clip(50, 220).astype(np.uint8)
    if with_dark_patch:
        arr[0, 10:35, 10:35] = 4  # clear dark shadow-suspect patch (`>= 16 px`, DN < 12)
    return RasterProduct(
        path=Path("syn_vis.tif"),
        sha256=hashlib.sha256(arr.tobytes()).hexdigest(),
        tier="tier_a_geotiff",
        georeferenced=True,
        coordinate_system_mode="lunar_georeferenced",
        width=width,
        height=height,
        count=1,
        dtypes=("uint8",),
        data=arr,
        valid_mask=np.ones((height, width), dtype=bool),
        nodata=0.0,
        crs=crs,
        transform=tr,
        gsd_x_m_per_px=gsd_m,
        gsd_y_m_per_px=gsd_m,
        bounds_projected_m=tr.bounds(width, height),
        semantic_role="orthomosaic_imagery",
        numeric_physical_values=True,
    )


def _make_dem(width: int = 20, height: int = 20, gsd_m: float = 1.0, slope_deg: float = 2.0) -> tuple[RasterProduct, Any]:
    from science.geospatial.registration import MultiLayerRegistrationResult

    crs = build_apollo17_lunar_crs(standard_parallel_1_deg=0.0, central_meridian_deg=0.0)
    tr = AffineTransform2D(gsd_m, 0.0, 0.0, 0.0, -gsd_m, float(height * gsd_m))
    dem = RasterProduct(
        path=Path("syn_dem.tif"),
        sha256="d" * 64,
        tier="tier_a_geotiff",
        georeferenced=True,
        coordinate_system_mode="lunar_georeferenced",
        width=width,
        height=height,
        count=1,
        dtypes=("float32",),
        data=np.zeros((1, height, width), dtype=np.float32),
        valid_mask=np.ones((height, width), dtype=bool),
        nodata=-9999.0,
        crs=crs,
        transform=tr,
        gsd_x_m_per_px=gsd_m,
        gsd_y_m_per_px=gsd_m,
        bounds_projected_m=tr.bounds(width, height),
        semantic_role="dem_elevation_m",
        numeric_physical_values=True,
    )
    reg = MultiLayerRegistrationResult(
        alignment_reports={},
        dem_native_gsd_m=gsd_m,
        dem_elevation_native_m=dem.data[0],
        dem_valid_mask_native=dem.valid_mask,
        dem_slope_deg_native=np.full((height, width), slope_deg, dtype=np.float32),
        dem_on_reference_grid_m=None,
        slope_on_reference_grid_deg=None,
        coverage_on_reference_grid=None,
        slope_source_note="synthetic constant",
    )
    return dem, reg


def _make_boulder(
    bid: str,
    *,
    cx_m: float,
    cy_m: float,
    feret_m: float,
    half_px_err_m: float = 0.02,
    conf: float = 0.45,
) -> BoulderCatalogueRecord:
    side = feret_m / math.sqrt(2.0)
    hx = 0.5 * side
    poly = [[cx_m - hx, cy_m - hx], [cx_m + hx, cy_m - hx], [cx_m + hx, cy_m + hx], [cx_m - hx, cy_m + hx]]
    area = side * side
    return BoulderCatalogueRecord(
        boulder_id=bid,
        source_image="syn_vis.tif",
        model_id="test_model",
        checkpoint_sha256="e" * 64,
        profile_id="quick_scan",
        confidence_raw=conf,
        confidence_calibrated=None,
        bbox_px=[0.0, 0.0, 10.0, 10.0],
        polygon_px=[[0.0, 0.0], [10.0, 0.0], [10.0, 10.0], [0.0, 10.0]],
        pixel_centroid=[5.0, 5.0],
        projected_centroid_m=[cx_m, cy_m],
        lunar_lon_lat_deg=[0.0, 0.0],
        crs="IAU_2015:30100",
        gsd_m_per_px=0.25,
        pixel_area=100.0,
        area_m2=area,
        feret_max_px=10.0,
        feret_max_m=feret_m,
        feret_min_px=10.0,
        feret_min_m=side,
        equivalent_diameter_px=10.0,
        equivalent_diameter_m=2.0 * math.sqrt(area / math.pi),
        major_axis_m=side,
        minor_axis_m=side,
        aspect_ratio=1.0,
        perimeter_m=4.0 * side,
        height_m=None,
        dem_elevation_m=None,
        dem_slope_deg=None,
        coverage_valid=True,
        uncertainty_flags=[],
        detectability_note="ok",
        provenance={},
        polygon_projected_m=poly,
        uncertainty={
            "half_pixel_diameter_uncertainty_m": half_px_err_m,
            "below_5px_provisional_floor": False,
        },
    )


def _make_validated_registry(ckpt_sha: str = "f" * 64) -> DetectabilityRegistry:
    reg = DetectabilityRegistry(min_band_samples=30, min_geo_groups=3)
    reg.register_benchmark_entry(
        checkpoint_sha256=ckpt_sha,
        method_name="standard_yolo",
        eval_fingerprint_sha256="fp_test",
        operating_conf=0.25,
        geographic_group_count=4,
        scientifically_optimized=True,
        pixel_bands={
            "1_to_3px": {"gt_count": 0, "tp": 0, "recall": None},
            "gt_3_to_5px": {"gt_count": 100, "tp": 55, "recall": 0.55},
            "gt_5_to_10px": {"gt_count": 200, "tp": 190, "recall": 0.95},
            "gt_10px": {"gt_count": 100, "tp": 96, "recall": 0.96},
        },
        physical_bands={
            "2_to_4m": {"gt_count": 150, "tp": 140, "recall": 0.9333},
            "ge_4m": {"gt_count": 150, "tp": 144, "recall": 0.96},
        },
    )
    return reg


class Stage03DUncertaintyTests(unittest.TestCase):
    def test_01_full_coverage_with_shadow_patch_missing_imagery_and_missing_slope(self):
        raster = _make_synthetic_image_with_dark_patch(with_dark_patch=True)
        grid = build_metric_analysis_grid(raster, cell_size_m=1.0)
        cov = assess_observation_coverage(grid, raster)
        self.assertEqual(cov.valid_raster_fraction, 1.0)  # 100% finite raster coverage

        vis = assess_visibility_proxy(grid, raster)
        self.assertTrue(vis.is_provisional_proxy)
        self.assertGreater(int((vis.visibility_proxy_grid == VISIBILITY_CLASS_CODES["CANDIDATE_SHADOW_OBSCURED"]).sum()), 0)

        # Missing imagery -> imagery_available False
        cov_missing = assess_observation_coverage(grid, None)
        self.assertFalse(cov_missing.imagery_available)
        self.assertEqual(cov_missing.valid_raster_fraction, 0.0)

        # With dark shadow patch + G1 validated detector -> shadow region becomes UNKNOWN (not LOW!) and compatibility is LIMITED
        ckpt = "f" * 64
        reg = _make_validated_registry(ckpt)
        dem, reg_layer = _make_dem(width=20, height=20, gsd_m=1.0, slope_deg=2.0)
        s02 = Stage02DetectionsInterchange(
            source_image="syn_vis.tif",
            model_id="g1_ok",
            checkpoint_path="g1.pt",
            checkpoint_sha256=ckpt,
            profile_id="quick_scan",
            method="standard_yolo",
            gsd_m_per_px=0.25,
            latency_ms=1.0,
            head_max_det=100,
            scientifically_optimized=True,
            g1_status="G1_PASSED",
            detections=(),
        )
        analysis = BoulderAnalysisResult(
            source_raster=raster, stage02=s02, records=(), lunar_feature_collection={}, registration=reg_layer, runtime_sec=0.01
        )
        pipe = Stage03DUncertaintyPipeline(detectability_registry=reg)
        mission = MissionRequirements(
            mission_id="m_ok",
            display_name="Validated Test Mission",
            min_hazardous_diameter_m=2.0,  # 2.0 / 0.25 = 8.0 px -> gt_5_to_10px -> recall 0.95!
            max_acceptable_slope_deg=8.0,
            require_clear_visibility=True,
            min_required_recall=0.90,
            require_g1_validated_detector=True,
        )
        res = pipe.run(analysis, hazard_config=default_threshold_config(), mission=mission, dem=dem)
        self.assertEqual(res.compatibility.overall_status, "LIMITED")
        # Cell (5, 5) sits inside the dark shadow patch (y=10..35 px @ 0.25m = rows 2..8, cols 2..8) -> UNKNOWN + SHADOW_SUSPECTED
        self.assertEqual(int(res.propagation.propagated_hazard_grid[5, 5]), HAZARD_CLASS_CODES["UNKNOWN"])
        self.assertIn("SHADOW_SUSPECTED", res.explain_cell(5, 5)["reason_codes"])

        # Clear interior cell (12, 12) passes completely -> LOW_MAPPED_HAZARD
        self.assertEqual(int(res.propagation.propagated_hazard_grid[12, 12]), HAZARD_CLASS_CODES["LOW_MAPPED_HAZARD"])

        # Missing slope (dem=None) drops clearly observable cells to UNKNOWN with TERRAIN_EVIDENCE_MISSING
        res_nodem = pipe.run(
            BoulderAnalysisResult(source_raster=raster, stage02=s02, records=(), lunar_feature_collection={}, registration=None, runtime_sec=0.01),
            hazard_config=default_threshold_config(),
            mission=mission,
            dem=None,
        )
        self.assertEqual(res_nodem.compatibility.overall_status, "INSUFFICIENT_EVIDENCE")
        self.assertEqual(int(res_nodem.propagation.propagated_hazard_grid[12, 12]), HAZARD_CLASS_CODES["UNKNOWN"])
        self.assertIn("TERRAIN_EVIDENCE_MISSING", res_nodem.explain_cell(12, 12)["reason_codes"])

    def test_02_detectability_empty_bands_invalid_recall_subpixel_and_confidence_mismatch(self):
        root = get_repo_root()
        det_reg = DetectabilityRegistry.from_workspace(repo_root=root)
        exp_c_sha = "373073d0b41b710206278d541d7edc17d552c3fdaf4989c537058fa4ea9ff645"

        # Empty validation band (1-3 px -> 0.9 m at 0.5 m/px = 1.8 px): empirical_recall MUST stay None (no extrapolation!)
        ev_empty = det_reg.evaluate(
            checkpoint_sha256=exp_c_sha,
            profile_id="quick_scan",
            source_gsd_m_per_px=0.5,
            required_diameter_m=0.9,
            min_required_recall=0.90,
        )
        self.assertIsNone(ev_empty.empirical_recall)
        self.assertFalse(ev_empty.empirical_recall_supported)

        # Subpixel 0.3 m obstacle at 0.6 m/px -> 0.50 px -> UNSUPPORTED_RESOLUTION
        ev_sub = det_reg.evaluate(
            checkpoint_sha256=exp_c_sha,
            profile_id="quick_scan",
            source_gsd_m_per_px=0.6,
            required_diameter_m=0.3,
        )
        self.assertFalse(ev_sub.geometry_supported)
        self.assertTrue(any("UNSUPPORTED_RESOLUTION" in r for r in ev_sub.reasons))

        # Invalid recall > 1.0 rejected cleanly
        bad_reg = DetectabilityRegistry()
        bad_reg.register_benchmark_entry(
            checkpoint_sha256="1" * 64,
            method_name="standard_yolo",
            eval_fingerprint_sha256="x",
            operating_conf=0.2,
            geographic_group_count=3,
            scientifically_optimized=True,
            pixel_bands={"gt_5_to_10px": {"gt_count": 50, "tp": 60, "recall": 1.2}},
            physical_bands={},
        )
        with self.assertRaises(ValueError):
            bad_reg.evaluate(checkpoint_sha256="1" * 64, profile_id="quick_scan", source_gsd_m_per_px=0.5, required_diameter_m=3.0)

        # Confidence Intelligence: exact checkpoint + matched profile works, swapped checkpoint or mismatched profile refuses cleanly!
        conf_int = DetectionConfidenceIntelligence.from_workspace(repo_root=root)
        ok_cal = conf_int.calibrate_score(0.45, checkpoint_sha256=exp_c_sha, profile_id="quick_scan", inference_method="standard_yolo")
        self.assertTrue(ok_cal.applicable)
        self.assertGreater(ok_cal.confidence_calibrated, 0.45)  # EXP-C is under-confident

        bad_ckpt = conf_int.calibrate_score(0.45, checkpoint_sha256="deadbeef" * 8, profile_id="quick_scan", inference_method="standard_yolo")
        self.assertFalse(bad_ckpt.applicable)
        self.assertEqual(bad_ckpt.applicability_status, "CHECKPOINT_MISMATCH")
        self.assertIsNone(bad_ckpt.confidence_calibrated)

        bad_prof = conf_int.calibrate_score(0.45, checkpoint_sha256=exp_c_sha, profile_id="regional_scan", inference_method="overlapping_tiled_native")
        self.assertFalse(bad_prof.applicable)
        self.assertEqual(bad_prof.applicability_status, "PROFILE_MISMATCH")
        self.assertIsNone(bad_prof.confidence_calibrated)

    def test_03_measurement_sensitivity_threshold_overlap_and_high_hazard_precedence(self):
        raster = _make_synthetic_image_with_dark_patch(with_dark_patch=True)
        dem, reg_layer = _make_dem(width=20, height=20, gsd_m=1.0, slope_deg=2.0)
        ckpt = "f" * 64
        reg = _make_validated_registry(ckpt)

        # Near-threshold boulder at clearly observable (10.5, 9.5) + HUGE >4m boulder inside shadow (3.5, 16.5)!
        b_near = _make_boulder("near", cx_m=10.5, cy_m=9.5, feret_m=1.90, half_px_err_m=0.20)
        b_huge_in_shadow = _make_boulder("huge_shad", cx_m=3.5, cy_m=16.5, feret_m=5.0, half_px_err_m=0.10)
        sens_near = evaluate_boulder_measurement_sensitivity(b_near, threshold_m=2.0)
        self.assertEqual(sens_near.threshold_state, "INTERSECTS_THRESHOLD_UNCERTAINTY")

        s02 = Stage02DetectionsInterchange(
            source_image="syn_vis.tif",
            model_id="g1_ok",
            checkpoint_path="g1.pt",
            checkpoint_sha256=ckpt,
            profile_id="quick_scan",
            method="standard_yolo",
            gsd_m_per_px=0.25,
            latency_ms=1.0,
            head_max_det=100,
            scientifically_optimized=True,
            g1_status="G1_PASSED",
            detections=(),
        )
        analysis = BoulderAnalysisResult(
            source_raster=raster,
            stage02=s02,
            records=(b_near, b_huge_in_shadow),
            lunar_feature_collection={},
            registration=reg_layer,
            runtime_sec=0.01,
        )
        pipe = Stage03DUncertaintyPipeline(detectability_registry=reg)
        mission = MissionRequirements(
            mission_id="m_ok",
            display_name="Validated Mission",
            min_hazardous_diameter_m=2.0,
            max_acceptable_slope_deg=8.0,
            require_clear_visibility=True,
            min_required_recall=0.90,
            require_g1_validated_detector=True,
        )
        res = pipe.run(analysis, hazard_config=default_threshold_config(), mission=mission, dem=dem)
        # Never fabricates landing risk probability
        self.assertIsNone(res.propagation.landing_risk_probability)
        # Huge boulder inside dark shadow patch MUST STAY HIGH_MAPPED_HAZARD while carrying SHADOW_SUSPECTED!
        self.assertEqual(int(res.propagation.propagated_hazard_grid[3, 3]), HAZARD_CLASS_CODES["HIGH_MAPPED_HAZARD"])
        self.assertIn("SHADOW_SUSPECTED", res.explain_cell(3, 3)["reason_codes"])
        # Near-threshold zone around (10.5, 9.5) is CAUTION with MEASUREMENT_THRESHOLD_OVERLAP, never green LOW!
        self.assertEqual(int(res.propagation.propagated_hazard_grid[10, 10]), HAZARD_CLASS_CODES["CAUTION"])
        self.assertIn("MEASUREMENT_THRESHOLD_OVERLAP", res.explain_cell(10, 10)["reason_codes"])

        # Compatibility becomes SUPPORTED on a completely shadow-free image!
        clear_raster = _make_synthetic_image_with_dark_patch(with_dark_patch=False)
        clear_an = BoulderAnalysisResult(
            source_raster=clear_raster, stage02=s02, records=(), lunar_feature_collection={}, registration=reg_layer, runtime_sec=0.01
        )
        res_clear = pipe.run(clear_an, hazard_config=default_threshold_config(), mission=mission, dem=dem)
        self.assertEqual(res_clear.compatibility.overall_status, "SUPPORTED")

        # Require obstacle height forces UNSUPPORTED + HEIGHT_ESTIMATE_UNAVAILABLE
        mission_h = MissionRequirements(
            mission_id="need_h", display_name="Need Height", min_hazardous_diameter_m=2.0, max_acceptable_slope_deg=8.0, require_obstacle_height=True
        )
        res_h = pipe.run(clear_an, hazard_config=default_threshold_config(), mission=mission_h, dem=dem)
        self.assertEqual(res_h.compatibility.overall_status, "UNSUPPORTED")
        self.assertIn("HEIGHT_ESTIMATE_UNAVAILABLE", res_h.explain_cell(10, 10)["reason_codes"])

    def test_04_cache_invalidation_checkpoint_substitution_and_geotiff_crs_export(self):
        raster = _make_synthetic_image_with_dark_patch(with_dark_patch=True)
        dem, reg_layer = _make_dem(width=20, height=20, gsd_m=1.0, slope_deg=2.0)
        ckpt1 = "1" * 64
        ckpt2 = "2" * 64
        reg = _make_validated_registry(ckpt1)
        reg.register_benchmark_entry(
            checkpoint_sha256=ckpt2,
            method_name="standard_yolo",
            eval_fingerprint_sha256="fp2",
            operating_conf=0.25,
            geographic_group_count=4,
            scientifically_optimized=False,
            pixel_bands={"gt_5_to_10px": {"gt_count": 200, "tp": 100, "recall": 0.50}},
            physical_bands={},
        )
        s02_a = Stage02DetectionsInterchange(
            source_image="syn_vis.tif", model_id="m1", checkpoint_path="1.pt", checkpoint_sha256=ckpt1,
            profile_id="quick_scan", method="standard_yolo", gsd_m_per_px=0.25, latency_ms=1.0,
            head_max_det=100, scientifically_optimized=True, g1_status="G1_PASSED", detections=(),
        )
        s02_b = Stage02DetectionsInterchange(
            source_image="syn_vis.tif", model_id="m2", checkpoint_path="2.pt", checkpoint_sha256=ckpt2,
            profile_id="quick_scan", method="standard_yolo", gsd_m_per_px=0.25, latency_ms=1.0,
            head_max_det=100, scientifically_optimized=False, g1_status="G1_NOT_PASSED_FALLBACK_ACTIVE", detections=(),
        )
        an1 = BoulderAnalysisResult(source_raster=raster, stage02=s02_a, records=(), lunar_feature_collection={}, registration=reg_layer, runtime_sec=0.01)
        an2 = BoulderAnalysisResult(source_raster=raster, stage02=s02_b, records=(), lunar_feature_collection={}, registration=reg_layer, runtime_sec=0.01)

        pipe = Stage03DUncertaintyPipeline(detectability_registry=reg)
        mission_a = general_terrain_screening_mission()
        r1 = pipe.run(an1, hazard_config=default_threshold_config(), mission=mission_a, dem=dem)
        self.assertFalse(r1.uncertainty_cache_hit)

        # Changing mission threshold reuses cached hazard & visibility layers (cache_hit=True, ai_inference_reexecuted=False)
        r2 = pipe.run(an1, hazard_config=default_threshold_config(), mission=large_obstacle_lander_mission(), dem=dem)
        self.assertTrue(r2.uncertainty_cache_hit)
        self.assertFalse(r2.ai_inference_reexecuted)

        # Changing visibility config invalidates visibility cache
        r3 = pipe.run(an1, hazard_config=default_threshold_config(), mission=mission_a, visibility_config=VisibilityConfig(version="v2-alt", dark_quantile=0.20), dem=dem)
        self.assertFalse(r3.uncertainty_cache_hit)

        # Checkpoint substitution updates detectability cleanly
        r_swap = pipe.run(an2, hazard_config=default_threshold_config(), mission=mission_a, dem=dem)
        self.assertFalse(r_swap.detectability.detectability_supported)

        # Verify all 9 GeoTIFF artifacts preserve Moon CRS via .venv-geo
        root = get_repo_root()
        with tempfile.TemporaryDirectory() as tmp:
            manifest = export_uncertainty_artifacts(r1, tmp, render_plots=True, repo_root=root)
            for fname in (
                "observation_coverage.tif",
                "visibility_proxy.tif",
                "visibility_quality.tif",
                "resolution_limit.tif",
                "detectability_status.tif",
                "measurement_quality.tif",
                "terrain_evidence_quality.tif",
                "mission_compatibility.tif",
                "unknown_reason_flags.tif",
                "hazard_classification.tif",
            ):
                p = Path(tmp) / fname
                self.assertTrue(p.exists(), msg=f"Missing {fname}")
                resp = call_geo_bridge("inspect_geotiff", {"path": str(p)}, repo_root=root)
                self.assertTrue(resp.ok, msg=resp.error)
                self.assertIn("MOON", str(resp.result["crs_wkt"]).upper())
            self.assertTrue(Path(manifest["visualizations"]["visibility_detectability_compatibility_png"]).exists())
            self.assertTrue(Path(manifest["visualizations"]["uncertainty_diagnostics_sensitivity_png"]).exists())

    def test_05_apollo17_three_mission_uncertainty_integration(self):
        root = get_repo_root()
        reg_dir = root / "scientific_data" / "sample_regions" / "apollo17"
        bundle = validate_apollo17_bundle(reg_dir, repo_root=root)
        ortho = bundle["products"]["orthomosaic"]
        dem = bundle["products"]["dem"]
        cov = bundle["products"]["coverage"]
        reg = register_terrain_layers(ortho, dem=dem, coverage=cov, color_slope_browse=bundle["products"]["slope"], resample_to_reference_grid=False, repo_root=root)

        cat_path = root / "science" / "reports" / "apollo17_exp_c_regional_v1" / "boulder_catalogue.json"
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
        analysis = LunarBoulderMeasurementEngine(repo_root=root).analyze_raster(ortho, stage02_override=s02, dem=dem, coverage=cov, registration=reg)

        pipe = Stage03DUncertaintyPipeline(repo_root=root)
        res_a = pipe.run(analysis, hazard_config=default_threshold_config(), mission=general_terrain_screening_mission(), dem=dem, coverage=cov)
        res_b = pipe.run(analysis, hazard_config=default_threshold_config(), mission=small_obstacle_rover_mission(), dem=dem, coverage=cov)
        res_c = pipe.run(analysis, hazard_config=default_threshold_config(), mission=large_obstacle_lander_mission(), dem=dem, coverage=cov)

        self.assertEqual(res_b.compatibility.overall_status, "UNSUPPORTED")
        self.assertEqual(res_c.compatibility.overall_status, "INSUFFICIENT_EVIDENCE")
        self.assertEqual(res_a.propagation.area_stats["LOW_MAPPED_HAZARD"]["cell_count"], 0)
        self.assertTrue(res_b.uncertainty_cache_hit)
        self.assertLess(res_b.recalculation_runtime_ms, 5000.0)


if __name__ == "__main__":
    unittest.main()
