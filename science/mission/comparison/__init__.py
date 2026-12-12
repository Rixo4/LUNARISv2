"""Stage 06E LUNARIS COMPARE package — immutable scenarios, paired baselines & cross-scenario comparisons."""
from science.mission.comparison.pipeline import (
    COMPARISON_ENGINE_VERSION,
    MissionComparisonEngine,
    build_comparison_cache_key,
)
from science.mission.comparison.scenarios import (
    MissionScenarioRecord,
    build_scenario_record,
    duplicate_scenario_with_changes,
)

__all__ = [
    "COMPARISON_ENGINE_VERSION",
    "MissionComparisonEngine",
    "MissionScenarioRecord",
    "build_comparison_cache_key",
    "build_scenario_record",
    "duplicate_scenario_with_changes",
]
