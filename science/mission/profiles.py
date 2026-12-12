"""Versioned illustrative spacecraft & rover mission profiles (Tasks 02 & 15)."""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass, field
from typing import Any, Literal


@dataclass(frozen=True)
class LandingFootSpec:
    """Single landing pad / foot geometry relative to spacecraft body center `(0, 0)`."""

    foot_id: str
    offset_x_m: float
    offset_y_m: float
    shape: Literal["circle", "rectangle"] = "circle"
    radius_m: float = 0.25
    width_m: float = 0.4
    length_m: float = 0.4

    def __post_init__(self) -> None:
        if not self.foot_id.strip():
            raise ValueError("foot_id must be non-empty.")
        for name, val in (
            ("offset_x_m", self.offset_x_m),
            ("offset_y_m", self.offset_y_m),
            ("radius_m", self.radius_m),
            ("width_m", self.width_m),
            ("length_m", self.length_m),
        ):
            if not math.isfinite(val):
                raise ValueError(f"Non-finite landing foot parameter {name}: {val}")
        if self.shape == "circle" and self.radius_m <= 0:
            raise ValueError(f"Circular landing foot radius_m must be > 0: {self.radius_m}")
        if self.shape == "rectangle" and (self.width_m <= 0 or self.length_m <= 0):
            raise ValueError("Rectangular landing foot width_m and length_m must be > 0.")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _symmetric_quad_legs(half_span_x_m: float, half_span_y_m: float, pad_radius_m: float) -> tuple[LandingFootSpec, ...]:
    return (
        LandingFootSpec("leg_fl", -half_span_x_m, half_span_y_m, "circle", radius_m=pad_radius_m),
        LandingFootSpec("leg_fr", half_span_x_m, half_span_y_m, "circle", radius_m=pad_radius_m),
        LandingFootSpec("leg_rl", -half_span_x_m, -half_span_y_m, "circle", radius_m=pad_radius_m),
        LandingFootSpec("leg_rr", half_span_x_m, -half_span_y_m, "circle", radius_m=pad_radius_m),
    )


@dataclass(frozen=True)
class SpacecraftProfile:
    """Configurable, strictly illustrative spacecraft geometry & mission constraints (Task 02)."""

    profile_id: str
    display_name: str
    mission_kind: Literal["lander"] = "lander"
    profile_version: str = "1.0"
    body_shape: Literal["rectangle", "circle", "polygon"] = "rectangle"
    body_width_m: float = 4.0
    body_length_m: float = 4.0
    body_polygon_local_m: tuple[tuple[float, float], ...] | None = None
    landing_feet: tuple[LandingFootSpec, ...] = field(default_factory=tuple)
    horizontal_clearance_margin_m: float = 1.0
    max_slope_deg: float = 10.0
    max_roughness_m: float | None = 1.0
    min_hazardous_obstacle_m: float = 1.5
    min_observation_coverage_fraction: float = 0.95
    require_clear_visibility: bool = True
    require_terrain_evidence: bool = True
    require_vertical_clearance_evidence: bool = False
    require_g1_validated_detector: bool = True
    max_mapped_exposure_fraction: float = 0.0
    max_unknown_exposure_fraction: float = 0.0
    position_sigma_m: float = 2.0  # Illustrative scenario value for later Stage 06D Monte Carlo
    orientation_sigma_deg: float = 5.0
    is_illustrative_profile: bool = True
    disclaimer: str = (
        "Illustrative engineering demonstration profile ONLY; NOT actual spacecraft specifications or flight certification."
    )

    def __post_init__(self) -> None:
        if not self.profile_id.strip():
            raise ValueError("profile_id must be non-empty.")
        for name, val in (
            ("body_width_m", self.body_width_m),
            ("body_length_m", self.body_length_m),
            ("horizontal_clearance_margin_m", self.horizontal_clearance_margin_m),
            ("max_slope_deg", self.max_slope_deg),
            ("min_hazardous_obstacle_m", self.min_hazardous_obstacle_m),
            ("min_observation_coverage_fraction", self.min_observation_coverage_fraction),
            ("max_mapped_exposure_fraction", self.max_mapped_exposure_fraction),
            ("max_unknown_exposure_fraction", self.max_unknown_exposure_fraction),
            ("position_sigma_m", self.position_sigma_m),
            ("orientation_sigma_deg", self.orientation_sigma_deg),
        ):
            if not math.isfinite(val):
                raise ValueError(f"Non-finite SpacecraftProfile.{name}: {val}")
        if self.body_width_m <= 0 or self.body_length_m <= 0:
            raise ValueError("Spacecraft body dimensions must be > 0.")
        if self.body_width_m > 100.0 or self.body_length_m > 100.0:
            raise ValueError("Spacecraft body dimensions exceed valid local bounds (<= 100 m).")
        if self.horizontal_clearance_margin_m < 0.0 or self.horizontal_clearance_margin_m > 50.0:
            raise ValueError("horizontal_clearance_margin_m must be in [0, 50] m.")
        if self.max_slope_deg <= 0.0 or self.max_slope_deg > 60.0:
            raise ValueError("max_slope_deg must be in (0, 60] degrees.")
        if self.max_roughness_m is not None and (not math.isfinite(self.max_roughness_m) or self.max_roughness_m <= 0.0):
            raise ValueError(f"Invalid max_roughness_m: {self.max_roughness_m}")
        if self.min_hazardous_obstacle_m <= 0.0:
            raise ValueError("min_hazardous_obstacle_m must be > 0.")
        if not (0.0 < self.min_observation_coverage_fraction <= 1.0):
            raise ValueError("min_observation_coverage_fraction must lie in (0, 1].")
        if not (0.0 <= self.max_mapped_exposure_fraction <= 1.0):
            raise ValueError("max_mapped_exposure_fraction must lie in [0, 1].")
        if not (0.0 <= self.max_unknown_exposure_fraction <= 1.0):
            raise ValueError("max_unknown_exposure_fraction must lie in [0, 1].")
        if self.position_sigma_m < 0.0 or self.orientation_sigma_deg < 0.0:
            raise ValueError("Error model sigmas must be non-negative.")
        if self.body_shape == "polygon":
            if not self.body_polygon_local_m or len(self.body_polygon_local_m) < 3:
                raise ValueError("Polygon body_shape requires >= 3 local vertices.")

    @property
    def nominal_inscribed_radius_m(self) -> float:
        """Minimum half-width (safe lower bound for coarse EDT screening without false elimination)."""
        return 0.5 * min(self.body_width_m, self.body_length_m) + self.horizontal_clearance_margin_m

    @property
    def circumscribed_radius_m(self) -> float:
        """Max radius from origin across body and landing feet (used for diagnostics ONLY, never sole rejection)."""
        r = 0.5 * math.hypot(self.body_width_m, self.body_length_m)
        for foot in self.landing_feet:
            foot_r = foot.radius_m if foot.shape == "circle" else 0.5 * math.hypot(foot.width_m, foot.length_m)
            r = max(r, math.hypot(foot.offset_x_m, foot.offset_y_m) + foot_r)
        return r + self.horizontal_clearance_margin_m

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["landing_feet"] = [f.to_dict() for f in self.landing_feet]
        d["nominal_inscribed_radius_m"] = round(self.nominal_inscribed_radius_m, 4)
        d["circumscribed_radius_m"] = round(self.circumscribed_radius_m, 4)
        return d

    def canonical_digest(self) -> str:
        raw = json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


@dataclass(frozen=True)
class RoverProfile:
    """Configurable, strictly illustrative rover traversability & A* path-planning profile (Task 15)."""

    profile_id: str
    display_name: str
    mission_kind: Literal["rover"] = "rover"
    profile_version: str = "1.0"
    rover_width_m: float = 1.2
    rover_length_m: float = 1.8
    horizontal_clearance_m: float = 0.5
    min_hazardous_obstacle_m: float = 0.6
    max_slope_deg: float = 12.0
    max_roughness_m: float | None = 1.2
    require_terrain_evidence: bool = True
    require_g1_validated_detector: bool = True
    unknown_terrain_policy: Literal["BLOCKED", "PENALIZED_EXPLORATORY"] = "BLOCKED"
    connectivity: Literal[4, 8] = 8
    slope_penalty_weight: float = 0.08
    roughness_penalty_weight: float = 0.25
    obstacle_proximity_penalty_weight: float = 0.40
    obstacle_proximity_decay_m: float = 3.0
    unknown_penalty_weight: float = 25.0
    allow_segment_smoothing: bool = True
    is_illustrative_profile: bool = True
    disclaimer: str = (
        "Illustrative engineering demonstration rover profile ONLY; NOT actual flight-system parameters."
    )

    def __post_init__(self) -> None:
        if not self.profile_id.strip():
            raise ValueError("profile_id must be non-empty.")
        for name, val in (
            ("rover_width_m", self.rover_width_m),
            ("rover_length_m", self.rover_length_m),
            ("horizontal_clearance_m", self.horizontal_clearance_m),
            ("min_hazardous_obstacle_m", self.min_hazardous_obstacle_m),
            ("max_slope_deg", self.max_slope_deg),
            ("slope_penalty_weight", self.slope_penalty_weight),
            ("roughness_penalty_weight", self.roughness_penalty_weight),
            ("obstacle_proximity_penalty_weight", self.obstacle_proximity_penalty_weight),
            ("obstacle_proximity_decay_m", self.obstacle_proximity_decay_m),
            ("unknown_penalty_weight", self.unknown_penalty_weight),
        ):
            if not math.isfinite(val):
                raise ValueError(f"Non-finite RoverProfile.{name}: {val}")
        if self.rover_width_m <= 0 or self.rover_length_m <= 0:
            raise ValueError("Rover dimensions must be > 0.")
        if self.horizontal_clearance_m < 0:
            raise ValueError("Rover horizontal_clearance_m must be >= 0.")
        if self.min_hazardous_obstacle_m <= 0:
            raise ValueError("Rover min_hazardous_obstacle_m must be > 0.")
        if self.max_slope_deg <= 0 or self.max_slope_deg > 45.0:
            raise ValueError("Rover max_slope_deg must be in (0, 45].")
        if min(
            self.slope_penalty_weight,
            self.roughness_penalty_weight,
            self.obstacle_proximity_penalty_weight,
            self.unknown_penalty_weight,
        ) < 0.0:
            raise ValueError("Rover cost weights must be non-negative.")

    @property
    def effective_inflation_radius_m(self) -> float:
        """Conservative circumscribed circular radius `0.5 * hypot(width, length) + horizontal_clearance` for unconstrained yaw."""
        return 0.5 * math.hypot(self.rover_width_m, self.rover_length_m) + self.horizontal_clearance_m

    @property
    def half_width_only_radius_m(self) -> float:
        return 0.5 * self.rover_width_m + self.horizontal_clearance_m

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["effective_inflation_radius_m"] = round(self.effective_inflation_radius_m, 4)
        d["half_width_only_radius_m"] = round(self.half_width_only_radius_m, 4)
        d["envelope_assumption"] = "circumscribed_2d_circle_unconstrained_yaw"
        return d

    def canonical_digest(self) -> str:
        raw = json.dumps(self.to_dict(), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def micro_lander_profile() -> SpacecraftProfile:
    return SpacecraftProfile(
        profile_id="micro_lander_2m",
        display_name="Micro Lander (2m Illustrative)",
        body_width_m=2.0,
        body_length_m=2.0,
        landing_feet=_symmetric_quad_legs(1.15, 1.15, 0.20),
        horizontal_clearance_margin_m=0.5,
        max_slope_deg=12.0,
        max_roughness_m=1.0,
        min_hazardous_obstacle_m=1.2,
        position_sigma_m=1.0,
        orientation_sigma_deg=5.0,
    )


def standard_lander_profile() -> SpacecraftProfile:
    return SpacecraftProfile(
        profile_id="standard_lander_4m",
        display_name="Standard Lander (4m Illustrative)",
        body_width_m=4.0,
        body_length_m=4.0,
        landing_feet=_symmetric_quad_legs(2.25, 2.25, 0.35),
        horizontal_clearance_margin_m=1.0,
        max_slope_deg=10.0,
        max_roughness_m=1.0,
        min_hazardous_obstacle_m=2.0,
        position_sigma_m=2.0,
        orientation_sigma_deg=5.0,
    )


def heavy_lander_profile() -> SpacecraftProfile:
    return SpacecraftProfile(
        profile_id="heavy_lander_8m",
        display_name="Heavy Lander (8m Illustrative)",
        body_width_m=8.0,
        body_length_m=8.0,
        landing_feet=_symmetric_quad_legs(4.35, 4.35, 0.55),
        horizontal_clearance_margin_m=2.0,
        max_slope_deg=8.0,
        max_roughness_m=0.8,
        min_hazardous_obstacle_m=3.0,
        position_sigma_m=4.0,
        orientation_sigma_deg=5.0,
    )


def standard_rover_profile() -> RoverProfile:
    return RoverProfile(
        profile_id="standard_rover_illustrative",
        display_name="Standard Surface Rover (2.0m Obstacle Screening Illustrative)",
        rover_width_m=1.2,
        rover_length_m=1.8,
        horizontal_clearance_m=0.5,
        min_hazardous_obstacle_m=2.0,
        max_slope_deg=12.0,
        max_roughness_m=1.2,
        unknown_terrain_policy="BLOCKED",
    )


def small_rover_profile() -> RoverProfile:
    return RoverProfile(
        profile_id="small_obstacle_rover_illustrative",
        display_name="Small-Obstacle Rover (0.6m — Unsupported at 0.6 m/px)",
        rover_width_m=1.0,
        rover_length_m=1.4,
        horizontal_clearance_m=0.4,
        min_hazardous_obstacle_m=0.6,
        max_slope_deg=10.0,
        max_roughness_m=1.0,
        unknown_terrain_policy="BLOCKED",
    )


BUILTIN_LANDER_PROFILES: dict[str, SpacecraftProfile] = {
    "micro_lander_2m": micro_lander_profile(),
    "standard_lander_4m": standard_lander_profile(),
    "heavy_lander_8m": heavy_lander_profile(),
}

BUILTIN_ROVER_PROFILES: dict[str, RoverProfile] = {
    "standard_rover_illustrative": standard_rover_profile(),
    "small_obstacle_rover_illustrative": small_rover_profile(),
}


def list_builtin_mission_profiles() -> list[dict[str, Any]]:
    out = [p.to_dict() for p in BUILTIN_LANDER_PROFILES.values()]
    out.extend(p.to_dict() for p in BUILTIN_ROVER_PROFILES.values())
    return out


def get_builtin_mission_profile(profile_id: str) -> dict[str, Any] | None:
    if profile_id in BUILTIN_LANDER_PROFILES:
        return BUILTIN_LANDER_PROFILES[profile_id].to_dict()
    if profile_id in BUILTIN_ROVER_PROFILES:
        return BUILTIN_ROVER_PROFILES[profile_id].to_dict()
    return None
