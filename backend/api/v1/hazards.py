"""Dynamic Hazard Inspection & Recalculation v1 endpoints (Task 09 + Stage 04E Authz)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from fastapi.responses import JSONResponse

from backend.api.dependencies import (
    AppContainer,
    authorize_analysis_access,
    get_container,
    require_mutation_access,
    require_read_access,
)
from backend.auth.permissions import require_minimum_role
from backend.core.security import validate_safe_identifier
from backend.schemas.analyses_api import (
    HazardConfigurationInput,
    HazardRecalculateResponse,
    HazardSummaryResponse,
)
from backend.services.hazard_report_service import build_scientific_hazard_report

router = APIRouter(prefix="/v1/analyses/{analysis_id}/hazards", tags=["Hazards"])


def _safe_optional(fn: object, *args: object, **kwargs: object) -> object | None:
    try:
        return fn(*args, **kwargs)  # type: ignore[operator]
    except Exception:
        return None


@router.get("", response_model=HazardSummaryResponse)
@router.get("/summary", response_model=HazardSummaryResponse)
def get_hazard_summary(
    analysis_id: str,
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> dict:
    validate_safe_identifier(analysis_id, label="analysis_id")
    authorize_analysis_access(analysis_id, actor, container, minimum_role="VIEWER")
    return container.analysis_service.get_hazards_summary(analysis_id)


@router.get("/inspect")
def inspect_hazard_cell(
    analysis_id: str,
    row: int | None = Query(default=None, ge=0),
    col: int | None = Query(default=None, ge=0),
    lon_deg: float | None = Query(default=None),
    lat_deg: float | None = Query(default=None),
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> dict:
    validate_safe_identifier(analysis_id, label="analysis_id")
    authorize_analysis_access(analysis_id, actor, container, minimum_role="VIEWER")
    return container.analysis_service.inspect_hazard_cell(
        analysis_id,
        row=row,
        col=col,
        lon_deg=lon_deg,
        lat_deg=lat_deg,
    )


@router.post("/recalculate", response_model=HazardRecalculateResponse)
def recalculate_hazards(
    analysis_id: str,
    body: HazardConfigurationInput,
    actor: dict = Depends(require_mutation_access),
    container: AppContainer = Depends(get_container),
) -> JSONResponse:
    validate_safe_identifier(analysis_id, label="analysis_id")
    require_minimum_role(actor, "RESEARCHER", action="recalculate_hazards")
    authorize_analysis_access(analysis_id, actor, container, minimum_role="RESEARCHER")
    payload, code = container.analysis_service.recalculate_hazards(analysis_id, body.model_dump())
    return JSONResponse(status_code=code, content=payload)


@router.get("/report")
def get_scientific_hazard_report(
    analysis_id: str,
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> dict:
    validate_safe_identifier(analysis_id, label="analysis_id")
    authorize_analysis_access(analysis_id, actor, container, minimum_role="VIEWER")
    detail = container.analysis_service.get_analysis_detail(analysis_id)
    dataset_meta = container.dataset_service.get_dataset_metadata(detail["dataset_id"])
    hazard_summary = container.analysis_service.get_hazards_summary(analysis_id)
    evidence_dashboard = container.analysis_service.get_manifest_section(analysis_id, "evidence")
    terrain_meta = _safe_optional(container.visualization_service.get_terrain_metadata, analysis_id)
    layers_payload = _safe_optional(container.visualization_service.list_layers, analysis_id)
    boulders_page = _safe_optional(
        container.analysis_service.query_boulders,
        analysis_id,
        limit=500,
        sort_by="feret_max_m",
        sort_dir="desc",
    )
    model_detail = _safe_optional(container.model_service.get_model, detail["model_id"])
    capabilities_payload = _safe_optional(container.mission_service.get_advanced_capabilities, analysis_id)
    landing_list = _safe_optional(container.mission_service.list_results, analysis_id, "LANDING", limit=5)
    rover_list = _safe_optional(container.mission_service.list_results, analysis_id, "ROVER", limit=5)

    return build_scientific_hazard_report(
        analysis_detail=detail,
        dataset_meta=dataset_meta,
        hazard_summary=hazard_summary,
        evidence_dashboard=evidence_dashboard,
        terrain_meta=terrain_meta if isinstance(terrain_meta, dict) else None,
        layers_payload=layers_payload if isinstance(layers_payload, dict) else None,
        boulder_records=list(boulders_page.get("records") or []) if isinstance(boulders_page, dict) else [],
        model_detail=model_detail if isinstance(model_detail, dict) else None,
        capabilities_payload=capabilities_payload if isinstance(capabilities_payload, dict) else None,
        landing_latest=landing_list.get("latest") if isinstance(landing_list, dict) else None,
        rover_latest=rover_list.get("latest") if isinstance(rover_list, dict) else None,
    )
