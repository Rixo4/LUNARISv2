"""Photometric height uncertainty propagation (deterministic sensitivity & optional MC) (Task 08)."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from science.photometry.height_estimation import BoulderHeightEstimate
from science.photometry.shadow_measurement import ShadowLengthMeasurement
from science.photometry.solar_geometry import SolarGeometrySpec


@dataclass(frozen=True)
class HeightUncertaintyAssessment:
    """Explicit error breakdown & bounds without fabricating Gaussian errors."""

    boulder_id: str
    height_lower_m: float | None
    height_upper_m: float | None
    uncertainty_type: str | None  # "deterministic_sensitivity_NOT_statistical_ci" | "seeded_monte_carlo" | None
    shadow_boundary_sensitivity_m: float | None
    solar_angle_sensitivity_m: float | None
    terrain_correction_uncertainty_m: float | None
    unavailable_components: tuple[str, ...]
    mc_std_m: float | None = None
    mc_p05_m: float | None = None
    mc_p95_m: float | None = None


def propagate_height_uncertainty_deterministic(
    estimate: BoulderHeightEstimate,
    measurement: ShadowLengthMeasurement,
    solar_geometry: SolarGeometrySpec,
    *,
    casting_ambiguity_px: float = 0.0,
    terrain_elevation_diff_uncertainty_m: float | None = None,
) -> HeightUncertaintyAssessment:
    """Compute deterministic height sensitivity bounds strictly from documented contributors."""
    if estimate.height_m is None or measurement.shadow_length_m is None or solar_geometry.solar_elevation_deg is None:
        return HeightUncertaintyAssessment(
            boulder_id=estimate.boulder_id,
            height_lower_m=None,
            height_upper_m=None,
            uncertainty_type=None,
            shadow_boundary_sensitivity_m=None,
            solar_angle_sensitivity_m=None,
            terrain_correction_uncertainty_m=None,
            unavailable_components=("height_m_unavailable",),
        )

    unavailable: list[str] = []
    gsd = measurement.gsd_along_shadow_m_per_px
    elev_deg = solar_geometry.solar_elevation_deg
    dz = estimate.terrain_correction_m or 0.0

    # Shadow endpoint +/-0.5 px + casting ambiguity
    dl_m = (0.5 + max(0.0, float(casting_ambiguity_px))) * float(gsd) if gsd is not None else 0.0
    l_min = max(0.0, measurement.shadow_length_m - dl_m)
    l_max = measurement.shadow_length_m + dl_m

    dinc = solar_geometry.solar_incidence_uncertainty_deg
    if dinc is not None and math.isfinite(dinc) and dinc >= 0.0:
        e_min = max(0.5, elev_deg - dinc)
        e_max = min(89.5, elev_deg + dinc)
        solar_sens = round(
            0.5 * abs(measurement.shadow_length_m * (math.tan(math.radians(e_max)) - math.tan(math.radians(e_min)))),
            4,
        )
    else:
        e_min = elev_deg
        e_max = elev_deg
        solar_sens = None
        unavailable.append("solar_incidence_uncertainty_deg_undocumented")

    if terrain_elevation_diff_uncertainty_m is not None and math.isfinite(terrain_elevation_diff_uncertainty_m):
        ddz = abs(float(terrain_elevation_diff_uncertainty_m))
        terr_sens = round(ddz, 4)
    else:
        ddz = 0.0
        terr_sens = None
        if estimate.terrain_correction_m is None:
            unavailable.append("terrain_correction_unavailable")
        else:
            unavailable.append("terrain_elevation_diff_uncertainty_m_undocumented")

    h_lo = max(0.0, l_min * math.tan(math.radians(e_min)) + dz - ddz)
    h_hi = l_max * math.tan(math.radians(e_max)) + dz + ddz
    shad_sens = round(dl_m * math.tan(math.radians(elev_deg)), 4)

    return HeightUncertaintyAssessment(
        boulder_id=estimate.boulder_id,
        height_lower_m=round(h_lo, 4),
        height_upper_m=round(h_hi, 4),
        uncertainty_type="deterministic_sensitivity_NOT_statistical_ci",
        shadow_boundary_sensitivity_m=shad_sens,
        solar_angle_sensitivity_m=solar_sens,
        terrain_correction_uncertainty_m=terr_sens,
        unavailable_components=tuple(unavailable),
    )


def propagate_height_uncertainty_monte_carlo(
    estimate: BoulderHeightEstimate,
    measurement: ShadowLengthMeasurement,
    solar_geometry: SolarGeometrySpec,
    *,
    sigma_shadow_m: float,
    sigma_solar_elev_deg: float,
    sigma_terrain_dz_m: float = 0.0,
    n_samples: int = 2000,
    seed: int = 42,
) -> HeightUncertaintyAssessment:
    """Seeded Monte Carlo uncertainty propagation when explicit defensible sigmas are provided."""
    if estimate.height_m is None or measurement.shadow_length_m is None or solar_geometry.solar_elevation_deg is None:
        raise ValueError("Cannot run Monte Carlo height uncertainty on unavailable height estimate.")
    if any(not math.isfinite(s) or s < 0.0 for s in (sigma_shadow_m, sigma_solar_elev_deg, sigma_terrain_dz_m)):
        raise ValueError("Documented standard deviations must be finite and >= 0.")

    rng = np.random.default_rng(seed)
    L = np.maximum(0.0, rng.normal(measurement.shadow_length_m, sigma_shadow_m, size=n_samples))
    E = np.clip(rng.normal(solar_geometry.solar_elevation_deg, sigma_solar_elev_deg, size=n_samples), 0.5, 89.5)
    dz = (
        rng.normal(estimate.terrain_correction_m or 0.0, sigma_terrain_dz_m, size=n_samples)
        if sigma_terrain_dz_m > 0
        else np.full(n_samples, estimate.terrain_correction_m or 0.0)
    )
    heights = np.maximum(0.0, L * np.tan(np.radians(E)) + dz)
    p05, p95 = np.percentile(heights, [5.0, 95.0])
    return HeightUncertaintyAssessment(
        boulder_id=estimate.boulder_id,
        height_lower_m=round(float(p05), 4),
        height_upper_m=round(float(p95), 4),
        uncertainty_type="seeded_monte_carlo",
        shadow_boundary_sensitivity_m=round(sigma_shadow_m * math.tan(math.radians(solar_geometry.solar_elevation_deg)), 4),
        solar_angle_sensitivity_m=None,
        terrain_correction_uncertainty_m=round(sigma_terrain_dz_m, 4) if sigma_terrain_dz_m > 0 else None,
        unavailable_components=(),
        mc_std_m=round(float(np.std(heights)), 4),
        mc_p05_m=round(float(p05), 4),
        mc_p95_m=round(float(p95), 4),
    )
