"""Shared strict Pydantic v2 API models, error envelopes & readiness schemas (Tasks 03 & 04)."""
from __future__ import annotations

import math
from typing import Any

from pydantic import BaseModel, ConfigDict, model_validator


class StrictApiModel(BaseModel):
    """Base API schema strictly rejecting non-finite NaN/Inf floats and Earth CRS leaks."""

    model_config = ConfigDict(
        extra="forbid",
        ser_json_inf_nan="null",
        populate_by_name=True,
    )

    @model_validator(mode="before")
    @classmethod
    def _reject_nonfinite_inputs(cls, data: Any) -> Any:
        def _check(v: Any) -> None:
            if isinstance(v, float) and not math.isfinite(v):
                raise ValueError(f"Non-finite float {v!r} is forbidden in scientific API payloads.")
            if isinstance(v, dict):
                for vv in v.values():
                    _check(vv)
            elif isinstance(v, (list, tuple)):
                for vv in v:
                    _check(vv)

        _check(data)
        return data


class ErrorEnvelope(BaseModel):
    error: str
    detail: str
    status_code: int
    correlation_id: str


class RootInfoResponse(BaseModel):
    service: str
    version: str
    stage: str
    environment: str
    docs_url: str
    redoc_url: str
    openapi_url: str
    scientific_release_approved: bool = False


class HealthResponse(BaseModel):
    status: str
    service: str
    version: str
    stage: str
    g1_detector_passed: bool = False
    g2_scientific_release_passed: bool = False


class SubsystemReadiness(BaseModel):
    available: bool
    detail: str


class ReadinessResponse(BaseModel):
    ready: bool
    api_service: SubsystemReadiness
    science_worker: SubsystemReadiness
    geo_bridge: SubsystemReadiness
    model_artifacts: SubsystemReadiness
    scientific_data: SubsystemReadiness
    persistence_and_storage: SubsystemReadiness
    optional_redis_queue: SubsystemReadiness
    g1_detector_passed: bool = False
    g2_scientific_release_passed: bool = False
    readiness_cache: dict[str, Any] | None = None
    note: str = "HTTP service readiness does NOT grant Stage 02 G1 or Stage 03 G2 scientific approval."
