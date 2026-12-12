"""Analytical synthetic shadow scenes for photometric & terrain-correction validation (Task 13)."""
from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from science.geospatial.coordinates import AffineTransform2D
from science.geospatial.crs import build_apollo17_lunar_crs
from science.geospatial.raster import RasterProduct
from science.geospatial.registration import MultiLayerRegistrationResult
from science.photometry.height_estimation import estimate_boulder_height
from science.photometry.shadow_association import associate_boulders_with_shadows
from science.photometry.shadow_detection import detect_candidate_shadows
from science.photometry.shadow_measurement import measure_associated_shadows
from science.photometry.solar_geometry import SolarGeometrySpec, east_north_to_pixel_unit
from science.photometry.uncertainty import propagate_height_uncertainty_deterministic
from science.hazards.grid import build_metric_analysis_grid
from science.schemas.contracts import BoulderCatalogueRecord


@dataclass(frozen=True)
class SyntheticShadowScene:
    """Self-contained analytically known boulder + shadow + DEM test scene."""

    raster: RasterProduct
    boulders: tuple[BoulderCatalogueRecord, ...]
    solar_geometry: SolarGeometrySpec
    dem: RasterProduct | None
    registration: MultiLayerRegistrationResult | None
    expected_heights_m: dict[str, float]
    expected_shadow_lengths_m: dict[str, float]


def generate_synthetic_boulder_shadow_scene(
    *,
    width: int = 160,
    height: int = 160,
    gsd_x_m: float = 0.5,
    gsd_y_m: float = 0.5,
    rotation_deg: float = 0.0,
    solar_incidence_deg: float = 60.0,
    solar_azimuth_deg: float = 90.0,
    true_height_m: float = 5.0,
    boulder_radius_m: float = 2.0,
    slope_dz_at_tip_m: float = 0.0,
    clip_shadow_at_edge: bool = False,
    add_secondary_ambiguous_dark: bool = False,
) -> SyntheticShadowScene:
    """Synthesize a crisp boulder circle casting an exact geometric shadow under arbitrary affine/solar geometry."""
    crs = build_apollo17_lunar_crs(standard_parallel_1_deg=0.0, central_meridian_deg=0.0)
    tr = AffineTransform2D.from_rotation(
        origin_x=0.0,
        origin_y=float(height * gsd_y_m),
        pixel_size_x=gsd_x_m,
        pixel_size_y=gsd_y_m,
        rotation_deg=rotation_deg,
    )
    solar = SolarGeometrySpec.from_incidence_and_azimuth(
        solar_incidence_deg=solar_incidence_deg,
        solar_azimuth_deg=solar_azimuth_deg,
        solar_incidence_uncertainty_deg=0.5,
        source_product_id="SYNTHETIC_NAC_FRAME",
        acquisition_timestamp_utc="2026-01-01T00:00:00Z",
    )
    elev_rad = math.radians(solar.solar_elevation_deg)
    # Effective height above local ground at shadow endpoint determines horizontal shadow extent L:
    # H = L * tan(e) + slope_dz => L = max(0.5, (H - slope_dz) / tan(e))
    eff_drop_m = max(0.5, true_height_m - slope_dz_at_tip_m)
    true_shadow_m = eff_drop_m / math.tan(elev_rad)

    ux_px, uy_px = east_north_to_pixel_unit(solar.shadow_azimuth_deg, tr)
    bx, by = (10.0, float(height) / 2.0) if clip_shadow_at_edge else (float(width) / 2.0, float(height) / 2.0)

    # Render bright regolith background (DN=140), boulder top (DN=185), dark shadow (DN=8)
    img = np.full((1, height, width), 140, dtype=np.uint8)

    b_center_xm, b_center_ym = tr.forward(bx, by, offset="corner")
    shad_az = solar.shadow_azimuth_deg
    shad_rad = math.radians(shad_az)
    ex_u, ny_u = math.sin(shad_rad), math.cos(shad_rad)

    # Rasterize boulder circle of radius `boulder_radius_m` and shadow corridor in metric coords!
    yy, xx = np.mgrid[0:height, 0:width]
    cx_m = tr.a * (xx + 0.5) + tr.b * (yy + 0.5) + tr.c
    cy_m = tr.d * (xx + 0.5) + tr.e * (yy + 0.5) + tr.f
    rx = cx_m - b_center_xm
    ry = cy_m - b_center_ym

    boulder_mask = (rx * rx + ry * ry) <= (boulder_radius_m ** 2)
    # Shadow starts downstream from boulder outer circle along (ex_u, ny_u) for distance `true_shadow_m`
    s_proj = rx * ex_u + ry * ny_u
    perp_proj = abs(-ny_u * rx + ex_u * ry)
    half_w = boulder_radius_m * 0.85
    shadow_mask = (~boulder_mask) & (perp_proj <= half_w) & (s_proj >= 0.0) & (s_proj <= boulder_radius_m + true_shadow_m)

    img[0, shadow_mask] = 8
    if add_secondary_ambiguous_dark:
        # Place a competing detached dark blob inside the anti-solar cone (`>= 3 px` lateral gap so morphology keeps separate)
        s_sec = (~boulder_mask) & (s_proj >= boulder_radius_m + 2.5 * gsd_x_m) & (s_proj <= boulder_radius_m + 1.15 * true_shadow_m) & (rx * (-ny_u) + ry * ex_u >= half_w + 2.5 * gsd_x_m) & (rx * (-ny_u) + ry * ex_u <= half_w + 6.5 * gsd_x_m)
        img[0, s_sec] = 8
    img[0, boulder_mask] = 185

    raster = RasterProduct(
        path=Path("synthetic_photometry.tif"),
        sha256=hashlib.sha256(img.tobytes()).hexdigest(),
        tier="tier_a_geotiff",
        georeferenced=True,
        coordinate_system_mode="lunar_georeferenced",
        width=width,
        height=height,
        count=1,
        dtypes=("uint8",),
        data=img,
        valid_mask=np.ones((height, width), dtype=bool),
        nodata=0.0,
        crs=crs,
        transform=tr,
        gsd_x_m_per_px=tr.pixel_size_x,
        gsd_y_m_per_px=tr.pixel_size_y,
        bounds_projected_m=tr.bounds(width, height),
        semantic_role="orthomosaic_imagery",
        numeric_physical_values=True,
    )

    # Polygonal ring of boulder in pixel coordinates
    angles = np.linspace(0, 2 * math.pi, 32, endpoint=False)
    det = tr.determinant
    poly_px: list[list[float]] = []
    poly_proj: list[list[float]] = []
    for ang in angles:
        xm = b_center_xm + boulder_radius_m * math.cos(ang)
        ym = b_center_ym + boulder_radius_m * math.sin(ang)
        dx = xm - tr.c
        dy = ym - tr.f
        col = (tr.e * dx - tr.b * dy) / det
        row = (-tr.d * dx + tr.a * dy) / det
        poly_px.append([col, row])
        poly_proj.append([xm, ym])

    boulder_rec = BoulderCatalogueRecord(
        boulder_id="syn_b0001",
        source_image="synthetic_photometry.tif",
        model_id="synthetic_gt",
        checkpoint_sha256="0" * 64,
        profile_id="synthetic",
        confidence_raw=1.0,
        confidence_calibrated=1.0,
        bbox_px=[min(p[0] for p in poly_px), min(p[1] for p in poly_px), max(p[0] for p in poly_px), max(p[1] for p in poly_px)],
        polygon_px=poly_px,
        pixel_centroid=[bx, by],
        projected_centroid_m=[b_center_xm, b_center_ym],
        lunar_lon_lat_deg=[0.0, 0.0],
        crs="IAU_2015:30100",
        gsd_m_per_px=0.5 * (tr.pixel_size_x + tr.pixel_size_y),
        pixel_area=float(boulder_mask.sum()),
        area_m2=math.pi * (boulder_radius_m ** 2),
        feret_max_px=(2.0 * boulder_radius_m) / min(tr.pixel_size_x, tr.pixel_size_y),
        feret_max_m=2.0 * boulder_radius_m,
        feret_min_px=(2.0 * boulder_radius_m) / max(tr.pixel_size_x, tr.pixel_size_y),
        feret_min_m=2.0 * boulder_radius_m,
        equivalent_diameter_px=10.0,
        equivalent_diameter_m=2.0 * boulder_radius_m,
        major_axis_m=2.0 * boulder_radius_m,
        minor_axis_m=2.0 * boulder_radius_m,
        aspect_ratio=1.0,
        perimeter_m=2.0 * math.pi * boulder_radius_m,
        height_m=None,
        dem_elevation_m=None,
        dem_slope_deg=None,
        coverage_valid=True,
        uncertainty_flags=[],
        detectability_note="synthetic",
        provenance={},
        polygon_projected_m=poly_proj,
    )

    dem_prod = None
    reg_res = None
    if abs(slope_dz_at_tip_m) > 1e-9:
        # Linear planar slope z(s) = s_along * (slope_dz_at_tip_m / true_shadow_m) starting at boulder exit edge
        dem_arr = ((rx * ex_u + ry * ny_u - boulder_radius_m) * (slope_dz_at_tip_m / max(1e-6, true_shadow_m))).astype(np.float32)
        dem_prod = RasterProduct(
            path=Path("synthetic_dem.tif"),
            sha256=hashlib.sha256(dem_arr.tobytes()).hexdigest(),
            tier="tier_a_geotiff",
            georeferenced=True,
            coordinate_system_mode="lunar_georeferenced",
            width=width,
            height=height,
            count=1,
            dtypes=("float32",),
            data=dem_arr[np.newaxis, :, :],
            valid_mask=np.ones((height, width), dtype=bool),
            nodata=-9999.0,
            crs=crs,
            transform=tr,
            gsd_x_m_per_px=tr.pixel_size_x,
            gsd_y_m_per_px=tr.pixel_size_y,
            bounds_projected_m=tr.bounds(width, height),
            semantic_role="dem_elevation_m",
            numeric_physical_values=True,
        )
        slope_deg = math.degrees(math.atan(abs(slope_dz_at_tip_m / max(1e-6, true_shadow_m))))
        reg_res = MultiLayerRegistrationResult(
            alignment_reports={},
            dem_native_gsd_m=float(tr.pixel_size_x),
            dem_elevation_native_m=dem_arr,
            dem_valid_mask_native=dem_prod.valid_mask,
            dem_slope_deg_native=np.full((height, width), slope_deg, dtype=np.float32),
            dem_on_reference_grid_m=None,
            slope_on_reference_grid_deg=None,
            coverage_on_reference_grid=None,
            slope_source_note="synthetic slope",
        )

    return SyntheticShadowScene(
        raster=raster,
        boulders=(boulder_rec,),
        solar_geometry=solar,
        dem=dem_prod,
        registration=reg_res,
        expected_heights_m={"syn_b0001": true_height_m},
        expected_shadow_lengths_m={"syn_b0001": round(true_shadow_m, 4)},
    )


def evaluate_synthetic_suite() -> list[dict[str, Any]]:
    """Run analytical synthetic validation across incidence/azimuth/rotation/non-square/slope cases."""
    cases = [
        {"name": "flat_60inc_90az", "solar_incidence_deg": 60.0, "solar_azimuth_deg": 90.0, "true_height_m": 5.0},
        {"name": "flat_75inc_210az", "solar_incidence_deg": 75.0, "solar_azimuth_deg": 210.0, "true_height_m": 3.5},
        {"name": "rotated_25deg", "solar_incidence_deg": 65.0, "solar_azimuth_deg": 45.0, "rotation_deg": 25.0, "true_height_m": 4.2},
        {"name": "nonsquare_px", "solar_incidence_deg": 60.0, "solar_azimuth_deg": 135.0, "gsd_x_m": 0.4, "gsd_y_m": 0.8, "true_height_m": 4.0},
        {"name": "uphill_slope", "solar_incidence_deg": 65.0, "solar_azimuth_deg": 90.0, "true_height_m": 6.0, "slope_dz_at_tip_m": 1.5},
        {"name": "downhill_slope", "solar_incidence_deg": 65.0, "solar_azimuth_deg": 90.0, "true_height_m": 5.0, "slope_dz_at_tip_m": -1.5},
    ]
    results: list[dict[str, Any]] = []
    for c in cases:
        kw = {k: v for k, v in c.items() if k != "name"}
        scene = generate_synthetic_boulder_shadow_scene(**kw)
        grid = build_metric_analysis_grid(scene.raster, cell_size_m=0.5)
        det = detect_candidate_shadows(grid, scene.raster, solar_geometry=scene.solar_geometry, min_component_area_px=4)
        assoc = associate_boulders_with_shadows(
            scene.boulders, det, solar_geometry=scene.solar_geometry, transform=scene.raster.transform
        )
        meas = measure_associated_shadows(
            scene.boulders, det, assoc, transform=scene.raster.transform, crs=scene.raster.crs
        )
        est = estimate_boulder_height(
            meas["syn_b0001"],
            scene.solar_geometry,
            dem=scene.dem,
            registration=scene.registration,
            prefer_terrain_correction=(scene.dem is not None),
        )
        unc = propagate_height_uncertainty_deterministic(est, meas["syn_b0001"], scene.solar_geometry)
        err_m = abs(est.height_m - c["true_height_m"]) if est.height_m is not None else None
        results.append({
            "case": c["name"],
            "true_height_m": c["true_height_m"],
            "expected_shadow_m": scene.expected_shadow_lengths_m["syn_b0001"],
            "measured_shadow_m": meas["syn_b0001"].shadow_length_m,
            "estimated_height_m": est.height_m,
            "height_error_m": round(err_m, 4) if err_m is not None else None,
            "height_bounds_m": [unc.height_lower_m, unc.height_upper_m],
            "method": est.height_method,
            "assoc_status": assoc.associations["syn_b0001"].status,
        })
    return results
