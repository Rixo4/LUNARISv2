"""Parametric lunar size-frequency & cumulative fractional-area models (Task 05)."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

import numpy as np

DistributionFamily = Literal["power_law", "exponential", "truncated_power_law", "weibull"]


@dataclass(frozen=True)
class PopulationDistributionModel:
    """Explicitly parameterized, unit-tracked candidate SFD model on `[d_min_m, d_max_m]`."""

    family: DistributionFamily
    d_min_m: float
    d_max_m: float | None  # None -> unbounded upper tail (inf); float -> truncated upper bound
    n_ref_per_m2: float  # Cumulative number density N(>= d_min_m) in m^-2
    params: dict[str, float]
    parameter_units: dict[str, str]
    normalization_note: str
    domain_note: str

    def __post_init__(self) -> None:
        if not math.isfinite(self.d_min_m) or self.d_min_m <= 0.0:
            raise ValueError(f"d_min_m must be finite and > 0 (got {self.d_min_m})")
        if self.d_max_m is not None:
            if not math.isfinite(self.d_max_m) or self.d_max_m <= self.d_min_m:
                raise ValueError(f"d_max_m must be > d_min_m (got {self.d_max_m} <= {self.d_min_m})")
        if not math.isfinite(self.n_ref_per_m2) or self.n_ref_per_m2 < 0.0:
            raise ValueError(f"n_ref_per_m2 must be >= 0 (got {self.n_ref_per_m2})")

    def _validate_domain_array(self, d: np.ndarray | float) -> np.ndarray:
        arr = np.asarray(d, dtype=np.float64)
        if np.any(~np.isfinite(arr)) or np.any(arr <= 0.0):
            raise ValueError("Diameters evaluated on distribution must be finite and strictly positive.")
        return arr

    def survival(self, d: np.ndarray | float) -> np.ndarray:
        """Conditional survival probability S(D) = P(X >= D | X >= d_min_m, X <= d_max_m)."""
        arr = self._validate_domain_array(d)
        s = np.zeros_like(arr, dtype=np.float64)
        below = arr <= self.d_min_m
        s[below] = 1.0

        if self.d_max_m is None:
            active = arr > self.d_min_m
        else:
            active = (arr > self.d_min_m) & (arr < self.d_max_m)

        x = arr[active]
        if self.family == "power_law":
            b = float(self.params["b"])
            if b <= 0.0:
                raise ValueError(f"Power-law exponent b must be > 0 (got {b})")
            s[active] = (x / self.d_min_m) ** (-b)
        elif self.family == "exponential":
            lam = float(self.params["lambda_per_m"])
            if lam <= 0.0:
                raise ValueError(f"Exponential decay lambda_per_m must be > 0 (got {lam})")
            s[active] = np.exp(-lam * (x - self.d_min_m))
        elif self.family == "truncated_power_law":
            if self.d_max_m is None:
                raise ValueError("truncated_power_law requires finite d_max_m")
            b = float(self.params["b"])
            if abs(b) < 1e-8:
                s[active] = np.log(self.d_max_m / x) / math.log(self.d_max_m / self.d_min_m)
            else:
                denom = (self.d_min_m ** (-b)) - (self.d_max_m ** (-b))
                s[active] = ((x ** (-b)) - (self.d_max_m ** (-b))) / denom
        elif self.family == "weibull":
            k = float(self.params["k_shape"])
            scale = float(self.params["scale_m"])
            if k <= 0.0 or scale <= 0.0:
                raise ValueError("Weibull k_shape and scale_m must be > 0")
            base = (self.d_min_m / scale) ** k
            if self.d_max_m is None:
                s[active] = np.exp(-((x / scale) ** k) + base)
            else:
                s_hi = math.exp(-((self.d_max_m / scale) ** k) + base)
                s_x = np.exp(-((x / scale) ** k) + base)
                s[active] = np.clip((s_x - s_hi) / max(1.0 - s_hi, 1e-300), 0.0, 1.0)
        else:
            raise ValueError(f"Unknown distribution family: {self.family}")
        return np.clip(s, 0.0, 1.0)

    def pdf(self, d: np.ndarray | float) -> np.ndarray:
        """Normalized conditional PDF f(D) (units: m^-1) over `[d_min_m, d_max_m]`."""
        arr = self._validate_domain_array(d)
        p = np.zeros_like(arr, dtype=np.float64)
        in_dom = (arr >= self.d_min_m) if self.d_max_m is None else ((arr >= self.d_min_m) & (arr <= self.d_max_m))
        x = arr[in_dom]
        if x.size == 0:
            return p

        if self.family == "power_law":
            b = float(self.params["b"])
            p[in_dom] = (b / self.d_min_m) * ((x / self.d_min_m) ** (-b - 1.0))
        elif self.family == "exponential":
            lam = float(self.params["lambda_per_m"])
            p[in_dom] = lam * np.exp(-lam * (x - self.d_min_m))
        elif self.family == "truncated_power_law":
            assert self.d_max_m is not None
            b = float(self.params["b"])
            if abs(b) < 1e-8:
                p[in_dom] = 1.0 / (x * math.log(self.d_max_m / self.d_min_m))
            else:
                denom = (self.d_min_m ** (-b)) - (self.d_max_m ** (-b))
                p[in_dom] = b * (x ** (-b - 1.0)) / denom
        elif self.family == "weibull":
            k = float(self.params["k_shape"])
            scale = float(self.params["scale_m"])
            base = (self.d_min_m / scale) ** k
            raw_pdf = (k / scale) * ((x / scale) ** (k - 1.0)) * np.exp(-((x / scale) ** k) + base)
            if self.d_max_m is not None:
                norm = max(1.0 - math.exp(-((self.d_max_m / scale) ** k) + base), 1e-300)
                raw_pdf = raw_pdf / norm
            p[in_dom] = raw_pdf
        return p

    def cumulative_number_density(self, d: np.ndarray | float) -> np.ndarray:
        """Cumulative number density N(>= D) in boulders/m^2 (strictly distinct from fractional area!)."""
        return self.n_ref_per_m2 * self.survival(d)

    def interval_number_density(self, d_low_m: float, d_high_m: float) -> float:
        """Expected boulder number density in `[d_low_m, d_high_m]` in boulders/m^2."""
        if not (math.isfinite(d_low_m) and math.isfinite(d_high_m)) or d_low_m <= 0.0 or d_high_m <= d_low_m:
            raise ValueError(f"Interval [{d_low_m}, {d_high_m}] must be finite with 0 < d_low_m < d_high_m")
        # Evaluate cleanly on unclipped domain for extrapolated intervals below d_min_m if mathematically defined
        n_lo = self._untruncated_extrapolated_cum_density(d_low_m)
        n_hi = self._untruncated_extrapolated_cum_density(d_high_m)
        return max(0.0, float(n_lo - n_hi))

    def _untruncated_extrapolated_cum_density(self, d_val: float) -> float:
        """Evaluate N(>= D) formula cleanly, clamping to upper truncation `d_max_m` if bounded."""
        if self.d_max_m is not None and d_val >= self.d_max_m:
            return 0.0
        if self.family == "power_law":
            b = float(self.params["b"])
            return float(self.n_ref_per_m2 * ((d_val / self.d_min_m) ** (-b)))
        if self.family == "exponential":
            lam = float(self.params["lambda_per_m"])
            return float(self.n_ref_per_m2 * math.exp(-lam * (d_val - self.d_min_m)))
        if self.family == "truncated_power_law":
            assert self.d_max_m is not None
            b = float(self.params["b"])
            if abs(b) < 1e-8:
                scale = math.log(self.d_max_m / d_val) / math.log(self.d_max_m / self.d_min_m)
            else:
                denom = (self.d_min_m ** (-b)) - (self.d_max_m ** (-b))
                scale = ((d_val ** (-b)) - (self.d_max_m ** (-b))) / denom
            return float(self.n_ref_per_m2 * max(0.0, scale))
        if self.family == "weibull":
            k = float(self.params["k_shape"])
            scale = float(self.params["scale_m"])
            base = (self.d_min_m / scale) ** k
            raw = math.exp(-((d_val / scale) ** k) + base)
            if self.d_max_m is not None:
                s_hi = math.exp(-((self.d_max_m / scale) ** k) + base)
                raw = max(0.0, raw - s_hi) / max(1.0 - s_hi, 1e-300)
            return float(self.n_ref_per_m2 * raw)
        raise ValueError(f"Unsupported family: {self.family}")

    def extrapolated_pdf(self, d: np.ndarray | float) -> np.ndarray:
        """Evaluate `-d/dD [N(>=D)]` (density m^-3) over any strictly positive `d` below `d_max_m`."""
        arr = self._validate_domain_array(d)
        out = np.zeros_like(arr, dtype=np.float64)
        mask = (arr > 0.0) if self.d_max_m is None else ((arr > 0.0) & (arr <= self.d_max_m))
        x = arr[mask]
        if x.size == 0:
            return out
        if self.family == "power_law":
            b = float(self.params["b"])
            out[mask] = self.n_ref_per_m2 * (b / self.d_min_m) * ((x / self.d_min_m) ** (-b - 1.0))
        elif self.family == "exponential":
            lam = float(self.params["lambda_per_m"])
            out[mask] = self.n_ref_per_m2 * lam * np.exp(-lam * (x - self.d_min_m))
        elif self.family == "truncated_power_law":
            assert self.d_max_m is not None
            b = float(self.params["b"])
            if abs(b) < 1e-8:
                out[mask] = self.n_ref_per_m2 / (x * math.log(self.d_max_m / self.d_min_m))
            else:
                denom = (self.d_min_m ** (-b)) - (self.d_max_m ** (-b))
                out[mask] = self.n_ref_per_m2 * b * (x ** (-b - 1.0)) / denom
        elif self.family == "weibull":
            k = float(self.params["k_shape"])
            scale = float(self.params["scale_m"])
            base = (self.d_min_m / scale) ** k
            raw = self.n_ref_per_m2 * (k / scale) * ((x / scale) ** (k - 1.0)) * np.exp(-((x / scale) ** k) + base)
            if self.d_max_m is not None:
                norm = max(1.0 - math.exp(-((self.d_max_m / scale) ** k) + base), 1e-300)
                raw = raw / norm
            out[mask] = raw
        return out

    def interval_projected_fractional_area(self, d_low_m: float, d_high_m: float, *, n_quad: int = 2000) -> float:
        """Integrate projected circular boulder area fraction `(pi * D^2 / 4) * (-dN/dD) dD` over `[d_low_m, d_high_m]`."""
        if not (math.isfinite(d_low_m) and math.isfinite(d_high_m)) or d_low_m <= 0.0 or d_high_m <= d_low_m:
            raise ValueError(f"Interval [{d_low_m}, {d_high_m}] must have 0 < d_low_m < d_high_m")
        hi = min(d_high_m, self.d_max_m) if self.d_max_m is not None else d_high_m
        if hi <= d_low_m:
            return 0.0
        # Integrate in log-D space for high numerical precision across steep power laws
        u_grid = np.linspace(math.log(d_low_m), math.log(hi), int(n_quad), dtype=np.float64)
        d_grid = np.exp(u_grid)
        area_d = 0.25 * math.pi * (d_grid ** 2)
        integrand = area_d * self.extrapolated_pdf(d_grid) * d_grid  # dD = D * d(ln D)
        return float(np.trapezoid(integrand, u_grid))

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def make_power_law_model(
    *,
    d_min_m: float,
    b: float,
    n_ref_per_m2: float,
    d_max_m: float | None = None,
) -> PopulationDistributionModel:
    """Create canonical or upper-truncated power-law cumulative density model."""
    k_coeff = n_ref_per_m2 * (d_min_m ** b)
    if d_max_m is None:
        return PopulationDistributionModel(
            family="power_law",
            d_min_m=float(d_min_m),
            d_max_m=None,
            n_ref_per_m2=float(n_ref_per_m2),
            params={"b": float(b), "K_at_1m_equiv": float(k_coeff)},
            parameter_units={"b": "dimensionless_cumulative_exponent", "K_at_1m_equiv": "m^(b-2)"},
            normalization_note="Normalized so N(>= d_min_m) = n_ref_per_m2; PDF f(D) integrates to 1 on [d_min_m, inf).",
            domain_note=f"Cumulative number density N(>=D) on [d_min_m={d_min_m:.4f}, inf). Diverges in projected area if extrapolated -> 0 when b >= 2.",
        )
    return PopulationDistributionModel(
        family="truncated_power_law",
        d_min_m=float(d_min_m),
        d_max_m=float(d_max_m),
        n_ref_per_m2=float(n_ref_per_m2),
        params={"b": float(b), "d_max_m": float(d_max_m)},
        parameter_units={"b": "dimensionless_truncated_exponent", "d_max_m": "metres"},
        normalization_note=f"Normalized on bounded interval [d_min_m={d_min_m:.4f}, d_max_m={d_max_m:.4f}].",
        domain_note=f"Bounded cumulative number density N(>=D) with finite upper cutoff d_max_m={d_max_m:.4f} m.",
    )


def make_exponential_model(
    *,
    d_min_m: float,
    lambda_per_m: float,
    n_ref_per_m2: float,
) -> PopulationDistributionModel:
    """Create exponential cumulative number-density model `N(>=D) = n_ref * exp(-lambda * (D - d_min))`."""
    k0 = n_ref_per_m2 * math.exp(min(700.0, lambda_per_m * d_min_m))
    return PopulationDistributionModel(
        family="exponential",
        d_min_m=float(d_min_m),
        d_max_m=None,
        n_ref_per_m2=float(n_ref_per_m2),
        params={"lambda_per_m": float(lambda_per_m), "K0_at_0m": float(k0)},
        parameter_units={"lambda_per_m": "m^-1", "K0_at_0m": "m^-2"},
        normalization_note="Normalized on [d_min_m, inf) with N(>= d_min_m) = n_ref_per_m2.",
        domain_note="Cumulative number density N(>=D) in m^-2 (NOT cumulative fractional area F(>=D)!).",
    )


def make_weibull_model(
    *,
    d_min_m: float,
    k_shape: float,
    scale_m: float,
    n_ref_per_m2: float,
    d_max_m: float | None = None,
) -> PopulationDistributionModel:
    """Create left-truncated Weibull cumulative number-density model."""
    return PopulationDistributionModel(
        family="weibull",
        d_min_m=float(d_min_m),
        d_max_m=float(d_max_m) if d_max_m is not None else None,
        n_ref_per_m2=float(n_ref_per_m2),
        params={"k_shape": float(k_shape), "scale_m": float(scale_m)},
        parameter_units={"k_shape": "dimensionless", "scale_m": "metres"},
        normalization_note=f"Left-truncated at d_min_m={d_min_m:.4f} m.",
        domain_note="Stretched exponential / Weibull cumulative number-density model.",
    )
