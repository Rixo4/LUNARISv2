"""Background Job & Progress SSE API schemas (Task 15)."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel

JobTypeLiteral = Literal[
    "ANALYZE_REGION",
    "RECALCULATE_HAZARDS",
    "ASSESS_MISSION",
    "APPLY_REVIEW_REVISION",
    "RESTORE_REVISION",
    "GENERATE_EXPORT",
]

JobPhaseLiteral = Literal[
    "VALIDATING_INPUT",
    "LOADING_MODEL",
    "RUNNING_INFERENCE",
    "MEASURING_BOULDERS",
    "BUILDING_HAZARD_LAYERS",
    "ANALYZING_UNCERTAINTY",
    "RUNNING_OPTIONAL_SCIENCE",
    "PACKAGING_ARTIFACTS",
    "COMPLETED",
    "FAILED",
    "CANCELLED",
]


class JobStatusResponse(BaseModel):
    job_id: str
    analysis_id: str
    job_type: str
    queue_backend: str
    status: str
    phase: str
    progress_fraction: float
    attempts: int
    max_retries: int
    cancel_requested: bool
    heartbeat_utc: str | None
    created_utc: str
    updated_utc: str
    error: str | None
    result: dict[str, Any] | None


class JobEventResponse(BaseModel):
    seq: int
    job_id: str
    phase: str
    status: str
    progress_fraction: float
    message: str
    timestamp_utc: str


class JobCancelResponse(BaseModel):
    job_id: str
    analysis_id: str
    status: str
    cancel_requested: bool
    message: str
