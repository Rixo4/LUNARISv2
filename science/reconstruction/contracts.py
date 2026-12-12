"""Stage 06F immutable contracts for capabilities, repeated observations, multi-illumination & stereo."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

CapabilityState = Literal[
    "AVAILABLE",
    "AVAILABLE_WITH_LIMITATIONS",
    "INSUFFICIENT_EVIDENCE",
    "MISSING_REQUIRED_DATA",
    "UNSUPPORTED_PREREQUISITES",
    "SYNTHETIC_VALIDATED_ONLY",
    "EXPERIMENTAL",
    "NOT_AVAILABLE",
]

AssociationState = Literal[
    "matched",
    "unique_supported_observation",
    "ambiguous_correspondence",
    "registration_insufficient",
    "visibility_insufficient",
    "conflicting_observations",
]


@dataclass(frozen=True)
class AdvancedCapabilityStatus:
    """Explicit readiness & prerequisite disclosure for one conditional research capability."""

    capability_id: str
    display_name: str
    implementation_status: str
    validation_status: CapabilityState
    required_inputs: tuple[str, ...]
    available_inputs: tuple[str, ...]
    missing_inputs: tuple[str, ...]
    supported_operations: tuple[str, ...]
    scientific_limitations: tuple[str, ...]
    reason: str
    is_operational_for_apollo17: bool = False

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        for k in (
            "required_inputs",
            "available_inputs",
            "missing_inputs",
            "supported_operations",
            "scientific_limitations",
        ):
            d[k] = list(d[k])
        return d


@dataclass(frozen=True)
class RepeatedObservationRecord:
    """Immutable single-acquisition observation record with detection provenance."""

    observation_id: str
    source_image_id: str
    dataset_id: str
    acquisition_utc: str | None
    solar_incidence_deg: float | None
    solar_azimuth_ccw_deg: float | None
    emission_deg: float | None
    phase_deg: float | None
    source_raster_hash: str
    native_gsd_m: float
    crs_id: str
    transform_list: tuple[float, float, float, float, float, float]
    bounds_projected_m: tuple[float, float, float, float]
    valid_coverage_fraction: float
    registration_quality_note: str
    model_id: str
    checkpoint_sha256: str
    inference_profile: str
    is_blended_mosaic: bool = False
    is_synthetic: bool = False
    detection_records: tuple[dict[str, Any], ...] = ()
    obscured_regions_xy_m: tuple[tuple[float, float, float, float], ...] = ()

    def __post_init__(self) -> None:
        if not self.observation_id.strip():
            raise ValueError("observation_id must be non-empty.")
        if self.native_gsd_m <= 0.0:
            raise ValueError(f"native_gsd_m must be > 0, got {self.native_gsd_m}")
        if not (0.0 <= self.valid_coverage_fraction <= 1.0):
            raise ValueError(f"valid_coverage_fraction out of [0, 1]: {self.valid_coverage_fraction}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "observation_id": self.observation_id,
            "source_image_id": self.source_image_id,
            "dataset_id": self.dataset_id,
            "acquisition_utc": self.acquisition_utc,
            "solar_incidence_deg": self.solar_incidence_deg,
            "solar_azimuth_ccw_deg": self.solar_azimuth_ccw_deg,
            "emission_deg": self.emission_deg,
            "phase_deg": self.phase_deg,
            "source_raster_hash": self.source_raster_hash,
            "native_gsd_m": self.native_gsd_m,
            "crs_id": self.crs_id,
            "transform_list": list(self.transform_list),
            "bounds_projected_m": list(self.bounds_projected_m),
            "valid_coverage_fraction": self.valid_coverage_fraction,
            "registration_quality_note": self.registration_quality_note,
            "model_id": self.model_id,
            "checkpoint_sha256": self.checkpoint_sha256,
            "inference_profile": self.inference_profile,
            "is_blended_mosaic": self.is_blended_mosaic,
            "is_synthetic": self.is_synthetic,
            "detection_count": len(self.detection_records),
        }


@dataclass(frozen=True)
class RegistrationValidationResult:
    """Registration & resolution compatibility check between repeated observations."""

    reference_observation_id: str
    target_observation_id: str
    crs_compatible: bool
    overlap_exists: bool
    overlap_bounds_m: tuple[float, float, float, float] | None
    overlap_fraction: float
    gsd_ratio: float
    resolution_compatible: bool
    tie_point_count: int
    rmse_m: float | None
    max_residual_m: float | None
    registration_confidence: str
    usable: bool
    rejection_reasons: tuple[str, ...] = ()
    applied_shift_xy_m: tuple[float, float] = (0.0, 0.0)
    visual_mosaic_separate_from_science: bool = True

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["overlap_bounds_m"] = list(self.overlap_bounds_m) if self.overlap_bounds_m else None
        d["rejection_reasons"] = list(self.rejection_reasons)
        d["applied_shift_xy_m"] = list(self.applied_shift_xy_m)
        return d


@dataclass(frozen=True)
class FusedObservationAssociation:
    """Audit-preserving detection association record across repeated observations."""

    association_id: str
    association_state: AssociationState
    centroid_x_m: float
    centroid_y_m: float
    representative_diameter_m: float | None
    source_observation_ids: tuple[str, ...]
    source_detection_ids: tuple[str, ...]
    spatial_separation_m: float | None
    relative_diameter_diff: float | None
    review_required: bool
    reason: str
    raw_confidence_preserved: tuple[float | None, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["source_observation_ids"] = list(self.source_observation_ids)
        d["source_detection_ids"] = list(self.source_detection_ids)
        d["raw_confidence_preserved"] = list(self.raw_confidence_preserved)
        return d


@dataclass(frozen=True)
class MultiIlluminationFusionResult:
    """Complete Stage 06F multi-illumination registration + conditional fusion output."""

    observation_ids: tuple[str, ...]
    is_synthetic_validation: bool
    registration_reports: tuple[RegistrationValidationResult, ...]
    associations: tuple[FusedObservationAssociation, ...]
    state_counts: dict[str, int]
    usable_evidence_merged: bool
    scientific_limitations: tuple[str, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "observation_ids": list(self.observation_ids),
            "is_synthetic_validation": self.is_synthetic_validation,
            "registration_reports": [r.to_dict() for r in self.registration_reports],
            "associations": [a.to_dict() for a in self.associations],
            "state_counts": dict(self.state_counts),
            "usable_evidence_merged": self.usable_evidence_merged,
            "scientific_limitations": list(self.scientific_limitations),
        }


@dataclass(frozen=True)
class StereoPairInput:
    """Stereo observation pair & viewing-geometry metadata contract."""

    left_image_id: str
    right_image_id: str
    left_orbit_id: str | None
    right_orbit_id: str | None
    same_nac_left_right_strip: bool
    convergence_angle_deg: float | None
    solar_incidence_diff_deg: float | None
    overlap_fraction: float | None
    isis_calibrated: bool
    spice_kernels_available: bool
    crs_id: str = "IAU_2015:30100"

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class StereoDEMContract:
    """Output validation schema for NASA ASP / USGS ISIS reconstructed DEM products."""

    source_left_id: str
    source_right_id: str
    output_dem_hash: str | None
    native_gsd_m: float
    vertical_reference: str
    valid_coverage_fraction: float
    registration_residual_m: float | None
    completeness_fraction: float
    reference_comparison_performed: bool
    rmse_vs_reference_m: float | None
    pipeline_software: str = "UNAVAILABLE"
    is_synthetic: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
