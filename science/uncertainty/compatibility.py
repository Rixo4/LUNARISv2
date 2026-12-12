"""Mission compatibility schema, illustrative rover/lander presets, and grid mapping (Task 05)."""
from __future__ import annotations

import math
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

import numpy as np

from science.hazards.grid import MetricAnalysisGrid
from science.uncertainty.confidence import ConfidenceAssessment
from science.uncertainty.coverage import CoverageAvailabilityResult
from science.uncertainty.detectability import DetectabilityEvaluation
from science.uncertainty.measurement import SceneMeasurementUncertaintyResult
from science.uncertainty.terrain import TerrainUncertaintyResult
from science.uncertainty.visibility import VISIBILITY_CLASS_CODES, VisibilityAssessmentResult

CompatibilityStatus = Literal[
    "SUPPORTED",
    "LIMITED",
    "UNSUPPORTED",
    "INSUFFICIENT_EVIDENCE",
]

COMPATIBILITY_CODES: dict[str, int] = {
    "SUPPORTED": 0,
    "LIMITED": 1,
    "UNSUPPORTED": 2,
    "INSUFFICIENT_EVIDENCE": 3,
}
COMPATIBILITY_CODE_TO_NAME: dict[int, str] = {v: k for k, v in COMPATIBILITY_CODES.items()}


@dataclass(frozen=True)
class MissionRequirements:
    """Editable, versioned mission constraints (explicitly illustrative, NOT certified spacecraft specs)."""

    mission_id: str
    display_name: str
    min_hazardous_diameter_m: float
    max_acceptable_slope_deg: float
    min_observation_coverage_fraction: float = 0.80
    require_clear_visibility: bool = True
    min_required_recall: float = 0.90
    require_terrain_products: bool = True
    require_obstacle_height: bool = False
    max_allowable_height_m: float | None = None
    required_vertical_clearance_m: float | None = None
    max_height_uncertainty_m: float | None = None
    max_acceptable_diameter_uncertainty_m: float | None = None
    require_g1_validated_detector: bool = True
    is_illustrative_profile: bool = True
    notes: tuple[str, ...] = field(
        default_factory=lambda: (
            "Illustrative simulation mission requirements ONLY; NOT flight-certified spacecraft specifications.",
        )
    )

    def __post_init__(self) -> None:
        if not math.isfinite(self.min_hazardous_diameter_m) or self.min_hazardous_diameter_m <= 0:
            raise ValueError(f"Invalid min_hazardous_diameter_m: {self.min_hazardous_diameter_m}")
        if not math.isfinite(self.max_acceptable_slope_deg) or self.max_acceptable_slope_deg <= 0:
            raise ValueError(f"Invalid max_acceptable_slope_deg: {self.max_acceptable_slope_deg}")
        if not (0.0 < self.min_observation_coverage_fraction <= 1.0):
            raise ValueError("min_observation_coverage_fraction must lie in (0, 1]")
        if not (0.0 <= self.min_required_recall <= 1.0):
            raise ValueError("min_required_recall must lie in [0, 1]")
        if self.max_allowable_height_m is not None and (not math.isfinite(self.max_allowable_height_m) or self.max_allowable_height_m <= 0):
            raise ValueError(f"Invalid max_allowable_height_m: {self.max_allowable_height_m}")
        if self.required_vertical_clearance_m is not None and (not math.isfinite(self.required_vertical_clearance_m) or self.required_vertical_clearance_m <= 0):
            raise ValueError(f"Invalid required_vertical_clearance_m: {self.required_vertical_clearance_m}")
        if self.max_height_uncertainty_m is not None and (not math.isfinite(self.max_height_uncertainty_m) or self.max_height_uncertainty_m < 0):
            raise ValueError(f"Invalid max_height_uncertainty_m: {self.max_height_uncertainty_m}")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def general_terrain_screening_mission() -> MissionRequirements:
    """Scenario A — Illustrative general lunar hazard screening (`2.0 m` obstacle limit)."""
    return MissionRequirements(
        mission_id="scenario_a_general_screening",
        display_name="Scenario A — General Lunar Terrain Screening (Illustrative)",
        min_hazardous_diameter_m=2.0,
        max_acceptable_slope_deg=10.0,
        min_required_recall=0.90,
        require_terrain_products=True,
        require_obstacle_height=False,
        max_acceptable_diameter_uncertainty_m=1.0,
    )


def small_obstacle_rover_mission() -> MissionRequirements:
    """Scenario B — Illustrative small-obstacle rover needing `0.3 m` detection (`>5 px` impossible at `0.6 m/px`)."""
    return MissionRequirements(
        mission_id="scenario_b_small_rover",
        display_name="Scenario B — Small-Obstacle Rover Screening (0.3 m Illustrative)",
        min_hazardous_diameter_m=0.3,
        max_acceptable_slope_deg=8.0,
        min_required_recall=0.90,
        require_terrain_products=True,
        require_obstacle_height=False,
        max_acceptable_diameter_uncertainty_m=0.15,
    )


def large_obstacle_lander_mission() -> MissionRequirements:
    """Scenario C — Illustrative larger-obstacle lander (`4.0 m`), checks empirical model performance separately."""
    return MissionRequirements(
        mission_id="scenario_c_large_lander",
        display_name="Scenario C — Larger-Obstacle Landing Screening (4.0 m Illustrative)",
        min_hazardous_diameter_m=4.0,
        max_acceptable_slope_deg=10.0,
        min_required_recall=0.90,
        require_terrain_products=True,
        require_obstacle_height=False,
        max_acceptable_diameter_uncertainty_m=1.2,
    )


@dataclass(frozen=True)
class MissionCompatibilityAssessment:
    """Scene-wide & cell-level mission compatibility result with transparent geometric vs empirical split."""

    mission: MissionRequirements
    overall_status: CompatibilityStatus
    geometry_feasible: bool
    empirical_performance_supported: bool
    evidence_products_available: bool
    height_requirement_satisfied: bool
    compatibility_grid: np.ndarray  # uint8 (H, W) using COMPATIBILITY_CODES
    area_by_status: dict[str, dict[str, Any]]
    reasons: tuple[str, ...]
    explanation: str
    runtime_ms: float

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "mission_id": self.mission.mission_id,
            "display_name": self.mission.display_name,
            "is_illustrative_profile": self.mission.is_illustrative_profile,
            "min_hazardous_diameter_m": self.mission.min_hazardous_diameter_m,
            "overall_status": self.overall_status,
            "geometry_feasible": self.geometry_feasible,
            "empirical_performance_supported": self.empirical_performance_supported,
            "evidence_products_available": self.evidence_products_available,
            "height_requirement_satisfied": self.height_requirement_satisfied,
            "area_by_status": self.area_by_status,
            "reasons": list(self.reasons),
            "explanation": self.explanation,
        }


def assess_mission_compatibility(
    *,
    grid: MetricAnalysisGrid,
    coverage: CoverageAvailabilityResult,
    visibility: VisibilityAssessmentResult,
    detectability: DetectabilityEvaluation,
    terrain: TerrainUncertaintyResult,
    measurement: SceneMeasurementUncertaintyResult,
    confidence_sample: ConfidenceAssessment | None,
    mission: MissionRequirements,
    window_coverage_sufficient: np.ndarray | None = None,
) -> MissionCompatibilityAssessment:
    """Assess whether current data, resolution, visibility, terrain, and model support `mission`."""
    t0 = time.perf_counter()
    h, w = grid.height, grid.width
    reasons: list[str] = []

    geom_ok = bool(detectability.geometry_supported)
    emp_ok = bool(detectability.empirical_recall_supported and (not mission.require_g1_validated_detector or detectability.detector_g1_optimized))
    height_ok = not mission.require_obstacle_height  # Stage 03 has NO boulder height (`height_m=null`)
    terrain_ok = (not mission.require_terrain_products) or (terrain.valid_slope_fraction > 0.0)
    ev_avail = bool(coverage.imagery_available and terrain_ok and height_ok)

    if not coverage.imagery_available:
        reasons.append("OBSERVATION_MISSING: No valid source imagery available.")
    if not geom_ok:
        reasons.append(
            f"UNSUPPORTED_RESOLUTION: Required {mission.min_hazardous_diameter_m:.2f} m obstacle has "
            f"nominal extent {detectability.nominal_pixel_extent} px at GSD={detectability.source_gsd_m_per_px} m/px "
            f"(below provisional {detectability.provisional_5px_floor_m} m floor)."
        )
    if not emp_ok:
        if not detectability.detector_g1_optimized and mission.require_g1_validated_detector:
            reasons.append("MODEL_VALIDATION_PENDING: Gate G1 has not passed (`EXP-C` fallback active).")
        if not detectability.empirical_recall_supported:
            reasons.append(
                f"DETECTION_RECALL_INSUFFICIENT: Empirical recall={detectability.empirical_recall} "
                f"(95% CI {detectability.wilson_ci_95}) below target {mission.min_required_recall:.2f} or empty size band."
            )
    if mission.require_obstacle_height:
        reasons.append("HEIGHT_ESTIMATE_UNAVAILABLE: Mission requires boulder height_m, which is null without stereo/shadow inversion.")
    if mission.require_terrain_products and not terrain_ok:
        reasons.append("TERRAIN_EVIDENCE_MISSING: Mission requires terrain slope, which is unavailable.")
    if confidence_sample is not None and not confidence_sample.applicable:
        reasons.append(confidence_sample.warning)

    # Compute per-cell compatibility status cleanly
    comp_grid = np.full((h, w), COMPATIBILITY_CODES["INSUFFICIENT_EVIDENCE"], dtype=np.uint8)
    obs_ok = grid.observed_mask
    cov_ok = obs_ok if window_coverage_sufficient is None else (obs_ok & window_coverage_sufficient)
    slope_ok = terrain.slope_available_mask if mission.require_terrain_products else obs_ok
    vis_clear = (visibility.visibility_proxy_grid == VISIBILITY_CLASS_CODES["CLEARLY_OBSERVABLE"]) if mission.require_clear_visibility else obs_ok

    if (not coverage.imagery_available) or (not geom_ok) or mission.require_obstacle_height:
        # Fundamental resolution / physical capability impossibility -> UNSUPPORTED everywhere applicable
        hard_unsup = obs_ok if not geom_ok or mission.require_obstacle_height else np.zeros((h, w), dtype=bool)
        comp_grid[hard_unsup] = COMPATIBILITY_CODES["UNSUPPORTED"]
        comp_grid[~obs_ok] = COMPATIBILITY_CODES["INSUFFICIENT_EVIDENCE"]
    elif not emp_ok:
        # Geometry resolves the size, but G1 / empirical recall or missing evidence prevents full SUPPORTED -> INSUFFICIENT_EVIDENCE
        comp_grid[~cov_ok | ~slope_ok] = COMPATIBILITY_CODES["INSUFFICIENT_EVIDENCE"]
        # Partial / degraded visibility gets LIMITED or INSUFFICIENT_EVIDENCE cleanly
        comp_grid[obs_ok & cov_ok & slope_ok] = COMPATIBILITY_CODES["INSUFFICIENT_EVIDENCE"]
    else:
        # Both geometry and empirical recall validated!
        full_sup = obs_ok & cov_ok & slope_ok & vis_clear & (~measurement.window_unreliable_boulder_mask)
        limited_mask = obs_ok & cov_ok & (~full_sup) & slope_ok
        comp_grid[full_sup] = COMPATIBILITY_CODES["SUPPORTED"]
        comp_grid[limited_mask] = COMPATIBILITY_CODES["LIMITED"]

    # Determine overall compatibility headline cleanly
    if not coverage.imagery_available or (mission.require_terrain_products and terrain.valid_slope_fraction == 0.0):
        overall: CompatibilityStatus = "INSUFFICIENT_EVIDENCE" if geom_ok else "UNSUPPORTED"
    elif (not geom_ok) or mission.require_obstacle_height:
        overall = "UNSUPPORTED"
    elif not emp_ok:
        overall = "INSUFFICIENT_EVIDENCE"
    elif np.any(comp_grid == COMPATIBILITY_CODES["LIMITED"]) or int((comp_grid == COMPATIBILITY_CODES["SUPPORTED"]).sum()) == 0:
        overall = "LIMITED" if np.any((comp_grid == COMPATIBILITY_CODES["SUPPORTED"]) | (comp_grid == COMPATIBILITY_CODES["LIMITED"])) else "INSUFFICIENT_EVIDENCE"
    else:
        # Even if most cells supported, report LIMITED if any dark/shadow/low-contrast degraded cells exist
        has_degraded = bool(np.any(comp_grid == COMPATIBILITY_CODES["LIMITED"]))
        overall = "LIMITED" if has_degraded else "SUPPORTED"

    area_grid = grid.cell_surface_area_m2
    total_area = float(area_grid.sum())
    area_by_status: dict[str, dict[str, Any]] = {}
    for label, code in COMPATIBILITY_CODES.items():
        m = comp_grid == code
        a_m2 = float(area_grid[m].sum())
        area_by_status[label] = {
            "cell_count": int(m.sum()),
            "area_m2": round(a_m2, 3),
            "pct_of_grid": round((a_m2 / total_area) * 100.0, 3) if total_area > 0 else 0.0,
        }

    explanation = f"{mission.display_name}: status={overall}. " + (" | ".join(reasons) if reasons else "All geometric, empirical, and visibility criteria satisfied.")
    return MissionCompatibilityAssessment(
        mission=mission,
        overall_status=overall,
        geometry_feasible=geom_ok,
        empirical_performance_supported=emp_ok,
        evidence_products_available=ev_avail,
        height_requirement_satisfied=height_ok,
        compatibility_grid=comp_grid,
        area_by_status=area_by_status,
        reasons=tuple(reasons),
        explanation=explanation,
        runtime_ms=round((time.perf_counter() - t0) * 1000.0, 3),
    )
