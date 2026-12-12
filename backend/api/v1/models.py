"""Model Registry v1 endpoints (Task 05)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status

from backend.api.dependencies import AppContainer, get_container, require_read_access
from backend.schemas.models_api import (
    ModelCapabilitiesResponse,
    ModelDetailResponse,
    ModelSummaryResponse,
)

router = APIRouter(prefix="/v1/models", tags=["Models"])


@router.get("", response_model=list[ModelSummaryResponse])
def list_models(
    _: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> list[dict]:
    return container.model_service.list_models()


@router.get("/{model_id}", response_model=ModelDetailResponse)
def get_model(
    model_id: str,
    _: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> dict:
    model = container.model_service.get_model(model_id)
    if model is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown model_id: {model_id}")
    return model


@router.get("/{model_id}/capabilities", response_model=ModelCapabilitiesResponse)
def get_model_capabilities(
    model_id: str,
    _: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> dict:
    caps = container.model_service.get_model_capabilities(model_id)
    if caps is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown model_id: {model_id}")
    return caps
