"""Solar geometry validation and planar/pixel coordinate transformations (Tasks 02 & 03)."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

from science.geospatial.coordinates import AffineTransform2D

AzimuthConvention = Literal["clockwise_from_north"]
IncidenceReference = Literal["reference_sphere", "local_terrain_relative"]


class SolarGeometryError(ValueError):
    """Raised when solar incidence, elevation, azimuth, or mosaic lighting rules are violated."""


@dataclass(frozen=True)
class SolarGeometrySpec:
    """Verified solar illumination geometry for a single homogeneous lunar acquisition."""

    available: bool
    status: str  # "VERIFIED" | "SOLAR_GEOMETRY_UNAVAILABLE" | "MOSAIC_ILLUMINATION_CONFLICT"
    solar_incidence_deg: float | None = None
    solar_elevation_deg: float | None = None
    solar_azimuth_deg: float | None = None  # Direction TOWARD Sun, clockwise from geographic North [0, 360)
    shadow_azimuth_deg: float | None = None  # Anti-solar shadow direction (solar_azimuth + 180) % 360
    emission_angle_deg: float | None = None
    phase_angle_deg: float | None = None
    azimuth_convention: AzimuthConvention = "clockwise_from_north"
    incidence_reference: IncidenceReference = "reference_sphere"
    solar_incidence_uncertainty_deg: float | None = None
    solar_azimuth_uncertainty_deg: float | None = None
    acquisition_timestamp_utc: str | None = None
    source_product_id: str | None = None
    is_multi_acquisition_mosaic: bool = False
    has_verified_pixel_seam_backplane: bool = False
    reason: str = ""

    def __post_init__(self) -> None:
        if not self.available:
            return
        if self.is_multi_acquisition_mosaic and not self.has_verified_pixel_seam_backplane:
            raise SolarGeometryError(
                "Cannot assign single solar geometry to multi-acquisition mosaic without pixel seam backplane."
            )
        if self.solar_incidence_deg is None or self.solar_azimuth_deg is None:
            raise SolarGeometryError("Available SolarGeometrySpec requires both solar_incidence_deg and solar_azimuth_deg.")
        inc = float(self.solar_incidence_deg)
        if not math.isfinite(inc) or inc <= 0.0 or inc >= 90.0:
            raise SolarGeometryError(
                f"Invalid solar incidence angle {inc} deg: shadow photometry requires 0 < incidence < 90 deg."
            )
        elev = incidence_to_elevation_deg(inc)
        if self.solar_elevation_deg is not None and abs(float(self.solar_elevation_deg) - elev) > 1e-4:
            raise SolarGeometryError(
                f"Inconsistent solar_elevation_deg ({self.solar_elevation_deg}) vs 90 - incidence ({elev})."
            )
        az = float(self.solar_azimuth_deg)
        if not math.isfinite(az):
            raise SolarGeometryError(f"Non-finite solar_azimuth_deg: {az}")
        if self.emission_angle_deg is not None and (not math.isfinite(self.emission_angle_deg) or not (0.0 <= self.emission_angle_deg < 90.0)):
            raise SolarGeometryError(f"Invalid emission_angle_deg: {self.emission_angle_deg}")
        if self.phase_angle_deg is not None and (not math.isfinite(self.phase_angle_deg) or not (0.0 <= self.phase_angle_deg <= 180.0)):
            raise SolarGeometryError(f"Invalid phase_angle_deg: {self.phase_angle_deg}")

    @classmethod
    def unavailable(
        cls,
        *,
        status: str = "SOLAR_GEOMETRY_UNAVAILABLE",
        source_product_id: str | None = None,
        is_multi_acquisition_mosaic: bool = False,
        reason: str = "Verified solar incidence/azimuth unavailable.",
    ) -> "SolarGeometrySpec":
        return cls(
            available=False,
            status=status,
            source_product_id=source_product_id,
            is_multi_acquisition_mosaic=is_multi_acquisition_mosaic,
            reason=reason,
        )

    @classmethod
    def from_incidence_and_azimuth(
        cls,
        *,
        solar_incidence_deg: float,
        solar_azimuth_deg: float,
        emission_angle_deg: float | None = None,
        phase_angle_deg: float | None = None,
        incidence_reference: IncidenceReference = "reference_sphere",
        solar_incidence_uncertainty_deg: float | None = None,
        solar_azimuth_uncertainty_deg: float | None = None,
        acquisition_timestamp_utc: str | None = None,
        source_product_id: str | None = None,
    ) -> "SolarGeometrySpec":
        inc = float(solar_incidence_deg)
        az = float(solar_azimuth_deg) % 360.0
        elev = incidence_to_elevation_deg(inc)
        return cls(
            available=True,
            status="VERIFIED",
            solar_incidence_deg=round(inc, 6),
            solar_elevation_deg=round(elev, 6),
            solar_azimuth_deg=round(az, 6),
            shadow_azimuth_deg=round(solar_to_shadow_azimuth_deg(az), 6),
            emission_angle_deg=emission_angle_deg,
            phase_angle_deg=phase_angle_deg,
            incidence_reference=incidence_reference,
            solar_incidence_uncertainty_deg=solar_incidence_uncertainty_deg,
            solar_azimuth_uncertainty_deg=solar_azimuth_uncertainty_deg,
            acquisition_timestamp_utc=acquisition_timestamp_utc,
            source_product_id=source_product_id,
            reason="Verified single-acquisition solar geometry.",
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def incidence_to_elevation_deg(incidence_deg: float) -> float:
    """Convert solar incidence angle (from local zenith) into solar elevation above horizon."""
    inc = float(incidence_deg)
    if not math.isfinite(inc) or inc <= 0.0 or inc >= 90.0:
        raise SolarGeometryError(f"Incidence angle must satisfy 0 < inc < 90 deg; got {inc}")
    return 90.0 - inc


def solar_to_shadow_azimuth_deg(solar_azimuth_deg: float) -> float:
    """Return clockwise-from-North anti-solar shadow propagation azimuth `[0, 360)`."""
    if not math.isfinite(solar_azimuth_deg):
        raise SolarGeometryError(f"Non-finite solar_azimuth_deg: {solar_azimuth_deg}")
    return (float(solar_azimuth_deg) + 180.0) % 360.0


def lroc_isis_to_geographic_solar_azimuth_deg(
    north_azimuth_ccw_px_deg: float,
    sub_solar_azimuth_ccw_px_deg: float,
) -> float:
    """Convert LROC/ISIS3 image-space NorthAzimuth and SubSolarAzimuth into CW-from-North azimuth.

    In LROC CDR/ISIS3 image geometry, angles increase counter-clockwise relative to `+sample`.
    Clockwise geographic azimuth from North equals `(north_azimuth - sub_solar_azimuth) % 360`.
    """
    return (float(north_azimuth_ccw_px_deg) - float(sub_solar_azimuth_ccw_px_deg)) % 360.0


def azimuth_deg_to_east_north_unit(azimuth_cw_north_deg: float) -> tuple[float, float]:
    """Convert clockwise-from-North azimuth (deg) into `(east, north)` unit vector."""
    rad = math.radians(float(azimuth_cw_north_deg))
    return math.sin(rad), math.cos(rad)


def east_north_to_pixel_unit(
    azimuth_cw_north_deg: float,
    transform: AffineTransform2D,
) -> tuple[float, float]:
    """Transform geographic direction `(east, north)` into unit vector `(dcol, drow)` in image pixels.

    Uses the inverse linear part of full 6-parameter `AffineTransform2D` `[a, b; d, e]` so
    arbitrary raster rotation, reflection, shear, and non-square pixel aspect ratios are
    preserved exactly without assuming image up equals geographic North.
    """
    vx_m, vy_m = azimuth_deg_to_east_north_unit(azimuth_cw_north_deg)
    det = transform.determinant
    dc = (transform.e * vx_m - transform.b * vy_m) / det
    dr = (-transform.d * vx_m + transform.a * vy_m) / det
    norm = math.hypot(dc, dr)
    if norm <= 1e-12:
        raise SolarGeometryError("Zero-norm pixel direction vector under degenerate affine transform.")
    return dc / norm, dr / norm


def shadow_vectors_for_raster(
    solar: SolarGeometrySpec,
    transform: AffineTransform2D,
) -> dict[str, Any]:
    """Compute both metric `(east, north)` and image-pixel `(dcol, drow)` sun/shadow vectors."""
    if not solar.available or solar.solar_azimuth_deg is None or solar.shadow_azimuth_deg is None:
        raise SolarGeometryError("Cannot compute direction vectors when solar geometry is unavailable.")
    sun_en = azimuth_deg_to_east_north_unit(solar.solar_azimuth_deg)
    shad_en = azimuth_deg_to_east_north_unit(solar.shadow_azimuth_deg)
    sun_px = east_north_to_pixel_unit(solar.solar_azimuth_deg, transform)
    shad_px = east_north_to_pixel_unit(solar.shadow_azimuth_deg, transform)
    return {
        "solar_azimuth_deg": solar.solar_azimuth_deg,
        "shadow_azimuth_deg": solar.shadow_azimuth_deg,
        "sun_unit_east_north": [round(sun_en[0], 6), round(sun_en[1], 6)],
        "shadow_unit_east_north": [round(shad_en[0], 6), round(shad_en[1], 6)],
        "sun_unit_pixel_col_row": [round(sun_px[0], 6), round(sun_px[1], 6)],
        "shadow_unit_pixel_col_row": [round(shad_px[0], 6), round(shad_px[1], 6)],
    }
