"""Stage 06F & 06G advanced mission height clearance, residual population, gates & provenance."""
from science.mission.advanced.evidence_gates import (
    audit_g3_to_g6_gates,
    build_unified_mission_explanation,
    evaluate_mission_staleness,
)
from science.mission.advanced.height_clearance import (
    HeightClearanceAssessment,
    assess_height_aware_underbody_clearance,
)
from science.mission.advanced.provenance import (
    ADVANCED_ENGINE_VERSION,
    build_unified_mission_provenance,
)
from science.mission.advanced.residual_exposure import build_residual_population_exposure_summary

__all__ = [
    "ADVANCED_ENGINE_VERSION",
    "HeightClearanceAssessment",
    "assess_height_aware_underbody_clearance",
    "audit_g3_to_g6_gates",
    "build_residual_population_exposure_summary",
    "build_unified_mission_explanation",
    "build_unified_mission_provenance",
    "evaluate_mission_staleness",
]
