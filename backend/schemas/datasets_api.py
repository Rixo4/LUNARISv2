"""Dataset & Imagery API Pydantic schemas (Task 06)."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class DatasetSummaryResponse(BaseModel):
    dataset_id: str
    name: str
    tier: str
    coordinate_system_mode: str
    crs_id: str | None
    width_px: int
    height_px: int
    gsd_m_per_px: float | None
    imagery_sha256: str
    has_dem: bool
    has_coverage_mask: bool
    is_immutable: bool
    created_utc: str


class DatasetMetadataResponse(DatasetSummaryResponse):
    planetary_body: str = "moon"
    lunar_radius_m: float = 1_737_400.0
    metadata: dict[str, Any]
    preview_available: bool


class DatasetUploadResponse(BaseModel):
    dataset: DatasetSummaryResponse
    deduplicated: bool
    warnings: list[str]
