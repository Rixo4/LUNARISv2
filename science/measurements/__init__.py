"""Stage 03B — Physical Boulder Geometry, Uncertainty, Inference Fusion & Catalogue Export."""
from __future__ import annotations

from science.measurements.boulder import (
    BoulderAnalysisResult,
    LunarBoulderMeasurementEngine,
)
from science.measurements.catalogue import export_boulder_catalogue_bundle
from science.measurements.geometry import (
    PolygonMeasurements,
    compute_feret_diameters,
    compute_polygon_measurements,
    repair_polygon,
)
from science.measurements.uncertainty import (
    BoulderUncertaintyAssessment,
    assess_boulder_uncertainty,
)

__all__ = [
    "BoulderAnalysisResult",
    "BoulderUncertaintyAssessment",
    "LunarBoulderMeasurementEngine",
    "PolygonMeasurements",
    "assess_boulder_uncertainty",
    "compute_feret_diameters",
    "compute_polygon_measurements",
    "export_boulder_catalogue_bundle",
    "repair_polygon",
]
