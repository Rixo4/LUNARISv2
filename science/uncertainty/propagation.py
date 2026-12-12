"""Interval-based uncertainty & detectability propagation into 4-class hazard map (Task 08)."""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from science.hazards.classification import HazardClassificationResult
from science.hazards.explanations import HAZARD_CLASS_CODES
from science.hazards.grid import MetricAnalysisGrid
from science.uncertainty.compatibility import MissionRequirements
from science.uncertainty.confidence import ConfidenceAssessment
from science.uncertainty.detectability import DetectabilityEvaluation
from science.uncertainty.explanations import UNKNOWN_REASON_BITS, count_unknown_reasons
from science.uncertainty.measurement import SceneMeasurementUncertaintyResult
from science.uncertainty.terrain import TerrainUncertaintyResult
from science.uncertainty.visibility import VISIBILITY_CLASS_CODES, VisibilityAssessmentResult

DETECTABILITY_STATUS_CODES: dict[str, int] = {
    "UNSUPPORTED_RESOLUTION": 0,
    "UNSUPPORTED_OBJECT_SIZE": 1,
    "RECALL_INSUFFICIENT_OR_G1_PENDING": 2,
    "DETECTABILITY_SUPPORTED": 3,
    "UNOBSERVED": 255,
}


@dataclass(frozen=True)
class UncertaintyPropagationResult:
    """Propagated 4-class hazard grid + uint32 unknown reason flags + resolution limit rasters."""

    propagated_hazard_grid: np.ndarray  # uint8 (H, W) preserving 0=LOW, 1=CAUTION, 2=HIGH, 3=UNKNOWN
    unknown_reason_flags_grid: np.ndarray  # uint32 (H, W)
    detectability_status_grid: np.ndarray  # uint8 (H, W)
    resolution_limit_grid: np.ndarray  # float32 (H, W) metres (min_detectable_px * gsd)
    area_stats: dict[str, Any]
    unknown_reason_counts: dict[str, int]
    landing_risk_probability: None = None  # Never fabricated in Stage 03D!
    runtime_ms: float = 0.0
    caveat: str = (
        "Interval-based threshold sensitivity & evidence propagation ONLY; "
        "no statistical landing-risk probability or unvalidated safety guarantee."
    )


def propagate_uncertainty_to_hazards(
    *,
    grid: MetricAnalysisGrid,
    base_classification: HazardClassificationResult,
    visibility: VisibilityAssessmentResult,
    detectability: DetectabilityEvaluation,
    terrain: TerrainUncertaintyResult,
    measurement: SceneMeasurementUncertaintyResult,
    confidence_sample: ConfidenceAssessment | None,
    mission: MissionRequirements,
) -> UncertaintyPropagationResult:
    """Conservatively propagate visibility, detectability, terrain & boundary uncertainty into hazard classes."""
    t0 = time.perf_counter()
    h, w = grid.height, grid.width
    codes = base_classification.hazard_class_grid.copy()
    uflags = np.zeros((h, w), dtype=np.uint32)

    obs_ok = grid.observed_mask
    is_high = codes == HAZARD_CLASS_CODES["HIGH_MAPPED_HAZARD"]
    is_low = codes == HAZARD_CLASS_CODES["LOW_MAPPED_HAZARD"]

    # Always flag unavailable height honestly across observed area
    uflags[obs_ok] |= np.uint32(UNKNOWN_REASON_BITS["HEIGHT_ESTIMATE_UNAVAILABLE"])
    uflags[~obs_ok] |= np.uint32(UNKNOWN_REASON_BITS["OBSERVATION_MISSING"])

    # Visibility uncertainty flags
    shad_mask = obs_ok & (visibility.visibility_proxy_grid == VISIBILITY_CLASS_CODES["CANDIDATE_SHADOW_OBSCURED"])
    lowc_mask = obs_ok & (visibility.visibility_proxy_grid == VISIBILITY_CLASS_CODES["LOW_CONTRAST_AMBIGUOUS"])
    uflags[shad_mask] |= np.uint32(UNKNOWN_REASON_BITS["SHADOW_SUSPECTED"])
    uflags[lowc_mask] |= np.uint32(UNKNOWN_REASON_BITS["LOW_LOCAL_CONTRAST"])

    # Terrain missingness
    if base_classification.threshold_config.mode == "terrain_inclusive" or mission.require_terrain_products:
        uflags[obs_ok & (~terrain.slope_available_mask)] |= np.uint32(UNKNOWN_REASON_BITS["TERRAIN_EVIDENCE_MISSING"])

    # Calibration applicability flag
    if confidence_sample is not None and not confidence_sample.applicable:
        uflags[obs_ok] |= np.uint32(UNKNOWN_REASON_BITS["CALIBRATION_NOT_APPLICABLE"])

    # Detectability & empirical sample flags
    det_code = DETECTABILITY_STATUS_CODES["DETECTABILITY_SUPPORTED"]
    if not detectability.geometry_supported:
        if any(r.startswith("UNSUPPORTED_RESOLUTION") for r in detectability.reasons):
            uflags[obs_ok] |= np.uint32(UNKNOWN_REASON_BITS["UNSUPPORTED_RESOLUTION"])
            det_code = DETECTABILITY_STATUS_CODES["UNSUPPORTED_RESOLUTION"]
        else:
            uflags[obs_ok] |= np.uint32(UNKNOWN_REASON_BITS["UNSUPPORTED_OBJECT_SIZE"])
            det_code = DETECTABILITY_STATUS_CODES["UNSUPPORTED_OBJECT_SIZE"]

    if any(r.startswith("INSUFFICIENT_EVALUATION_SAMPLES") for r in detectability.reasons):
        uflags[obs_ok] |= np.uint32(UNKNOWN_REASON_BITS["INSUFFICIENT_EVALUATION_SAMPLES"])
        det_code = min(det_code, DETECTABILITY_STATUS_CODES["RECALL_INSUFFICIENT_OR_G1_PENDING"])
    if any(r.startswith("DETECTION_RECALL_INSUFFICIENT") for r in detectability.reasons):
        uflags[obs_ok] |= np.uint32(UNKNOWN_REASON_BITS["DETECTION_RECALL_INSUFFICIENT"])
        det_code = min(det_code, DETECTABILITY_STATUS_CODES["RECALL_INSUFFICIENT_OR_G1_PENDING"])
    if (not detectability.detector_g1_optimized) and mission.require_g1_validated_detector:
        uflags[obs_ok] |= np.uint32(UNKNOWN_REASON_BITS["MODEL_VALIDATION_PENDING"])
        det_code = min(det_code, DETECTABILITY_STATUS_CODES["RECALL_INSUFFICIENT_OR_G1_PENDING"])

    det_status_grid = np.full((h, w), DETECTABILITY_STATUS_CODES["UNOBSERVED"], dtype=np.uint8)
    det_status_grid[obs_ok] = np.uint8(det_code)

    floor_val = detectability.provisional_5px_floor_m
    res_limit_grid = (
        np.where(obs_ok, float(floor_val), np.nan).astype(np.float32)
        if floor_val is not None
        else np.full((h, w), np.nan, dtype=np.float32)
    )

    # Measurement threshold-overlap interval check
    overlap_mask = measurement.window_threshold_overlap_mask
    uflags[overlap_mask] |= np.uint32(UNKNOWN_REASON_BITS["MEASUREMENT_THRESHOLD_OVERLAP"])

    # Propagation Rules (strict precedence!):
    # 1. Known HIGH_MAPPED_HAZARD stays HIGH_MAPPED_HAZARD unconditionally (flags stay attached).
    # 2. Absent HIGH, any missing observation / unsupported visibility (when required) / unsupported mission detectability /
    #    missing required height or slope forces UNKNOWN (3).
    force_unknown = (~obs_ok)
    if mission.require_clear_visibility:
        force_unknown = force_unknown | shad_mask | lowc_mask
    if not detectability.detectability_supported or (mission.require_g1_validated_detector and not detectability.detector_g1_optimized):
        force_unknown = force_unknown | obs_ok
    if mission.require_terrain_products:
        force_unknown = force_unknown | (obs_ok & (~terrain.slope_available_mask))
    if mission.require_obstacle_height:
        force_unknown = force_unknown | obs_ok

    codes[(~is_high) & force_unknown] = HAZARD_CLASS_CODES["UNKNOWN"]

    # 3. Remaining non-HIGH, non-UNKNOWN cells that overlap threshold uncertainty cannot stay LOW -> upgrade to CAUTION
    still_low = codes == HAZARD_CLASS_CODES["LOW_MAPPED_HAZARD"]
    codes[still_low & (overlap_mask | measurement.window_unreliable_boulder_mask)] = HAZARD_CLASS_CODES["CAUTION"]

    area_grid = grid.cell_surface_area_m2
    total_area = float(area_grid.sum())
    obs_area = float(area_grid[obs_ok].sum())

    def _entry(mask: np.ndarray) -> dict[str, Any]:
        am2 = float(area_grid[mask].sum())
        om2 = float(area_grid[mask & obs_ok].sum())
        return {
            "cell_count": int(mask.sum()),
            "area_m2": round(am2, 3),
            "pct_of_grid": round((am2 / total_area) * 100.0, 3) if total_area > 0 else 0.0,
            "pct_of_observed": round((om2 / obs_area) * 100.0, 3) if obs_area > 0 else 0.0,
        }

    area_stats = {
        "total_grid_area_m2": round(total_area, 3),
        "observed_area_m2": round(obs_area, 3),
        "LOW_MAPPED_HAZARD": _entry(codes == HAZARD_CLASS_CODES["LOW_MAPPED_HAZARD"]),
        "CAUTION": _entry(codes == HAZARD_CLASS_CODES["CAUTION"]),
        "HIGH_MAPPED_HAZARD": _entry(codes == HAZARD_CLASS_CODES["HIGH_MAPPED_HAZARD"]),
        "UNKNOWN": _entry(codes == HAZARD_CLASS_CODES["UNKNOWN"]),
    }
    return UncertaintyPropagationResult(
        propagated_hazard_grid=codes,
        unknown_reason_flags_grid=uflags,
        detectability_status_grid=det_status_grid,
        resolution_limit_grid=res_limit_grid,
        area_stats=area_stats,
        unknown_reason_counts=count_unknown_reasons(uflags),
        runtime_ms=round((time.perf_counter() - t0) * 1000.0, 3),
    )
