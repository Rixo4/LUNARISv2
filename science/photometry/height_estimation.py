"""Conditional lunar boulder height estimation from shadow length & DEM relief (Task 07)."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Literal

from science.geospatial.raster import RasterProduct
from science.geospatial.registration import MultiLayerRegistrationResult
from science.photometry.shadow_measurement import ShadowLengthMeasurement
from science.photometry.solar_geometry import SolarGeometrySpec
from science.photometry.terrain_correction import TerrainCorrectionSample, sample_shadow_terrain_correction

HeightMethodStatus = Literal[
    "FLAT_TERRAIN_CONDITIONAL",
    "TERRAIN_CORRECTED_CONDITIONAL",
    "INSUFFICIENT_GEOMETRY",
    "UNAVAILABLE",
]


@dataclass(frozen=True)
class BoulderHeightEstimate:
    """Photometric boulder height estimate preserving method, flat/corrected delta, and rejections."""

    boulder_id: str
    height_m: float | None
    flat_terrain_height_m: float | None
    height_method: HeightMethodStatus | None
    height_status: HeightMethodStatus
    terrain_correction_m: float | None
    shadow_length_m: float | None
    shadow_length_px: float | None
    solar_incidence_deg: float | None
    solar_elevation_deg: float | None
    solar_azimuth_deg: float | None
    rejection_reason: str | None
    flags: tuple[str, ...]


def estimate_boulder_height(
    measurement: ShadowLengthMeasurement,
    solar_geometry: SolarGeometrySpec,
    *,
    dem: RasterProduct | None = None,
    registration: MultiLayerRegistrationResult | None = None,
    prefer_terrain_correction: bool = True,
) -> BoulderHeightEstimate:
    """Compute flat-terrain or terrain-corrected conditional height; never infer from diameter."""
    if not solar_geometry.available or solar_geometry.solar_elevation_deg is None:
        return BoulderHeightEstimate(
            boulder_id=measurement.boulder_id,
            height_m=None,
            flat_terrain_height_m=None,
            height_method=None,
            height_status="UNAVAILABLE",
            terrain_correction_m=None,
            shadow_length_m=None,
            shadow_length_px=None,
            solar_incidence_deg=None,
            solar_elevation_deg=None,
            solar_azimuth_deg=None,
            rejection_reason="SOLAR_GEOMETRY_UNAVAILABLE",
            flags=("SOLAR_GEOMETRY_UNAVAILABLE", "HEIGHT_ESTIMATE_UNAVAILABLE"),
        )

    if not measurement.valid or measurement.shadow_length_m is None:
        return BoulderHeightEstimate(
            boulder_id=measurement.boulder_id,
            height_m=None,
            flat_terrain_height_m=None,
            height_method=None,
            height_status="INSUFFICIENT_GEOMETRY" if measurement.shadow_length_px is not None else "UNAVAILABLE",
            terrain_correction_m=None,
            shadow_length_m=measurement.shadow_length_m,
            shadow_length_px=measurement.shadow_length_px,
            solar_incidence_deg=solar_geometry.solar_incidence_deg,
            solar_elevation_deg=solar_geometry.solar_elevation_deg,
            solar_azimuth_deg=solar_geometry.solar_azimuth_deg,
            rejection_reason=measurement.rejection_reason or "SHADOW_NOT_VALID",
            flags=measurement.flags,
        )

    elev_rad = math.radians(solar_geometry.solar_elevation_deg)
    flat_h = measurement.shadow_length_m * math.tan(elev_rad)
    flags = list(measurement.flags)

    # Avoid double-counting slope when solar_incidence_deg is already local terrain-relative
    use_dem = prefer_terrain_correction and (solar_geometry.incidence_reference == "reference_sphere")
    terr_sample: TerrainCorrectionSample = sample_shadow_terrain_correction(
        casting_point_projected_m=measurement.casting_point_projected_m,
        shadow_endpoint_projected_m=measurement.shadow_endpoint_projected_m,
        dem=dem if use_dem else None,
        registration=registration if use_dem else None,
        double_counted_local_incidence=(solar_geometry.incidence_reference == "local_terrain_relative" and prefer_terrain_correction and dem is not None),
    )
    flags.extend(terr_sample.flags)

    if terr_sample.available and terr_sample.terrain_correction_m is not None:
        corr_h = flat_h + terr_sample.terrain_correction_m
        if corr_h <= 0.0 or not math.isfinite(corr_h):
            # Reject physically inconsistent negative/zero height cleanly (NEVER silently clamp to 0!)
            flags.append("PHYSICAL_INCONSISTENCY_NONPOSITIVE_HEIGHT")
            return BoulderHeightEstimate(
                boulder_id=measurement.boulder_id,
                height_m=None,
                flat_terrain_height_m=round(flat_h, 4),
                height_method=None,
                height_status="INSUFFICIENT_GEOMETRY",
                terrain_correction_m=terr_sample.terrain_correction_m,
                shadow_length_m=measurement.shadow_length_m,
                shadow_length_px=measurement.shadow_length_px,
                solar_incidence_deg=solar_geometry.solar_incidence_deg,
                solar_elevation_deg=solar_geometry.solar_elevation_deg,
                solar_azimuth_deg=solar_geometry.solar_azimuth_deg,
                rejection_reason="PHYSICAL_INCONSISTENCY_NONPOSITIVE_HEIGHT",
                flags=tuple(flags),
            )
        return BoulderHeightEstimate(
            boulder_id=measurement.boulder_id,
            height_m=round(corr_h, 4),
            flat_terrain_height_m=round(flat_h, 4),
            height_method="TERRAIN_CORRECTED_CONDITIONAL",
            height_status="TERRAIN_CORRECTED_CONDITIONAL",
            terrain_correction_m=terr_sample.terrain_correction_m,
            shadow_length_m=measurement.shadow_length_m,
            shadow_length_px=measurement.shadow_length_px,
            solar_incidence_deg=solar_geometry.solar_incidence_deg,
            solar_elevation_deg=solar_geometry.solar_elevation_deg,
            solar_azimuth_deg=solar_geometry.solar_azimuth_deg,
            rejection_reason=None,
            flags=tuple(flags),
        )

    if flat_h <= 0.0 or not math.isfinite(flat_h):
        return BoulderHeightEstimate(
            boulder_id=measurement.boulder_id,
            height_m=None,
            flat_terrain_height_m=None,
            height_method=None,
            height_status="INSUFFICIENT_GEOMETRY",
            terrain_correction_m=None,
            shadow_length_m=measurement.shadow_length_m,
            shadow_length_px=measurement.shadow_length_px,
            solar_incidence_deg=solar_geometry.solar_incidence_deg,
            solar_elevation_deg=solar_geometry.solar_elevation_deg,
            solar_azimuth_deg=solar_geometry.solar_azimuth_deg,
            rejection_reason="NONPOSITIVE_FLAT_HEIGHT",
            flags=tuple(flags),
        )

    return BoulderHeightEstimate(
        boulder_id=measurement.boulder_id,
        height_m=round(flat_h, 4),
        flat_terrain_height_m=round(flat_h, 4),
        height_method="FLAT_TERRAIN_CONDITIONAL",
        height_status="FLAT_TERRAIN_CONDITIONAL",
        terrain_correction_m=None,
        shadow_length_m=measurement.shadow_length_m,
        shadow_length_px=measurement.shadow_length_px,
        solar_incidence_deg=solar_geometry.solar_incidence_deg,
        solar_elevation_deg=solar_geometry.solar_elevation_deg,
        solar_azimuth_deg=solar_geometry.solar_azimuth_deg,
        rejection_reason=None,
        flags=tuple(flags),
    )
