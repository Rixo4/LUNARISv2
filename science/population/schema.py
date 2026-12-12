"""Versioned Stage 03F population-model scientific record schema (Task 15)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

POPULATION_SCHEMA_VERSION = "3.1.0-stage03f"

PopulationValidationStatus = Literal[
    "NOT_AVAILABLE",
    "INSUFFICIENT_DATA",
    "DESCRIPTIVE_ONLY",
    "EXPERIMENTAL_CONDITIONAL",
    "INDEPENDENTLY_VALIDATED",
]

ALLOWED_POPULATION_STATUSES: tuple[str, ...] = (
    "NOT_AVAILABLE",
    "INSUFFICIENT_DATA",
    "DESCRIPTIVE_ONLY",
    "EXPERIMENTAL_CONDITIONAL",
    "INDEPENDENTLY_VALIDATED",
)


@dataclass(frozen=True)
class PopulationModelRecord:
    """Versioned, provenance-complete Stage 03F population output record (null for unsupported fields)."""

    source_id: str | None
    model_checkpoint_sha256: str | None
    inference_profile: str | None
    survey_area_m2: float | None
    diameter_definition: str | None
    observed_population_count: int | None
    fitting_population_count: int | None
    fitting_diameter_min_m: float | None
    fitting_diameter_max_m: float | None
    distribution_type: str | None
    distribution_parameters: dict[str, Any] = field(default_factory=dict)
    unresolved_diameter_interval_m: tuple[float, float] | list[float] | None = None
    estimated_unresolved_density_per_m2: float | None = None
    estimated_unresolved_abundance: float | None = None
    uncertainty_interval: dict[str, Any] | None = None
    uncertainty_type: str | None = None
    completeness_model_status: str | None = None
    validation_status: PopulationValidationStatus = "DESCRIPTIVE_ONLY"
    assumptions: tuple[str, ...] | list[str] = ()
    quality_flags: tuple[str, ...] | list[str] = ()
    provenance: dict[str, Any] = field(default_factory=dict)
    schema_version: str = POPULATION_SCHEMA_VERSION

    def __post_init__(self) -> None:
        if self.validation_status not in ALLOWED_POPULATION_STATUSES:
            raise ValueError(
                f"Invalid validation_status '{self.validation_status}'; expected one of {ALLOWED_POPULATION_STATUSES}"
            )

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        if isinstance(d.get("unresolved_diameter_interval_m"), tuple):
            d["unresolved_diameter_interval_m"] = list(d["unresolved_diameter_interval_m"])
        d["assumptions"] = list(d.get("assumptions") or [])
        d["quality_flags"] = list(d.get("quality_flags") or [])
        return d
