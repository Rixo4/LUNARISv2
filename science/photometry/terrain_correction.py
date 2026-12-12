"""DEM terrain-slope elevation correction for boulder shadow height estimation (Task 07)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from science.geospatial.raster import RasterProduct
from science.geospatial.registration import MultiLayerRegistrationResult, sample_layers_at_points


@dataclass(frozen=True)
class TerrainCorrectionSample:
    """Elevation difference between shadow endpoint and boulder base on consistent vertical datum."""

    available: bool
    boulder_base_elevation_m: float | None
    shadow_endpoint_elevation_m: float | None
    terrain_correction_m: float | None  # shadow_endpoint_elevation_m - boulder_base_elevation_m
    dem_native_gsd_m: float | None
    vertical_datum: str
    flags: tuple[str, ...]


def sample_shadow_terrain_correction(
    *,
    casting_point_projected_m: list[float] | None,
    shadow_endpoint_projected_m: list[float] | None,
    dem: RasterProduct | None,
    registration: MultiLayerRegistrationResult | None,
    double_counted_local_incidence: bool = False,
) -> TerrainCorrectionSample:
    """Sample `z_endpoint - z_base` cleanly from registered DEM without double counting slopes."""
    if double_counted_local_incidence:
        return TerrainCorrectionSample(
            available=False,
            boulder_base_elevation_m=None,
            shadow_endpoint_elevation_m=None,
            terrain_correction_m=None,
            dem_native_gsd_m=dem.nominal_gsd_m_per_px if dem else None,
            vertical_datum="N/A",
            flags=("TERRAIN_CORRECTION_SKIPPED_LOCAL_INCIDENCE_USED",),
        )

    if (
        dem is None
        or registration is None
        or casting_point_projected_m is None
        or shadow_endpoint_projected_m is None
    ):
        return TerrainCorrectionSample(
            available=False,
            boulder_base_elevation_m=None,
            shadow_endpoint_elevation_m=None,
            terrain_correction_m=None,
            dem_native_gsd_m=dem.nominal_gsd_m_per_px if dem else None,
            vertical_datum="unavailable",
            flags=("DEM_UNAVAILABLE_FOR_TERRAIN_CORRECTION",),
        )

    samples = sample_layers_at_points(
        [
            (float(casting_point_projected_m[0]), float(casting_point_projected_m[1])),
            (float(shadow_endpoint_projected_m[0]), float(shadow_endpoint_projected_m[1])),
        ],
        dem=dem,
        reg_result=registration,
    )
    z_base = samples[0].get("dem_elevation_m")
    z_end = samples[1].get("dem_elevation_m")
    if z_base is None or z_end is None:
        return TerrainCorrectionSample(
            available=False,
            boulder_base_elevation_m=z_base,
            shadow_endpoint_elevation_m=z_end,
            terrain_correction_m=None,
            dem_native_gsd_m=float(registration.dem_native_gsd_m),
            vertical_datum=f"lunar_sphere_{int(dem.crs.radius_m) if dem.crs else 1737400}m",
            flags=("DEM_NODATA_AT_CAST_OR_ENDPOINT",),
        )

    dz = round(float(z_end) - float(z_base), 4)
    flags = [f"DEM_NATIVE_GSD_{registration.dem_native_gsd_m:.2f}M_REGIONAL_GRADIENT_ONLY"]
    if registration.dem_native_gsd_m >= 1.5:
        flags.append("COARSE_DEM_MAY_NOT_CAPTURE_SUBPIXEL_RELIEF")
    return TerrainCorrectionSample(
        available=True,
        boulder_base_elevation_m=round(float(z_base), 4),
        shadow_endpoint_elevation_m=round(float(z_end), 4),
        terrain_correction_m=dz,
        dem_native_gsd_m=float(registration.dem_native_gsd_m),
        vertical_datum=f"lunar_sphere_{int(dem.crs.radius_m) if dem.crs else 1737400}m",
        flags=tuple(flags),
    )
