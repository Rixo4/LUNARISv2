"""Spatial block bootstrap, measurement perturbation & multi-source uncertainty analysis (Task 11)."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np

from science.population.catalogue import DiameterDefinition, PopulationCatalogue
from science.population.distributions import DistributionFamily
from science.population.fitting import fit_distribution_mle


@dataclass(frozen=True)
class PopulationUncertaintyResult:
    """Explicit uncertainty breakdown distinguishing model-conditional intervals from unquantified bias."""

    family: DistributionFamily
    d_min_m: float
    d_max_m: float | None
    interval_type: str  # "model_conditional_spatial_block_bootstrap" | "deterministic_scenario_sensitivity"
    empirically_validated_predictive_interval: None  # Never fabricated without external unresolved validation!
    n_bootstrap_replicates: int
    n_bootstrap_successful: int
    seed: int
    param_bootstrap_summary: dict[str, dict[str, float | None]]
    extrap_density_03_3m_per_m2_interval: tuple[float | None, float | None]
    extrap_abundance_03_3m_fraction_interval: tuple[float | None, float | None]
    measurement_perturbation_sensitivity: dict[str, Any]
    cutoff_sensitivity_span: dict[str, Any]
    model_choice_sensitivity_span: dict[str, Any]
    quantified_uncertainty_sources: tuple[str, ...]
    unquantified_uncertainty_sources: tuple[str, ...]
    caveat: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def propagate_population_uncertainty(
    catalogue: PopulationCatalogue,
    *,
    diameter_definition: DiameterDefinition = "equivalent_diameter_m",
    family: DistributionFamily = "truncated_power_law",
    d_min_m: float = 3.0,
    d_max_m: float | None = None,
    block_ids_per_record: tuple[int, ...] | np.ndarray | None = None,
    n_bootstrap: int = 80,
    seed: int = 42,
    min_sample_size: int = 20,
    extrap_d_low_m: float = 0.3,
    extrap_d_high_m: float = 3.0,
) -> PopulationUncertaintyResult:
    """Run seeded spatial block bootstrap + measurement quantization + cutoff/model sensitivity."""
    diams, accepted, _ = catalogue.extract_diameters(diameter_definition)
    area_m2 = catalogue.survey_area_m2
    n_all = int(diams.size)

    if block_ids_per_record is not None and len(block_ids_per_record) == n_all:
        blocks = np.asarray(block_ids_per_record, dtype=int)
    else:
        # Fallback spatial grouping into 2x2 quadrants by centroid if available, else chunks
        xs = np.array([r.projected_x_m if r.projected_x_m is not None else float(i) for i, r in enumerate(accepted)], dtype=np.float64)
        ys = np.array([r.projected_y_m if r.projected_y_m is not None else 0.0 for r in accepted], dtype=np.float64)
        mx = float(np.median(xs)) if n_all > 0 else 0.0
        my = float(np.median(ys)) if n_all > 0 else 0.0
        blocks = ((xs >= mx).astype(int) * 2 + (ys >= my).astype(int)) if n_all >= 4 else np.zeros(n_all, dtype=int)

    uniq_blocks = np.unique(blocks)
    n_blocks = int(uniq_blocks.size)
    rng = np.random.default_rng(seed)

    # Map block indices cleanly
    block_slices: list[np.ndarray] = [np.flatnonzero(blocks == blk) for blk in uniq_blocks]

    param_draws: dict[str, list[float]] = {}
    ext_dens_draws: list[float] = []
    ext_ab_draws: list[float] = []
    n_ok = 0

    for _ in range(n_bootstrap):
        sampled_blk_idx = rng.integers(0, n_blocks, size=n_blocks)
        idx_list = [block_slices[k] for k in sampled_blk_idx]
        boot_idx = np.concatenate(idx_list) if idx_list else np.array([], dtype=int)
        if boot_idx.size == 0:
            continue
        boot_d = diams[boot_idx]
        # Note: spatial block bootstrap draws `n_blocks` blocks with total sampled area ~ area_m2
        fit = fit_distribution_mle(
            boot_d,
            family=family,
            d_min_m=d_min_m,
            survey_area_m2=area_m2,
            d_max_m=d_max_m,
            min_sample_size=min_sample_size,
            ks_bootstrap_draws=0,
        )
        if not fit.accepted_fit or fit.model is None:
            continue
        n_ok += 1
        for k, v in fit.model.params.items():
            param_draws.setdefault(k, []).append(float(v))
        ext_d = fit.model.interval_number_density(extrap_d_low_m, min(extrap_d_high_m, fit.model.d_max_m or extrap_d_high_m))
        ext_a = fit.model.interval_projected_fractional_area(extrap_d_low_m, min(extrap_d_high_m, fit.model.d_max_m or extrap_d_high_m))
        if math.isfinite(ext_d):
            ext_dens_draws.append(ext_d)
        if math.isfinite(ext_a):
            ext_ab_draws.append(ext_a)

    param_summary: dict[str, dict[str, float | None]] = {}
    for k, vals in param_draws.items():
        arr = np.asarray(vals, dtype=np.float64)
        param_summary[k] = {
            "median": round(float(np.median(arr)), 5),
            "p05": round(float(np.quantile(arr, 0.05)), 5),
            "p95": round(float(np.quantile(arr, 0.95)), 5),
            "std": round(float(np.std(arr, ddof=1)) if arr.size > 1 else 0.0, 5),
        }

    dens_ci = (
        (round(float(np.quantile(ext_dens_draws, 0.05)), 6), round(float(np.quantile(ext_dens_draws, 0.95)), 6))
        if len(ext_dens_draws) >= 5
        else (None, None)
    )
    ab_ci = (
        (round(float(np.quantile(ext_ab_draws, 0.05)), 6), round(float(np.quantile(ext_ab_draws, 0.95)), 6))
        if len(ext_ab_draws) >= 5
        else (None, None)
    )

    # Deterministic +/- 0.5 px + registration diameter perturbation sensitivity
    uncs = np.array(
        [
            float(r.half_pixel_diameter_uncertainty_m or (0.5 * (r.gsd_m_per_px or 0.0)))
            + float(r.registration_uncertainty_m or 0.0)
            for r in accepted
        ],
        dtype=np.float64,
    )
    meas_sens: dict[str, Any] = {}
    for label, shifted_d in (
        ("lower_bound_minus_0p5px", np.maximum(1e-3, diams - uncs)),
        ("nominal", diams),
        ("upper_bound_plus_0p5px", diams + uncs),
    ):
        f_sh = fit_distribution_mle(
            shifted_d,
            family=family,
            d_min_m=d_min_m,
            survey_area_m2=area_m2,
            d_max_m=d_max_m,
            min_sample_size=min_sample_size,
            ks_bootstrap_draws=0,
        )
        meas_sens[label] = {
            "n_fit": f_sh.fitting_sample_size,
            "accepted": f_sh.accepted_fit,
            "params": {k: round(float(v), 5) for k, v in f_sh.model.params.items()} if f_sh.model else {},
        }

    # Cutoff sensitivity span across d_min_m - 1px, d_min_m, d_min_m + 1px
    step = float(catalogue.gsd_m_per_px or 0.5)
    cut_span: dict[str, Any] = {}
    for c_cand in (max(0.5, d_min_m - step), d_min_m, d_min_m + step):
        f_c = fit_distribution_mle(
            diams,
            family=family,
            d_min_m=c_cand,
            survey_area_m2=area_m2,
            d_max_m=d_max_m,
            min_sample_size=min_sample_size,
            ks_bootstrap_draws=0,
        )
        cut_span[f"d_min_{c_cand:.2f}m"] = {
            "n_fit": f_c.fitting_sample_size,
            "accepted": f_c.accepted_fit,
            "params": {k: round(float(v), 5) for k, v in f_c.model.params.items()} if f_c.model else {},
        }

    # Cross-model extrapolation sensitivity span
    fam_span: dict[str, Any] = {}
    for fam in ("power_law", "exponential", "truncated_power_law", "weibull"):
        f_m = fit_distribution_mle(
            diams,
            family=fam,
            d_min_m=d_min_m,
            survey_area_m2=area_m2,
            d_max_m=d_max_m,
            min_sample_size=min_sample_size,
            ks_bootstrap_draws=0,
        )
        fam_span[fam] = {
            "accepted": f_m.accepted_fit,
            "extrap_density_03_3m_per_m2": round(
                f_m.model.interval_number_density(extrap_d_low_m, min(extrap_d_high_m, f_m.model.d_max_m or extrap_d_high_m)), 6
            )
            if (f_m.accepted_fit and f_m.model)
            else None,
            "extrap_abundance_03_3m_fraction": round(
                f_m.model.interval_projected_fractional_area(extrap_d_low_m, min(extrap_d_high_m, f_m.model.d_max_m or extrap_d_high_m)), 6
            )
            if (f_m.accepted_fit and f_m.model)
            else None,
        }

    quantified = (
        f"Finite sample & spatial clustering variance via {n_blocks}-block spatial bootstrap (seed={seed})",
        "Deterministic +/-0.5 px + registration diameter measurement bound sensitivity",
        "Lower fitting cutoff d_min_m perturbation sensitivity",
        "Cross-family model specification divergence (power-law vs exponential vs truncated power-law vs Weibull)",
    )
    unquantified = (
        "Unknown detection completeness & false-positive contamination rate for unbenchmarked/G1-pending detector",
        "Unknown unresolved SFD slope below optical resolution limit (potential break in power-law slope)",
        "Boulders occluded within shadows or low-contrast regolith regions (~5.8% area on Apollo 17)",
        "Height-dependent tipping/clearance risk (boulder height_m = null in mosaic photometry)",
    )

    return PopulationUncertaintyResult(
        family=family,
        d_min_m=d_min_m,
        d_max_m=d_max_m,
        interval_type="model_conditional_spatial_block_bootstrap" if n_ok >= 5 else "deterministic_scenario_sensitivity",
        empirically_validated_predictive_interval=None,
        n_bootstrap_replicates=n_bootstrap,
        n_bootstrap_successful=n_ok,
        seed=seed,
        param_bootstrap_summary=param_summary,
        extrap_density_03_3m_per_m2_interval=dens_ci,
        extrap_abundance_03_3m_fraction_interval=ab_ci,
        measurement_perturbation_sensitivity=meas_sens,
        cutoff_sensitivity_span=cut_span,
        model_choice_sensitivity_span=fam_span,
        quantified_uncertainty_sources=quantified,
        unquantified_uncertainty_sources=unquantified,
        caveat=(
            "Intervals reflect model-conditional sampling/measurement sensitivity ONLY; "
            "they are NOT empirically validated predictive confidence intervals for true unresolved terrain rocks."
        ),
    )
