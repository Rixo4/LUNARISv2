"""Stage 03C — Dynamic Lunar Hazard Intelligence Engine."""
from __future__ import annotations

from science.hazards.abundance import RockAbundanceResult, compute_rock_abundance
from science.hazards.classification import (
    DetectabilitySafeguardStatus,
    HazardClassificationResult,
    classify_dynamic_hazard,
    evaluate_detectability_safeguard,
)
from science.hazards.clearance import (
    ClearanceAnalysisResult,
    compare_raster_vs_exact_clearance,
    compute_exact_clearance_shapely,
    compute_obstacle_and_clearance,
)
from science.hazards.density import (
    MovingWindowDensityResult,
    compute_density_reference_exact,
    compute_moving_window_density,
)
from science.hazards.explanations import (
    HAZARD_CLASS_CODES,
    HAZARD_CODE_TO_NAME,
    REASON_FLAG_BITS,
    count_reason_codes,
    decode_reason_flags,
    explain_analysis_cell,
)
from science.hazards.grid import MetricAnalysisGrid, build_metric_analysis_grid
from science.hazards.obstacle_size import (
    ObstacleSizeIntensityResult,
    compute_boulder_size_intensity,
)
from science.hazards.pipeline import (
    CachedEvidenceLayers,
    HazardPipelineResult,
    Stage03HazardPipeline,
    export_hazard_artifacts,
)
from science.hazards.terrain import TerrainEvidenceResult, integrate_terrain_evidence
from science.hazards.thresholds import (
    HazardThresholdConfig,
    conservative_threshold_config,
    default_threshold_config,
    permissive_threshold_config,
)

__all__ = [
    "CachedEvidenceLayers",
    "ClearanceAnalysisResult",
    "DetectabilitySafeguardStatus",
    "HAZARD_CLASS_CODES",
    "HAZARD_CODE_TO_NAME",
    "HazardClassificationResult",
    "HazardPipelineResult",
    "HazardThresholdConfig",
    "MetricAnalysisGrid",
    "MovingWindowDensityResult",
    "ObstacleSizeIntensityResult",
    "REASON_FLAG_BITS",
    "RockAbundanceResult",
    "Stage03HazardPipeline",
    "TerrainEvidenceResult",
    "build_metric_analysis_grid",
    "classify_dynamic_hazard",
    "compare_raster_vs_exact_clearance",
    "compute_boulder_size_intensity",
    "compute_density_reference_exact",
    "compute_exact_clearance_shapely",
    "compute_moving_window_density",
    "compute_obstacle_and_clearance",
    "compute_rock_abundance",
    "conservative_threshold_config",
    "count_reason_codes",
    "decode_reason_flags",
    "default_threshold_config",
    "evaluate_detectability_safeguard",
    "explain_analysis_cell",
    "export_hazard_artifacts",
    "integrate_terrain_evidence",
    "permissive_threshold_config",
]
