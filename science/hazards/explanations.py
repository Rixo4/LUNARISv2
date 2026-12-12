"""Machine-readable reason flags and human-readable interactive cell explanation engine."""
from __future__ import annotations

from typing import Any

import numpy as np

from science.hazards.thresholds import HazardThresholdConfig

HAZARD_CLASS_CODES: dict[str, int] = {
    "LOW_MAPPED_HAZARD": 0,
    "CAUTION": 1,
    "HIGH_MAPPED_HAZARD": 2,
    "UNKNOWN": 3,
}
HAZARD_CODE_TO_NAME: dict[int, str] = {v: k for k, v in HAZARD_CLASS_CODES.items()}

# Stable uint32 bit flags for `hazard_reason_flags.tif`
REASON_FLAG_BITS: dict[str, int] = {
    "BOULDER_DIAMETER_EXCEEDED": 1 << 0,
    "BOULDER_DENSITY_EXCEEDED": 1 << 1,
    "TERRAIN_SLOPE_EXCEEDED": 1 << 2,
    "CLEARANCE_VIOLATED": 1 << 3,
    "BOULDER_DIAMETER_CAUTION": 1 << 4,
    "BOULDER_DENSITY_CAUTION": 1 << 5,
    "TERRAIN_SLOPE_CAUTION": 1 << 6,
    "CLEARANCE_CAUTION": 1 << 7,
    "MEASUREMENT_NEAR_THRESHOLD": 1 << 8,
    "INSUFFICIENT_COVERAGE": 1 << 9,
    "OUTSIDE_OBSERVED_AREA": 1 << 10,
    "DETECTABILITY_UNSUPPORTED": 1 << 11,
    "TERRAIN_DATA_UNAVAILABLE": 1 << 12,
    "NO_MAPPED_BOULDERS_IN_WINDOW": 1 << 13,
    "FORBIDDEN_GEOMETRY_OVERLAP": 1 << 14,
}


def decode_reason_flags(bitmask: int) -> list[str]:
    """Decode a uint32 reason bitmask into ordered machine-readable reason code names."""
    val = int(bitmask)
    return [name for name, bit in REASON_FLAG_BITS.items() if (val & bit) != 0]


def count_reason_codes(reason_flags_raster: np.ndarray) -> dict[str, int]:
    """Count total cells carrying each reason code across the analysis grid."""
    counts: dict[str, int] = {}
    arr = np.asarray(reason_flags_raster, dtype=np.uint32)
    for name, bit in REASON_FLAG_BITS.items():
        cnt = int(np.count_nonzero((arr & np.uint32(bit)) != 0))
        if cnt > 0:
            counts[name] = cnt
    return counts


def explain_analysis_cell(
    *,
    row: int,
    col: int,
    hazard_code: int,
    reason_bitmask: int,
    max_diameter_m: float | None,
    density_per_100m2: float | None,
    rock_abundance_pct: float | None,
    slope_deg: float | None,
    clearance_m: float | None,
    coverage_fraction: float | None,
    threshold_config: HazardThresholdConfig,
    source_image: str,
    model_id: str,
) -> dict[str, Any]:
    """Generate structured interactive inspection payload for a single metric analysis cell."""
    hazard_name = HAZARD_CODE_TO_NAME.get(int(hazard_code), "UNKNOWN")
    reasons = decode_reason_flags(reason_bitmask)

    available: dict[str, float] = {}
    missing: list[str] = []
    if max_diameter_m is not None and np.isfinite(max_diameter_m):
        available["max_diameter_m"] = round(float(max_diameter_m), 4)
    else:
        missing.append("max_diameter_m")
    if density_per_100m2 is not None and np.isfinite(density_per_100m2):
        available["density_per_100m2"] = round(float(density_per_100m2), 4)
    else:
        missing.append("density_per_100m2")
    if rock_abundance_pct is not None and np.isfinite(rock_abundance_pct):
        available["rock_abundance_pct"] = round(float(rock_abundance_pct), 4)
    else:
        missing.append("rock_abundance_pct")
    if slope_deg is not None and np.isfinite(slope_deg):
        available["slope_deg"] = round(float(slope_deg), 4)
    else:
        missing.append("slope_deg")
    if clearance_m is not None and np.isfinite(clearance_m):
        available["clearance_m"] = round(float(clearance_m), 4)
    else:
        missing.append("clearance_m")

    triggered_thresholds: list[dict[str, Any]] = []
    if "BOULDER_DIAMETER_EXCEEDED" in reasons:
        triggered_thresholds.append({"metric": threshold_config.diameter_metric, "limit": threshold_config.diameter_high_above_m, "severity": "HIGH"})
    elif "BOULDER_DIAMETER_CAUTION" in reasons:
        triggered_thresholds.append({"metric": threshold_config.diameter_metric, "limit": threshold_config.diameter_low_upper_m, "severity": "CAUTION"})
    if "BOULDER_DENSITY_EXCEEDED" in reasons:
        triggered_thresholds.append({"metric": "density_per_100m2", "limit": threshold_config.density_high_above_per_100m2, "severity": "HIGH"})
    elif "BOULDER_DENSITY_CAUTION" in reasons:
        triggered_thresholds.append({"metric": "density_per_100m2", "limit": threshold_config.density_low_upper_per_100m2, "severity": "CAUTION"})
    if "TERRAIN_SLOPE_EXCEEDED" in reasons:
        triggered_thresholds.append({"metric": "slope_deg", "limit": threshold_config.slope_high_above_deg, "severity": "HIGH"})
    elif "TERRAIN_SLOPE_CAUTION" in reasons:
        triggered_thresholds.append({"metric": "slope_deg", "limit": threshold_config.slope_low_upper_deg, "severity": "CAUTION"})
    if "CLEARANCE_VIOLATED" in reasons and threshold_config.clearance_hard_high_m is not None:
        triggered_thresholds.append({"metric": "clearance_m", "limit": threshold_config.clearance_hard_high_m, "severity": "HIGH"})
    elif "CLEARANCE_CAUTION" in reasons and threshold_config.clearance_min_low_m is not None:
        triggered_thresholds.append({"metric": "clearance_m", "limit": threshold_config.clearance_min_low_m, "severity": "CAUTION"})

    quality_flags = [
        r for r in reasons if r in {
            "INSUFFICIENT_COVERAGE",
            "OUTSIDE_OBSERVED_AREA",
            "DETECTABILITY_UNSUPPORTED",
            "TERRAIN_DATA_UNAVAILABLE",
            "MEASUREMENT_NEAR_THRESHOLD",
            "NO_MAPPED_BOULDERS_IN_WINDOW",
        }
    ]

    summary_parts = [f"Cell ({row}, {col}) classified as {hazard_name}."]
    if triggered_thresholds:
        trig_str = ", ".join(f"{t['metric']} ({t['severity']})" for t in triggered_thresholds)
        summary_parts.append(f"Triggered thresholds: {trig_str}.")
    if quality_flags:
        summary_parts.append(f"Safeguard/quality flags: {', '.join(quality_flags)}.")

    return {
        "row": int(row),
        "col": int(col),
        "hazard_class": hazard_name,
        "hazard_code": int(hazard_code),
        "reason_codes": reasons,
        "triggered_thresholds": triggered_thresholds,
        "available_measurements": available,
        "missing_measurements": missing,
        "window_coverage_fraction": round(float(coverage_fraction), 4) if coverage_fraction is not None and np.isfinite(coverage_fraction) else None,
        "quality_flags": quality_flags,
        "explanation": " ".join(summary_parts),
        "source_image": source_image,
        "model_version": model_id,
        "threshold_config_version": threshold_config.version,
        "analysis_mode": threshold_config.mode,
    }
