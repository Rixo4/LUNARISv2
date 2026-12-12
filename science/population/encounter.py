"""Conditional statistical footprint encounter interface for future Stage 06 (Task 12)."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class FootprintGeometrySpec:
    """Spacecraft / rover footprint geometry separating pad area from expanded Minkowski intersection."""

    footprint_id: str
    footprint_shape: str  # "circular_lander" | "rectangular_rover_or_pad"
    physical_radius_m: float | None = None
    width_m: float | None = None
    length_m: float | None = None
    representative_obstacle_diameter_m: float = 0.0  # 0.0 -> obstacle-center encounter ONLY
    spacecraft_clearance_buffer_m: float = 0.0  # Extra radial pad clearance beyond obstacle radius

    @property
    def obstacle_radius_m(self) -> float:
        return max(0.0, float(self.representative_obstacle_diameter_m)) * 0.5

    @property
    def total_radial_buffer_m(self) -> float:
        if self.spacecraft_clearance_buffer_m < 0.0 or not math.isfinite(self.spacecraft_clearance_buffer_m):
            raise ValueError(f"Invalid spacecraft_clearance_buffer_m: {self.spacecraft_clearance_buffer_m}")
        return self.obstacle_radius_m + float(self.spacecraft_clearance_buffer_m)

    def nominal_footprint_area_m2(self) -> float:
        if self.footprint_shape == "circular_lander":
            if self.physical_radius_m is None or not math.isfinite(self.physical_radius_m) or self.physical_radius_m < 0:
                raise ValueError(f"Invalid circular footprint radius: {self.physical_radius_m}")
            return float(math.pi * (self.physical_radius_m ** 2))
        if self.footprint_shape == "rectangular_rover_or_pad":
            if self.width_m is None or self.length_m is None or self.width_m < 0 or self.length_m < 0:
                raise ValueError(f"Invalid rectangular dimensions: {self.width_m}x{self.length_m}")
            return float(self.width_m * self.length_m)
        raise ValueError(f"Unknown footprint_shape: {self.footprint_shape}")

    def effective_intersection_area_m2(self) -> float:
        """Compute Minkowski sum footprint + radial buffer (r_obs = D_obs / 2 + spacecraft_clearance_buffer_m)."""
        r_buf = self.total_radial_buffer_m
        if self.footprint_shape == "circular_lander":
            assert self.physical_radius_m is not None
            return float(math.pi * ((self.physical_radius_m + r_buf) ** 2))
        assert self.width_m is not None and self.length_m is not None
        # Minkowski sum of W x L rectangle + disk of radius r_buf = W*L + 2*(W+L)*r_buf + pi*r_buf^2
        return float(
            self.width_m * self.length_m
            + 2.0 * (self.width_m + self.length_m) * r_buf
            + math.pi * (r_buf ** 2)
        )


@dataclass(frozen=True)
class ConditionalEncounterEstimate:
    """Conditional Poisson encounter probability (strictly NOT a certified landing failure rate)."""

    footprint_id: str
    density_per_m2: float
    nominal_footprint_area_m2: float
    effective_footprint_area_m2: float
    representative_obstacle_diameter_m: float
    obstacle_radius_expansion_m: float
    spacecraft_clearance_buffer_m: float
    total_radial_buffer_m: float
    expected_mean_count_mu: float
    p_at_least_one_encounter: float
    p_zero_encounters: float
    point_process_assumption: str
    clustering_detected: bool
    completeness_established: bool
    status: str  # "HYPOTHETICAL_POISSON_ASSUMPTION_ONLY" | "CONDITIONAL_UNVALIDATED_EXTRAPOLATION" | "ZERO_RATE_OR_AREA"
    is_certified_landing_failure_probability: bool
    combined_with_visible_hazards: bool
    caveats: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def compute_conditional_poisson_encounter(
    *,
    unresolved_density_per_m2: float,
    footprint: FootprintGeometrySpec | None = None,
    effective_footprint_area_m2: float | None = None,
    clustering_detected: bool = False,
    completeness_established: bool = False,
) -> ConditionalEncounterEstimate:
    """Compute numerically stable `1 - exp(-mu)` under explicit homogeneous Poisson caveats."""
    if not math.isfinite(unresolved_density_per_m2) or unresolved_density_per_m2 < 0.0:
        raise ValueError(f"unresolved_density_per_m2 must be finite and >= 0 (got {unresolved_density_per_m2})")

    if footprint is not None:
        nom_area = footprint.nominal_footprint_area_m2()
        eff_area = footprint.effective_intersection_area_m2()
        fp_id = footprint.footprint_id
        rep_d = float(footprint.representative_obstacle_diameter_m)
        obs_r = footprint.obstacle_radius_m
        clr_buf = float(footprint.spacecraft_clearance_buffer_m)
        tot_r_buf = footprint.total_radial_buffer_m
    elif effective_footprint_area_m2 is not None:
        if not math.isfinite(effective_footprint_area_m2) or effective_footprint_area_m2 < 0.0:
            raise ValueError(f"effective_footprint_area_m2 must be finite and >= 0 (got {effective_footprint_area_m2})")
        nom_area = float(effective_footprint_area_m2)
        eff_area = float(effective_footprint_area_m2)
        fp_id = "custom_effective_area"
        rep_d = 0.0
        obs_r = 0.0
        clr_buf = 0.0
        tot_r_buf = 0.0
    else:
        raise ValueError("Provide either `footprint` or `effective_footprint_area_m2`.")

    mu = float(unresolved_density_per_m2 * eff_area)
    if mu == 0.0:
        p_one = 0.0
        p_zero = 1.0
        status = "ZERO_RATE_OR_AREA"
    else:
        # Numerically stable: -expm1(-mu) avoids catastrophic cancellation for tiny mu
        p_one = float(-math.expm1(-mu)) if mu < 700.0 else 1.0
        p_zero = float(math.exp(-mu)) if mu < 700.0 else 0.0
        status = (
            "HYPOTHETICAL_POISSON_ASSUMPTION_ONLY"
            if (clustering_detected or not completeness_established)
            else "CONDITIONAL_UNVALIDATED_EXTRAPOLATION"
        )

    caveats: list[str] = [
        "Assumes homogeneous spatial Poisson point process `P(>=1) = 1 - exp(-lambda * A_eff)`.",
        "This is a conditional statistical encounter index, NOT a measured spacecraft landing-failure probability.",
        "Kept strictly separate from directly mapped visible hazards; never assumes blind statistical independence.",
    ]
    if rep_d <= 0.0:
        caveats.append("representative_obstacle_diameter_m=0.0 -> obstacle-center encounter model only (ignores finite obstacle radius intersection).")
    if clustering_detected:
        caveats.append("SPATIAL CLUSTERING DETECTED: CSR Poisson independence assumption is violated locally; overdispersed clustering inflates empty-gap variance and encounter heterogeneity.")
    if not completeness_established:
        caveats.append("Input unresolved density relies on unvalidated/incomplete statistical extrapolation.")

    return ConditionalEncounterEstimate(
        footprint_id=fp_id,
        density_per_m2=round(unresolved_density_per_m2, 8),
        nominal_footprint_area_m2=round(nom_area, 4),
        effective_footprint_area_m2=round(eff_area, 4),
        representative_obstacle_diameter_m=round(rep_d, 4),
        obstacle_radius_expansion_m=round(obs_r, 4),
        spacecraft_clearance_buffer_m=round(clr_buf, 4),
        total_radial_buffer_m=round(tot_r_buf, 4),
        expected_mean_count_mu=round(mu, 6),
        p_at_least_one_encounter=round(p_one, 8),
        p_zero_encounters=round(p_zero, 8),
        point_process_assumption="homogeneous_poisson_spatial_point_process",
        clustering_detected=clustering_detected,
        completeness_established=completeness_established,
        status=status,
        is_certified_landing_failure_probability=False,
        combined_with_visible_hazards=False,
        caveats=tuple(caveats),
    )
