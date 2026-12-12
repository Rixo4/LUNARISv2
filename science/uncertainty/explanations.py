"""Stage 03D explainable uncertainty reason codes and cell-level inspector payload (Task 10)."""
from __future__ import annotations

from typing import Any

import numpy as np

from science.hazards.explanations import HAZARD_CODE_TO_NAME
from science.uncertainty.compatibility import COMPATIBILITY_CODE_TO_NAME, MissionRequirements
from science.uncertainty.confidence import ConfidenceAssessment
from science.uncertainty.detectability import DetectabilityEvaluation
from science.uncertainty.visibility import VISIBILITY_CODE_TO_NAME

# Stable uint32 bit flags for `unknown_reason_flags.tif`
UNKNOWN_REASON_BITS: dict[str, int] = {
    "MODEL_VALIDATION_PENDING": 1 << 0,
    "DETECTION_RECALL_INSUFFICIENT": 1 << 1,
    "UNSUPPORTED_OBJECT_SIZE": 1 << 2,
    "UNSUPPORTED_RESOLUTION": 1 << 3,
    "SHADOW_SUSPECTED": 1 << 4,
    "LOW_LOCAL_CONTRAST": 1 << 5,
    "OBSERVATION_MISSING": 1 << 6,
    "TERRAIN_EVIDENCE_MISSING": 1 << 7,
    "HEIGHT_ESTIMATE_UNAVAILABLE": 1 << 8,
    "MEASUREMENT_THRESHOLD_OVERLAP": 1 << 9,
    "CALIBRATION_NOT_APPLICABLE": 1 << 10,
    "INSUFFICIENT_EVALUATION_SAMPLES": 1 << 11,
}


def decode_unknown_reasons(bitmask: int) -> list[str]:
    """Decode a uint32 Stage 03D reason bitmask into ordered reason code strings."""
    val = int(bitmask)
    return [name for name, bit in UNKNOWN_REASON_BITS.items() if (val & bit) != 0]


def count_unknown_reasons(unknown_flags_grid: np.ndarray) -> dict[str, int]:
    """Count occurrences of each Stage 03D unknown-reason flag across all grid cells."""
    counts: dict[str, int] = {}
    arr = np.asarray(unknown_flags_grid, dtype=np.uint32)
    for name, bit in UNKNOWN_REASON_BITS.items():
        c = int(np.count_nonzero((arr & np.uint32(bit)) != 0))
        if c > 0:
            counts[name] = c
    return counts


def explain_uncertainty_cell(
    *,
    row: int,
    col: int,
    hazard_code: int,
    unknown_bitmask: int,
    visibility_code: int,
    visibility_quality: float | None,
    compatibility_code: int,
    max_diameter_m: float | None,
    density_per_100m2: float | None,
    slope_deg: float | None,
    clearance_m: float | None,
    mission: MissionRequirements,
    detectability: DetectabilityEvaluation,
    confidence_assessment: ConfidenceAssessment | None,
    source_image: str,
    model_id: str,
    checkpoint_sha256: str,
    profile_id: str,
) -> dict[str, Any]:
    """Return full interactive cell-inspection explanation payload (never fabricates probabilities)."""
    hazard_name = HAZARD_CODE_TO_NAME.get(int(hazard_code), "UNKNOWN")
    vis_name = VISIBILITY_CODE_TO_NAME.get(int(visibility_code), "OUTSIDE_VALID_COVERAGE")
    compat_name = COMPATIBILITY_CODE_TO_NAME.get(int(compatibility_code), "INSUFFICIENT_EVIDENCE")
    reason_codes = decode_unknown_reasons(unknown_bitmask)

    mapped_evidence: dict[str, Any] = {}
    missing_evidence: list[str] = ["height_m"]
    if max_diameter_m is not None and np.isfinite(max_diameter_m):
        mapped_evidence["max_diameter_m"] = round(float(max_diameter_m), 4)
    else:
        missing_evidence.append("max_diameter_m")
    if density_per_100m2 is not None and np.isfinite(density_per_100m2):
        mapped_evidence["density_per_100m2"] = round(float(density_per_100m2), 4)
    else:
        missing_evidence.append("density_per_100m2")
    if slope_deg is not None and np.isfinite(slope_deg):
        mapped_evidence["slope_deg"] = round(float(slope_deg), 4)
    else:
        missing_evidence.append("slope_deg")
    if clearance_m is not None and np.isfinite(clearance_m):
        mapped_evidence["clearance_m"] = round(float(clearance_m), 4)
    else:
        missing_evidence.append("clearance_m")

    meas_limitations: list[str] = ["HEIGHT_ESTIMATE_UNAVAILABLE (height_m is null)"]
    if "MEASUREMENT_THRESHOLD_OVERLAP" in reason_codes:
        meas_limitations.append("Half-pixel boundary sensitivity overlaps decision threshold.")

    parts = [
        f"Cell ({row}, {col}) hazard={hazard_name}, compatibility={compat_name}, visibility={vis_name}."
    ]
    if reason_codes:
        parts.append(f"Uncertainty reasons: {', '.join(reason_codes)}.")

    return {
        "row": int(row),
        "col": int(col),
        "hazard_classification": hazard_name,
        "hazard_code": int(hazard_code),
        "compatibility_decision": compat_name,
        "reason_codes": reason_codes,
        "mapped_evidence": mapped_evidence,
        "missing_evidence": missing_evidence,
        "visibility_assessment": {
            "class": vis_name,
            "is_provisional_proxy": True,
            "visibility_quality_proxy": round(float(visibility_quality), 4)
            if visibility_quality is not None and np.isfinite(visibility_quality)
            else None,
        },
        "native_resolution_m_per_px": detectability.source_gsd_m_per_px,
        "required_mission_obstacle_m": mission.min_hazardous_diameter_m,
        "nominal_pixel_extent": detectability.nominal_pixel_extent,
        "empirical_model_capability": {
            "pixel_band": detectability.pixel_band,
            "empirical_recall": detectability.empirical_recall,
            "wilson_ci_95": list(detectability.wilson_ci_95),
            "detector_g1_optimized": detectability.detector_g1_optimized,
            "calibration_applicable": bool(confidence_assessment and confidence_assessment.applicable),
        },
        "measurement_limitations": meas_limitations,
        "landing_risk_probability": None,  # Never fabricated in Stage 03!
        "explanation": " ".join(parts),
        "provenance": {
            "source_image": source_image,
            "model_id": model_id,
            "checkpoint_sha256": checkpoint_sha256,
            "profile_id": profile_id,
            "mission_id": mission.mission_id,
        },
    }
