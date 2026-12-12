"""Stage 03B geometric & terrain uncertainty assessment (never confuses confidence with physical precision)."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any

from ml.inference.measurement import PROVISIONAL_MIN_DETECTABLE_PX


@dataclass(frozen=True)
class BoulderUncertaintyAssessment:
    """Explicit error-bound & provenance flags for one measured boulder."""

    flags: tuple[str, ...]
    equivalent_diameter_bounds_m: list[float] | None
    half_pixel_diameter_uncertainty_m: float | None
    registration_uncertainty_m: float | None
    dem_gsd_m: float | None
    below_5px_provisional_floor: bool
    slope_derived_from: str
    height_status: str
    notes: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def assess_boulder_uncertainty(
    *,
    confidence_raw: float,
    confidence_calibrated: float | None,
    gsd_x_m: float | None,
    gsd_y_m: float | None,
    native_max_dim_px: float,
    area_m2: float | None,
    perimeter_m: float | None,
    equivalent_diameter_m: float | None,
    geometry_valid_raw: bool,
    geometry_repaired: bool,
    boundary_clipped: bool,
    georeferenced: bool,
    rotated_affine: bool,
    dem_gsd_m: float | None,
    registration_offset_m: float | None,
    coverage_valid: bool | None,
    scientifically_optimized: bool,
) -> BoulderUncertaintyAssessment:
    """Quantify geometric sensitivity, registration residual, and operational flags honestly."""
    flags: list[str] = []
    notes: list[str] = []

    if not scientifically_optimized:
        flags.append("G1_NOT_PASSED_FALLBACK_MODEL")
    if confidence_calibrated is None:
        flags.append("UNSPECIFIED_CALIBRATION_PROVISIONAL_SCORE")
        notes.append(
            "Detection confidence is model score only, separate from physical boulder probability or geometric accuracy."
        )

    below_5px = native_max_dim_px < PROVISIONAL_MIN_DETECTABLE_PX
    if below_5px:
        flags.append("BELOW_5PX_PROVISIONAL_DETECTABILITY_FLOOR")

    if not geometry_valid_raw and geometry_repaired:
        flags.append("GEOMETRY_SELF_INTERSECTION_REPAIRED")
    if boundary_clipped:
        flags.append("CLIPPED_BY_IMAGE_BOUNDARY")
    if not georeferenced:
        flags.append("IMAGE_LOCAL_NOT_GEOREFERENCED")
    if rotated_affine:
        flags.append("ROTATED_AFFINE_TRANSFORM")
    if gsd_x_m is not None and gsd_y_m is not None and abs(gsd_x_m - gsd_y_m) > 1e-6:
        flags.append("NON_SQUARE_PIXELS")

    nominal_gsd = 0.5 * (gsd_x_m + gsd_y_m) if (gsd_x_m is not None and gsd_y_m is not None) else None
    if nominal_gsd is None:
        flags.append("MISSING_GSD_NO_PHYSICAL_METRES")

    if coverage_valid is False:
        flags.append("INVALID_COVERAGE_OR_NODATA_UNDER_BOULDER")

    flags.append("HEIGHT_M_UNAVAILABLE_NOT_FABRICATED")

    # Conservative geometric boundary sensitivity: +/- 0.5 px polygon boundary shift
    # For area A and perimeter P, delta_A ~ +/- 0.5 * gsd * P => delta_D = delta_A / (pi * D / 2)
    eq_bounds: list[float] | None = None
    half_px_err_m: float | None = None
    if (
        nominal_gsd is not None
        and area_m2 is not None
        and perimeter_m is not None
        and equivalent_diameter_m is not None
        and area_m2 > 0
    ):
        delta_px_m = 0.5 * nominal_gsd
        delta_area = delta_px_m * perimeter_m
        a_lo = max(0.0, area_m2 - delta_area)
        a_hi = area_m2 + delta_area
        d_lo = 2.0 * math.sqrt(a_lo / math.pi) if a_lo > 0 else 0.0
        d_hi = 2.0 * math.sqrt(a_hi / math.pi)
        half_px_err_m = round(0.5 * (d_hi - d_lo), 4)
        eq_bounds = [round(d_lo, 4), round(d_hi, 4)]
        notes.append(
            f"Boundary quantization +/-0.5 px ({delta_px_m:.2f} m) shifts equivalent diameter to [{d_lo:.2f}, {d_hi:.2f}] m."
        )

    if dem_gsd_m is not None:
        slope_from = f"dem_finite_diff_{dem_gsd_m:.2f}m_native_NOT_color_browse"
        notes.append(
            f"Terrain slope & elevation sampled from {dem_gsd_m:.2f} m/px DEM (1 boulder typically spans sub-pixel DEM cell)."
        )
    else:
        slope_from = "unavailable"

    return BoulderUncertaintyAssessment(
        flags=tuple(flags),
        equivalent_diameter_bounds_m=eq_bounds,
        half_pixel_diameter_uncertainty_m=half_px_err_m,
        registration_uncertainty_m=round(registration_offset_m, 6) if registration_offset_m is not None else None,
        dem_gsd_m=dem_gsd_m,
        below_5px_provisional_floor=below_5px,
        slope_derived_from=slope_from,
        height_status="null_without_verified_shadow_or_stereo_inversion",
        notes=tuple(notes),
    )
