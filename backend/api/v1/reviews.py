"""Human Verification Reviews & Versioned Revision v1 endpoints (Task 11 + Stage 04E Authz)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, status

from backend.api.dependencies import (
    AppContainer,
    authorize_analysis_access,
    get_container,
    require_mutation_access,
    require_read_access,
)
from backend.auth.permissions import require_minimum_role
from backend.core.security import validate_safe_identifier
from backend.schemas.reviews_api import (
    ReviewRevisionAcceptedResponse,
    ReviewSubmissionRequest,
    RevisionRestoreRequest,
    RevisionSummaryResponse,
)

router = APIRouter(prefix="/v1/analyses/{analysis_id}", tags=["Human Verification"])


@router.get("/reviews", response_model=list[RevisionSummaryResponse])
@router.get("/revisions", response_model=list[RevisionSummaryResponse])
def list_revisions(
    analysis_id: str,
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> list[dict]:
    validate_safe_identifier(analysis_id, label="analysis_id")
    authorize_analysis_access(analysis_id, actor, container, minimum_role="VIEWER")
    return container.analysis_service.list_revisions(analysis_id)


@router.post("/reviews", response_model=ReviewRevisionAcceptedResponse, status_code=status.HTTP_202_ACCEPTED)
def submit_review_revision(
    analysis_id: str,
    body: ReviewSubmissionRequest,
    actor: dict = Depends(require_mutation_access),
    container: AppContainer = Depends(get_container),
) -> dict:
    validate_safe_identifier(analysis_id, label="analysis_id")
    require_minimum_role(actor, "REVIEWER", action="submit_review_revision")
    authorize_analysis_access(analysis_id, actor, container, minimum_role="REVIEWER")
    return container.analysis_service.submit_review_revision(
        analysis_id,
        expected_parent_revision_id=body.expected_parent_revision_id,
        summary_reason=body.summary_reason,
        actions=[a.model_dump() for a in body.actions],
        actor_identity=actor,
        is_demonstration_only=body.is_demonstration_only,
    )


@router.post("/revisions/{revision_id}/restore", response_model=ReviewRevisionAcceptedResponse, status_code=status.HTTP_202_ACCEPTED)
def restore_revision(
    analysis_id: str,
    revision_id: str,
    body: RevisionRestoreRequest,
    actor: dict = Depends(require_mutation_access),
    container: AppContainer = Depends(get_container),
) -> dict:
    validate_safe_identifier(analysis_id, label="analysis_id")
    validate_safe_identifier(revision_id, label="revision_id")
    require_minimum_role(actor, "OWNER", action="restore_revision")
    authorize_analysis_access(analysis_id, actor, container, minimum_role="OWNER")
    return container.analysis_service.restore_revision(
        analysis_id,
        revision_id,
        expected_parent_revision_id=body.expected_parent_revision_id,
        reason=body.reason,
        actor_identity=actor,
        is_demonstration_only=body.is_demonstration_only,
    )
