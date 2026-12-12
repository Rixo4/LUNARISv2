"""Stage 03E — LUNARIS PHOTON: Solar Geometry, Shadow Photometry & Height Estimation."""
from __future__ import annotations

from science.photometry.height_estimation import BoulderHeightEstimate, estimate_boulder_height
from science.photometry.metadata import (
    APOLLO17_NAC_MOSAIC_CONSTITUENTS,
    IlluminationProvenance,
    build_illumination_observation_record,
    inspect_apollo17_illumination_provenance,
)
from science.photometry.pipeline import (
    PhotometryPipelineResult,
    Stage03EPhotometryPipeline,
    evaluate_height_aware_mission_screening,
)
from science.photometry.shadow_association import (
    BoulderShadowAssociation,
    SceneShadowAssociationResult,
    associate_boulders_with_shadows,
)
from science.photometry.shadow_detection import (
    CandidateShadowDetectionResult,
    ShadowCandidateComponent,
    detect_candidate_shadows,
)
from science.photometry.shadow_measurement import ShadowLengthMeasurement, measure_associated_shadows
from science.photometry.solar_geometry import (
    SolarGeometryError,
    SolarGeometrySpec,
    azimuth_deg_to_east_north_unit,
    east_north_to_pixel_unit,
    incidence_to_elevation_deg,
    lroc_isis_to_geographic_solar_azimuth_deg,
    shadow_vectors_for_raster,
    solar_to_shadow_azimuth_deg,
)
from science.photometry.terrain_correction import TerrainCorrectionSample, sample_shadow_terrain_correction
from science.photometry.uncertainty import (
    HeightUncertaintyAssessment,
    propagate_height_uncertainty_deterministic,
    propagate_height_uncertainty_monte_carlo,
)
from science.photometry.validation import (
    SyntheticShadowScene,
    evaluate_synthetic_suite,
    generate_synthetic_boulder_shadow_scene,
)

__all__ = [
    "APOLLO17_NAC_MOSAIC_CONSTITUENTS",
    "BoulderHeightEstimate",
    "BoulderShadowAssociation",
    "CandidateShadowDetectionResult",
    "HeightUncertaintyAssessment",
    "IlluminationProvenance",
    "PhotometryPipelineResult",
    "SceneShadowAssociationResult",
    "ShadowCandidateComponent",
    "ShadowLengthMeasurement",
    "SolarGeometryError",
    "SolarGeometrySpec",
    "Stage03EPhotometryPipeline",
    "SyntheticShadowScene",
    "TerrainCorrectionSample",
    "associate_boulders_with_shadows",
    "azimuth_deg_to_east_north_unit",
    "build_illumination_observation_record",
    "detect_candidate_shadows",
    "east_north_to_pixel_unit",
    "estimate_boulder_height",
    "evaluate_height_aware_mission_screening",
    "evaluate_synthetic_suite",
    "generate_synthetic_boulder_shadow_scene",
    "incidence_to_elevation_deg",
    "inspect_apollo17_illumination_provenance",
    "lroc_isis_to_geographic_solar_azimuth_deg",
    "measure_associated_shadows",
    "propagate_height_uncertainty_deterministic",
    "propagate_height_uncertainty_monte_carlo",
    "sample_shadow_terrain_correction",
    "shadow_vectors_for_raster",
    "solar_to_shadow_azimuth_deg",
]
