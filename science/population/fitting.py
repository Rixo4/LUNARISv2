"""Statistically defensible MLE, truncated MLE, completeness-aware fitting & GOF diagnostics (Task 06)."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any, Callable

import numpy as np
from scipy import optimize, stats

from science.population.distributions import (
    DistributionFamily,
    PopulationDistributionModel,
    make_exponential_model,
    make_power_law_model,
    make_weibull_model,
)


@dataclass(frozen=True)
class FitResult:
    """Complete parametric MLE & goodness-of-fit outcome with explicit failure handling."""

    family: DistributionFamily
    converged: bool
    accepted_fit: bool
    rejection_reason: str | None
    fitting_sample_size: int
    d_min_m: float
    d_max_m: float | None
    survey_area_m2: float
    method: str
    completeness_corrected: bool
    model: PopulationDistributionModel | None
    parameter_se: dict[str, float | None]
    log_likelihood: float | None
    aic: float | None
    aicc: float | None
    bic: float | None
    ks_statistic: float | None
    ks_pvalue: float | None
    ks_bootstrap_replicates: int
    diag_cum_loglog_ols_b: float | None
    assumptions: tuple[str, ...]
    warnings: tuple[str, ...]

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "family": self.family,
            "converged": self.converged,
            "accepted_fit": self.accepted_fit,
            "rejection_reason": self.rejection_reason,
            "fitting_sample_size": self.fitting_sample_size,
            "d_min_m": round(self.d_min_m, 5),
            "d_max_m": round(self.d_max_m, 5) if self.d_max_m is not None else None,
            "survey_area_m2": round(self.survey_area_m2, 3),
            "method": self.method,
            "completeness_corrected": self.completeness_corrected,
            "params": {k: round(float(v), 6) for k, v in self.model.params.items()} if self.model is not None else {},
            "n_ref_per_m2": round(self.model.n_ref_per_m2, 8) if self.model is not None else None,
            "parameter_se": {k: (round(float(v), 6) if v is not None else None) for k, v in self.parameter_se.items()},
            "log_likelihood": round(self.log_likelihood, 4) if self.log_likelihood is not None else None,
            "aic": round(self.aic, 4) if self.aic is not None else None,
            "aicc": round(self.aicc, 4) if self.aicc is not None else None,
            "bic": round(self.bic, 4) if self.bic is not None else None,
            "ks_statistic": round(self.ks_statistic, 5) if self.ks_statistic is not None else None,
            "ks_pvalue": round(self.ks_pvalue, 4) if self.ks_pvalue is not None else None,
            "ks_bootstrap_replicates": self.ks_bootstrap_replicates,
            "diag_cum_loglog_ols_b": round(self.diag_cum_loglog_ols_b, 4) if self.diag_cum_loglog_ols_b is not None else None,
            "assumptions": list(self.assumptions),
            "warnings": list(self.warnings),
        }


def _compute_aic_aicc_bic(ll: float, k_params: int, n: int) -> tuple[float, float | None, float]:
    aic = 2.0 * k_params - 2.0 * ll
    aicc = aic + (2.0 * k_params * (k_params + 1)) / (n - k_params - 1) if n > (k_params + 1) else None
    bic = k_params * math.log(n) - 2.0 * ll
    return aic, aicc, bic


def _diag_cum_loglog_ols(x: np.ndarray) -> float | None:
    """Secondary diagnostic ONLY: unweighted cumulative log-log OLS (dependent points, not primary inference)."""
    if x.size < 3:
        return None
    xs = np.sort(x)
    # Use unique sizes with cumulative count >= x
    uniq, counts = np.unique(xs, return_counts=True)
    cum = np.cumsum(counts[::-1])[::-1]
    # Exclude tail count=1 point distortion optionally or keep full
    if uniq.size < 3:
        return None
    lx = np.log(uniq)
    ly = np.log(cum)
    slope, _, _, _, _ = stats.linregress(lx, ly)
    return float(-slope) if math.isfinite(slope) else None


def _ks_and_parametric_p(
    x: np.ndarray,
    model: PopulationDistributionModel,
    *,
    n_boot: int = 200,
    seed: int = 42,
) -> tuple[float, float | None]:
    """Compute exact continuous 1-sample KS statistic vs fitted CDF and seeded Monte Carlo p-value."""
    xs = np.sort(x)
    n = xs.size
    cdf_vals = 1.0 - model.survival(xs)
    # Exact two-sided KS D = max(i/n - F(x_i), F(x_i) - (i-1)/n)
    i_vals = np.arange(1, n + 1, dtype=np.float64)
    d_plus = np.max(i_vals / n - cdf_vals)
    d_minus = np.max(cdf_vals - (i_vals - 1.0) / n)
    ks_obs = float(max(d_plus, d_minus))

    if n_boot <= 0 or n < 5:
        return ks_obs, None

    rng = np.random.default_rng(seed)
    ge_count = 0
    valid_boots = 0
    for _ in range(n_boot):
        u = rng.uniform(1e-12, 1.0 - 1e-12, size=n)
        synth = _sample_from_model_u(model, u)
        if synth is None or synth.size < n:
            continue
        refit = _fast_refit_for_ks(synth, model.family, model.d_min_m, model.d_max_m)
        if refit is None:
            continue
        valid_boots += 1
        ss = np.sort(synth)
        scdf = 1.0 - refit.survival(ss)
        sd_obs = float(max(np.max(i_vals / n - scdf), np.max(scdf - (i_vals - 1.0) / n)))
        if sd_obs >= ks_obs:
            ge_count += 1
    if valid_boots == 0:
        return ks_obs, None
    # Finite-simulation unbiased Monte Carlo p-value (North et al. 2002 / Davison & Hinkley 1997): (r + 1) / (B + 1)
    return ks_obs, float((ge_count + 1) / (valid_boots + 1))


def _sample_from_model_u(model: PopulationDistributionModel, u: np.ndarray) -> np.ndarray | None:
    """Inverse-CDF exact sampler on `[d_min_m, d_max_m]` for KS bootstrap."""
    d0 = model.d_min_m
    d1 = model.d_max_m
    if model.family == "power_law":
        b = float(model.params["b"])
        return d0 * ((1.0 - u) ** (-1.0 / b))
    if model.family == "exponential":
        lam = float(model.params["lambda_per_m"])
        return d0 - np.log(1.0 - u) / lam
    if model.family == "truncated_power_law":
        assert d1 is not None
        b = float(model.params["b"])
        if abs(b) < 1e-8:
            return d0 * ((d1 / d0) ** u)
        t0 = d0 ** (-b)
        t1 = d1 ** (-b)
        return (t0 - u * (t0 - t1)) ** (-1.0 / b)
    if model.family == "weibull":
        k = float(model.params["k_shape"])
        scale = float(model.params["scale_m"])
        base = (d0 / scale) ** k
        if d1 is None:
            return scale * ((base - np.log(1.0 - u)) ** (1.0 / k))
        s_hi = math.exp(-((d1 / scale) ** k) + base)
        target_s = 1.0 - u * (1.0 - s_hi)
        return scale * ((base - np.log(np.clip(target_s, 1e-300, 1.0))) ** (1.0 / k))
    return None


def _fast_refit_for_ks(
    x: np.ndarray,
    family: DistributionFamily,
    d_min_m: float,
    d_max_m: float | None,
) -> PopulationDistributionModel | None:
    """Fast parameter-only refit inside parametric KS bootstrap."""
    n = x.size
    if family == "power_law":
        s_log = float(np.sum(np.log(x / d_min_m)))
        if s_log <= 0:
            return None
        return make_power_law_model(d_min_m=d_min_m, b=n / s_log, n_ref_per_m2=1.0)
    if family == "exponential":
        s_diff = float(np.sum(x - d_min_m))
        if s_diff <= 0:
            return None
        return make_exponential_model(d_min_m=d_min_m, lambda_per_m=n / s_diff, n_ref_per_m2=1.0)
    if family == "truncated_power_law" and d_max_m is not None:
        lx = np.log(x)
        res = optimize.minimize_scalar(
            lambda b: -_truncated_power_law_ll(lx, b, d_min_m, d_max_m),
            bounds=(0.05, 12.0),
            method="bounded",
        )
        if not res.success:
            return None
        return make_power_law_model(d_min_m=d_min_m, b=float(res.x), n_ref_per_m2=1.0, d_max_m=d_max_m)
    if family == "weibull":
        res = optimize.minimize(
            lambda th: -_weibull_truncated_ll(x, math.exp(th[0]), math.exp(th[1]), d_min_m, d_max_m),
            x0=np.array([0.0, math.log(max(float(np.mean(x)), d_min_m))], dtype=np.float64),
            method="Nelder-Mead",
            options={"maxiter": 200},
        )
        if not res.success:
            return None
        return make_weibull_model(
            d_min_m=d_min_m,
            k_shape=math.exp(float(res.x[0])),
            scale_m=math.exp(float(res.x[1])),
            n_ref_per_m2=1.0,
            d_max_m=d_max_m,
        )
    return None


def _truncated_power_law_ll(lx: np.ndarray, b: float, d_min_m: float, d_max_m: float) -> float:
    n = lx.size
    if abs(b) < 1e-8:
        log_norm = math.log(math.log(d_max_m / d_min_m))
        return float(-n * log_norm - np.sum(lx))
    denom = (d_min_m ** (-b)) - (d_max_m ** (-b))
    if denom <= 0.0 or b <= 0.0:
        return -1e18
    return float(n * math.log(b) - n * math.log(denom) - (b + 1.0) * np.sum(lx))


def _weibull_truncated_ll(
    x: np.ndarray,
    k_shape: float,
    scale_m: float,
    d_min_m: float,
    d_max_m: float | None,
) -> float:
    if k_shape <= 0.0 or scale_m <= 0.0 or not (math.isfinite(k_shape) and math.isfinite(scale_m)):
        return -1e18
    base = (d_min_m / scale_m) ** k_shape
    norm = 1.0
    if d_max_m is not None:
        norm = 1.0 - math.exp(-((d_max_m / scale_m) ** k_shape) + base)
        if norm <= 1e-300:
            return -1e18
    scaled = x / scale_m
    ll = np.sum(
        math.log(k_shape / scale_m)
        + (k_shape - 1.0) * np.log(scaled)
        - (scaled ** k_shape)
        + base
        - math.log(norm)
    )
    return float(ll) if math.isfinite(ll) else -1e18


def _reject_fit(
    *,
    family: DistributionFamily,
    n_fit: int,
    d_min_m: float,
    d_max_m: float | None,
    survey_area_m2: float,
    method: str,
    completeness_corrected: bool,
    reason: str,
    warnings: list[str] | None = None,
) -> FitResult:
    return FitResult(
        family=family,
        converged=False,
        accepted_fit=False,
        rejection_reason=reason,
        fitting_sample_size=n_fit,
        d_min_m=d_min_m,
        d_max_m=d_max_m,
        survey_area_m2=survey_area_m2,
        method=method,
        completeness_corrected=completeness_corrected,
        model=None,
        parameter_se={},
        log_likelihood=None,
        aic=None,
        aicc=None,
        bic=None,
        ks_statistic=None,
        ks_pvalue=None,
        ks_bootstrap_replicates=0,
        diag_cum_loglog_ols_b=None,
        assumptions=(),
        warnings=tuple(warnings or []),
    )


def fit_distribution_mle(
    diameters_m: np.ndarray,
    *,
    family: DistributionFamily,
    d_min_m: float,
    survey_area_m2: float,
    d_max_m: float | None = None,
    min_sample_size: int = 20,
    completeness_fn: Callable[[np.ndarray], np.ndarray] | None = None,
    ks_bootstrap_draws: int = 200,
    seed: int = 42,
) -> FitResult:
    """Fit candidate boulder SFD over `[d_min_m, d_max_m]` using continuous (or weighted) MLE."""
    if not math.isfinite(d_min_m) or d_min_m <= 0.0:
        raise ValueError(f"d_min_m must be finite and > 0 (got {d_min_m})")
    if d_max_m is not None and (not math.isfinite(d_max_m) or d_max_m <= d_min_m):
        raise ValueError(f"d_max_m must be finite and > d_min_m (got {d_max_m})")
    if not math.isfinite(survey_area_m2) or survey_area_m2 <= 0.0:
        raise ValueError(f"survey_area_m2 must be > 0 (got {survey_area_m2})")

    arr = np.asarray(diameters_m, dtype=np.float64)
    if arr.size == 0 or np.any(~np.isfinite(arr)) or np.any(arr <= 0.0):
        return _reject_fit(
            family=family,
            n_fit=0,
            d_min_m=d_min_m,
            d_max_m=d_max_m,
            survey_area_m2=survey_area_m2,
            method="continuous_mle",
            completeness_corrected=completeness_fn is not None,
            reason="No valid strictly positive finite diameters available for fitting.",
        )

    mask = arr >= d_min_m
    if d_max_m is not None:
        mask = mask & (arr <= d_max_m)
    x = np.sort(arr[mask])
    n = int(x.size)

    if n < min_sample_size:
        return _reject_fit(
            family=family,
            n_fit=n,
            d_min_m=d_min_m,
            d_max_m=d_max_m,
            survey_area_m2=survey_area_m2,
            method="continuous_mle",
            completeness_corrected=completeness_fn is not None,
            reason=f"Insufficient fitting samples ({n} < min_sample_size={min_sample_size}) on [{d_min_m:.3f}, {d_max_m or 'inf'}].",
        )
    if float(x[-1] - x[0]) < 1e-9:
        return _reject_fit(
            family=family,
            n_fit=n,
            d_min_m=d_min_m,
            d_max_m=d_max_m,
            survey_area_m2=survey_area_m2,
            method="continuous_mle",
            completeness_corrected=completeness_fn is not None,
            reason="Zero variance in fitting diameters (degenerate sample).",
        )

    warnings: list[str] = []
    assumptions = [
        f"Continuous domain MLE conditioned on [{d_min_m:.4f}, {d_max_m if d_max_m is not None else 'inf'}) m.",
        "Assumes detections within fitting range reflect independent draws from conditional distribution.",
    ]

    # Completeness-corrected MLE if empirically supplied (and strictly positive in domain)
    if completeness_fn is not None:
        c_obs = np.asarray(completeness_fn(x), dtype=np.float64)
        if np.any(~np.isfinite(c_obs)) or np.any(c_obs <= 0.0) or np.any(c_obs > 1.0 + 1e-6):
            return _reject_fit(
                family=family,
                n_fit=n,
                d_min_m=d_min_m,
                d_max_m=d_max_m,
                survey_area_m2=survey_area_m2,
                method="completeness_weighted_mle",
                completeness_corrected=True,
                reason="Supplied completeness_fn returned invalid/non-positive probabilities in fitting interval.",
            )
        assumptions.append("Includes explicit empirical completeness curve weighting p_obs(D) propto c(D)*f(D).")
        return _fit_with_completeness_mle(
            x=x,
            c_obs=c_obs,
            completeness_fn=completeness_fn,
            family=family,
            d_min_m=d_min_m,
            d_max_m=d_max_m,
            survey_area_m2=survey_area_m2,
            assumptions=tuple(assumptions),
            warnings=warnings,
        )

    n_ref_per_m2 = float(n / survey_area_m2)
    diag_ols = _diag_cum_loglog_ols(x)
    if diag_ols is not None:
        warnings.append(
            f"Diagnostic cumulative log-log OLS slope ({diag_ols:.3f}) reported strictly for comparison; cumulative points are dependent."
        )

    if family == "power_law":
        s_log = float(np.sum(np.log(x / d_min_m)))
        if s_log <= 0.0:
            return _reject_fit(
                family=family, n_fit=n, d_min_m=d_min_m, d_max_m=d_max_m,
                survey_area_m2=survey_area_m2, method="continuous_mle",
                completeness_corrected=False, reason="Non-positive log-diameter sum for power-law MLE.",
            )
        b_hat = float(n / s_log)
        if not math.isfinite(b_hat) or b_hat <= 0.0 or b_hat > 25.0:
            return _reject_fit(
                family=family, n_fit=n, d_min_m=d_min_m, d_max_m=d_max_m,
                survey_area_m2=survey_area_m2, method="continuous_mle",
                completeness_corrected=False, reason=f"Unstable power-law exponent estimate b={b_hat:.4f}.",
            )
        model = make_power_law_model(d_min_m=d_min_m, b=b_hat, n_ref_per_m2=n_ref_per_m2)
        se = {"b": float(b_hat / math.sqrt(n))}
        ll = float(np.sum(np.log(np.maximum(model.pdf(x), 1e-300))))
        k_params = 1

    elif family == "exponential":
        s_diff = float(np.sum(x - d_min_m))
        if s_diff <= 0.0:
            return _reject_fit(
                family=family, n_fit=n, d_min_m=d_min_m, d_max_m=d_max_m,
                survey_area_m2=survey_area_m2, method="continuous_mle",
                completeness_corrected=False, reason="Non-positive shifted diameter sum for exponential MLE.",
            )
        lam_hat = float(n / s_diff)
        if not math.isfinite(lam_hat) or lam_hat <= 0.0:
            return _reject_fit(
                family=family, n_fit=n, d_min_m=d_min_m, d_max_m=d_max_m,
                survey_area_m2=survey_area_m2, method="continuous_mle",
                completeness_corrected=False, reason=f"Invalid exponential parameter lambda={lam_hat}.",
            )
        model = make_exponential_model(d_min_m=d_min_m, lambda_per_m=lam_hat, n_ref_per_m2=n_ref_per_m2)
        se = {"lambda_per_m": float(lam_hat / math.sqrt(n))}
        ll = float(np.sum(np.log(np.maximum(model.pdf(x), 1e-300))))
        k_params = 1

    elif family == "truncated_power_law":
        d_hi = float(d_max_m) if d_max_m is not None else float(x[-1] * 1.05)
        if d_max_m is None:
            warnings.append(f"d_max_m not specified; truncated power-law upper limit set to 1.05 * max(D) = {d_hi:.3f} m.")
        lx = np.log(x)
        res = optimize.minimize_scalar(
            lambda b: -_truncated_power_law_ll(lx, b, d_min_m, d_hi),
            bounds=(0.05, 15.0),
            method="bounded",
        )
        if not res.success or not math.isfinite(float(res.x)):
            return _reject_fit(
                family=family, n_fit=n, d_min_m=d_min_m, d_max_m=d_hi,
                survey_area_m2=survey_area_m2, method="truncated_mle",
                completeness_corrected=False, reason="Truncated power-law optimizer failed to converge.",
            )
        b_hat = float(res.x)
        if b_hat >= 14.9:
            return _reject_fit(
                family=family, n_fit=n, d_min_m=d_min_m, d_max_m=d_hi,
                survey_area_m2=survey_area_m2, method="truncated_mle",
                completeness_corrected=False, reason="Truncated power-law exponent hit optimization boundary (>= 14.9).",
            )
        model = make_power_law_model(d_min_m=d_min_m, b=b_hat, n_ref_per_m2=n_ref_per_m2, d_max_m=d_hi)
        ll = float(_truncated_power_law_ll(lx, b_hat, d_min_m, d_hi))
        # Numeric second derivative Fisher SE
        eps = 1e-4
        ll_p = _truncated_power_law_ll(lx, b_hat + eps, d_min_m, d_hi)
        ll_m = _truncated_power_law_ll(lx, max(1e-4, b_hat - eps), d_min_m, d_hi)
        d2 = (ll_p - 2.0 * ll + ll_m) / (eps ** 2)
        b_se = float(1.0 / math.sqrt(-d2)) if d2 < -1e-12 else None
        se = {"b": b_se}
        k_params = 1 if d_max_m is not None else 2
        d_max_m = d_hi

    elif family == "weibull":
        init_scale = max(float(np.mean(x)), d_min_m * 1.1)
        res = optimize.minimize(
            lambda th: -_weibull_truncated_ll(x, math.exp(th[0]), math.exp(th[1]), d_min_m, d_max_m),
            x0=np.array([0.0, math.log(init_scale)], dtype=np.float64),
            method="L-BFGS-B",
            bounds=[(-2.5, 2.5), (math.log(d_min_m * 0.05), math.log(max(x[-1] * 20.0, d_min_m * 10.0)))],
        )
        if not res.success or not np.all(np.isfinite(res.x)):
            return _reject_fit(
                family=family, n_fit=n, d_min_m=d_min_m, d_max_m=d_max_m,
                survey_area_m2=survey_area_m2, method="truncated_weibull_mle",
                completeness_corrected=False, reason="Left-truncated Weibull MLE failed to converge.",
            )
        k_hat = float(math.exp(res.x[0]))
        s_hat = float(math.exp(res.x[1]))
        model = make_weibull_model(d_min_m=d_min_m, k_shape=k_hat, scale_m=s_hat, n_ref_per_m2=n_ref_per_m2, d_max_m=d_max_m)
        ll = float(_weibull_truncated_ll(x, k_hat, s_hat, d_min_m, d_max_m))
        se = {"k_shape": None, "scale_m": None}
        k_params = 2
    else:
        raise ValueError(f"Unsupported distribution family: {family}")

    aic, aicc, bic = _compute_aic_aicc_bic(ll, k_params, n)
    ks_stat, ks_p = _ks_and_parametric_p(x, model, n_boot=ks_bootstrap_draws, seed=seed)

    return FitResult(
        family=family,
        converged=True,
        accepted_fit=True,
        rejection_reason=None,
        fitting_sample_size=n,
        d_min_m=d_min_m,
        d_max_m=d_max_m,
        survey_area_m2=survey_area_m2,
        method="truncated_mle" if family in ("truncated_power_law", "weibull") else "continuous_mle",
        completeness_corrected=False,
        model=model,
        parameter_se=se,
        log_likelihood=ll,
        aic=aic,
        aicc=aicc,
        bic=bic,
        ks_statistic=ks_stat,
        ks_pvalue=ks_p,
        ks_bootstrap_replicates=int(ks_bootstrap_draws),
        diag_cum_loglog_ols_b=diag_ols,
        assumptions=tuple(assumptions),
        warnings=tuple(warnings),
    )


def _fit_with_completeness_mle(
    *,
    x: np.ndarray,
    c_obs: np.ndarray,
    completeness_fn: Callable[[np.ndarray], np.ndarray],
    family: DistributionFamily,
    d_min_m: float,
    d_max_m: float | None,
    survey_area_m2: float,
    assumptions: tuple[str, ...],
    warnings: list[str],
) -> FitResult:
    """Fit parametric SFD adjusted for known completeness `c(D)` via normalized likelihood."""
    n = int(x.size)
    hi = float(d_max_m) if d_max_m is not None else float(max(x[-1] * 5.0, d_min_m * 10.0))
    u_grid = np.linspace(math.log(d_min_m), math.log(hi), 1200, dtype=np.float64)
    d_grid = np.exp(u_grid)
    c_grid = np.clip(np.asarray(completeness_fn(d_grid), dtype=np.float64), 1e-6, 1.0)

    def _build(p1: float, p2: float | None = None) -> PopulationDistributionModel:
        if family == "power_law":
            return make_power_law_model(d_min_m=d_min_m, b=p1, n_ref_per_m2=1.0)
        if family == "truncated_power_law":
            return make_power_law_model(d_min_m=d_min_m, b=p1, n_ref_per_m2=1.0, d_max_m=hi)
        if family == "exponential":
            return make_exponential_model(d_min_m=d_min_m, lambda_per_m=p1, n_ref_per_m2=1.0)
        return make_weibull_model(d_min_m=d_min_m, k_shape=p1, scale_m=float(p2 or 1.0), n_ref_per_m2=1.0, d_max_m=d_max_m)

    def _neg_ll(theta: float | np.ndarray) -> float:
        if family == "weibull":
            assert isinstance(theta, np.ndarray)
            m = _build(math.exp(float(theta[0])), math.exp(float(theta[1])))
        else:
            m = _build(float(theta))
        norm_integrand = c_grid * m.pdf(d_grid) * d_grid
        norm_z = float(np.trapezoid(norm_integrand, u_grid))
        if not math.isfinite(norm_z) or norm_z <= 1e-300:
            return 1e18
        p_obs = np.maximum(c_obs * m.pdf(x) / norm_z, 1e-300)
        return float(-np.sum(np.log(p_obs)))

    if family in ("power_law", "truncated_power_law", "exponential"):
        res = optimize.minimize_scalar(_neg_ll, bounds=(0.05, 10.0), method="bounded")
        if not res.success:
            return _reject_fit(
                family=family, n_fit=n, d_min_m=d_min_m, d_max_m=d_max_m,
                survey_area_m2=survey_area_m2, method="completeness_weighted_mle",
                completeness_corrected=True, reason="Completeness-weighted MLE failed to converge.",
            )
        p_opt = float(res.x)
        m_unit = _build(p_opt)
        ll = float(-res.fun)
        k_p = 1
        se_key = "lambda_per_m" if family == "exponential" else "b"
        se = {se_key: float(p_opt / math.sqrt(n))}
    else:
        res = optimize.minimize(
            _neg_ll,
            x0=np.array([0.0, math.log(max(float(np.mean(x)), d_min_m))], dtype=np.float64),
            method="Nelder-Mead",
        )
        if not res.success:
            return _reject_fit(
                family=family, n_fit=n, d_min_m=d_min_m, d_max_m=d_max_m,
                survey_area_m2=survey_area_m2, method="completeness_weighted_mle",
                completeness_corrected=True, reason="Completeness-weighted Weibull MLE failed to converge.",
            )
        p1, p2 = math.exp(float(res.x[0])), math.exp(float(res.x[1]))
        m_unit = _build(p1, p2)
        ll = float(-res.fun)
        k_p = 2
        se = {"k_shape": None, "scale_m": None}

    # Completeness-corrected cumulative number density at d_min_m = sum(1 / c(D_i)) / area
    n_corr_per_m2 = float(np.sum(1.0 / np.clip(c_obs, 1e-6, 1.0)) / survey_area_m2)
    final_model = PopulationDistributionModel(
        family=m_unit.family,
        d_min_m=m_unit.d_min_m,
        d_max_m=m_unit.d_max_m,
        n_ref_per_m2=n_corr_per_m2,
        params=m_unit.params,
        parameter_units=m_unit.parameter_units,
        normalization_note=m_unit.normalization_note + " Scaled by Horvitz-Thompson sum(1/c(D_i))/A.",
        domain_note=m_unit.domain_note,
    )
    aic, aicc, bic = _compute_aic_aicc_bic(ll, k_p, n)
    return FitResult(
        family=family,
        converged=True,
        accepted_fit=True,
        rejection_reason=None,
        fitting_sample_size=n,
        d_min_m=d_min_m,
        d_max_m=d_max_m,
        survey_area_m2=survey_area_m2,
        method="completeness_weighted_mle",
        completeness_corrected=True,
        model=final_model,
        parameter_se=se,
        log_likelihood=ll,
        aic=aic,
        aicc=aicc,
        bic=bic,
        ks_statistic=None,
        ks_pvalue=None,
        ks_bootstrap_replicates=0,
        diag_cum_loglog_ols_b=_diag_cum_loglog_ols(x),
        assumptions=assumptions,
        warnings=tuple(warnings),
    )


def sweep_lower_cutoff_sensitivity(
    diameters_m: np.ndarray,
    *,
    cutoffs_m: list[float] | tuple[float, ...],
    survey_area_m2: float,
    family: DistributionFamily = "power_law",
    min_sample_size: int = 20,
    d_max_m: float | None = None,
) -> list[dict[str, Any]]:
    """Run candidate lower-cutoff sweep to diagnose parameter stability across `d_min_m`."""
    rows: list[dict[str, Any]] = []
    for dcut in cutoffs_m:
        fit = fit_distribution_mle(
            diameters_m,
            family=family,
            d_min_m=float(dcut),
            survey_area_m2=survey_area_m2,
            d_max_m=d_max_m,
            min_sample_size=min_sample_size,
            ks_bootstrap_draws=80,
            seed=42,
        )
        rows.append(
            {
                "d_min_m": round(float(dcut), 4),
                "sample_count": fit.fitting_sample_size,
                "accepted_fit": fit.accepted_fit,
                "rejection_reason": fit.rejection_reason,
                "params": dict(fit.model.params) if fit.model else {},
                "parameter_se": dict(fit.parameter_se),
                "ks_statistic": round(fit.ks_statistic, 5) if fit.ks_statistic is not None else None,
                "ks_pvalue": round(fit.ks_pvalue, 4) if fit.ks_pvalue is not None else None,
                "ks_bootstrap_replicates": fit.ks_bootstrap_replicates,
                "aic": round(fit.aic, 3) if fit.aic is not None else None,
            }
        )
    return rows
