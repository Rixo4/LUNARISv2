"""Canonical Stage 04 scientific worker processing phases & step mapping (Task 15)."""
from __future__ import annotations

WORKER_PHASES: tuple[str, ...] = (
    "VALIDATING_INPUT",
    "LOADING_MODEL",
    "RUNNING_INFERENCE",
    "MEASURING_BOULDERS",
    "BUILDING_HAZARD_LAYERS",
    "ANALYZING_UNCERTAINTY",
    "RUNNING_OPTIONAL_SCIENCE",
    "PACKAGING_ARTIFACTS",
    "COMPLETED",
)

ENGINE_STEP_TO_WORKER_PHASE: dict[str, tuple[str, float]] = {
    "init": ("VALIDATING_INPUT", 0.05),
    "geospatial_ingestion": ("VALIDATING_INPUT", 0.15),
    "perception_and_measurements": ("MEASURING_BOULDERS", 0.35),
    "dynamic_hazards": ("BUILDING_HAZARD_LAYERS", 0.55),
    "uncertainty_intelligence": ("ANALYZING_UNCERTAINTY", 0.72),
    "research_photometry_and_population": ("RUNNING_OPTIONAL_SCIENCE", 0.88),
    "completed": ("PACKAGING_ARTIFACTS", 0.95),
}
