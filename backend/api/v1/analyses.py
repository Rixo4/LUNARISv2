"""Analysis Lifecycle v1 endpoints (Task 07 + Stage 04E BOLA Authz)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status

from backend.api.dependencies import (
    AppContainer,
    authorize_analysis_access,
    authorize_dataset_access,
    get_container,
    require_mutation_access,
    require_read_access,
    resolve_upload_project_scope,
)
from backend.auth.permissions import require_minimum_role
from backend.core.security import validate_safe_identifier
from backend.schemas.analyses_api import (
    AnalysisAcceptedResponse,
    AnalysisCreateRequest,
    AnalysisDetailResponse,
    AnalysisStatusResponse,
    AnalysisSummaryItem,
)
from backend.schemas.jobs_api import JobCancelResponse

router = APIRouter(prefix="/v1/analyses", tags=["Analyses"])


@router.post("", response_model=AnalysisAcceptedResponse, status_code=status.HTTP_202_ACCEPTED)
def create_analysis(
    body: AnalysisCreateRequest,
    actor: dict = Depends(require_mutation_access),
    container: AppContainer = Depends(get_container),
) -> dict:
    require_minimum_role(actor, "RESEARCHER", action="create_analysis")
    ds_row = authorize_dataset_access(body.dataset_id, actor, container, minimum_role="VIEWER")
    if body.dataset_id != "apollo17":
        ds_meta = container.dataset_service.get_dataset_metadata(body.dataset_id)
        domain_meta = (ds_meta.get("metadata") or {}).get("lunar_domain_validation") or {}
        if domain_meta.get("accepted") is not True:
            from science.geospatial.lunar_domain_gate import validate_lunar_domain_image

            files = container.dataset_service.resolve_internal_files(body.dataset_id)
            if files.get("imagery") is not None:
                domain_res = validate_lunar_domain_image(files["imagery"])
                if not domain_res.accepted:
                    is_rejected = domain_res.outcome == "REJECTED"
                    raise HTTPException(
                        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                        detail={
                            "code": "UNSUPPORTED_IMAGERY" if is_rejected else "LUNAR_IMAGERY_UNCERTAIN",
                            "outcome": domain_res.outcome,
                            "message": (
                                "This image does not appear to contain supported lunar surface imagery. "
                                "Please upload a valid lunar terrain image and try again."
                                if is_rejected
                                else "Lunar surface imagery could not be reliably verified for this file."
                            ),
                            "reason": domain_res.reason,
                            "lunar_probability": domain_res.lunar_probability,
                            "top_non_lunar_category": domain_res.top_non_lunar_category,
                        },
                    )
    default_proj = ds_row.get("project_id") if body.dataset_id != "apollo17" else None
    project_id, owner_id = resolve_upload_project_scope(actor, default_proj, minimum_role="RESEARCHER")
    accepted, _ = container.analysis_service.submit_analysis(
        body.model_dump(),
        project_id=project_id,
        owner_user_id=owner_id,
    )
    return accepted


@router.get("", response_model=list[AnalysisSummaryItem])
def list_analyses(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> list[dict]:
    if str(actor.get("auth_mode") or "local_demo") == "supabase":
        actor_id = str(actor.get("actor_id") or "")
        project_roles = dict(actor.get("project_roles") or {})
        raw_all = container.analysis_repo.list_all(limit=max(limit + offset, 200), offset=0)
        visible = [
            container.analysis_service._summary_row(r)
            for r in raw_all
            if (
                bool(r.get("is_demonstration", False))
                or r.get("owner_user_id") == actor_id
                or (r.get("project_id") in project_roles)
            )
        ]
        return visible[offset : offset + limit]
    return container.analysis_service.list_analyses(limit=limit, offset=offset)


@router.get("/{analysis_id}", response_model=AnalysisDetailResponse)
def get_analysis(
    analysis_id: str,
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> dict:
    validate_safe_identifier(analysis_id, label="analysis_id")
    authorize_analysis_access(analysis_id, actor, container, minimum_role="VIEWER")
    return container.analysis_service.get_analysis_detail(analysis_id)


@router.get("/{analysis_id}/status", response_model=AnalysisStatusResponse)
def get_analysis_status(
    analysis_id: str,
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> dict:
    validate_safe_identifier(analysis_id, label="analysis_id")
    authorize_analysis_access(analysis_id, actor, container, minimum_role="VIEWER")
    return container.analysis_service.get_analysis_status(analysis_id)


@router.get("/{analysis_id}/capabilities")
def get_analysis_capabilities(
    analysis_id: str,
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> dict:
    validate_safe_identifier(analysis_id, label="analysis_id")
    authorize_analysis_access(analysis_id, actor, container, minimum_role="VIEWER")
    return container.analysis_service.get_capabilities(analysis_id)


@router.post("/{analysis_id}/cancel", response_model=JobCancelResponse)
def cancel_analysis(
    analysis_id: str,
    actor: dict = Depends(require_mutation_access),
    container: AppContainer = Depends(get_container),
) -> dict:
    validate_safe_identifier(analysis_id, label="analysis_id")
    require_minimum_role(actor, "RESEARCHER", action="cancel_analysis")
    authorize_analysis_access(analysis_id, actor, container, minimum_role="RESEARCHER")
    return container.analysis_service.cancel_analysis(analysis_id)
