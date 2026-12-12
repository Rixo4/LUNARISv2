"""Artifact storage, manifest persistence & Stage 03G export bundling service (Task 16)."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import mimetypes
import tempfile
from pathlib import Path
from typing import Any

from fastapi import HTTPException, status

from backend.core.config import BackendSettings
from backend.infrastructure.storage import ArtifactStorageBackend
from backend.repositories.base import ArtifactRepository


def _guess_media_type(rel_name: str) -> str:
    low = rel_name.lower()
    if low.endswith(".zip"):
        return "application/zip"
    if low.endswith(".geojson"):
        return "application/geo+json"
    if low.endswith(".json"):
        return "application/json"
    if low.endswith(".csv"):
        return "text/csv"
    if low.endswith(".tif") or low.endswith(".tiff"):
        return "image/tiff"
    if low.endswith(".png"):
        return "image/png"
    if low.endswith(".md") or low.endswith(".sha256"):
        return "text/plain"
    mt, _ = mimetypes.guess_type(rel_name)
    return mt or "application/octet-stream"


class ArtifactService:
    """Manages server-owned artifacts & export ZIP bundles with path-safe download IDs."""

    def __init__(
        self,
        *,
        settings: BackendSettings,
        artifact_repo: ArtifactRepository,
        storage: ArtifactStorageBackend,
    ) -> None:
        self._settings = settings
        self._repo = artifact_repo
        self._storage = storage

    def publish_file_artifact(
        self,
        *,
        analysis_id: str,
        revision_id: str,
        hazard_version: int,
        kind: str,
        relative_name: str,
        src_path: Path,
        media_type: str | None = None,
    ) -> dict[str, Any]:
        storage_key = f"analyses/{analysis_id}/{revision_id}/h{hazard_version}/{relative_name}"
        sha, size = self._storage.copy_from_file(src_path, storage_key)
        aid = f"art_{hashlib.sha256(storage_key.encode('utf-8')).hexdigest()[:16]}"
        rec = {
            "artifact_id": aid,
            "analysis_id": analysis_id,
            "revision_id": revision_id,
            "hazard_version": hazard_version,
            "kind": kind,
            "relative_name": relative_name,
            "media_type": media_type or _guess_media_type(relative_name),
            "size_bytes": size,
            "sha256": sha,
            "storage_key": storage_key,
            "created_utc": datetime.now(timezone.utc).isoformat(),
        }
        self._repo.save(rec)
        return self._public_record(rec)

    def publish_bytes_artifact(
        self,
        *,
        analysis_id: str,
        revision_id: str,
        hazard_version: int,
        kind: str,
        relative_name: str,
        data: bytes,
        media_type: str | None = None,
    ) -> dict[str, Any]:
        storage_key = f"analyses/{analysis_id}/{revision_id}/h{hazard_version}/{relative_name}"
        sha, size = self._storage.put_bytes(storage_key, data)
        aid = f"art_{hashlib.sha256(storage_key.encode('utf-8')).hexdigest()[:16]}"
        rec = {
            "artifact_id": aid,
            "analysis_id": analysis_id,
            "revision_id": revision_id,
            "hazard_version": hazard_version,
            "kind": kind,
            "relative_name": relative_name,
            "media_type": media_type or _guess_media_type(relative_name),
            "size_bytes": size,
            "sha256": sha,
            "storage_key": storage_key,
            "created_utc": datetime.now(timezone.utc).isoformat(),
        }
        self._repo.save(rec)
        return self._public_record(rec)

    def list_artifacts(self, analysis_id: str, *, kind: str | None = None) -> list[dict[str, Any]]:
        rows = self._repo.list_for_analysis(analysis_id, kind=kind)
        return [self._public_record(r) for r in rows]

    def get_artifact_for_download(self, artifact_id: str) -> tuple[dict[str, Any], Path]:
        rec = self._repo.get(artifact_id)
        if rec is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown artifact_id: {artifact_id}")
        local_path = self._storage.resolve_local_path(rec["storage_key"])
        if not local_path.is_file():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Artifact payload missing on storage backend.")
        return self._public_record(rec), local_path

    def publish_export_bundle(
        self,
        *,
        analysis_id: str,
        revision_id: str,
        hazard_version: int,
        export_result: dict[str, Any],
    ) -> dict[str, Any]:
        """Ingest Stage 03G `export_analysis` output directory & ZIP atomically into managed store."""
        bundle_dir = Path(export_result["bundle_dir"])
        zip_path = Path(export_result["zip_path"]) if export_result.get("zip_path") else None

        total_bytes = sum(
            (bundle_dir / entry["relative_path"]).stat().st_size
            for entry in (export_result.get("artifacts") or [])
            if (bundle_dir / entry["relative_path"]).is_file()
        )
        if zip_path and zip_path.is_file():
            total_bytes += zip_path.stat().st_size
        if total_bytes > self._settings.max_export_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=(
                    f"Export bundle size ({total_bytes} bytes) exceeds max_export_bytes="
                    f"{self._settings.max_export_bytes}."
                ),
            )

        published: list[dict[str, Any]] = []
        for entry in export_result.get("artifacts") or []:
            rel = entry["relative_path"]
            fpath = bundle_dir / rel
            if fpath.is_file():
                kind = f"export_{entry.get('category', 'file')}"
                published.append(
                    self.publish_file_artifact(
                        analysis_id=analysis_id,
                        revision_id=revision_id,
                        hazard_version=hazard_version,
                        kind=kind,
                        relative_name=f"export/{rel}",
                        src_path=fpath,
                    )
                )

        zip_pub: dict[str, Any] | None = None
        if zip_path and zip_path.is_file():
            zip_pub = self.publish_file_artifact(
                analysis_id=analysis_id,
                revision_id=revision_id,
                hazard_version=hazard_version,
                kind="export_zip",
                relative_name="export/LUNARIS_ANALYSIS.zip",
                src_path=zip_path,
                media_type="application/zip",
            )

        return {
            "analysis_id": analysis_id,
            "revision_id": revision_id,
            "hazard_version": hazard_version,
            "bundle_name": "LUNARIS_ANALYSIS",
            "artifact_count": len(published) + (1 if zip_pub else 0),
            "zip_artifact_id": zip_pub["artifact_id"] if zip_pub else None,
            "zip_download_url": zip_pub["download_url"] if zip_pub else None,
            "zip_sha256": zip_pub["sha256"] if zip_pub else None,
            "artifacts": published,
        }

    def _public_record(self, rec: dict[str, Any]) -> dict[str, Any]:
        return {
            "artifact_id": rec["artifact_id"],
            "analysis_id": rec["analysis_id"],
            "revision_id": rec["revision_id"],
            "hazard_version": int(rec["hazard_version"]),
            "kind": rec["kind"],
            "relative_name": rec["relative_name"],
            "media_type": rec["media_type"],
            "size_bytes": int(rec["size_bytes"]),
            "sha256": rec["sha256"],
            "download_url": f"/v1/artifacts/{rec['artifact_id']}",
            "created_utc": rec.get("created_utc") or datetime.now(timezone.utc).isoformat(),
        }
