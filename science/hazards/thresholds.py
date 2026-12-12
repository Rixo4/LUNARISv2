"""Stage 03C — Versioned, editable lunar hazard thresholds and preset scenarios."""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import asdict, dataclass, field
from typing import Any, Literal

AnalysisMode = Literal["terrain_inclusive", "boulder_only"]


@dataclass(frozen=True)
class HazardThresholdConfig:
    """Editable, validated Stage 03C simulation thresholds (NOT NASA/vehicle standards).

    Classification boundary semantics (Task 08):
    - `value < low_upper` -> strict low-hazard candidate
    - `low_upper <= value <= high_above` -> caution band (boundary values equal to cutoffs map to CAUTION!)
    - `value > high_above` -> hard high-hazard exceedance
    """

    version: str = "v3.1-default-illustrative"
    scenario_name: str = "default"
    mode: AnalysisMode = "terrain_inclusive"
    is_illustrative_default: bool = True

    # Diameter thresholds (horizontal equivalent / max Feret diameter in metres)
    diameter_low_upper_m: float = 2.0
    diameter_high_above_m: float = 4.0
    diameter_metric: Literal["feret_max_m", "equivalent_diameter_m"] = "feret_max_m"

    # Density thresholds (boulders per 100 m^2)
    density_low_upper_per_100m2: float = 2.0
    density_high_above_per_100m2: float = 5.0

    # Terrain slope thresholds (degrees, derived from DEM finite differences)
    slope_low_upper_deg: float = 5.0
    slope_high_above_deg: float = 10.0

    # Optional clearance thresholds (horizontal distance in metres from mapped obstacles / unknown edges)
    clearance_min_low_m: float | None = None
    clearance_hard_high_m: float | None = None
    obstacle_buffer_m: float = 0.0

    # Moving window & analysis grid configuration
    window_width_m: float = 10.0
    window_height_m: float = 10.0
    cell_size_m: float = 1.0
    min_valid_coverage_fraction: float = 0.80

    # Boulder acceptance filters
    min_boulder_diameter_m: float | None = None
    min_confidence: float | None = None
    include_below_detectability_floor: bool = True

    # Scientific safeguards (Task 09)
    mission_critical_diameter_m: float = 2.0
    min_detectable_px: float = 5.0
    require_g1_validated_detector: bool = True
    near_threshold_use_uncertainty: bool = True

    notes: tuple[str, ...] = field(
        default_factory=lambda: (
            "Illustrative simulation thresholds from LUNARIS V3.1 TECHNICAL_LOCK.md; NOT NASA or vehicle standards.",
            "Boundary values equal to low_upper or high_above belong to CAUTION.",
        )
    )

    def __post_init__(self) -> None:
        self.validate()

    def validate(self) -> None:
        pos_checks = (
            ("diameter_low_upper_m", self.diameter_low_upper_m),
            ("diameter_high_above_m", self.diameter_high_above_m),
            ("density_low_upper_per_100m2", self.density_low_upper_per_100m2),
            ("density_high_above_per_100m2", self.density_high_above_per_100m2),
            ("slope_low_upper_deg", self.slope_low_upper_deg),
            ("slope_high_above_deg", self.slope_high_above_deg),
            ("window_width_m", self.window_width_m),
            ("window_height_m", self.window_height_m),
            ("cell_size_m", self.cell_size_m),
            ("mission_critical_diameter_m", self.mission_critical_diameter_m),
            ("min_detectable_px", self.min_detectable_px),
        )
        for name, val in pos_checks:
            if not math.isfinite(float(val)) or float(val) <= 0.0:
                raise ValueError(f"Threshold '{name}' must be finite and > 0; got {val}")

        if self.diameter_high_above_m < self.diameter_low_upper_m:
            raise ValueError("diameter_high_above_m must be >= diameter_low_upper_m")
        if self.density_high_above_per_100m2 < self.density_low_upper_per_100m2:
            raise ValueError("density_high_above_per_100m2 must be >= density_low_upper_per_100m2")
        if self.slope_high_above_deg < self.slope_low_upper_deg:
            raise ValueError("slope_high_above_deg must be >= slope_low_upper_deg")
        if not (0.0 < self.min_valid_coverage_fraction <= 1.0):
            raise ValueError("min_valid_coverage_fraction must lie in (0.0, 1.0]")
        if self.obstacle_buffer_m < 0.0 or not math.isfinite(self.obstacle_buffer_m):
            raise ValueError("obstacle_buffer_m must be >= 0 and finite")
        if self.clearance_hard_high_m is not None and self.clearance_hard_high_m < 0.0:
            raise ValueError("clearance_hard_high_m must be >= 0")
        if self.clearance_min_low_m is not None:
            if self.clearance_min_low_m < 0.0:
                raise ValueError("clearance_min_low_m must be >= 0")
            if self.clearance_hard_high_m is not None and self.clearance_min_low_m < self.clearance_hard_high_m:
                raise ValueError("clearance_min_low_m must be >= clearance_hard_high_m")
        if self.min_confidence is not None and not (0.0 <= self.min_confidence <= 1.0):
            raise ValueError("min_confidence must lie in [0.0, 1.0]")
        if self.min_boulder_diameter_m is not None and self.min_boulder_diameter_m < 0.0:
            raise ValueError("min_boulder_diameter_m must be >= 0")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def evidence_key_dict(self) -> dict[str, Any]:
        """Subset of fields whose modification invalidates cached moving-window/clearance layers."""
        return {
            "window_width_m": self.window_width_m,
            "window_height_m": self.window_height_m,
            "cell_size_m": self.cell_size_m,
            "obstacle_buffer_m": self.obstacle_buffer_m,
            "min_boulder_diameter_m": self.min_boulder_diameter_m,
            "min_confidence": self.min_confidence,
            "include_below_detectability_floor": self.include_below_detectability_floor,
            "diameter_metric": self.diameter_metric,
        }

    def evidence_hash(self) -> str:
        raw = json.dumps(self.evidence_key_dict(), sort_keys=True).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()[:16]

    def config_hash(self) -> str:
        raw = json.dumps(self.to_dict(), sort_keys=True).encode("utf-8")
        return hashlib.sha256(raw).hexdigest()[:16]


def default_threshold_config(
    *,
    mode: AnalysisMode = "terrain_inclusive",
    require_g1_validated_detector: bool = True,
) -> HazardThresholdConfig:
    """Scenario A — Locked V3.1 illustrative defaults."""
    return HazardThresholdConfig(
        version="v3.1-scenario-a-default",
        scenario_name="Scenario A — Default thresholds",
        mode=mode,
        require_g1_validated_detector=require_g1_validated_detector,
    )


def conservative_threshold_config(
    *,
    mode: AnalysisMode = "terrain_inclusive",
    require_g1_validated_detector: bool = True,
) -> HazardThresholdConfig:
    """Scenario B — Stricter obstacle size, density, slope, and clearance limits."""
    return HazardThresholdConfig(
        version="v3.1-scenario-b-conservative",
        scenario_name="Scenario B — Conservative thresholds",
        mode=mode,
        diameter_low_upper_m=1.5,
        diameter_high_above_m=3.0,
        density_low_upper_per_100m2=1.0,
        density_high_above_per_100m2=3.0,
        slope_low_upper_deg=3.0,
        slope_high_above_deg=7.0,
        clearance_min_low_m=4.0,
        clearance_hard_high_m=2.0,
        mission_critical_diameter_m=1.5,
        require_g1_validated_detector=require_g1_validated_detector,
    )


def permissive_threshold_config(
    *,
    mode: AnalysisMode = "terrain_inclusive",
    require_g1_validated_detector: bool = True,
) -> HazardThresholdConfig:
    """Scenario C — Relaxed illustrative limits while preserving scientific evidence safeguards."""
    return HazardThresholdConfig(
        version="v3.1-scenario-c-permissive",
        scenario_name="Scenario C — Permissive thresholds",
        mode=mode,
        diameter_low_upper_m=3.0,
        diameter_high_above_m=6.0,
        density_low_upper_per_100m2=4.0,
        density_high_above_per_100m2=8.0,
        slope_low_upper_deg=8.0,
        slope_high_above_deg=15.0,
        mission_critical_diameter_m=3.0,
        require_g1_validated_detector=require_g1_validated_detector,
    )
