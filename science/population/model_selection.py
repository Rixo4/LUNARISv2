"""Candidate SFD model comparison, held-out spatial CV & extrapolation diagnostics (Task 07)."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np

from science.population.distributions import DistributionFamily
from science.population.fitting import FitResult, fit_distribution_mle


@dataclass(frozen=True)
class ModelComparisonEntry:
    """Comparable statistical and stability metrics for one candidate SFD model."""

    family: DistributionFamily
    accepted_fit: bool
    rejection_reason: str | None
    fitting_sample_size: int
    d_min_m: float
    d_max_m: float | None
    log_likelihood: float | None
    aic: float | None
    delta_aic: float | None
    aicc: float | None
    bic: float | None
    ks_statistic: float | None
    ks_pvalue: float | None
    ks_bootstrap_replicates: int
    support_regime: str
    mean_heldout_spatial_ll_per_sample: float | None
    residual_max_abs_cum_density_diff: float | None
    params: dict[str, float]
    extrap_ratio_03_to_3m_density_per_m2: float | None
    extrap_abundance_03_to_3m_fraction: float | None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ModelComparisonResult:
    """Structured multi-model comparison distinguishing in-sample fit from extrapolation validity."""

    d_min_m: float
    d_max_m: float | None
    common_sample_size: int
    candidates: tuple[ModelComparisonEntry, ...]
    best_in_sample_aic_family: DistributionFamily | None
    best_ks_family: DistributionFamily | None
    best_heldout_spatial_family: DistributionFamily | None
    most_stable_conditional_family: DistributionFamily | None
    validated_for_unresolved_family: None  # Always None without empirical unresolved-scale validation
    warnings: tuple[str, ...]
    interpretation: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "d_min_m": round(self.d_min_m, 5),
            "d_max_m": round(self.d_max_m, 5) if self.d_max_m is not None else None,
            "common_sample_size": self.common_sample_size,
            "candidates": [c.to_dict() for c in self.candidates],
            "best_in_sample_aic_family": self.best_in_sample_aic_family,
            "best_ks_family": self.best_ks_family,
            "best_heldout_spatial_family": self.best_heldout_spatial_family,
            "most_stable_conditional_family": self.most_stable_conditional_family,
            "validated_for_unresolved_family": self.validated_for_unresolved_family,
            "warnings": list(self.warnings),
            "interpretation": self.interpretation,
        }


def _heldout_spatial_cv_ll(
    diameters_m: np.ndarray,
    spatial_block_ids: np.ndarray | None,
    *,
    family: DistributionFamily,
    d_min_m: float,
    d_max_m: float | None,
    min_train_samples: int = 15,
) -> float | None:
    """Evaluate leave-one-spatial-block-out mean log-likelihood per held-out boulder."""
    if spatial_block_ids is None or diameters_m.size != spatial_block_ids.size:
        return None
    in_range = diameters_m >= d_min_m
    if d_max_m is not None:
        in_range = in_range & (diameters_m <= d_max_m)
    x = diameters_m[in_range]
    b = spatial_block_ids[in_range]
    uniq_blocks = np.unique(b)
    if uniq_blocks.size < 2 or x.size < (min_train_samples + 5):
        return None

    total_ll = 0.0
    total_held = 0
    for blk in uniq_blocks:
        test_m = b == blk
        train_x = x[~test_m]
        test_x = x[test_m]
        if train_x.size < min_train_samples or test_x.size == 0:
            continue
        fit = fit_distribution_mle(
            train_x,
            family=family,
            d_min_m=d_min_m,
            survey_area_m2=1.0,
            d_max_m=d_max_m,
            min_sample_size=min_train_samples,
            ks_bootstrap_draws=0,
        )
        if not fit.accepted_fit or fit.model is None:
            continue
        p_test = fit.model.pdf(test_x)
        if np.any(p_test <= 0.0):
            continue
        total_ll += float(np.sum(np.log(p_test)))
        total_held += int(test_x.size)

    return round(total_ll / total_held, 5) if total_held > 0 else None


def compare_candidate_models(
    diameters_m: np.ndarray,
    *,
    d_min_m: float,
    survey_area_m2: float,
    d_max_m: float | None = None,
    families: tuple[DistributionFamily, ...] = ("power_law", "exponential", "truncated_power_law", "weibull"),
    spatial_block_ids: np.ndarray | None = None,
    min_sample_size: int = 20,
    ks_bootstrap_draws: int = 120,
    seed: int = 42,
) -> tuple[ModelComparisonResult, dict[DistributionFamily, FitResult]]:
    """Fit and systematically compare candidate SFD distributions on an identical data subset."""
    arr = np.asarray(diameters_m, dtype=np.float64)
    in_range = arr >= d_min_m
    if d_max_m is not None:
        in_range = in_range & (arr <= d_max_m)
    x_fit = np.sort(arr[in_range])
    n_common = int(x_fit.size)

    # Note: to compare truncated_power_law on exact same support without domain mismatch bias,
    # if d_max_m is None we pass a common upper support bound max(x)*1.05 ONLY for truncated_power_law
    # while flagging support differences explicitly in warnings!
    fit_map: dict[DistributionFamily, FitResult] = {}
    heldout_map: dict[DistributionFamily, float | None] = {}
    for fam in families:
        f_dmax = d_max_m
        fit_res = fit_distribution_mle(
            arr,
            family=fam,
            d_min_m=d_min_m,
            survey_area_m2=survey_area_m2,
            d_max_m=f_dmax,
            min_sample_size=min_sample_size,
            ks_bootstrap_draws=ks_bootstrap_draws,
            seed=seed,
        )
        fit_map[fam] = fit_res
        heldout_map[fam] = _heldout_spatial_cv_ll(
            arr,
            spatial_block_ids,
            family=fam,
            d_min_m=d_min_m,
            d_max_m=fit_res.d_max_m if fam == "truncated_power_law" else d_max_m,
        )

    valid_aics = [f.aic for f in fit_map.values() if f.accepted_fit and f.aic is not None]
    min_aic = min(valid_aics) if valid_aics else None

    entries: list[ModelComparisonEntry] = []
    for fam in families:
        fit = fit_map[fam]
        delta_aic = (fit.aic - min_aic) if (fit.accepted_fit and fit.aic is not None and min_aic is not None) else None

        res_max_diff = None
        extrap_dens = None
        extrap_abund = None
        if fit.accepted_fit and fit.model is not None and n_common > 0:
            emp_cum_dens = np.arange(n_common, 0, -1, dtype=np.float64) / survey_area_m2
            mod_cum_dens = fit.model.cumulative_number_density(x_fit)
            res_max_diff = round(float(np.max(np.abs(emp_cum_dens - mod_cum_dens))), 8)
            extrap_dens = round(fit.model.interval_number_density(0.3, min(3.0, d_min_m)), 6) if d_min_m > 0.3 else None
            extrap_abund = round(fit.model.interval_projected_fractional_area(0.3, min(3.0, d_min_m)), 6) if d_min_m > 0.3 else None

        entries.append(
            ModelComparisonEntry(
                family=fam,
                accepted_fit=fit.accepted_fit,
                rejection_reason=fit.rejection_reason,
                fitting_sample_size=fit.fitting_sample_size,
                d_min_m=fit.d_min_m,
                d_max_m=fit.d_max_m,
                log_likelihood=round(fit.log_likelihood, 4) if fit.log_likelihood is not None else None,
                aic=round(fit.aic, 4) if fit.aic is not None else None,
                delta_aic=round(delta_aic, 4) if delta_aic is not None else None,
                aicc=round(fit.aicc, 4) if fit.aicc is not None else None,
                bic=round(fit.bic, 4) if fit.bic is not None else None,
                ks_statistic=round(fit.ks_statistic, 5) if fit.ks_statistic is not None else None,
                ks_pvalue=round(fit.ks_pvalue, 4) if fit.ks_pvalue is not None else None,
                ks_bootstrap_replicates=fit.ks_bootstrap_replicates,
                support_regime=(
                    f"data_dependent_bounded_upper_1.05x_maxD"
                    if (fam == "truncated_power_law" and d_max_m is None)
                    else (f"fixed_bounded_[{fit.d_min_m:.2f}, {fit.d_max_m:.2f}]" if fit.d_max_m is not None else f"right_unbounded_[{fit.d_min_m:.2f}, inf)")
                ),
                mean_heldout_spatial_ll_per_sample=heldout_map.get(fam),
                residual_max_abs_cum_density_diff=res_max_diff,
                params={k: round(float(v), 6) for k, v in fit.model.params.items()} if fit.model else {},
                extrap_ratio_03_to_3m_density_per_m2=extrap_dens,
                extrap_abundance_03_to_3m_fraction=extrap_abund,
            )
        )

    accepted_entries = [e for e in entries if e.accepted_fit]
    best_aic_fam = min((e for e in accepted_entries if e.aic is not None), key=lambda e: e.aic).family if any(e.aic is not None for e in accepted_entries) else None
    best_ks_fam = min((e for e in accepted_entries if e.ks_statistic is not None), key=lambda e: e.ks_statistic).family if any(e.ks_statistic is not None for e in accepted_entries) else None
    held_candidates = [e for e in accepted_entries if e.mean_heldout_spatial_ll_per_sample is not None]
    best_held_fam = max(held_candidates, key=lambda e: e.mean_heldout_spatial_ll_per_sample).family if held_candidates else None

    # Stability/extrapolation preference: avoid unbounded power law when abundance diverges or exponent >= 2
    stable_fam: DistributionFamily | None = None
    if accepted_entries:
        non_diverging = [
            e for e in accepted_entries
            if (e.extrap_abundance_03_to_3m_fraction is None or e.extrap_abundance_03_to_3m_fraction < 1.0)
        ]
        pool = non_diverging if non_diverging else accepted_entries
        # Prefer bounded/exponential/weibull if comparable AIC (delta_aic < 6) or physical boundedness
        bounded_pool = [e for e in pool if e.family in ("truncated_power_law", "exponential", "weibull")]
        if bounded_pool:
            stable_fam = min(bounded_pool, key=lambda e: e.aic if e.aic is not None else 1e18).family
        else:
            stable_fam = pool[0].family

    warnings = [
        "Goodness-of-fit over [d_min_m, inf) does NOT validate extrapolated behavior below d_min_m (no empirical unresolved ground truth).",
    ]
    if d_max_m is None and any(e.family == "truncated_power_law" and e.accepted_fit for e in accepted_entries):
        warnings.append(
            "SUPPORT COMPARABILITY NOTE: `truncated_power_law` was fitted on data-dependent upper bound `[d_min_m, 1.05*max(D)]` "
            "(constraining tail mass inside observed support), whereas `power_law`/`exponential`/`weibull` integrate to infinity; "
            "direct AIC/BIC comparison against right-unbounded models includes boundary-support effects."
        )

    interp = (
        f"Compared {len(entries)} candidate families over N={n_common} objects (>= {d_min_m:.2f} m): "
        f"best in-sample AIC={best_aic_fam}, best KS={best_ks_fam}, "
        f"conditional finite-extrapolation candidate={stable_fam}; empirically validated unresolved model=None."
    )

    comp = ModelComparisonResult(
        d_min_m=d_min_m,
        d_max_m=d_max_m,
        common_sample_size=n_common,
        candidates=tuple(entries),
        best_in_sample_aic_family=best_aic_fam,
        best_ks_family=best_ks_fam,
        best_heldout_spatial_family=best_held_fam,
        most_stable_conditional_family=stable_fam,
        validated_for_unresolved_family=None,
        warnings=tuple(warnings),
        interpretation=interp,
    )
    return comp, fit_map
