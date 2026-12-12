"""Unified Stage 03G analysis request, execution mode & deterministic configuration hashing (Task 03 & 06)."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Literal

from science.hazards.thresholds import HazardThresholdConfig
from science.photometry.solar_geometry import SolarGeometrySpec
from science.population.catalogue import DiameterDefinition
from science.uncertainty.compatibility import MissionRequirements, general_terrain_screening_mission
from science.uncertainty.visibility import VisibilityConfig

ExecutionMode = Literal["essential", "scientific", "research"]
ALLOWED_EXECUTION_MODES: tuple[str, ...] = ("essential", "scientific", "research")


@dataclass(frozen=True)
class AnalysisRequest:
    """Declarative request for `LunarisScienceEngine.analyze_region`."""

    source_imagery_path: str | Path
    dem_path: str | Path | None = None
    coverage_path: str | Path | None = None
    assumed_gsd_m_per_px: float | None = None
    cached_catalogue_path: str | Path | None = None
    cached_stage02_json_path: str | Path | None = None
    checkpoint_path: str | Path | None = None
    inference_profile: str = "regional_scan"
    confidence_threshold: float | None = None
    mode: ExecutionMode = "scientific"
    hazard_config: HazardThresholdConfig = field(default_factory=HazardThresholdConfig)
    mission_requirements: MissionRequirements = field(default_factory=general_terrain_screening_mission)
    visibility_config: VisibilityConfig = field(default_factory=VisibilityConfig)
    solar_geometry: SolarGeometrySpec | None = None
    solar_product_id: str | None = None
    population_diameter_definition: DiameterDefinition = "equivalent_diameter_m"
    population_d_min_m: float | None = None
    population_unresolved_interval_m: tuple[float, float] = (0.3, 3.0)
    population_n_bootstrap: int = 40
    seed: int = 42
    analysis_id: str | None = None
    is_demonstration: bool = False
    region_id: str | None = None

    def __post_init__(self) -> None:
        if self.mode not in ALLOWED_EXECUTION_MODES:
            raise ValueError(f"Unsupported execution mode '{self.mode}'; choose from {ALLOWED_EXECUTION_MODES}")

    def config_hash(self) -> str:
        """Return deterministic SHA-256 prefix over scientific parameters (excluding local filesystem paths)."""
        payload = {
            "inference_profile": self.inference_profile,
            "confidence_threshold": self.confidence_threshold,
            "mode": self.mode,
            "hazard_config": self.hazard_config.to_dict(),
            "mission_requirements": self.mission_requirements.to_dict(),
            "visibility_version": self.visibility_config.version,
            "solar_geometry": self.solar_geometry.to_dict() if self.solar_geometry else None,
            "population_diameter_definition": self.population_diameter_definition,
            "population_d_min_m": self.population_d_min_m,
            "population_unresolved_interval_m": list(self.population_unresolved_interval_m),
            "population_n_bootstrap": self.population_n_bootstrap,
            "seed": self.seed,
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:20]

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_imagery_path": str(self.source_imagery_path),
            "dem_path": str(self.dem_path) if self.dem_path else None,
            "coverage_path": str(self.coverage_path) if self.coverage_path else None,
            "cached_catalogue_path": str(self.cached_catalogue_path) if self.cached_catalogue_path else None,
            "checkpoint_path": str(self.checkpoint_path) if self.checkpoint_path else None,
            "inference_profile": self.inference_profile,
            "confidence_threshold": self.confidence_threshold,
            "mode": self.mode,
            "hazard_config": self.hazard_config.to_dict(),
            "mission_requirements": self.mission_requirements.to_dict(),
            "solar_geometry": self.solar_geometry.to_dict() if self.solar_geometry else None,
            "population_diameter_definition": self.population_diameter_definition,
            "population_d_min_m": self.population_d_min_m,
            "population_unresolved_interval_m": list(self.population_unresolved_interval_m),
            "seed": self.seed,
            "is_demonstration": self.is_demonstration,
            "region_id": self.region_id,
            "config_hash": self.config_hash(),
        }
