"""Stage 06D immutable simulation contracts, error models, intervals & result schemas (Tasks 01–13)."""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

SIMULATION_ENGINE_VERSION = "06D-v1"

SamplingMethod = Literal["monte_carlo", "sobol"]
SimulationStageMode = Literal["screening", "finalist", "two_stage"]
TouchdownEventCategory = Literal["NEITHER", "H_ONLY", "U_ONLY", "BOTH"]


@dataclass(frozen=True)
class TouchdownDistributionSpec:
    """Explicitly assumed touchdown displacement + orientation error model (NOT empirical telemetry)."""

    distribution_id: str = "illustrative_bivariate_gaussian_2m"
    mean_x_m: float = 0.0
    mean_y_m: float = 0.0
    sigma_x_m: float = 2.0
    sigma_y_m: float = 2.0
    rho_xy: float = 0.0
    orientation_sigma_deg: float = 0.0
    nominal_orientation_deg: float = 0.0
    orientation_independent: bool = True
    seed: int = 42
    sampling_method: SamplingMethod = "monte_carlo"
    sample_count: int = 1000
    sobol_scramble_replicates: int = 4
    assumption_disclaimer: str = (
        "Assumed scenario dispersion model for conditional evaluation ONLY; NOT empirically measured spacecraft dispersion."
    )

    def __post_init__(self) -> None:
        if not self.distribution_id.strip():
            raise ValueError("distribution_id must be non-empty.")
        vals = (
            self.mean_x_m,
            self.mean_y_m,
            self.sigma_x_m,
            self.sigma_y_m,
            self.rho_xy,
            self.orientation_sigma_deg,
            self.nominal_orientation_deg,
        )
        if not all(math.isfinite(float(v)) for v in vals):
            raise ValueError(f"Non-finite parameter in TouchdownDistributionSpec: {vals}")
        if self.sigma_x_m < 0.0 or self.sigma_y_m < 0.0:
            raise ValueError(f"Standard deviations must be >= 0: ({self.sigma_x_m}, {self.sigma_y_m})")
        if self.rho_xy <= -1.0 or self.rho_xy >= 1.0:
            if abs(abs(self.rho_xy) - 1.0) > 1e-12:
                raise ValueError(f"Correlation rho_xy must be in [-1, 1] (rejected invalid {self.rho_xy}).")
        if self.orientation_sigma_deg < 0.0 or self.orientation_sigma_deg > 180.0:
            raise ValueError(f"orientation_sigma_deg must be in [0, 180]: {self.orientation_sigma_deg}")
        if self.sample_count < 1 or self.sample_count > 50000:
            raise ValueError(f"sample_count must be in [1, 50000]: {self.sample_count}")
        if self.sampling_method == "sobol":
            if (self.sample_count & (self.sample_count - 1)) != 0:
                raise ValueError(
                    f"Sobol quasi-Monte Carlo requires exact power-of-two sample_count (got {self.sample_count})."
                )
        if self.sobol_scramble_replicates < 1 or self.sobol_scramble_replicates > 16:
            raise ValueError("sobol_scramble_replicates must be in [1, 16].")

    def covariance_matrix_m2(self) -> list[list[float]]:
        cov_xy = self.rho_xy * self.sigma_x_m * self.sigma_y_m
        return [
            [round(self.sigma_x_m ** 2, 8), round(cov_xy, 8)],
            [round(cov_xy, 8), round(self.sigma_y_m ** 2, 8)],
        ]

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["covariance_matrix_m2"] = self.covariance_matrix_m2()
        return d

    def canonical_digest(self) -> str:
        raw = json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


@dataclass(frozen=True)
class SampleBatchMetadata:
    """Versioned sampling reproducibility provenance."""

    sampling_method: SamplingMethod
    seed: int
    generator: str
    sample_count: int
    sample_array_digest: str
    standard_normal_digest: str
    simulation_version: str = SIMULATION_ENGINE_VERSION
    scramble_replicate_count: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class TouchdownSamplePoint:
    """Single simulated touchdown realization for visual inspection (never random noise)."""

    sample_index: int
    dx_m: float
    dy_m: float
    dtheta_deg: float
    x_m: float
    y_m: float
    theta_deg: float
    px: list[float] | None
    event_h: bool
    event_u: bool
    event_category: TouchdownEventCategory
    nominal_clearance_m: float
    cause_flags: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["cause_flags"] = list(self.cause_flags)
        return d


@dataclass(frozen=True)
class WilsonInterval:
    """Binomial score uncertainty interval quantifying IID sampling variability ONLY."""

    estimate: float
    lower: float
    upper: float
    confidence_level: float
    event_count: int
    sample_count: int
    method: str = "wilson_score"
    scope_note: str = (
        "Quantifies IID Monte Carlo finite-sample variance ONLY; does NOT include detector recall, DEM, or dispersion errors."
    )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class SobolScrambleVariability:
    """Numerical variability estimate across independent scrambled Sobol replicates."""

    replicate_count: int
    sample_count_per_replicate: int
    mean_estimate: float
    std_dev: float
    min_estimate: float
    max_estimate: float
    note: str = "Sobol numerical scramble variability only (IID Wilson intervals intentionally omitted)."

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ClearanceQuantiles:
    """Mapped horizontal clearance distribution measured from unbuffered nominal footprint."""

    min_m: float
    p05_m: float
    median_m: float
    p95_m: float
    max_m: float
    collision_frequency: float
    definition: str = "unbuffered_nominal_footprint_to_mapped_obstacle_m"
    zero_clearance_note: str = (
        "0.0 m clearance indicates obstacle contact/intersection only, NOT penetration depth or vertical clearance."
    )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ExposureMetricsSummary:
    """Conditional mapped & unknown event proportions with exact identity reconciliation."""

    sample_count: int
    h_count: int
    u_count: int
    h_only_count: int
    u_only_count: int
    h_and_u_count: int
    neither_count: int
    h_or_u_count: int
    p_h: float
    p_u: float
    p_h_and_u: float
    p_h_or_u: float
    complement_neither_fraction: float
    slope_violation_count: int
    roughness_violation_count: int
    cause_counts: dict[str, int]
    intervals_applicable: bool
    intervals: dict[str, WilsonInterval] | None
    sobol_variability: dict[str, SobolScrambleVariability] | None
    clearance_quantiles: ClearanceQuantiles
    p_h_given_u: float | None = None
    complement_label: str = "Neither mapped event observed under the assumed scenario"

    def to_dict(self) -> dict[str, Any]:
        return {
            "sample_count": self.sample_count,
            "h_count": self.h_count,
            "u_count": self.u_count,
            "h_only_count": self.h_only_count,
            "u_only_count": self.u_only_count,
            "h_and_u_count": self.h_and_u_count,
            "neither_count": self.neither_count,
            "h_or_u_count": self.h_or_u_count,
            "p_h": self.p_h,
            "p_u": self.p_u,
            "p_h_and_u": self.p_h_and_u,
            "p_h_or_u": self.p_h_or_u,
            "p_h_given_u": self.p_h_given_u,
            "complement_neither_fraction": self.complement_neither_fraction,
            "complement_label": self.complement_label,
            "slope_violation_count": self.slope_violation_count,
            "roughness_violation_count": self.roughness_violation_count,
            "cause_counts": dict(self.cause_counts),
            "intervals_applicable": self.intervals_applicable,
            "intervals": {k: v.to_dict() for k, v in self.intervals.items()} if self.intervals else None,
            "sobol_variability": (
                {k: v.to_dict() for k, v in self.sobol_variability.items()} if self.sobol_variability else None
            ),
            "clearance_quantiles": self.clearance_quantiles.to_dict(),
        }


@dataclass(frozen=True)
class CandidateSimulationRecord:
    """Conditional touchdown exposure outcome for one candidate pose `(x_m, y_m, theta_deg)`."""

    candidate_id: str
    risk_rank: int | None
    pareto_optimal: bool
    screening_classification: str
    x_m: float
    y_m: float
    theta_deg: float
    center_px: list[float]
    center_lunar_lon_lat_deg: list[float] | None
    body_polygon_px: list[list[float]]
    foot_polygons_px: list[list[list[float]]]
    buffered_polygon_px: list[list[float]]
    nominal_evaluation: dict[str, Any]
    exposure: ExposureMetricsSummary
    dispersion_contours: list[dict[str, Any]]
    full_sample_count: int
    rendered_sample_count: int
    rendered_samples: tuple[TouchdownSamplePoint, ...]
    convergence_trace: list[dict[str, Any]]
    explanation: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "candidate_id": self.candidate_id,
            "risk_rank": self.risk_rank,
            "pareto_optimal": self.pareto_optimal,
            "screening_classification": self.screening_classification,
            "x_m": self.x_m,
            "y_m": self.y_m,
            "theta_deg": self.theta_deg,
            "center_px": self.center_px,
            "center_lunar_lon_lat_deg": self.center_lunar_lon_lat_deg,
            "body_polygon_px": self.body_polygon_px,
            "foot_polygons_px": self.foot_polygons_px,
            "buffered_polygon_px": self.buffered_polygon_px,
            "nominal_evaluation": self.nominal_evaluation,
            "exposure": self.exposure.to_dict(),
            "dispersion_contours": list(self.dispersion_contours),
            "full_sample_count": self.full_sample_count,
            "rendered_sample_count": self.rendered_sample_count,
            "rendered_samples": [s.to_dict() for s in self.rendered_samples],
            "convergence_trace": list(self.convergence_trace),
            "explanation": self.explanation,
        }


@dataclass(frozen=True)
class TouchdownSimulationResult:
    """Complete Stage 06D conditional simulation output bundle."""

    result_id: str
    analysis_id: str | None
    revision_id: str
    hazard_version: int
    simulation_cache_key: str
    cache_hit: bool
    ai_inference_reexecuted: bool
    profile: dict[str, Any]
    distribution: TouchdownDistributionSpec
    stage_mode: SimulationStageMode
    screening_sample_count: int
    finalist_sample_count: int
    sample_metadata: SampleBatchMetadata
    finalist_sample_metadata: SampleBatchMetadata | None
    screening_mode: str
    outcome_status: str
    gate_assessment: dict[str, Any]
    candidates: tuple[CandidateSimulationRecord, ...]
    exploratory_candidates: tuple[CandidateSimulationRecord, ...]
    pareto_frontier_ids: tuple[str, ...]
    sensitivity_runs: list[dict[str, Any]]
    runtime_ms: float
    diagnostics: dict[str, Any]
    coordinate_system_mode: str
    crs_id: str | None
    provenance: dict[str, Any]
    scientific_limitations: tuple[str, ...]
    is_flight_certified: bool = False
    created_utc: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "result_id": self.result_id,
            "analysis_id": self.analysis_id,
            "revision_id": self.revision_id,
            "hazard_version": self.hazard_version,
            "simulation_cache_key": self.simulation_cache_key,
            "cache_hit": self.cache_hit,
            "ai_inference_reexecuted": self.ai_inference_reexecuted,
            "profile": self.profile,
            "distribution": self.distribution.to_dict(),
            "stage_mode": self.stage_mode,
            "screening_sample_count": self.screening_sample_count,
            "finalist_sample_count": self.finalist_sample_count,
            "sample_metadata": self.sample_metadata.to_dict(),
            "finalist_sample_metadata": (
                self.finalist_sample_metadata.to_dict() if self.finalist_sample_metadata else None
            ),
            "screening_mode": self.screening_mode,
            "outcome_status": self.outcome_status,
            "gate_assessment": self.gate_assessment,
            "candidates": [c.to_dict() for c in self.candidates],
            "exploratory_candidates": [c.to_dict() for c in self.exploratory_candidates],
            "pareto_frontier_ids": list(self.pareto_frontier_ids),
            "sensitivity_runs": list(self.sensitivity_runs),
            "runtime_ms": self.runtime_ms,
            "diagnostics": dict(self.diagnostics),
            "coordinate_system_mode": self.coordinate_system_mode,
            "crs_id": self.crs_id,
            "provenance": dict(self.provenance),
            "scientific_limitations": list(self.scientific_limitations),
            "is_flight_certified": False,
            "created_utc": self.created_utc,
        }
