"""Job Status, Polling Events, SSE Stream & Cancellation v1 endpoints (Task 15 + Stage 04E Authz)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse

from backend.api.dependencies import (
    AppContainer,
    authorize_job_access,
    get_container,
    require_mutation_access,
    require_read_access,
)
from backend.auth.permissions import require_minimum_role
from backend.core.security import validate_safe_identifier
from backend.schemas.jobs_api import JobCancelResponse, JobEventResponse, JobStatusResponse

router = APIRouter(prefix="/v1/jobs", tags=["Jobs"])


@router.get("/{job_id}", response_model=JobStatusResponse)
def get_job_status(
    job_id: str,
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> dict:
    validate_safe_identifier(job_id, label="job_id")
    return authorize_job_access(job_id, actor, container, minimum_role="VIEWER")


@router.get("/{job_id}/events")
def get_job_events(
    job_id: str,
    after_seq: int = Query(0, ge=0),
    stream: bool = Query(False, description="Set stream=true for Server-Sent Events"),
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> object:
    validate_safe_identifier(job_id, label="job_id")
    authorize_job_access(job_id, actor, container, minimum_role="VIEWER")
    if stream:
        return StreamingResponse(
            container.job_service.stream_sse_events(job_id, last_seq=after_seq),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )
    return [JobEventResponse(**ev).model_dump() for ev in container.job_service.list_events(job_id, after_seq=after_seq)]


@router.post("/{job_id}/cancel", response_model=JobCancelResponse)
def cancel_job(
    job_id: str,
    actor: dict = Depends(require_mutation_access),
    container: AppContainer = Depends(get_container),
) -> dict:
    validate_safe_identifier(job_id, label="job_id")
    require_minimum_role(actor, "RESEARCHER", action="cancel_job")
    authorize_job_access(job_id, actor, container, minimum_role="RESEARCHER")
    return container.job_service.cancel_job(job_id)
