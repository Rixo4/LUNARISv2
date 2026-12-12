"""Human Verification & Revision API schemas (Task 11)."""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

from backend.schemas.common import StrictApiModel

ReviewActionLiteral = Literal[
    "accept_detection",
    "reject_false_positive",
    "add_missed_boulder",
    "edit_polygon",
    "mark_uncertain",
    "mark_unusable_area",
    "add_note",
]


class ReviewActionSchema(StrictApiModel):
    action: ReviewActionLiteral
    target_boulder_id: str | None = None
    polygon_px: list[list[float]] | None = None
    unusable_polygon_px: list[list[float]] | None = None
    reason: str = Field(..., min_length=1, max_length=500)
    notes: str = Field("", max_length=2000)


class ReviewSubmissionRequest(StrictApiModel):
    expected_parent_revision_id: str = Field(..., min_length=1)
    summary_reason: str = Field("Manual verification review", min_length=1, max_length=500)
    actions: list[ReviewActionSchema] = Field(..., min_length=1, max_length=200)
    is_demonstration_only: bool = False
    client_reviewer_label: str | None = Field(default=None, max_length=100)


class RevisionRestoreRequest(StrictApiModel):
    expected_parent_revision_id: str = Field(..., min_length=1)
    reason: str = Field("Restore earlier verified revision", min_length=1, max_length=500)
    is_demonstration_only: bool = False


class ReviewRevisionAcceptedResponse(BaseModel):
    analysis_id: str
    job_id: str
    previous_revision_id: str
    target_status: str
    actor_identity: dict[str, Any]


class RevisionSummaryResponse(BaseModel):
    revision_id: str
    parent_revision_id: str | None
    revision_number: int
    created_utc: str
    reviewer_id: str
    summary_reason: str
    active_boulder_count: int
    accepted_count: int
    rejected_count: int
    uncertain_count: int
    human_added_count: int
    edited_count: int
    unusable_area_count: int
    note_count: int
    catalogue_digest: str
    baseline_ai_digest: str
    is_demonstration_only: bool
    human_verified_not_ground_truth: bool
    actions: list[dict[str, Any]]
