"""Stage 04D (LUNARIS STREAM) Visualization Layer Registry, Tiles, COG, Inspection & Terrain v1 API."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from backend.api.dependencies import (
    AppContainer,
    get_container,
    require_mutation_access,
    require_read_access,
)
from backend.auth.permissions import authorize_project_resource, require_minimum_role
from backend.core.security import validate_safe_identifier

router = APIRouter(prefix="/v1/analyses/{analysis_id}", tags=["Visualization & Stream"])


def _authorize_analysis_access(
    analysis_id: str,
    actor: dict,
    container: AppContainer,
    *,
    minimum_role: str = "VIEWER",
) -> None:
    raw = container.analysis_repo.get(analysis_id)
    if raw is not None:
        authorize_project_resource(
            actor,
            resource_project_id=raw.get("project_id"),
            resource_owner_id=raw.get("owner_user_id"),
            minimum_role=minimum_role,  # type: ignore[arg-type]
            is_public_demo=bool(raw.get("is_demonstration", False)),
        )


@router.get("/layers")
def list_visualization_layers(
    analysis_id: str,
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> dict:
    validate_safe_identifier(analysis_id, label="analysis_id")
    _authorize_analysis_access(analysis_id, actor, container, minimum_role="VIEWER")
    return container.visualization_service.list_layers(analysis_id)


@router.get("/layers/{layer_id}")
def get_visualization_layer(
    analysis_id: str,
    layer_id: str,
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> dict:
    validate_safe_identifier(analysis_id, label="analysis_id")
    validate_safe_identifier(layer_id, label="layer_id")
    _authorize_analysis_access(analysis_id, actor, container, minimum_role="VIEWER")
    return container.visualization_service.get_layer_descriptor(analysis_id, layer_id)


@router.get("/layers/{layer_id}/metadata")
def get_visualization_layer_metadata(
    analysis_id: str,
    layer_id: str,
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> dict:
    validate_safe_identifier(analysis_id, label="analysis_id")
    validate_safe_identifier(layer_id, label="layer_id")
    _authorize_analysis_access(analysis_id, actor, container, minimum_role="VIEWER")
    return container.visualization_service.get_layer_metadata(analysis_id, layer_id)


@router.get("/layers/{layer_id}/legend")
def get_visualization_layer_legend(
    analysis_id: str,
    layer_id: str,
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> dict:
    validate_safe_identifier(analysis_id, label="analysis_id")
    validate_safe_identifier(layer_id, label="layer_id")
    _authorize_analysis_access(analysis_id, actor, container, minimum_role="VIEWER")
    return container.visualization_service.get_layer_descriptor(analysis_id, layer_id)["legend"]


@router.get("/layers/{layer_id}/preview")
def get_visualization_layer_preview(
    analysis_id: str,
    layer_id: str,
    palette: str | None = Query(default=None),
    vmin: float | None = Query(default=None),
    vmax: float | None = Query(default=None),
    opacity: float = Query(0.90, ge=0.0, le=1.0),
    highlight_min: float | None = Query(default=None),
    highlight_max: float | None = Query(default=None),
    max_dim: int = Query(512, ge=64, le=2048),
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> Response:
    validate_safe_identifier(analysis_id, label="analysis_id")
    validate_safe_identifier(layer_id, label="layer_id")
    _authorize_analysis_access(analysis_id, actor, container, minimum_role="VIEWER")
    png_bytes, cache_hit = container.visualization_service.render_layer_preview_png(
        analysis_id,
        layer_id,
        palette=palette,
        vmin=vmin,
        vmax=vmax,
        opacity=opacity,
        highlight_min=highlight_min,
        highlight_max=highlight_max,
        max_dim=max_dim,
    )
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={"X-Preview-Cache": "HIT" if cache_hit else "MISS"},
    )


@router.get("/layers/{layer_id}/tiles/{z}/{x}/{y}")
def get_visualization_layer_tile(
    analysis_id: str,
    layer_id: str,
    z: int,
    x: int,
    y: int,
    tile_size_px: int = Query(256, ge=64, le=1024),
    palette: str | None = Query(default=None),
    vmin: float | None = Query(default=None),
    vmax: float | None = Query(default=None),
    opacity: float = Query(0.90, ge=0.0, le=1.0),
    highlight_min: float | None = Query(default=None),
    highlight_max: float | None = Query(default=None),
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> Response:
    validate_safe_identifier(analysis_id, label="analysis_id")
    validate_safe_identifier(layer_id, label="layer_id")
    _authorize_analysis_access(analysis_id, actor, container, minimum_role="VIEWER")
    png_bytes, cache_hit, etag = container.visualization_service.render_layer_tile_png(
        analysis_id,
        layer_id,
        z=z,
        x=x,
        y=y,
        tile_size_px=tile_size_px,
        palette=palette,
        vmin=vmin,
        vmax=vmax,
        opacity=opacity,
        highlight_min=highlight_min,
        highlight_max=highlight_max,
    )
    return Response(
        content=png_bytes,
        media_type="image/png",
        headers={
            "X-Tile-Cache": "HIT" if cache_hit else "MISS",
            "ETag": f'"{etag}"',
            "Cache-Control": "public, max-age=3600",
        },
    )


@router.get("/layers/{layer_id}/inspect")
def inspect_visualization_layer_point(
    analysis_id: str,
    layer_id: str,
    row: int | None = Query(default=None, ge=0),
    col: int | None = Query(default=None, ge=0),
    lon_deg: float | None = Query(default=None),
    lat_deg: float | None = Query(default=None),
    px_x: float | None = Query(default=None, ge=0.0),
    px_y: float | None = Query(default=None, ge=0.0),
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> dict:
    validate_safe_identifier(analysis_id, label="analysis_id")
    validate_safe_identifier(layer_id, label="layer_id")
    _authorize_analysis_access(analysis_id, actor, container, minimum_role="VIEWER")
    return container.visualization_service.inspect_point(
        analysis_id,
        layer_id,
        row=row,
        col=col,
        lon_deg=lon_deg,
        lat_deg=lat_deg,
        px_x=px_x,
        px_y=px_y,
    )


@router.post("/layers/{layer_id}/cog", status_code=status.HTTP_201_CREATED)
def generate_layer_cog(
    analysis_id: str,
    layer_id: str,
    actor: dict = Depends(require_mutation_access),
    container: AppContainer = Depends(get_container),
) -> dict:
    validate_safe_identifier(analysis_id, label="analysis_id")
    validate_safe_identifier(layer_id, label="layer_id")
    require_minimum_role(actor, "RESEARCHER", action="generate_layer_cog")
    _authorize_analysis_access(analysis_id, actor, container, minimum_role="RESEARCHER")
    return container.visualization_service.generate_and_validate_cog(analysis_id, layer_id)


@router.get("/terrain/metadata")
def get_terrain_metadata(
    analysis_id: str,
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> dict:
    validate_safe_identifier(analysis_id, label="analysis_id")
    _authorize_analysis_access(analysis_id, actor, container, minimum_role="VIEWER")
    return container.visualization_service.get_terrain_metadata(analysis_id)


@router.get("/terrain/grid")
def get_terrain_grid(
    analysis_id: str,
    stride: int = Query(1, ge=1, le=16),
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> dict:
    validate_safe_identifier(analysis_id, label="analysis_id")
    _authorize_analysis_access(analysis_id, actor, container, minimum_role="VIEWER")
    return container.visualization_service.get_terrain_grid(analysis_id, stride=stride)
