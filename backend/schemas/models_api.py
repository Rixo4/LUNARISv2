"""Model Registry Pydantic API schemas (Task 05)."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class ModelSummaryResponse(BaseModel):
    model_id: str
    architecture: str
    checkpoint_available: bool
    checkpoint_sha256: str | None
    g1_status: str
    scientifically_optimized: bool
    is_fallback: bool
    status_label: str
    supported_inference_profiles: list[str]


class ModelDetailResponse(ModelSummaryResponse):
    validation_metrics: dict[str, Any]
    validation_methodology: str
    calibration_available_profiles: list[str]
    detectability_available_profiles: list[str]
    limitations: list[str]


class ModelCapabilitiesResponse(BaseModel):
    model_id: str
    checkpoint_available: bool
    checkpoint_sha256: str | None
    g1_status: str
    profiles: dict[str, dict[str, Any]]
    limitations: list[str]
