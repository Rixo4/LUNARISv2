"""Versioned Stage 06A/06B/06C scientific contracts, reason codes, and dataclasses (Tasks 01, 04, 07)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

MissionOutcomeStatus = Literal[
    "SUPPORTED",
    "LIMITED_SCREENING_ONLY",
    "INSUFFICIENT_EVIDENCE",
    "UNSUPPORTED",
    "NO_FEASIBLE_CANDIDATE",
]

LandingScreeningMode = Literal[
    "strict_scientific",
    "exploratory_mapped_only",
]

RoverRouteStatus = Literal[
    "FEASIBLE_UNDER_MAPPED_CONSTRAINTS",
    "EVIDENCE_LIMITED",
    "UNSUPPORTED",
    "UNAVAILABLE",
]

REASON_CODES: tuple[str, ...] = (
    "MAPPED_OBSTACLE_INTERSECTION",
    "INSUFFICIENT_HORIZONTAL_CLEARANCE",
    "LANDING_FOOT_INTERSECTION",
    "OUTSIDE_OBSERVED_REGION",
    "UNKNOWN_TERRAIN_INTERSECTION",
    "SLOPE_LIMIT_EXCEEDED",
    "ROUGHNESS_LIMIT_EXCEEDED",
    "REQUIRED_TERRAIN_UNAVAILABLE",
    "DETECTABILITY_INSUFFICIENT",
    "HEIGHT_EVIDENCE_UNAVAILABLE",
    "MISSION_REQUIREMENTS_UNSUPPORTED",
    "NO_FEASIBLE_CANDIDATE",
    "START_BLOCKED_OR_OUTSIDE",
    "END_BLOCKED_OR_OUTSIDE",
    "START_IN_UNKNOWN_TERRAIN",
    "END_IN_UNKNOWN_TERRAIN",
    "DISCONNECTED_TRAVERSABILITY_GRAPH",
    "SEGMENT_OBSTACLE_CROSSING",
    "SEGMENT_UNKNOWN_CROSSING",
)


@dataclass(frozen=True)
class TerrainSampleStats:
    """Terrain evidence summary computed strictly over cells intersecting a candidate/route."""

    terrain_available: bool
    elevation_min_m: float | None
    elevation_max_m: float | None
    elevation_range_m: float | None
    slope_mean_deg: float | None
    slope_max_deg: float | None
    roughness_max_m: float | None
    valid_terrain_fraction: float
    dem_native_gsd_m: float | None
    sampling_baseline_note: str = (
        "DEM-derived statistics at native 2.0 m/px terrain resolution ONLY; "
        "does NOT resolve sub-2 m leg roughness or individual boulder heights."
    )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class CandidateConstraintEvaluation:
    """Exact Shapely + evidence constraint evaluation of one candidate pose `(x_m, y_m, theta_deg)`."""

    candidate_id: str
    x_m: float
    y_m: float
    theta_deg: float
    feasible: bool
    reason_codes: tuple[str, ...]
    nearest_obstacle_id: str | None
    nominal_clearance_m: float
    buffered_clearance_m: float
    footprint_area_m2: float
    buffered_area_m2: float
    mapped_obstacle_intersection_m2: float
    mapped_obstacle_exposure_fraction: float
    foot_intersections: tuple[str, ...]
    outside_observed_area_m2: float
    observed_coverage_fraction: float
    unknown_intersection_m2: float
    unknown_exposure_fraction: float
    terrain_stats: TerrainSampleStats
    boundary_contact_violation: bool
    constraint_checks: dict[str, bool]

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["reason_codes"] = list(self.reason_codes)
        d["foot_intersections"] = list(self.foot_intersections)
        return d


@dataclass(frozen=True)
class LandingCandidateRecord:
    """Ranked candidate pose with projected, image-pixel, and lunar coordinate rings for visualization."""

    rank: int | None
    candidate_id: str
    screening_classification: Literal[
        "DETERMINISTIC_CANDIDATE_SCREENING",
        "LIMITED_MAPPED_OBSTACLE_SCREENING_ONLY",
    ]
    ranking_method: str
    evaluation: CandidateConstraintEvaluation
    body_polygon_projected_m: list[list[float]]
    body_polygon_px: list[list[float]]
    body_polygon_lunar_lon_lat_deg: list[list[float]] | None
    foot_polygons_projected_m: list[list[list[float]]]
    foot_polygons_px: list[list[list[float]]]
    buffered_polygon_projected_m: list[list[float]]
    buffered_polygon_px: list[list[float]]
    center_px: list[float]
    center_lunar_lon_lat_deg: list[float] | None
    explanation: str
    limitations: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["limitations"] = list(self.limitations)
        return d


@dataclass(frozen=True)
class BaselineComparisonRecord:
    """Identical-evidence comparison across Fixed-Threshold, Centre-Point, and Exact LUNARIS Footprint."""

    method_id: Literal["fixed_threshold", "centre_point", "lunaris_exact_footprint"]
    method_label: str
    candidate_centers_considered: int
    method_accepted_positions: int
    exact_feasible_verified: int
    false_acceptance_count: int
    retained_candidate_fraction: float
    best_pose_nominal_clearance_m: float | None
    best_pose_obstacle_intersection_m2: float | None
    best_pose_unknown_fraction: float | None
    best_pose_reason_codes: tuple[str, ...]
    representative_pose_xy_theta: tuple[float, float, float] | None
    representative_pose_px: tuple[float, float] | None
    notes: tuple[str, ...] = field(default_factory=tuple)
    positions_examined: int | None = None
    poses_evaluated: int | None = None
    denominator_label: str = "coarse_grid_centers"
    coarse_domain_acceptance_fraction: float | None = None

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["best_pose_reason_codes"] = list(self.best_pose_reason_codes)
        d["notes"] = list(self.notes)
        return d


@dataclass(frozen=True)
class LandingGateAssessment:
    """Scientific compatibility & abstention gate evaluation before recommending poses."""

    outcome_status: MissionOutcomeStatus
    full_suitability_supported: bool
    exploratory_screening_permitted: bool
    blocking_reasons: tuple[str, ...]
    scientific_limitations: tuple[str, ...]
    recommended_actions: tuple[str, ...]
    nominal_obstacle_px: float | None
    applicable_empirical_recall: float | None
    g1_validated: bool
    height_evidence_available: bool
    terrain_evidence_available: bool
    provisional_five_px_band_warning: bool = False
    detectability_boundary_note: str = (
        "3.0 px hard minimum physical geometry cutoff; 3.0-5.0 px sits below the locked "
        "provisional 5-pixel development band and is NOT empirically validated detectability."
    )

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["blocking_reasons"] = list(self.blocking_reasons)
        d["scientific_limitations"] = list(self.scientific_limitations)
        d["recommended_actions"] = list(self.recommended_actions)
        return d


@dataclass(frozen=True)
class LandingOptimizationResult:
    """Complete Stage 06A/06B output bundle including provenance, rankings, baselines & abstentions."""

    result_id: str
    analysis_id: str | None
    revision_id: str
    hazard_version: int
    mission_cache_key: str
    cache_hit: bool
    ai_inference_reexecuted: bool
    profile: dict[str, Any]
    screening_mode: LandingScreeningMode
    outcome_status: MissionOutcomeStatus
    gate_assessment: LandingGateAssessment
    candidates: tuple[LandingCandidateRecord, ...]
    exploratory_candidates: tuple[LandingCandidateRecord, ...]
    baselines: tuple[BaselineComparisonRecord, ...]
    search_diagnostics: dict[str, Any]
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
            "mission_cache_key": self.mission_cache_key,
            "cache_hit": self.cache_hit,
            "ai_inference_reexecuted": self.ai_inference_reexecuted,
            "profile": self.profile,
            "screening_mode": self.screening_mode,
            "outcome_status": self.outcome_status,
            "gate_assessment": self.gate_assessment.to_dict(),
            "candidates": [c.to_dict() for c in self.candidates],
            "exploratory_candidates": [c.to_dict() for c in self.exploratory_candidates],
            "baselines": [b.to_dict() for b in self.baselines],
            "search_diagnostics": self.search_diagnostics,
            "coordinate_system_mode": self.coordinate_system_mode,
            "crs_id": self.crs_id,
            "provenance": self.provenance,
            "scientific_limitations": list(self.scientific_limitations),
            "is_flight_certified": False,
            "created_utc": self.created_utc,
        }


@dataclass(frozen=True)
class RoverRouteSegmentCheck:
    """Segment-by-segment exact continuous geometry validation record."""

    segment_index: int
    start_xy_m: tuple[float, float]
    end_xy_m: tuple[float, float]
    length_m: float
    intersects_inflated_obstacle: bool
    intersects_unknown: bool
    outside_observed_region: bool
    max_slope_deg: float | None
    missing_terrain_fraction: float
    valid: bool
    reason_codes: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["reason_codes"] = list(self.reason_codes)
        return d


@dataclass(frozen=True)
class RoverRouteResult:
    """Complete Stage 06C LUNARIS PATHFINDER route planning output bundle."""

    result_id: str
    analysis_id: str | None
    revision_id: str
    hazard_version: int
    mission_cache_key: str
    cache_hit: bool
    ai_inference_reexecuted: bool
    status: RoverRouteStatus
    feasible: bool
    rover_profile: dict[str, Any]
    start_xy_m: tuple[float, float]
    end_xy_m: tuple[float, float]
    start_px: tuple[float, float]
    end_px: tuple[float, float]
    start_lon_lat_deg: tuple[float, float] | None
    end_lon_lat_deg: tuple[float, float] | None
    waypoints_projected_m: list[list[float]]
    waypoints_px: list[list[float]]
    waypoints_lon_lat_deg: list[list[float]] | None
    elevation_profile_m: list[float | None]
    route_length_m: float | None
    straight_line_distance_m: float
    total_route_cost: float | None
    min_mapped_obstacle_clearance_m: float | None
    slope_mean_deg: float | None
    slope_max_deg: float | None
    roughness_max_m: float | None
    unknown_exposure_fraction: float | None
    observed_coverage_fraction: float
    expanded_grid_nodes: int
    segment_checks: tuple[RoverRouteSegmentCheck, ...]
    reason_codes: tuple[str, ...]
    explanation: str
    scientific_limitations: tuple[str, ...]
    diagnostics: dict[str, Any]
    coordinate_system_mode: str
    crs_id: str | None
    traversability_grid_meta: dict[str, Any]
    provenance: dict[str, Any]
    is_traversability_guaranteed: bool = False
    created_utc: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "result_id": self.result_id,
            "analysis_id": self.analysis_id,
            "revision_id": self.revision_id,
            "hazard_version": self.hazard_version,
            "mission_cache_key": self.mission_cache_key,
            "cache_hit": self.cache_hit,
            "ai_inference_reexecuted": self.ai_inference_reexecuted,
            "status": self.status,
            "feasible": self.feasible,
            "rover_profile": self.rover_profile,
            "start_xy_m": list(self.start_xy_m),
            "end_xy_m": list(self.end_xy_m),
            "start_px": list(self.start_px),
            "end_px": list(self.end_px),
            "start_lon_lat_deg": list(self.start_lon_lat_deg) if self.start_lon_lat_deg else None,
            "end_lon_lat_deg": list(self.end_lon_lat_deg) if self.end_lon_lat_deg else None,
            "waypoints_projected_m": self.waypoints_projected_m,
            "waypoints_px": self.waypoints_px,
            "waypoints_lon_lat_deg": self.waypoints_lon_lat_deg,
            "elevation_profile_m": self.elevation_profile_m,
            "route_length_m": self.route_length_m,
            "straight_line_distance_m": self.straight_line_distance_m,
            "total_route_cost": self.total_route_cost,
            "min_mapped_obstacle_clearance_m": self.min_mapped_obstacle_clearance_m,
            "slope_mean_deg": self.slope_mean_deg,
            "slope_max_deg": self.slope_max_deg,
            "roughness_max_m": self.roughness_max_m,
            "unknown_exposure_fraction": self.unknown_exposure_fraction,
            "observed_coverage_fraction": self.observed_coverage_fraction,
            "expanded_grid_nodes": self.expanded_grid_nodes,
            "segment_checks": [s.to_dict() for s in self.segment_checks],
            "reason_codes": list(self.reason_codes),
            "explanation": self.explanation,
            "scientific_limitations": list(self.scientific_limitations),
            "diagnostics": self.diagnostics,
            "coordinate_system_mode": self.coordinate_system_mode,
            "crs_id": self.crs_id,
            "traversability_grid_meta": self.traversability_grid_meta,
            "provenance": self.provenance,
            "is_traversability_guaranteed": False,
            "created_utc": self.created_utc,
        }
