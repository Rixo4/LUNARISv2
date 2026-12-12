"""Conditional unresolved-boulder population estimation & double-counting guard (Task 08)."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any

from science.population.abundance import AbundanceConsistencyResult, compute_modelled_rock_abundance
from science.population.catalogue import DiameterDefinition, PopulationCatalogue
from science.population.completeness import CompletenessAssessment
from science.population.distributions import PopulationDistributionModel


@dataclass(frozen=True)
class UnresolvedExtrapolationResult:
    """Conditional extrapolated population & abundance over a finite `[d_low_m, d_high_m]` interval."""

    d_low_m: float
    d_high_m: float
    distribution_family: str
    completeness_established: bool
    output_semantics: str  # "MODEL_EXTRAPOLATED_TOTAL_IN_INTERVAL" | "CONDITIONAL_INCREMENTAL_ABOVE_MAPPED" | "UNSUPPORTED_UNPHYSICAL"
    survey_area_m2: float
    mapped_count_in_interval: int
    mapped_density_in_interval_per_m2: float
    modelled_total_density_per_m2: float | None
    modelled_total_count_in_area: float | None
    incremental_unseen_density_per_m2: float | None
    incremental_unseen_count_in_area: float | None
    abundance: AbundanceConsistencyResult | None
    extrapolation_distance_ratio: float  # d_min_fit / d_low_m
    fabricated_individual_coordinates: bool
    warnings: tuple[str, ...]
    explanation: str

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        return d


def estimate_conditional_unresolved_population(
    model: PopulationDistributionModel,
    *,
    catalogue: PopulationCatalogue | None = None,
    completeness: CompletenessAssessment | None = None,
    diameter_definition: DiameterDefinition = "equivalent_diameter_m",
    d_low_m: float = 0.3,
    d_high_m: float = 3.0,
    survey_area_m2: float | None = None,
    min_allowed_d_low_m: float = 0.05,
    max_extrapolation_ratio: float = 25.0,
) -> UnresolvedExtrapolationResult:
    """Estimate conditional population in finite `[d_low_m, d_high_m]` without double-counting or synthesis."""
    if not (math.isfinite(d_low_m) and math.isfinite(d_high_m)) or d_low_m <= 0.0 or d_high_m <= d_low_m:
        raise ValueError(
            f"Extrapolation interval [{d_low_m}, {d_high_m}] must be finite with 0 < d_low_m < d_high_m; "
            "infinite extrapolation toward D -> 0 is forbidden."
        )
    if d_low_m < min_allowed_d_low_m:
        raise ValueError(
            f"d_low_m={d_low_m} m below physical continuum lower limit {min_allowed_d_low_m} m."
        )

    area_m2 = float(survey_area_m2 if survey_area_m2 is not None else (catalogue.survey_area_m2 if catalogue else 0.0))
    if not math.isfinite(area_m2) or area_m2 <= 0.0:
        raise ValueError(f"Valid positive survey_area_m2 required (got {area_m2})")

    extrap_ratio = float(model.d_min_m / d_low_m) if d_low_m < model.d_min_m else 1.0
    comp_ok = bool(completeness.empirical_completeness_established) if completeness is not None else False

    mapped_cnt = 0
    mapped_area_in_band = 0.0
    if catalogue is not None:
        diams, accepted, _ = catalogue.extract_diameters(diameter_definition)
        in_band = (diams >= d_low_m) & (diams < d_high_m)
        mapped_cnt = int(in_band.sum())
        mapped_area_in_band = float(
            sum(
                float(accepted[i].area_m2)
                if accepted[i].area_m2 is not None
                else float(0.25 * math.pi * diams[i] ** 2)
                for i in range(len(accepted))
                if in_band[i]
            )
        )
    mapped_dens = mapped_cnt / area_m2

    warnings: list[str] = [
        "No synthetic individual boulder coordinates generated (`fabricated_individual_coordinates=False`).",
    ]
    if extrap_ratio > max_extrapolation_ratio:
        warnings.append(
            f"Large extrapolation ratio ({extrap_ratio:.1f}x below fit cutoff {model.d_min_m:.2f} m > {max_extrapolation_ratio:.1f}x); rejected as unsupported."
        )
        return UnresolvedExtrapolationResult(
            d_low_m=d_low_m,
            d_high_m=d_high_m,
            distribution_family=model.family,
            completeness_established=comp_ok,
            output_semantics="UNSUPPORTED_UNPHYSICAL",
            survey_area_m2=area_m2,
            mapped_count_in_interval=mapped_cnt,
            mapped_density_in_interval_per_m2=round(mapped_dens, 8),
            modelled_total_density_per_m2=None,
            modelled_total_count_in_area=None,
            incremental_unseen_density_per_m2=None,
            incremental_unseen_count_in_area=None,
            abundance=None,
            extrapolation_distance_ratio=round(extrap_ratio, 3),
            fabricated_individual_coordinates=False,
            warnings=tuple(warnings),
            explanation=warnings[-1],
        )

    tot_dens = model.interval_number_density(d_low_m, d_high_m)
    tot_cnt = tot_dens * area_m2
    abund = compute_modelled_rock_abundance(
        model,
        d_low_m=d_low_m,
        d_high_m=d_high_m,
        survey_area_m2=area_m2,
        mapped_polygon_area_in_band_m2=mapped_area_in_band if catalogue is not None else None,
    )

    if not abund.physically_consistent:
        warnings.append(
            f"Physical rock-abundance consistency failed ({', '.join(abund.flags)}); conditional extrapolation rejected."
        )
        return UnresolvedExtrapolationResult(
            d_low_m=d_low_m,
            d_high_m=d_high_m,
            distribution_family=model.family,
            completeness_established=comp_ok,
            output_semantics="UNSUPPORTED_UNPHYSICAL",
            survey_area_m2=area_m2,
            mapped_count_in_interval=mapped_cnt,
            mapped_density_in_interval_per_m2=round(mapped_dens, 8),
            modelled_total_density_per_m2=round(tot_dens, 8),
            modelled_total_count_in_area=round(tot_cnt, 2),
            incremental_unseen_density_per_m2=None,
            incremental_unseen_count_in_area=None,
            abundance=abund,
            extrapolation_distance_ratio=round(extrap_ratio, 3),
            fabricated_individual_coordinates=False,
            warnings=tuple(warnings),
            explanation=warnings[-1],
        )

    # Anti-double-counting: separate total modelled interval population from incremental unseen!
    inc_cnt = max(0.0, tot_cnt - float(mapped_cnt))
    inc_dens = inc_cnt / area_m2

    if not comp_ok:
        semantics = "MODEL_EXTRAPOLATED_TOTAL_IN_INTERVAL"
        warnings.append(
            "Detection completeness is UNESTABLISHED/INCOMPLETE; modelled density represents an unvalidated "
            "model-extrapolated total over [d_low_m, d_high_m], NOT an empirically verified incremental unseen count."
        )
    else:
        semantics = "CONDITIONAL_INCREMENTAL_ABOVE_MAPPED"

    if extrap_ratio > 3.0:
        warnings.append(
            f"Model extrapolated {extrap_ratio:.2f}x below lower fit cutoff ({model.d_min_m:.2f} m -> {d_low_m:.2f} m); strongly dependent on parametric family."
        )

    expl = (
        f"Conditional {model.family} over [{d_low_m:.2f}, {d_high_m:.2f}] m: "
        f"modelled total={tot_dens:.4f} /m^2 ({tot_cnt:.1f} over {area_m2:.1f} m^2), "
        f"already mapped in band={mapped_cnt}, incremental above mapped={inc_cnt:.1f}, "
        f"summed area={(abund.modelled_summed_projected_area_fraction or 0.0) * 100:.3f}%. "
        f"Semantics={semantics}."
    )

    return UnresolvedExtrapolationResult(
        d_low_m=d_low_m,
        d_high_m=d_high_m,
        distribution_family=model.family,
        completeness_established=comp_ok,
        output_semantics=semantics,
        survey_area_m2=area_m2,
        mapped_count_in_interval=mapped_cnt,
        mapped_density_in_interval_per_m2=round(mapped_dens, 8),
        modelled_total_density_per_m2=round(tot_dens, 8),
        modelled_total_count_in_area=round(tot_cnt, 2),
        incremental_unseen_density_per_m2=round(inc_dens, 8) if comp_ok else None,
        incremental_unseen_count_in_area=round(inc_cnt, 2) if comp_ok else None,
        abundance=abund,
        extrapolation_distance_ratio=round(extrap_ratio, 3),
        fabricated_individual_coordinates=False,
        warnings=tuple(warnings),
        explanation=expl,
    )
