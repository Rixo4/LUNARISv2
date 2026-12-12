"""Artifact & Export API Pydantic schemas (Task 16)."""
from __future__ import annotations

from pydantic import BaseModel

from backend.schemas.common import StrictApiModel


class ArtifactMetadataResponse(BaseModel):
    artifact_id: str
    analysis_id: str
    revision_id: str
    hazard_version: int
    kind: str
    relative_name: str
    media_type: str
    size_bytes: int
    sha256: str
    download_url: str
    created_utc: str


class ExportCreateRequest(StrictApiModel):
    create_zip: bool = True
    include_visualizations: bool = True
    include_mission_intelligence: bool = True


class ExportSummaryResponse(BaseModel):
    analysis_id: str
    revision_id: str
    hazard_version: int
    bundle_name: str
    artifact_count: int
    zip_artifact_id: str | None
    zip_download_url: str | None
    zip_sha256: str | None
    artifacts: list[ArtifactMetadataResponse]
