"""Stage 03 Geospatial, Hazard & Uncertainty Intelligence — Contracts & Interfaces.

Defines data contracts connecting Stage 02 checkpoint-agnostic detection outputs
(`ml.inference.engine.LunarBoulderDetector`) with upcoming Stage 03 lunar CRS
georeferencing, moving-window density, DEM slope alignment, and 4-class hazard
mapping (`docs/TECHNICAL_LOCK.md` sections 4, 5, and 9).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

HazardClass = Literal["low_mapped_hazard", "caution", "high_mapped_hazard", "unknown"]
PerceptionGateStatus = Literal["G1_NOT_PASSED_FALLBACK_ACTIVE", "G1_PASSED"]

LOCKED_LUNAR_CRS = "IAU_2015:30100"
LOCKED_LUNAR_RADIUS_M = 1_737_400.0


@dataclass(frozen=True)
class HazardThresholds:
    """Editable, versioned simulation thresholds (`TECHNICAL_LOCK.md` §5; NOT NASA standards)."""

    version: str = "v3.1-provisional"
    window_size_m: float = 10.0
    max_diameter_low_m: float = 2.0
    max_diameter_high_m: float = 4.0
    density_low_per_100m2: float = 2.0
    density_high_per_100m2: float = 5.0
    slope_low_deg: float = 5.0
    slope_high_deg: float = 10.0
    min_resolvable_px: float = 5.0


@dataclass(frozen=True)
class Stage02PerceptionEnvelope:
    """Normalized handoff payload from Stage 02 detector to Stage 03 geospatial fusion."""

    source_image_id: str
    model_id: str
    checkpoint_sha256: str
    profile_id: str
    gsd_m_per_px: float | None
    detections: list[dict[str, Any]]
    g1_status: PerceptionGateStatus = "G1_NOT_PASSED_FALLBACK_ACTIVE"
    scientifically_optimized: bool = False
    crs_wkt_or_id: str = LOCKED_LUNAR_CRS
    notes: tuple[str, ...] = field(
        default_factory=lambda: (
            "Raw/calibrated detection confidence is separate from physical hazard probability.",
            "Detections below 5 px native size cannot verify terrain safety below detectability floor.",
        )
    )
