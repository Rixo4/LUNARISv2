"""Artifacts, Byte-Range Streaming, R2 Presign & Verified Export Bundle v1 endpoints (Stage 04B/04C/04D)."""
from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import FileResponse, RedirectResponse, StreamingResponse

from backend.api.dependencies import (
    AppContainer,
    authorize_analysis_access,
    get_container,
    require_mutation_access,
    require_read_access,
)
from backend.auth.permissions import authorize_project_resource, require_minimum_role
from backend.core.security import validate_safe_identifier
from backend.schemas.artifacts_api import ArtifactMetadataResponse, ExportCreateRequest

router = APIRouter(prefix="/v1", tags=["Artifacts & Exports"])

_RANGE_RE = re.compile(r"^bytes=(\d+)-(\d*)$")


def _serve_artifact_response(
    *,
    artifact_id: str,
    request: Request,
    actor: dict,
    container: AppContainer,
    allow_presign_redirect: bool = False,
) -> Response:
    validate_safe_identifier(artifact_id, label="artifact_id")
    raw_rec = container.artifact_repo.get(artifact_id)
    if raw_rec is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown artifact_id: {artifact_id}")

    ds_row = container.analysis_repo.get(raw_rec["analysis_id"])
    proj_id = (ds_row or {}).get("project_id") or raw_rec.get("project_id")
    owner_id = (ds_row or {}).get("owner_user_id")
    is_demo = bool((ds_row or {}).get("is_demonstration", False))
    authorize_project_resource(
        actor,
        resource_project_id=proj_id,
        resource_owner_id=owner_id,
        minimum_role="VIEWER",
        is_public_demo=is_demo,
    )

    if allow_presign_redirect and container.storage.backend_name == "r2":
        presigned = container.storage.generate_presigned_download_url(
            raw_rec["storage_key"],
            ttl_sec=container.settings.r2_presign_ttl_sec,
        )
        if presigned:
            return RedirectResponse(url=presigned, status_code=status.HTTP_307_TEMPORARY_REDIRECT)

    meta = container.artifact_service._public_record(raw_rec)
    range_hdr = (request.headers.get("range") or "").strip()
    if range_hdr:
        m = _RANGE_RE.match(range_hdr)
        if not m:
            raise HTTPException(status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE, detail="Malformed Range header.")
        start = int(m.group(1))
        end = int(m.group(2)) if m.group(2) else None
        total_size = int(meta["size_bytes"])
        if start >= total_size:
            raise HTTPException(status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE, detail="Range start past EOF.")
        actual_end = total_size - 1 if end is None else min(total_size - 1, end)
        chunk = container.storage.read_range(raw_rec["storage_key"], start, actual_end)
        return Response(
            content=chunk,
            status_code=status.HTTP_206_PARTIAL_CONTENT,
            media_type=meta["media_type"],
            headers={
                "Accept-Ranges": "bytes",
                "Content-Range": f"bytes {start}-{actual_end}/{total_size}",
                "Content-Length": str(len(chunk)),
                "X-Lunaris-Sha256": meta["sha256"],
            },
        )

    if container.storage.backend_name == "local":
        file_path = container.storage.resolve_local_path(raw_rec["storage_key"])
        if not file_path.is_file():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Artifact payload missing on storage backend.")
        return FileResponse(
            path=file_path,
            media_type=meta["media_type"],
            filename=file_path.name,
            headers={"Accept-Ranges": "bytes", "X-Lunaris-Sha256": meta["sha256"]},
        )

    stream = container.storage.open_stream(raw_rec["storage_key"])
    return StreamingResponse(
        iter(lambda: stream.read(65536), b""),
        media_type=meta["media_type"],
        headers={"Accept-Ranges": "bytes", "X-Lunaris-Sha256": meta["sha256"]},
    )


@router.get("/analyses/{analysis_id}/artifacts", response_model=list[ArtifactMetadataResponse])
def list_analysis_artifacts(
    analysis_id: str,
    kind: str | None = Query(default=None),
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> list[dict]:
    validate_safe_identifier(analysis_id, label="analysis_id")
    authorize_analysis_access(analysis_id, actor, container, minimum_role="VIEWER")
    container.analysis_service.get_analysis_status(analysis_id)
    return container.artifact_service.list_artifacts(analysis_id, kind=kind)


@router.get("/artifacts/{artifact_id}/metadata", response_model=ArtifactMetadataResponse)
def get_artifact_metadata(
    artifact_id: str,
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> dict:
    validate_safe_identifier(artifact_id, label="artifact_id")
    raw_rec = container.artifact_repo.get(artifact_id)
    if raw_rec is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown artifact_id: {artifact_id}")
    ds_row = container.analysis_repo.get(raw_rec["analysis_id"])
    authorize_project_resource(
        actor,
        resource_project_id=(ds_row or {}).get("project_id") or raw_rec.get("project_id"),
        resource_owner_id=(ds_row or {}).get("owner_user_id"),
        minimum_role="VIEWER",
        is_public_demo=bool((ds_row or {}).get("is_demonstration", False)),
    )
    return container.artifact_service._public_record(raw_rec)


@router.get("/artifacts/{artifact_id}")
def download_artifact_default(
    artifact_id: str,
    request: Request,
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> Response:
    return _serve_artifact_response(
        artifact_id=artifact_id,
        request=request,
        actor=actor,
        container=container,
        allow_presign_redirect=False,
    )


@router.get("/artifacts/{artifact_id}/download")
def download_artifact_stream_or_presigned(
    artifact_id: str,
    request: Request,
    presigned: bool = Query(default=False, description="Return short-lived presigned redirect when R2 backend active"),
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> Response:
    return _serve_artifact_response(
        artifact_id=artifact_id,
        request=request,
        actor=actor,
        container=container,
        allow_presign_redirect=presigned,
    )


@router.post("/analyses/{analysis_id}/exports", status_code=status.HTTP_202_ACCEPTED)
def create_analysis_export(
    analysis_id: str,
    body: ExportCreateRequest,
    actor: dict = Depends(require_mutation_access),
    container: AppContainer = Depends(get_container),
) -> dict:
    validate_safe_identifier(analysis_id, label="analysis_id")
    require_minimum_role(actor, "RESEARCHER", action="create_analysis_export")
    authorize_analysis_access(analysis_id, actor, container, minimum_role="RESEARCHER")
    return container.analysis_service.request_export(analysis_id, body.model_dump())


@router.get("/analyses/{analysis_id}/exports")
def get_analysis_exports(
    analysis_id: str,
    download_zip: bool = Query(default=False),
    actor: dict = Depends(require_read_access),
    container: AppContainer = Depends(get_container),
) -> object:
    validate_safe_identifier(analysis_id, label="analysis_id")
    authorize_analysis_access(analysis_id, actor, container, minimum_role="VIEWER")
    container.analysis_service.get_analysis_status(analysis_id)
    arts = container.artifact_service.list_artifacts(analysis_id)
    zips = [a for a in arts if a["kind"] == "export_zip"]
    exports = [a for a in arts if a["kind"].startswith("export_")]
    if download_zip:
        if not zips:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No export ZIP bundle has been generated yet; POST /v1/analyses/{id}/exports first.",
            )
        meta, fpath = container.artifact_service.get_artifact_for_download(zips[0]["artifact_id"])
        return FileResponse(
            path=fpath,
            media_type="application/zip",
            filename="LUNARIS_ANALYSIS.zip",
            headers={"X-Lunaris-Sha256": meta["sha256"]},
        )
    return {
        "analysis_id": analysis_id,
        "zip_available": len(zips) > 0,
        "latest_zip": zips[0] if zips else None,
        "export_artifact_count": len(exports),
        "artifacts": exports,
    }
