"""Comprehensive Stage 03A & 03B geospatial and physical measurement tests."""
from __future__ import annotations

import copy
import math
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from ml.inference.engine import LunarBoulderDetector
from ml.utils.env import get_repo_root
from science.geospatial.coordinates import (
    AffineTransform2D,
    fit_affine_from_gcps,
    pixel_to_lonlat,
    verify_coordinate_roundtrip,
)
from science.geospatial.crs import (
    EarthCRSRejectedError,
    LunarEquirectangularProjection,
    LunarLocalAEQD,
    LunarPolarStereographicProjection,
    build_apollo17_lunar_crs,
    lunar_geodesic_distance_m,
    parse_lunar_crs_wkt,
    unwrap_antimeridian_ring,
    LunarCRSDefinition,
)
from science.geospatial.geo_bridge import call_geo_bridge
from science.geospatial.raster import (
    RasterProduct,
    UnsupportedRawPlanetaryProductError,
    load_raster_product,
)
from science.geospatial.registration import (
    compute_dem_slope_deg,
    register_terrain_layers,
    resample_raster_to_reference,
    sample_layers_at_points,
    verify_cross_layer_alignment,
)
from science.geospatial.validation import validate_apollo17_bundle, validate_raster_product
from science.measurements.boulder import LunarBoulderMeasurementEngine
from science.measurements.catalogue import export_boulder_catalogue_bundle
from science.measurements.geometry import compute_feret_diameters, compute_polygon_measurements
from science.schemas.contracts import (
    Stage02DetectionsInterchange,
    validate_boulder_catalogue_record,
    validate_lunar_feature_collection,
)


def _make_synthetic_georef_raster(
    *,
    width: int = 200,
    height: int = 200,
    transform: AffineTransform2D | None = None,
    crs: LunarCRSDefinition | None = None,
) -> RasterProduct:
    crs = crs or build_apollo17_lunar_crs(standard_parallel_1_deg=0.0, central_meridian_deg=180.0)
    transform = transform or AffineTransform2D(0.5, 0.0, -4000000.0, 0.0, -0.5, 500000.0)
    arr = np.full((1, height, width), 80, dtype=np.uint8)
    return RasterProduct(
        path=Path("synthetic_ortho.tif"),
        sha256="0" * 64,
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
        transform=transform,
        gsd_x_m_per_px=transform.pixel_size_x,
        gsd_y_m_per_px=transform.pixel_size_y,
        bounds_projected_m=transform.bounds(width, height),
        semantic_role="orthomosaic_imagery",
        numeric_physical_values=True,
    )


class Stage03GeospatialTests(unittest.TestCase):
    def test_01_apollo17_real_metadata_crs_and_pyproj_parity(self):
        root = get_repo_root()
        reg_dir = root / "scientific_data" / "sample_regions" / "apollo17"
        bundle = validate_apollo17_bundle(reg_dir, repo_root=root)
        self.assertTrue(bundle["valid"])

        ortho = bundle["products"]["orthomosaic"]
        dem = bundle["products"]["dem"]
        slope = bundle["products"]["slope"]
        cov = bundle["products"]["coverage"]

        self.assertEqual((ortho.width, ortho.height), (840, 840))
        self.assertAlmostEqual(ortho.gsd_x_m_per_px, 0.6, places=6)
        self.assertEqual((dem.width, dem.height), (252, 252))
        self.assertAlmostEqual(dem.gsd_x_m_per_px, 2.0, places=6)
        self.assertEqual(ortho.crs.standard_parallel_1_deg, 20.0)
        self.assertEqual(ortho.crs.central_meridian_deg, 180.0)
        self.assertEqual(slope.semantic_role, "color_slope_visualization")
        self.assertFalse(slope.numeric_physical_values)

        # Verify pure-Python Equirectangular CRS matches authoritative pyproj in .venv-geo
        lon, lat = pixel_to_lonlat(ortho.transform, ortho.crs, 420.5, 420.5, offset="corner")
        xm, ym = ortho.transform.forward(420.5, 420.5, offset="corner")
        resp = call_geo_bridge(
            "pyproj_transform_points",
            {"src_crs": ortho.crs.wkt, "dst_crs": "IAU_2015:30100" if False else ortho.crs.to_proj4().replace("+proj=eqc", "+proj=longlat").split("+lat_ts")[0] + "+R=1737400 +no_defs", "points": [[xm, ym]]},
            repo_root=root,
        )
        self.assertTrue(resp.ok, msg=resp.error)
        py_lon, py_lat = resp.result["points"][0]
        self.assertAlmostEqual(lon, py_lon, places=8)
        self.assertAlmostEqual(lat, py_lat, places=8)

        # Cross-layer registration & real slope derivation
        reg = register_terrain_layers(
            ortho,
            dem=dem,
            coverage=cov,
            color_slope_browse=slope,
            resample_to_reference_grid=True,
            repo_root=root,
        )
        self.assertTrue(reg.alignment_reports["dem"].aligned_within_tol)
        self.assertFalse(reg.terrain_supports_boulder_height)
        self.assertFalse(reg.upsampling_adds_terrain_resolution)
        self.assertGreater(float(np.nanmax(reg.dem_slope_deg_native)), 0.5)

    def test_02_coordinate_roundtrip_and_earth_crs_rejection(self):
        crs_a17 = build_apollo17_lunar_crs(standard_parallel_1_deg=20.0, central_meridian_deg=180.0)
        tr = AffineTransform2D(0.6, 0.0, -4252458.0, 0.0, -0.6, 612504.0)
        rep = verify_coordinate_roundtrip(tr, crs_a17, 840, 840)
        self.assertTrue(rep.passed)
        self.assertLess(rep.max_pixel_error_px, 1e-8)
        self.assertLess(rep.max_projected_error_m, 1e-6)

        for earth_crs in ("EPSG:4326", "EPSG:3857", "WGS 84", "EPSG:32615"):
            with self.assertRaises(EarthCRSRejectedError):
                parse_lunar_crs_wkt(earth_crs)

    def test_03_rotated_affine_and_nonsquare_pixels(self):
        crs_eq = build_apollo17_lunar_crs(standard_parallel_1_deg=0.0, central_meridian_deg=0.0)
        # 30 deg rotation, non-square pixels (0.5 m x 1.0 m)
        tr = AffineTransform2D.from_rotation(
            origin_x=-100.0,
            origin_y=100.0,
            pixel_size_x=0.5,
            pixel_size_y=1.0,
            rotation_deg=30.0,
        )
        rep = verify_coordinate_roundtrip(tr, crs_eq, 100, 100)
        self.assertTrue(rep.passed)

        # 20 px x 10 px rectangle near equator (0 deg lat, 0 deg lon) -> 10 m x 10 m square on Moon!
        rect_px = [[20.0, 20.0], [40.0, 20.0], [40.0, 30.0], [20.0, 30.0]]
        meas = compute_polygon_measurements(
            rect_px,
            image_width=100,
            image_height=100,
            transform=tr,
            crs=crs_eq,
        )
        self.assertAlmostEqual(meas.pixel_area, 200.0, places=3)
        self.assertAlmostEqual(meas.area_m2, 100.0, delta=0.1)
        self.assertAlmostEqual(meas.feret_min_m, 10.0, delta=0.02)
        self.assertAlmostEqual(meas.feret_max_m, math.hypot(10.0, 10.0), delta=0.02)
        self.assertAlmostEqual(meas.aspect_ratio, 1.0, delta=0.01)

    def test_04_polar_stereographic_and_antimeridian_handling(self):
        polar_crs = LunarCRSDefinition(
            crs_id="IAU_2015:30100",
            projection="polar_stereographic",
            standard_parallel_1_deg=-90.0,
            central_meridian_deg=0.0,
            latitude_of_origin_deg=-90.0,
        )
        proj = LunarPolarStereographicProjection(polar_crs)
        x, y = proj.lonlat_to_xy(45.0, -89.5)
        lon2, lat2 = proj.xy_to_lonlat(x, y)
        self.assertAlmostEqual(lon2, 45.0, places=7)
        self.assertAlmostEqual(lat2, -89.5, places=7)

        # Antimeridian ring should unwrap smoothly without a 359.9 deg jump
        ring = unwrap_antimeridian_ring([(179.95, 0.0), (-179.95, 0.0), (-179.95, 0.1), (179.95, 0.1)])
        lons = [p[0] for p in ring]
        self.assertLess(max(lons) - min(lons), 1.0)

        # Geodesic across antimeridian ~ 0.1 deg * R * pi/180 ~ 3032 m (NOT 10,910 km)
        dist = lunar_geodesic_distance_m(0.0, 179.95, 0.0, -179.95)
        self.assertAlmostEqual(dist, math.radians(0.1) * 1_737_400.0, delta=1.0)

        # Local AEQD circle near South Pole (-89 deg) yields exact surface area pi*r^2
        aeqd = LunarLocalAEQD(center_lon_deg=10.0, center_lat_deg=-89.0)
        angles = np.linspace(0, 2 * math.pi, 180, endpoint=False)
        radius_m = 25.0
        ll = [aeqd.xy_to_lonlat(radius_m * math.cos(a), radius_m * math.sin(a)) for a in angles]
        pts_back = [aeqd.lonlat_to_xy(lon, lat) for lon, lat in ll]
        f_min, f_max = compute_feret_diameters(pts_back)
        self.assertAlmostEqual(f_min, 50.0, delta=0.05)
        self.assertAlmostEqual(f_max, 50.0, delta=0.05)

    def test_05_known_geometry_self_intersection_and_boundary_clipping(self):
        # Self-intersecting bowtie polygon on edge of image -> repaired + boundary clipped
        bowtie = [[0.0, 5.0], [10.0, 15.0], [10.0, 5.0], [0.0, 15.0]]
        crs = build_apollo17_lunar_crs(standard_parallel_1_deg=0.0, central_meridian_deg=0.0)
        tr = AffineTransform2D(1.0, 0.0, 0.0, 0.0, -1.0, 100.0)
        meas = compute_polygon_measurements(
            bowtie,
            image_width=100,
            image_height=100,
            transform=tr,
            crs=crs,
        )
        self.assertFalse(meas.geometry_valid_raw)
        self.assertTrue(meas.geometry_repaired)
        self.assertTrue(meas.boundary_clipped)
        self.assertGreater(meas.area_m2, 0.0)

    def test_06_tier_a_b_c_and_missing_corrupt_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            td = Path(tmp)
            # Tier C raw PDS fails cleanly with actionable ISIS3/SPICE guidance
            raw_img = td / "M111111111LE.IMG"
            raw_img.write_bytes(b"PDS_VERSION_ID = PDS3")
            with self.assertRaises(UnsupportedRawPlanetaryProductError) as ctx:
                load_raster_product(raw_img)
            self.assertIn("lronac2isis", str(ctx.exception))
            self.assertIn("spiceinit", str(ctx.exception))

            # Tier B PNG without georeferencing -> image_local, never fake lon/lat
            png = td / "sample.png"
            Image.fromarray(np.full((64, 64, 3), 120, dtype=np.uint8)).save(png)
            prod_no_gsd = load_raster_product(png)
            self.assertEqual(prod_no_gsd.coordinate_system_mode, "image_local")
            self.assertFalse(prod_no_gsd.georeferenced)
            self.assertIsNone(prod_no_gsd.nominal_gsd_m_per_px)

            # Tier B PNG with collinear GCPs fails explicitly
            with self.assertRaises(ValueError):
                fit_affine_from_gcps([
                    {"col": 0, "row": 0, "x": 0, "y": 0},
                    {"col": 10, "row": 10, "x": 10, "y": -10},
                    {"col": 20, "row": 20, "x": 20, "y": -20},
                ])

            # Tier B PNG with 3 non-collinear GCPs + Lunar CRS -> georeferenced with RMSE
            prod_gcp = load_raster_product(
                png,
                control_points=[
                    {"col": 0, "row": 0, "x": 100.0, "y": 200.0},
                    {"col": 64, "row": 0, "x": 132.0, "y": 200.0},
                    {"col": 0, "row": 64, "x": 100.0, "y": 168.0},
                ],
                crs_wkt_or_id="IAU_2015:30100",
            )
            self.assertTrue(prod_gcp.georeferenced)
            self.assertAlmostEqual(prod_gcp.gcp_rmse_m, 0.0, places=8)
            self.assertAlmostEqual(prod_gcp.gsd_x_m_per_px, 0.5, places=6)

            # Zero/negative GSD fails cleanly
            with self.assertRaises(ValueError):
                load_raster_product(png, assumed_gsd_m_per_px=0.0)

            # Corrupt image rejected
            bad_png = td / "corrupt.png"
            bad_png.write_bytes(b"not a real png file")
            with self.assertRaises(ValueError):
                load_raster_product(bad_png)

    def test_07_dem_nodata_propagation_and_discrete_mask_guard(self):
        # Verify DEM slope masks NoData borders cleanly without spike artifacts
        dem = np.tile(np.linspace(0.0, 10.0, 10, dtype=np.float32), (10, 1))
        valid = np.ones_like(dem, dtype=bool)
        valid[4:6, 4:6] = False
        dem[4:6, 4:6] = -3.4028226550889045e38
        slope = compute_dem_slope_deg(dem, valid, gsd_x_m=2.0, gsd_y_m=2.0)
        self.assertTrue(np.isnan(slope[4, 4]))
        self.assertTrue(np.isnan(slope[3, 4]))  # neighbor stencil touches NoData -> NaN!
        self.assertTrue(np.isfinite(slope[1, 1]))

        # Discrete mask resampling rejects bilinear/cubic
        root = get_repo_root()
        cov_path = root / "scientific_data" / "sample_regions" / "apollo17" / "masks" / "coverage.tif"
        ortho_path = root / "scientific_data" / "sample_regions" / "apollo17" / "imagery" / "orthomosaic.tif"
        ortho = load_raster_product(ortho_path, repo_root=root, expected_role="orthomosaic")
        cov = load_raster_product(cov_path, repo_root=root, expected_role="coverage")
        with self.assertRaises(ValueError):
            resample_raster_to_reference(cov, ortho, resampling="bilinear", repo_root=root)

        # Non-overlapping raster fails cross-layer alignment
        other = _make_synthetic_georef_raster(
            transform=AffineTransform2D(0.6, 0.0, 1000.0, 0.0, -0.6, 1000.0),
            crs=ortho.crs,
        )
        rep = verify_cross_layer_alignment(ortho, other)
        self.assertFalse(rep.overlaps)
        self.assertFalse(rep.aligned_within_tol)

    def test_08_checkpoint_agnostic_fusion_immutability_and_catalogue_export(self):
        ortho = _make_synthetic_georef_raster()
        # Synthetic detections: 1 valid large boulder (>5 px), 1 sub-5 px edge boulder
        raw_dets = [
            {
                "bbox": [40.0, 40.0, 60.0, 50.0],
                "confidence": 0.87,
                "detection_confidence_raw": 0.87,
                "class_id": 0,
                "polygon": [[40.0, 40.0], [60.0, 40.0], [60.0, 50.0], [40.0, 50.0]],
                "bbox_max_dim_px": 20.0,
            },
            {
                "bbox": [0.0, 2.0, 3.0, 5.0],
                "confidence": 0.42,
                "detection_confidence_raw": 0.42,
                "class_id": 0,
                "polygon": [[0.0, 2.0], [3.0, 2.0], [3.0, 5.0], [0.0, 5.0]],
                "bbox_max_dim_px": 3.0,
            },
        ]
        raw_copy = copy.deepcopy(raw_dets)
        s02 = Stage02DetectionsInterchange(
            source_image="synthetic_ortho.tif",
            model_id="alt_checkpoint_e01_yolo11s_seg",
            checkpoint_path="alt/best.pt",
            checkpoint_sha256="abc123",
            profile_id="regional_scan",
            method="tiled_overlap",
            gsd_m_per_px=0.5,
            latency_ms=12.3,
            head_max_det=1000,
            scientifically_optimized=False,
            g1_status="G1_NOT_PASSED_FALLBACK_ACTIVE",
            detections=tuple(raw_dets),
        )
        engine = LunarBoulderMeasurementEngine()
        res = engine.analyze_raster(ortho, stage02_override=s02)

        # Raw Stage 02 detections untouched
        self.assertEqual(raw_dets, raw_copy)
        self.assertEqual(len(res.records), 2)
        r0, r1 = res.records[0], res.records[1]
        self.assertIsNone(r0.height_m)
        self.assertIsNone(r0.dem_elevation_m)
        self.assertIn("BELOW_5PX_PROVISIONAL_DETECTABILITY_FLOOR", r1.uncertainty_flags)
        self.assertIn("CLIPPED_BY_IMAGE_BOUNDARY", r1.uncertainty_flags)
        self.assertEqual(validate_boulder_catalogue_record(r0.to_dict()), [])
        self.assertEqual(validate_lunar_feature_collection(res.lunar_feature_collection), [])

        with tempfile.TemporaryDirectory() as tmp:
            out = export_boulder_catalogue_bundle(res, tmp, render_plots=True)
            for k in ("boulder_catalogue_json", "boulder_catalogue_csv", "lunar_feature_collection", "metadata_and_quality_report_json"):
                self.assertTrue(Path(out[k]).exists())
            for png_k in ("overlay_png", "georeferenced_map_png", "distributions_png"):
                self.assertTrue(Path(out["visualizations"][png_k]).exists())

    def test_09_real_detector_missing_gsd_tier_b_honesty(self):
        root = get_repo_root()
        with tempfile.TemporaryDirectory() as tmp:
            png = Path(tmp) / "unreferenced_moon_crop.png"
            Image.fromarray(np.full((128, 128, 3), 90, dtype=np.uint8)).save(png)
            prod = load_raster_product(png)
            det = LunarBoulderDetector(repo_root=root, device="cpu")
            engine = LunarBoulderMeasurementEngine(detector=det, repo_root=root)
            res = engine.analyze_raster(prod, profile="quick_scan")
            self.assertEqual(res.lunar_feature_collection["coordinate_system_mode"], "image_local")
            self.assertIsNone(res.summary["survey_area_m2"])
            for rec in res.records:
                self.assertIsNone(rec.lunar_lon_lat_deg)
                self.assertIsNone(rec.area_m2)
                self.assertIsNone(rec.height_m)


if __name__ == "__main__":
    unittest.main()
