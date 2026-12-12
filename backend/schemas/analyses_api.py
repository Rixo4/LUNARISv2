"""Analyses, Boulders, Hazards, Missions & Scientific Evidence API schemas (Tasks 07-10)."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from backend.schemas.common import StrictApiModel


class HazardConfigurationInput(StrictApiModel):
    config_version: str = "v3.1-custom"
    mode: Literal["terrain_inclusive", "boulder_only"] = "terrain_inclusive"
    cell_size_m: float = Field(1.0, gt=0.0, le=50.0)
    window_width_m: float = Field(10.0, gt=0.0, le=500.0)
    window_height_m: float = Field(10.0, gt=0.0, le=500.0)
    min_valid_coverage_fraction: float = Field(0.80, gt=0.0, le=1.0)
    diameter_metric: Literal["feret_max_m", "equivalent_diameter_m"] = "feret_max_m"
    diameter_low_upper_m: float = Field(2.0, gt=0.0)
    diameter_high_above_m: float = Field(4.0, gt=0.0)
    density_low_upper_per_100m2: float = Field(2.0, ge=0.0)
    density_high_above_per_100m2: float = Field(5.0, ge=0.0)
    slope_low_upper_deg: float = Field(5.0, ge=0.0, le=90.0)
    slope_high_above_deg: float = Field(10.0, ge=0.0, le=90.0)
    clearance_min_low_m: float | None = Field(default=None, ge=0.0)
    clearance_hard_high_m: float | None = Field(default=None, ge=0.0)
    obstacle_buffer_m: float = Field(0.0, ge=0.0)
    min_boulder_diameter_m: float | None = Field(default=None, gt=0.0)
    min_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    include_below_detectability_floor: bool = True
    near_threshold_use_uncertainty: bool = True
    mission_critical_diameter_m: float = Field(2.0, gt=0.0)
    min_detectable_px: float = Field(5.0, gt=0.0)
    require_g1_validated_detector: bool = True
    async_if_rebuild_required: bool = True


class MissionRequirementsInput(StrictApiModel):
    mission_id: str = "custom_mission"
    display_name: str = "Custom Lunar Mission Requirements (Illustrative)"
    min_hazardous_diameter_m: float = Field(2.0, gt=0.0)
    max_acceptable_slope_deg: float = Field(10.0, ge=0.0, le=90.0)
    min_observation_coverage_fraction: float = Field(0.80, gt=0.0, le=1.0)
    require_clear_visibility: bool = True
    min_required_recall: float = Field(0.90, ge=0.0, le=1.0)
    require_terrain_products: bool = True
    require_obstacle_height: bool = False
    max_allowable_height_m: float | None = Field(default=None, gt=0.0)
    required_vertical_clearance_m: float | None = Field(default=None, gt=0.0)
    max_height_uncertainty_m: float | None = Field(default=None, ge=0.0)
    max_acceptable_diameter_uncertainty_m: float | None = Field(default=None, gt=0.0)
    require_g1_validated_detector: bool = True
    is_illustrative_profile: bool = True


class AnalysisCreateRequest(StrictApiModel):
    dataset_id: str = Field("apollo17", min_length=1, max_length=128)
    model_id: str = Field("lunaris-v3-exp-c-yolo26s-seg", min_length=1, max_length=128)
    inference_profile: Literal["quick_scan", "regional_scan", "precision_scan"] = "regional_scan"
    execution_mode: Literal["essential", "scientific", "research"] = "scientific"
    reuse_cached_detections: bool = True
    confidence_threshold: float | None = Field(default=None, ge=0.0, le=1.0)
    hazard_configuration: HazardConfigurationInput | dict[str, Any] = Field(default_factory=HazardConfigurationInput)
    mission_requirements: MissionRequirementsInput | dict[str, Any] = Field(default_factory=MissionRequirementsInput)
    idempotency_key: str | None = Field(default=None, min_length=1, max_length=128)
    is_demonstration: bool = False


class AnalysisAcceptedResponse(BaseModel):
    analysis_id: str
    job_id: str
    status: str
    execution_mode: str
    reuse_cached_detections: bool
    deduplicated: bool = False
    status_url: str
    job_url: str


class AnalysisSummaryItem(BaseModel):
    analysis_id: str
    dataset_id: str
    model_id: str
    inference_profile: str
    execution_mode: str
    execution_state: str
    active_revision_id: str
    hazard_version: int
    latest_job_id: str | None
    is_demonstration: bool
    created_utc: str
    updated_utc: str


class AnalysisDetailResponse(AnalysisSummaryItem):
    manifest: dict[str, Any] | None


class AnalysisStatusResponse(BaseModel):
    analysis_id: str
    execution_state: str
    active_revision_id: str
    hazard_version: int
    latest_job_id: str | None
    job_status: str | None
    job_phase: str | None
    progress_fraction: float | None
    error: str | None


class BoulderListResponse(BaseModel):
    analysis_id: str
    revision_id: str
    total_filtered: int
    limit: int
    offset: int
    records: list[dict[str, Any]]


class HazardSummaryResponse(BaseModel):
    analysis_id: str
    revision_id: str
    hazard_version: int
    threshold_config: dict[str, Any]
    area_stats: dict[str, Any]
    density_summary: dict[str, Any]
    unioned_mapped_rock_area_m2: float
    unioned_mapped_rock_fraction: float
    clearance_summary: dict[str, Any]
    safeguard_low_hazard_supported: bool
    preserved_classes: list[str] = ["LOW_MAPPED_HAZARD", "CAUTION", "HIGH_MAPPED_HAZARD", "UNKNOWN"]
    cache_hit: bool = False
    ai_inference_reexecuted: bool = False
    processing_duration_ms: float = 0.0
    updated_layers: list[dict[str, Any]] = []


class HazardRecalculateResponse(BaseModel):
    mode: Literal["synchronous_cached", "async_evidence_rebuild"]
    analysis_id: str
    hazard_version: int
    revision_id: str
    job_id: str | None = None
    ai_inference_reexecuted: bool = False
    hazard_summary: HazardSummaryResponse | None = None


class MissionAssessResponse(BaseModel):
    analysis_id: str
    revision_id: str
    mission_compatibility: dict[str, Any]
    processing_duration_ms: float
