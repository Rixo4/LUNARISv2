"""Physically consistent lunar rock-abundance integration & divergence guards (Task 09)."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any

from science.population.distributions import PopulationDistributionModel


@dataclass(frozen=True)
class AbundanceConsistencyResult:
    """Distinguishes mapped visible polygon area from modelled summed & random-overlap areas."""

    d_low_m: float
    d_high_m: float
    survey_area_m2: float
    mapped_polygon_area_in_band_m2: float | None
    mapped_polygon_fractional_area: float | None
    modelled_summed_projected_area_fraction: float | None
    modelled_poisson_surface_occupation_fraction: float | None
    physically_consistent: bool
    flags: tuple[str, ...]
    explanation: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def compute_modelled_rock_abundance(
    model: PopulationDistributionModel,
    *,
    d_low_m: float,
    d_high_m: float,
    survey_area_m2: float,
    mapped_polygon_area_in_band_m2: float | None = None,
    physical_max_summed_fraction: float = 1.0,
) -> AbundanceConsistencyResult:
    """Integrate `pi * D^2 / 4 * (-dN/dD) dD` and enforce hard physical bounds (never clips to 100%)."""
    if not (math.isfinite(d_low_m) and math.isfinite(d_high_m)) or d_low_m <= 0.0 or d_high_m <= d_low_m:
        raise ValueError(f"Abundance interval [{d_low_m}, {d_high_m}] must have 0 < d_low_m < d_high_m")
    if not math.isfinite(survey_area_m2) or survey_area_m2 <= 0.0:
        raise ValueError(f"survey_area_m2 must be > 0 (got {survey_area_m2})")

    flags: list[str] = []
    mapped_frac = (
        round(mapped_polygon_area_in_band_m2 / survey_area_m2, 6)
        if mapped_polygon_area_in_band_m2 is not None
        else None
    )

    f_sum = model.interval_projected_fractional_area(d_low_m, d_high_m)
    if not math.isfinite(f_sum) or f_sum < 0.0:
        return AbundanceConsistencyResult(
            d_low_m=d_low_m,
            d_high_m=d_high_m,
            survey_area_m2=survey_area_m2,
            mapped_polygon_area_in_band_m2=mapped_polygon_area_in_band_m2,
            mapped_polygon_fractional_area=mapped_frac,
            modelled_summed_projected_area_fraction=None,
            modelled_poisson_surface_occupation_fraction=None,
            physically_consistent=False,
            flags=("NON_FINITE_OR_NEGATIVE_INTEGRAL",),
            explanation="Integrated rock abundance was non-finite or negative; rejected.",
        )

    # Poisson overlap formula 1 - exp(-F_sum) cannot rescue physically impossible summed area > physical_max_summed_fraction!
    f_occ = -math.expm1(-f_sum) if f_sum < 700.0 else 1.0
    phys_ok = True

    if f_sum > physical_max_summed_fraction:
        phys_ok = False
        flags.append(
            f"UNPHYSICAL_ABUNDANCE_EXCEEDS_{int(round(physical_max_summed_fraction * 100))}PCT"
        )
    if model.family == "power_law" and float(model.params.get("b", 0.0)) >= 2.0:
        flags.append("POWER_LAW_SLOPE_GE_2_SMALL_D_DIVERGENCE_WARNING")
    if mapped_frac is not None and f_sum < mapped_frac - 1e-6:
        flags.append("MODELLED_AREA_BELOW_MAPPED_POLYGON_AREA_IN_BAND")

    expl = (
        f"Over [{d_low_m:.3f}, {d_high_m:.3f}] m: summed projected area F_sum={f_sum * 100:.4f}% "
        f"(Poisson random-overlap surface occupation={f_occ * 100:.4f}%). "
        + ("PHYSICALLY CONSISTENT." if phys_ok else f"REJECTED/FLAGGED: {', '.join(flags)} (NEVER clipped to 100%).")
    )

    return AbundanceConsistencyResult(
        d_low_m=d_low_m,
        d_high_m=d_high_m,
        survey_area_m2=survey_area_m2,
        mapped_polygon_area_in_band_m2=round(mapped_polygon_area_in_band_m2, 4) if mapped_polygon_area_in_band_m2 is not None else None,
        mapped_polygon_fractional_area=mapped_frac,
        modelled_summed_projected_area_fraction=round(f_sum, 8),
        modelled_poisson_surface_occupation_fraction=round(f_occ, 8),
        physically_consistent=phys_ok,
        flags=tuple(flags),
        explanation=expl,
    )
