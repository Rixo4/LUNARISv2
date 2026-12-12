"""Observed lunar boulder size-frequency & fractional-area distributions (Task 03)."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np

from science.population.catalogue import DiameterDefinition, PopulationCatalogue


@dataclass(frozen=True)
class SizeFrequencyBin:
    """Single logarithmic size bin for observed boulder SFD diagnostics."""

    d_low_m: float
    d_high_m: float
    d_mid_geom_m: float
    bin_width_m: float
    count: int
    cumulative_count_ge_d_low: int
    differential_density_per_m2_per_m: float
    cumulative_density_per_m2: float
    cumulative_density_per_100m2: float
    bin_mapped_polygon_area_m2: float
    cumulative_mapped_fractional_area: float
    cumulative_circular_fractional_area: float
    poisson_count_sigma: float

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ObservedSizeFrequencyResult:
    """Complete descriptive SFD output for one explicit physical diameter definition."""

    source_id: str
    diameter_definition: DiameterDefinition
    survey_area_m2: float
    nominal_raster_area_m2: float | None
    mapped_count: int
    rejected_or_excluded_counts: dict[str, int]
    equivalent_diameter_summary_m: dict[str, float | int | None]
    feret_max_summary_m: dict[str, float | int | None]
    active_summary_m: dict[str, float | int | None]
    mapped_polygon_area_m2: float
    mapped_fractional_area: float
    unioned_occupied_rock_area_m2: float | None
    unioned_occupied_fractional_area: float | None
    circular_equivalent_area_m2: float
    circular_fractional_area: float
    total_density_per_m2: float
    total_density_per_100m2: float
    total_density_per_km2: float
    sorted_diameters_m: tuple[float, ...]
    cumulative_count_ge_d: tuple[int, ...]
    cumulative_density_per_m2: tuple[float, ...]
    cumulative_mapped_fractional_area: tuple[float, ...]
    bin_ratio: float
    log_bins: tuple[SizeFrequencyBin, ...]
    notes: tuple[str, ...] = ()

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "source_id": self.source_id,
            "diameter_definition": self.diameter_definition,
            "survey_area_m2": round(self.survey_area_m2, 3),
            "nominal_raster_area_m2": round(self.nominal_raster_area_m2, 3) if self.nominal_raster_area_m2 is not None else None,
            "mapped_count": self.mapped_count,
            "rejected_or_excluded_counts": dict(self.rejected_or_excluded_counts),
            "equivalent_diameter_summary_m": dict(self.equivalent_diameter_summary_m),
            "feret_max_summary_m": dict(self.feret_max_summary_m),
            "mapped_polygon_area_m2": round(self.mapped_polygon_area_m2, 4),
            "mapped_fractional_area": round(self.mapped_fractional_area, 6),
            "mapped_fractional_area_pct": round(self.mapped_fractional_area * 100.0, 4),
            "unioned_occupied_rock_area_m2": round(self.unioned_occupied_rock_area_m2, 4) if self.unioned_occupied_rock_area_m2 is not None else None,
            "unioned_occupied_fractional_area": round(self.unioned_occupied_fractional_area, 6) if self.unioned_occupied_fractional_area is not None else None,
            "unioned_occupied_fractional_area_pct": round(self.unioned_occupied_fractional_area * 100.0, 4) if self.unioned_occupied_fractional_area is not None else None,
            "area_definition_note": "mapped_polygon_area_m2 is summed per-boulder polygon area (before overlap union); unioned_occupied_rock_area_m2 deduplicates adjacent overlaps & clips to observed AOI (Stage 03C unary_union).",
            "circular_equivalent_area_m2": round(self.circular_equivalent_area_m2, 4),
            "circular_fractional_area": round(self.circular_fractional_area, 6),
            "total_density_per_m2": round(self.total_density_per_m2, 8),
            "total_density_per_100m2": round(self.total_density_per_100m2, 6),
            "total_density_per_km2": round(self.total_density_per_km2, 2),
            "bin_ratio": self.bin_ratio,
            "non_empty_bin_count": sum(1 for b in self.log_bins if b.count > 0),
            "log_bins": [b.to_dict() for b in self.log_bins],
            "notes": list(self.notes),
        }


def summarize_array_stats(vals: np.ndarray) -> dict[str, float | int | None]:
    """Compute descriptive quantiles without fitting or assuming a parametric model."""
    if vals.size == 0:
        return {
            "count": 0,
            "min": None,
            "p10": None,
            "q25": None,
            "median": None,
            "mean": None,
            "q75": None,
            "p90": None,
            "max": None,
            "std": None,
        }
    return {
        "count": int(vals.size),
        "min": round(float(np.min(vals)), 4),
        "p10": round(float(np.quantile(vals, 0.10)), 4),
        "q25": round(float(np.quantile(vals, 0.25)), 4),
        "median": round(float(np.median(vals)), 4),
        "mean": round(float(np.mean(vals)), 4),
        "q75": round(float(np.quantile(vals, 0.75)), 4),
        "p90": round(float(np.quantile(vals, 0.90)), 4),
        "max": round(float(np.max(vals)), 4),
        "std": round(float(np.std(vals, ddof=1)) if vals.size > 1 else 0.0, 4),
    }


def compute_observed_size_frequency(
    catalogue: PopulationCatalogue,
    *,
    diameter_definition: DiameterDefinition = "equivalent_diameter_m",
    bin_ratio: float = 10.0 ** 0.1,
    min_confidence: float | None = None,
    valid_coverage_only: bool = True,
    min_diameter_m: float | None = None,
    max_diameter_m: float | None = None,
    unioned_occupied_rock_area_m2: float | None = None,
) -> ObservedSizeFrequencyResult:
    """Compute non-parametric observed SFD, cumulative density, and fractional area in physical units."""
    if not math.isfinite(bin_ratio) or bin_ratio <= 1.0:
        raise ValueError(f"Logarithmic bin_ratio must be finite and > 1.0 (got {bin_ratio})")

    diams, accepted, excluded = catalogue.extract_diameters(
        diameter_definition,
        min_confidence=min_confidence,
        valid_coverage_only=valid_coverage_only,
        min_diameter_m=min_diameter_m,
        max_diameter_m=max_diameter_m,
    )

    eq_vals = np.asarray(
        [r.equivalent_diameter_m for r in catalogue.records if r.equivalent_diameter_m is not None],
        dtype=np.float64,
    )
    fer_vals = np.asarray(
        [r.feret_max_m for r in catalogue.records if r.feret_max_m is not None],
        dtype=np.float64,
    )
    eq_summary = summarize_array_stats(eq_vals)
    fer_summary = summarize_array_stats(fer_vals)
    active_summary = summarize_array_stats(diams)

    area_m2 = catalogue.survey_area_m2
    n_obs = int(diams.size)

    if n_obs == 0:
        return ObservedSizeFrequencyResult(
            source_id=catalogue.source_id,
            diameter_definition=diameter_definition,
            survey_area_m2=area_m2,
            nominal_raster_area_m2=catalogue.nominal_raster_area_m2,
            mapped_count=0,
            rejected_or_excluded_counts=excluded,
            equivalent_diameter_summary_m=eq_summary,
            feret_max_summary_m=fer_summary,
            active_summary_m=active_summary,
            mapped_polygon_area_m2=0.0,
            mapped_fractional_area=0.0,
            unioned_occupied_rock_area_m2=unioned_occupied_rock_area_m2,
            unioned_occupied_fractional_area=(unioned_occupied_rock_area_m2 / area_m2) if unioned_occupied_rock_area_m2 is not None else None,
            circular_equivalent_area_m2=0.0,
            circular_fractional_area=0.0,
            total_density_per_m2=0.0,
            total_density_per_100m2=0.0,
            total_density_per_km2=0.0,
            sorted_diameters_m=(),
            cumulative_count_ge_d=(),
            cumulative_density_per_m2=(),
            cumulative_mapped_fractional_area=(),
            bin_ratio=float(bin_ratio),
            log_bins=(),
            notes=("Zero valid mapped boulders satisfied filtering criteria.",),
        )

    # Sort ascending to compute exact empirical survival N(>=D_i)
    order = np.argsort(diams, kind="mergesort")
    d_sorted = diams[order]
    poly_areas = np.asarray(
        [
            float(accepted[i].area_m2)
            if accepted[i].area_m2 is not None
            else float(0.25 * math.pi * d_sorted[k] ** 2)
            for k, i in enumerate(order)
        ],
        dtype=np.float64,
    )
    circ_areas = 0.25 * math.pi * (d_sorted ** 2)

    cum_counts = np.arange(n_obs, 0, -1, dtype=np.int64)
    cum_dens = cum_counts / area_m2
    # Reverse cumsum of areas gives sum_{j >= i} area_j
    cum_poly_area = np.cumsum(poly_areas[::-1])[::-1]
    cum_frac_area = cum_poly_area / area_m2

    # Construct clean power-of-ratio bin grid anchored on d_min..d_max
    d_min = float(d_sorted[0])
    d_max = float(d_sorted[-1])
    k_lo = math.floor(math.log(d_min, bin_ratio))
    k_hi = math.ceil(math.log(d_max, bin_ratio))
    if k_hi <= k_lo:
        k_hi = k_lo + 1
    edges = [bin_ratio ** k for k in range(k_lo, k_hi + 1)]
    if edges[-1] <= d_max:
        edges.append(edges[-1] * bin_ratio)

    bins: list[SizeFrequencyBin] = []
    for i in range(len(edges) - 1):
        lo = float(edges[i])
        hi = float(edges[i + 1])
        width = hi - lo
        in_bin = (d_sorted >= lo) & (d_sorted < hi) if i < len(edges) - 2 else (d_sorted >= lo) & (d_sorted <= hi)
        cnt = int(np.count_nonzero(in_bin))
        ge_mask = d_sorted >= lo
        cum_cnt = int(np.count_nonzero(ge_mask))
        bin_poly = float(poly_areas[in_bin].sum())
        cum_poly = float(poly_areas[ge_mask].sum())
        cum_circ = float(circ_areas[ge_mask].sum())
        bins.append(
            SizeFrequencyBin(
                d_low_m=round(lo, 5),
                d_high_m=round(hi, 5),
                d_mid_geom_m=round(math.sqrt(lo * hi), 5),
                bin_width_m=round(width, 5),
                count=cnt,
                cumulative_count_ge_d_low=cum_cnt,
                differential_density_per_m2_per_m=round(cnt / (area_m2 * width), 8),
                cumulative_density_per_m2=round(cum_cnt / area_m2, 8),
                cumulative_density_per_100m2=round((cum_cnt / area_m2) * 100.0, 6),
                bin_mapped_polygon_area_m2=round(bin_poly, 5),
                cumulative_mapped_fractional_area=round(cum_poly / area_m2, 6),
                cumulative_circular_fractional_area=round(cum_circ / area_m2, 6),
                poisson_count_sigma=round(math.sqrt(cnt), 4),
            )
        )

    total_poly = float(poly_areas.sum())
    total_circ = float(circ_areas.sum())
    notes = (
        f"Survey densities normalized by valid surveyed area {area_m2:.3f} m^2 (not uncorrected nominal raster extent).",
        f"Active diameter definition='{diameter_definition}'; equivalent circular and Feret diameters reported separately without mixing.",
        "Cumulative fractional area computed from mapped polygons (summed without union) alongside circular equivalent comparison.",
    )

    return ObservedSizeFrequencyResult(
        source_id=catalogue.source_id,
        diameter_definition=diameter_definition,
        survey_area_m2=area_m2,
        nominal_raster_area_m2=catalogue.nominal_raster_area_m2,
        mapped_count=n_obs,
        rejected_or_excluded_counts=excluded,
        equivalent_diameter_summary_m=eq_summary,
        feret_max_summary_m=fer_summary,
        active_summary_m=active_summary,
        mapped_polygon_area_m2=total_poly,
        mapped_fractional_area=total_poly / area_m2,
        unioned_occupied_rock_area_m2=unioned_occupied_rock_area_m2,
        unioned_occupied_fractional_area=(unioned_occupied_rock_area_m2 / area_m2) if unioned_occupied_rock_area_m2 is not None else None,
        circular_equivalent_area_m2=total_circ,
        circular_fractional_area=total_circ / area_m2,
        total_density_per_m2=n_obs / area_m2,
        total_density_per_100m2=(n_obs / area_m2) * 100.0,
        total_density_per_km2=(n_obs / area_m2) * 1_000_000.0,
        sorted_diameters_m=tuple(round(float(x), 6) for x in d_sorted),
        cumulative_count_ge_d=tuple(int(x) for x in cum_counts),
        cumulative_density_per_m2=tuple(float(x) for x in cum_dens),
        cumulative_mapped_fractional_area=tuple(float(x) for x in cum_frac_area),
        bin_ratio=float(bin_ratio),
        log_bins=tuple(bins),
        notes=notes,
    )
