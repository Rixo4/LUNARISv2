"""Comprehensive Stage 03E shadow photometry, solar geometry & height tests (Task 15)."""
from __future__ import annotations

import json
import math
import unittest
from pathlib import Path

from ml.utils.env import get_repo_root
from science.geospatial.coordinates import AffineTransform2D
from science.geospatial.registration import register_terrain_layers
from science.geospatial.validation import validate_apollo17_bundle
from science.measurements.boulder import LunarBoulderMeasurementEngine
from science.photometry.height_estimation import estimate_boulder_height
from science.photometry.metadata import inspect_apollo17_illumination_provenance
from science.photometry.pipeline import Stage03EPhotometryPipeline, evaluate_height_aware_mission_screening
from science.photometry.shadow_association import associate_boulders_with_shadows
from science.photometry.shadow_detection import detect_candidate_shadows
from science.photometry.shadow_measurement import measure_associated_shadows
from science.photometry.solar_geometry import (
    SolarGeometryError,
    SolarGeometrySpec,
    east_north_to_pixel_unit,
    incidence_to_elevation_deg,
    lroc_isis_to_geographic_solar_azimuth_deg,
    solar_to_shadow_azimuth_deg,
)
from science.photometry.uncertainty import (
    propagate_height_uncertainty_deterministic,
    propagate_height_uncertainty_monte_carlo,
)
from science.photometry.validation import generate_synthetic_boulder_shadow_scene
from science.hazards.grid import build_metric_analysis_grid
from science.schemas.contracts import Stage02DetectionsInterchange, validate_boulder_catalogue_record
from science.uncertainty.compatibility import MissionRequirements


class Stage03EPhotometryTests(unittest.TestCase):
    def test_01_solar_conversions_invalid_angles_and_mosaic_rejection(self):
        # 1. Incidence-to-elevation & anti-solar azimuth
        self.assertAlmostEqual(incidence_to_elevation_deg(60.0), 30.0, places=8)
        self.assertAlmostEqual(solar_to_shadow_azimuth_deg(110.0), 290.0, places=8)
        self.assertAlmostEqual(lroc_isis_to_geographic_solar_azimuth_deg(257.02, 165.23), 91.79, places=4)

        # 2. Solar-to-image direction transformation accounting for axis flip & 90 deg rotation
        tr_rot90 = AffineTransform2D.from_rotation(origin_x=0.0, origin_y=100.0, pixel_size_x=1.0, pixel_size_y=1.0, rotation_deg=90.0)
        # Geographic East (az=90 -> (1, 0)): rotating north-up +col->+N, +row->+E maps East to +row (0, +1)
        dc, dr = east_north_to_pixel_unit(90.0, tr_rot90)
        self.assertAlmostEqual(dc, 0.0, places=5)
        self.assertAlmostEqual(dr, 1.0, places=5)

        # 3. Invalid solar geometry rejection
        for bad_inc in (0.0, -5.0, 90.0, 95.0, float("nan")):
            with self.assertRaises(SolarGeometryError):
                SolarGeometrySpec.from_incidence_and_azimuth(solar_incidence_deg=bad_inc, solar_azimuth_deg=90.0)
        with self.assertRaises(SolarGeometryError):
            SolarGeometrySpec(
                available=True,
                status="VERIFIED",
                solar_incidence_deg=60.0,
                solar_azimuth_deg=90.0,
                is_multi_acquisition_mosaic=True,
                has_verified_pixel_seam_backplane=False,
            )

    def test_02_synthetic_flat_rotated_nonsquare_and_terrain_corrected_heights(self):
        # Flat terrain: incidence 60 deg (elev 30 deg), East sun, true H=5.0 m
        sc_flat = generate_synthetic_boulder_shadow_scene(
            solar_incidence_deg=60.0, solar_azimuth_deg=90.0, true_height_m=5.0
        )
        g_flat = build_metric_analysis_grid(sc_flat.raster, cell_size_m=0.5)
        det = detect_candidate_shadows(g_flat, sc_flat.raster, solar_geometry=sc_flat.solar_geometry, min_component_area_px=4)
        assoc = associate_boulders_with_shadows(
            sc_flat.boulders, det, solar_geometry=sc_flat.solar_geometry, transform=sc_flat.raster.transform
        )
        self.assertEqual(assoc.associations["syn_b0001"].status, "DIRECTION_CONSISTENT")
        meas = measure_associated_shadows(
            sc_flat.boulders, det, assoc, transform=sc_flat.raster.transform, crs=sc_flat.raster.crs
        )
        est = estimate_boulder_height(meas["syn_b0001"], sc_flat.solar_geometry)
        self.assertEqual(est.height_method, "FLAT_TERRAIN_CONDITIONAL")
        self.assertAlmostEqual(est.height_m, 5.0, delta=0.4)

        # Uphill terrain correction (+1.5 m rise) AND downhill terrain correction (-1.5 m drop)
        for dz, true_h in ((1.5, 6.0), (-1.5, 5.0)):
            sc_slp = generate_synthetic_boulder_shadow_scene(
                solar_incidence_deg=65.0, solar_azimuth_deg=90.0, true_height_m=true_h, slope_dz_at_tip_m=dz
            )
            gs = build_metric_analysis_grid(sc_slp.raster, cell_size_m=0.5)
            d_s = detect_candidate_shadows(gs, sc_slp.raster, solar_geometry=sc_slp.solar_geometry, min_component_area_px=4)
            a_s = associate_boulders_with_shadows(
                sc_slp.boulders, d_s, solar_geometry=sc_slp.solar_geometry, transform=sc_slp.raster.transform
            )
            m_s = measure_associated_shadows(
                sc_slp.boulders, d_s, a_s, transform=sc_slp.raster.transform, crs=sc_slp.raster.crs
            )
            e_s = estimate_boulder_height(
                m_s["syn_b0001"], sc_slp.solar_geometry, dem=sc_slp.dem, registration=sc_slp.registration
            )
            self.assertEqual(e_s.height_method, "TERRAIN_CORRECTED_CONDITIONAL")
            self.assertAlmostEqual(e_s.height_m, true_h, delta=0.5)

        # Rotated + non-square pixel coordinate system
        sc_rn = generate_synthetic_boulder_shadow_scene(
            gsd_x_m=0.4, gsd_y_m=0.8, rotation_deg=25.0, solar_incidence_deg=60.0, solar_azimuth_deg=135.0, true_height_m=4.0
        )
        self.assertIn("MOON", sc_rn.raster.crs.wkt.upper())
        g_rn = build_metric_analysis_grid(sc_rn.raster, cell_size_m=0.5)
        d_rn = detect_candidate_shadows(g_rn, sc_rn.raster, solar_geometry=sc_rn.solar_geometry, min_component_area_px=4)
        a_rn = associate_boulders_with_shadows(
            sc_rn.boulders, d_rn, solar_geometry=sc_rn.solar_geometry, transform=sc_rn.raster.transform
        )
        m_rn = measure_associated_shadows(
            sc_rn.boulders, d_rn, a_rn, transform=sc_rn.raster.transform, crs=sc_rn.raster.crs
        )
        e_rn = estimate_boulder_height(m_rn["syn_b0001"], sc_rn.solar_geometry)
        self.assertAlmostEqual(e_rn.height_m, 4.0, delta=0.6)

    def test_03_clipped_ambiguous_subpixel_height_uncertainty_and_abstention(self):
        # 1. Clipped shadow at image edge -> SHADOW_CLIPPED -> null height
        sc_clip = generate_synthetic_boulder_shadow_scene(
            solar_incidence_deg=78.0, solar_azimuth_deg=90.0, true_height_m=6.0, clip_shadow_at_edge=True
        )
        gc = build_metric_analysis_grid(sc_clip.raster, cell_size_m=0.5)
        dc = detect_candidate_shadows(gc, sc_clip.raster, solar_geometry=sc_clip.solar_geometry, min_component_area_px=4)
        ac = associate_boulders_with_shadows(
            sc_clip.boulders, dc, solar_geometry=sc_clip.solar_geometry, transform=sc_clip.raster.transform
        )
        self.assertEqual(ac.associations["syn_b0001"].status, "SHADOW_CLIPPED")
        mc = measure_associated_shadows(
            sc_clip.boulders, dc, ac, transform=sc_clip.raster.transform, crs=sc_clip.raster.crs
        )
        self.assertFalse(mc["syn_b0001"].valid)
        self.assertIsNone(mc["syn_b0001"].shadow_length_m)

        # 2. Multiple competing dark components -> MULTIPLE_CANDIDATES
        sc_mult = generate_synthetic_boulder_shadow_scene(
            solar_incidence_deg=60.0, solar_azimuth_deg=90.0, true_height_m=3.0, add_secondary_ambiguous_dark=True
        )
        gm = build_metric_analysis_grid(sc_mult.raster, cell_size_m=0.5)
        dm = detect_candidate_shadows(gm, sc_mult.raster, solar_geometry=sc_mult.solar_geometry, min_component_area_px=4)
        am = associate_boulders_with_shadows(
            sc_mult.boulders, dm, solar_geometry=sc_mult.solar_geometry, transform=sc_mult.raster.transform
        )
        self.assertEqual(am.associations["syn_b0001"].status, "MULTIPLE_CANDIDATES")

        # 3. Subpixel/short shadow (< 2 px) rejected
        sc_short = generate_synthetic_boulder_shadow_scene(
            gsd_x_m=1.0, gsd_y_m=1.0, solar_incidence_deg=30.0, solar_azimuth_deg=90.0, true_height_m=1.2
        )
        gs = build_metric_analysis_grid(sc_short.raster, cell_size_m=1.0)
        ds = detect_candidate_shadows(gs, sc_short.raster, solar_geometry=sc_short.solar_geometry, min_component_area_px=1)
        as_ = associate_boulders_with_shadows(
            sc_short.boulders, ds, solar_geometry=sc_short.solar_geometry, transform=sc_short.raster.transform
        )
        ms = measure_associated_shadows(
            sc_short.boulders, ds, as_, transform=sc_short.raster.transform, crs=sc_short.raster.crs, min_valid_shadow_px=2.0
        )
        self.assertFalse(ms["syn_b0001"].valid)

        # 4. Deterministic + seeded MC uncertainty propagation on valid flat scene
        sc_ok = generate_synthetic_boulder_shadow_scene(solar_incidence_deg=60.0, solar_azimuth_deg=90.0, true_height_m=5.0)
        gok = build_metric_analysis_grid(sc_ok.raster, cell_size_m=0.5)
        dok = detect_candidate_shadows(gok, sc_ok.raster, solar_geometry=sc_ok.solar_geometry)
        aok = associate_boulders_with_shadows(sc_ok.boulders, dok, solar_geometry=sc_ok.solar_geometry, transform=sc_ok.raster.transform)
        mok = measure_associated_shadows(sc_ok.boulders, dok, aok, transform=sc_ok.raster.transform, crs=sc_ok.raster.crs)
        eok = estimate_boulder_height(mok["syn_b0001"], sc_ok.solar_geometry)
        unc_det = propagate_height_uncertainty_deterministic(eok, mok["syn_b0001"], sc_ok.solar_geometry)
        self.assertEqual(unc_det.uncertainty_type, "deterministic_sensitivity_NOT_statistical_ci")
        self.assertLess(unc_det.height_lower_m, eok.height_m)
        self.assertGreater(unc_det.height_upper_m, eok.height_m)
        unc_mc = propagate_height_uncertainty_monte_carlo(eok, mok["syn_b0001"], sc_ok.solar_geometry, sigma_shadow_m=0.25, sigma_solar_elev_deg=0.5)
        self.assertEqual(unc_mc.uncertainty_type, "seeded_monte_carlo")

    def test_04_apollo17_missing_solar_preservation_null_heights_and_backward_compatibility(self):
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

        prov = inspect_apollo17_illumination_provenance(reg_dir)
        self.assertFalse(prov.solar_geometry.available)
        self.assertEqual(prov.solar_geometry.status, "SOLAR_GEOMETRY_UNAVAILABLE")

        mission = MissionRequirements(
            mission_id="req_h", display_name="Vertical Clearance Mission", min_hazardous_diameter_m=2.0, max_acceptable_slope_deg=10.0, require_obstacle_height=True, max_allowable_height_m=0.5
        )
        res = Stage03EPhotometryPipeline().run(analysis, provenance=prov, dem=dem, registration=reg, mission=mission)
        self.assertFalse(res.ai_inference_reexecuted)
        self.assertGreater(res.shadow_detection.summary["total_dark_components"], 50)
        self.assertEqual(len(res.enriched_records), 237)

        # Every boulder height stays null, backward-compatible with Stage 03B schema, screening abstains!
        for rec in res.enriched_records:
            self.assertIsNone(rec["height_m"])
            self.assertEqual(rec["height_status"], "UNAVAILABLE")
            self.assertEqual(rec["shadow_association_status"], "SOLAR_GEOMETRY_UNAVAILABLE")
            self.assertEqual(validate_boulder_catalogue_record(rec), [])
        self.assertEqual(res.height_screening_summary["screening_status"], "ABSTAINED_HEIGHT_UNAVAILABLE")


if __name__ == "__main__":
    unittest.main()
