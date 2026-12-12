"""LUNARIS Stage 06A/06B/06C Deterministic Mission Intelligence Package."""
from science.mission.baselines import evaluate_landing_baselines
from science.mission.candidate_generation import CandidateSearchConfig, generate_coarse_candidates
from science.mission.compatibility import assess_landing_mission_gate, assess_rover_mission_gate
from science.mission.contracts import (
    BaselineComparisonRecord,
    CandidateConstraintEvaluation,
    LandingCandidateRecord,
    LandingGateAssessment,
    LandingOptimizationResult,
    RoverRouteResult,
    RoverRouteSegmentCheck,
    TerrainSampleStats,
)
from science.mission.evidence import (
    MissionEvidenceBundle,
    assemble_mission_evidence_from_session,
    assemble_synthetic_mission_evidence,
)
from science.mission.footprint import evaluate_footprint_constraints
from science.mission.geometry import SpacecraftPoseGeometry, build_spacecraft_geometry
from science.mission.landing import LandingMissionEngine, build_landing_mission_cache_key
from science.mission.profiles import (
    BUILTIN_LANDER_PROFILES,
    BUILTIN_ROVER_PROFILES,
    LandingFootSpec,
    RoverProfile,
    SpacecraftProfile,
    get_builtin_mission_profile,
    heavy_lander_profile,
    list_builtin_mission_profiles,
    micro_lander_profile,
    standard_lander_profile,
    standard_rover_profile,
)
from science.mission.rover.pipeline import RoverPathfinderEngine

__all__ = [
    "BUILTIN_LANDER_PROFILES",
    "BUILTIN_ROVER_PROFILES",
    "BaselineComparisonRecord",
    "CandidateConstraintEvaluation",
    "CandidateSearchConfig",
    "LandingCandidateRecord",
    "LandingFootSpec",
    "LandingGateAssessment",
    "LandingMissionEngine",
    "LandingOptimizationResult",
    "MissionEvidenceBundle",
    "RoverPathfinderEngine",
    "RoverProfile",
    "RoverRouteResult",
    "RoverRouteSegmentCheck",
    "SpacecraftPoseGeometry",
    "SpacecraftProfile",
    "TerrainSampleStats",
    "assemble_mission_evidence_from_session",
    "assemble_synthetic_mission_evidence",
    "assess_landing_mission_gate",
    "assess_rover_mission_gate",
    "build_landing_mission_cache_key",
    "build_spacecraft_geometry",
    "evaluate_footprint_constraints",
    "evaluate_landing_baselines",
    "generate_coarse_candidates",
    "get_builtin_mission_profile",
    "heavy_lander_profile",
    "list_builtin_mission_profiles",
    "micro_lander_profile",
    "standard_lander_profile",
    "standard_rover_profile",
]
