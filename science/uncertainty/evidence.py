"""Independent evidence availability layers and non-probabilistic heuristic summary (Tasks 02 & 09)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np

from science.uncertainty.confidence import ConfidenceAssessment
from science.uncertainty.coverage import CoverageAvailabilityResult
from science.uncertainty.detectability import DetectabilityEvaluation
from science.uncertainty.measurement import SceneMeasurementUncertaintyResult
from science.uncertainty.terrain import TerrainUncertaintyResult
from science.uncertainty.visibility import VISIBILITY_CLASS_CODES, VisibilityAssessmentResult


@dataclass(frozen=True)
class EvidenceAvailabilityBundle:
    """Explicit inventory separating all independent evidence components from hazard severity."""

    imagery_available: bool
    valid_raster_fraction: float
    clearly_observable_fraction: float
    candidate_shadow_fraction: float
    low_contrast_fraction: float
    elevation_available: bool
    slope_available: bool
    valid_slope_fraction: float
    height_available: bool
    native_imagery_gsd_m: float | None
    native_dem_gsd_m: float | None
    detector_g1_optimized: bool
    calibration_applicable: bool
    detectability_supported: bool
    descriptive_completeness_heuristic_grid: np.ndarray  # float32 [0, 1] NOT a probability!
    heuristic_disclaimer: str = (
        "Descriptive evidence completeness index ONLY (fraction of required criteria present and clear); "
        "explicitly NOT a statistical confidence percentage or terrain safety probability."
    )

    def to_summary_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d.pop("descriptive_completeness_heuristic_grid", None)
        return d


def build_evidence_availability_bundle(
    *,
    coverage: CoverageAvailabilityResult,
    visibility: VisibilityAssessmentResult,
    detectability: DetectabilityEvaluation,
    terrain: TerrainUncertaintyResult,
    measurement: SceneMeasurementUncertaintyResult,
    confidence_sample: ConfidenceAssessment | None,
) -> EvidenceAvailabilityBundle:
    """Assemble explicit non-conflated evidence summary and descriptive frontend heuristic index."""
    obs_mask = coverage.observation_coverage == 1
    obs_cnt = max(1, int(obs_mask.sum()))
    clear_mask = visibility.visibility_proxy_grid == VISIBILITY_CLASS_CODES["CLEARLY_OBSERVABLE"]
    shad_mask = visibility.visibility_proxy_grid == VISIBILITY_CLASS_CODES["CANDIDATE_SHADOW_OBSCURED"]
    lowc_mask = visibility.visibility_proxy_grid == VISIBILITY_CLASS_CODES["LOW_CONTRAST_AMBIGUOUS"]

    # Equal-weight component presence fraction purely for visual quicklook sorting (0.0..1.0)
    comp_cov = coverage.observation_coverage.astype(np.float32)
    comp_vis = np.where(clear_mask, 1.0, np.where(lowc_mask, 0.4, 0.0)).astype(np.float32)
    comp_slope = terrain.slope_available_mask.astype(np.float32)
    comp_det = np.where(obs_mask, 1.0 if detectability.detectability_supported else 0.0, 0.0).astype(np.float32)
    comp_g1 = np.where(obs_mask, 1.0 if detectability.detector_g1_optimized else 0.0, 0.0).astype(np.float32)
    heuristic = (comp_cov + comp_vis + comp_slope + comp_det + comp_g1) / 5.0

    return EvidenceAvailabilityBundle(
        imagery_available=coverage.imagery_available,
        valid_raster_fraction=coverage.valid_raster_fraction,
        clearly_observable_fraction=round(float(clear_mask.sum() / obs_cnt), 6) if coverage.imagery_available else 0.0,
        candidate_shadow_fraction=round(float(shad_mask.sum() / obs_cnt), 6) if coverage.imagery_available else 0.0,
        low_contrast_fraction=round(float(lowc_mask.sum() / obs_cnt), 6) if coverage.imagery_available else 0.0,
        elevation_available=bool(np.any(terrain.elevation_available_mask)),
        slope_available=bool(np.any(terrain.slope_available_mask)),
        valid_slope_fraction=terrain.valid_slope_fraction,
        height_available=False,
        native_imagery_gsd_m=detectability.source_gsd_m_per_px,
        native_dem_gsd_m=terrain.dem_native_gsd_m,
        detector_g1_optimized=detectability.detector_g1_optimized,
        calibration_applicable=bool(confidence_sample and confidence_sample.applicable),
        detectability_supported=detectability.detectability_supported,
        descriptive_completeness_heuristic_grid=heuristic.astype(np.float32),
    )
