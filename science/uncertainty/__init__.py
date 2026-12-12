"""Stage 03D — Quantitative Uncertainty, Visibility, Detectability, Confidence & Mission Compatibility."""
from __future__ import annotations

from science.uncertainty.compatibility import (
    COMPATIBILITY_CODES,
    MissionCompatibilityAssessment,
    MissionRequirements,
    assess_mission_compatibility,
    general_terrain_screening_mission,
    large_obstacle_lander_mission,
    small_obstacle_rover_mission,
)
from science.uncertainty.confidence import (
    ConfidenceAssessment,
    DetectionConfidenceIntelligence,
)
from science.uncertainty.coverage import CoverageAvailabilityResult, assess_observation_coverage
from science.uncertainty.detectability import (
    DetectabilityBandRecord,
    DetectabilityEvaluation,
    DetectabilityRegistry,
    wilson_binomial_interval,
)
from science.uncertainty.evidence import EvidenceAvailabilityBundle, build_evidence_availability_bundle
from science.uncertainty.explanations import (
    UNKNOWN_REASON_BITS,
    count_unknown_reasons,
    decode_unknown_reasons,
    explain_uncertainty_cell,
)
from science.uncertainty.measurement import (
    BoulderMeasurementSensitivity,
    SceneMeasurementUncertaintyResult,
    analyze_scene_measurement_uncertainty,
    evaluate_boulder_measurement_sensitivity,
)
from science.uncertainty.pipeline import (
    Stage03DUncertaintyPipeline,
    UncertaintyPipelineResult,
    export_uncertainty_artifacts,
)
from science.uncertainty.propagation import (
    DETECTABILITY_STATUS_CODES,
    UncertaintyPropagationResult,
    propagate_uncertainty_to_hazards,
)
from science.uncertainty.terrain import TERRAIN_QUALITY_CODES, TerrainUncertaintyResult, assess_terrain_evidence_quality
from science.uncertainty.visibility import (
    VISIBILITY_CLASS_CODES,
    VisibilityAssessmentResult,
    VisibilityConfig,
    assess_visibility_proxy,
)

__all__ = [
    "BoulderMeasurementSensitivity",
    "COMPATIBILITY_CODES",
    "ConfidenceAssessment",
    "CoverageAvailabilityResult",
    "DETECTABILITY_STATUS_CODES",
    "DetectabilityBandRecord",
    "DetectabilityEvaluation",
    "DetectabilityRegistry",
    "DetectionConfidenceIntelligence",
    "EvidenceAvailabilityBundle",
    "MissionCompatibilityAssessment",
    "MissionRequirements",
    "SceneMeasurementUncertaintyResult",
    "Stage03DUncertaintyPipeline",
    "TERRAIN_QUALITY_CODES",
    "TerrainUncertaintyResult",
    "UNKNOWN_REASON_BITS",
    "UncertaintyPipelineResult",
    "UncertaintyPropagationResult",
    "VISIBILITY_CLASS_CODES",
    "VisibilityAssessmentResult",
    "VisibilityConfig",
    "analyze_scene_measurement_uncertainty",
    "assess_mission_compatibility",
    "assess_observation_coverage",
    "assess_terrain_evidence_quality",
    "assess_visibility_proxy",
    "build_evidence_availability_bundle",
    "count_unknown_reasons",
    "decode_unknown_reasons",
    "evaluate_boulder_measurement_sensitivity",
    "explain_uncertainty_cell",
    "export_uncertainty_artifacts",
    "general_terrain_screening_mission",
    "large_obstacle_lander_mission",
    "propagate_uncertainty_to_hazards",
    "small_obstacle_rover_mission",
    "wilson_binomial_interval",
]
