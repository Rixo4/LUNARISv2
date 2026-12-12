"""Boulder Catalogue & Spatial Vector v1 endpoints (Task 08)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status

from backend.api.dependencies import (
    AppContainer,
    authorize_analysis_access,
    get_container,
    require_read_access,
)
from backend.core.security import validate_safe_identifier
from backend.schemas.analyses_api import BoulderListResponse

router = APIRouter(prefix="/v1/analyses/{analysis_id}/boulders", tags=["Boulders"])


@router.get("", response_model=BoulderListResponse)
def list_boulders(
    analysis_id: str,
    limit: int = Query(50, ge=1, le=500),
    offset: int = Query(0, ge=0),
    sort_by: str = Query("boulder_id"),
    sort_dir: str = Query("asc"),
    min_confidence: float | None = Query(default=None, ge=0.0, le=1.0),
    min_diameter_m: float | None = Query(default=None, gt=0.0),
    max_diameter_m: float | None = Query(default=None, gt=0.0),
    diameter_metric: str = Query("equivalent_diameter_m"),
    quality_flag: str | None = Query(default=None),
    review_status: str | None = Query(default=None),
    bbox_px: str | None = Query(default=None, description="Comma-separated x1,y1,x2,y2 pixel bounding box"),
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> dict:
    validate_safe_identifier(analysis_id, label="analysis_id")
    authorize_analysis_access(analysis_id, actor, container, minimum_role="VIEWER")
    bbox_tuple = None
    if bbox_px:
        parts = bbox_px.split(",")
        if len(parts) != 4:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="bbox_px must be x1,y1,x2,y2.")
        bbox_tuple = tuple(float(p) for p in parts)  # type: ignore[assignment]
    return container.analysis_service.query_boulders(
        analysis_id,
        limit=limit,
        offset=offset,
        sort_by=sort_by,
        sort_dir=sort_dir,
        min_confidence=min_confidence,
        min_diameter_m=min_diameter_m,
        max_diameter_m=max_diameter_m,
        diameter_metric=diameter_metric,
        quality_flag=quality_flag,
        review_status=review_status,
        bbox_px=bbox_tuple,
    )


@router.get("/statistics")
def get_boulder_statistics(
    analysis_id: str,
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> dict:
    validate_safe_identifier(analysis_id, label="analysis_id")
    authorize_analysis_access(analysis_id, actor, container, minimum_role="VIEWER")
    return container.analysis_service.get_boulder_statistics(analysis_id)


@router.get("/spatial")
def get_boulder_spatial(
    analysis_id: str,
    limit: int = Query(500, ge=1, le=2000),
    offset: int = Query(0, ge=0),
    min_confidence: float | None = Query(default=None, ge=0.0, le=1.0),
    min_diameter_m: float | None = Query(default=None, gt=0.0),
    max_diameter_m: float | None = Query(default=None, gt=0.0),
    diameter_metric: str = Query("equivalent_diameter_m"),
    review_status: str | None = Query(default=None),
    quality_flag: str | None = Query(default=None),
    bbox_px: str | None = Query(default=None, description="Pixel bbox x1,y1,x2,y2"),
    bbox_projected: str | None = Query(default=None, description="Projected metric bbox xmin,ymin,xmax,ymax"),
    bbox_lonlat: str | None = Query(default=None, description="Lunar lon/lat bbox lon_min,lat_min,lon_max,lat_max"),
    near_point_m: str | None = Query(default=None, description="Projected metric point x_m,y_m"),
    near_radius_m: float | None = Query(default=None, gt=0.0),
    geometry_mode: str = Query("full", pattern="^(full|centroid|simplified)$"),
    simplify_tolerance_px: float = Query(1.5, gt=0.0, le=20.0),
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> dict:
    validate_safe_identifier(analysis_id, label="analysis_id")
    authorize_analysis_access(analysis_id, actor, container, minimum_role="VIEWER")

    def _parse4(raw: str | None, name: str) -> tuple[float, float, float, float] | None:
        if not raw:
            return None
        parts = raw.split(",")
        if len(parts) != 4:
            raise HTTPException(status_code=400, detail=f"{name} must be 4 comma-separated numbers.")
        return tuple(float(p) for p in parts)  # type: ignore[return-value]

    near_pt = None
    if near_point_m:
        pts = near_point_m.split(",")
        if len(pts) != 2:
            raise HTTPException(status_code=400, detail="near_point_m must be x_m,y_m.")
        near_pt = (float(pts[0]), float(pts[1]))

    return container.visualization_service.query_boulders_spatial_filtered(
        analysis_id,
        limit=limit,
        offset=offset,
        min_confidence=min_confidence,
        min_diameter_m=min_diameter_m,
        max_diameter_m=max_diameter_m,
        diameter_metric=diameter_metric,  # type: ignore[arg-type]
        review_status=review_status,
        quality_flag=quality_flag,
        bbox_px=_parse4(bbox_px, "bbox_px"),
        bbox_projected_m=_parse4(bbox_projected, "bbox_projected"),
        bbox_lonlat_deg=_parse4(bbox_lonlat, "bbox_lonlat"),
        near_point_m=near_pt,
        near_radius_m=near_radius_m,
        geometry_mode=geometry_mode,  # type: ignore[arg-type]
        simplify_tolerance_px=simplify_tolerance_px,
    )


@router.get("/{boulder_id}")
def get_boulder_detail(
    analysis_id: str,
    boulder_id: str,
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> dict:
    validate_safe_identifier(analysis_id, label="analysis_id")
    validate_safe_identifier(boulder_id, label="boulder_id")
    authorize_analysis_access(analysis_id, actor, container, minimum_role="VIEWER")
    return container.analysis_service.get_boulder_detail(analysis_id, boulder_id)
