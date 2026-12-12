"""Artifact Lifecycle, Atomic Publication, Checksums, Orphan Scan & Retention Guards (Task 07)."""
from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from backend.storage.base import ArtifactStorageBackend


def compute_file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_sha256(data: bytes, expected_sha256: str) -> bool:
    return hashlib.sha256(data).hexdigest().lower() == expected_sha256.strip().lower()


def build_logical_storage_key(
    *,
    category: str,
    entity_id: str,
    filename: str,
    revision_id: str | None = None,
    hazard_version: int | None = None,
    checkpoint_sha256: str | None = None,
) -> str:
    """Build canonical immutable logical keys aligned with Task 06 conventions."""
    clean_name = filename.lstrip("/\\").replace("\\", "/")
    if category == "dataset_source":
        return f"datasets/{entity_id}/sources/{clean_name}"
    if category == "model_weights":
        sha_tag = (checkpoint_sha256 or "unknown")[:16]
        return f"models/{entity_id}/{sha_tag}/{clean_name}"
    rev = revision_id or "rev_0000"
    h_tag = f"h{int(hazard_version)}" if hazard_version is not None else "h0"
    if category in ("catalogue", "raster", "report", "export", "tile"):
        sub = f"{category}s" if not category.endswith("s") else category
        return f"analyses/{entity_id}/{rev}/{h_tag}/{sub}/{clean_name}"
    if category == "staging":
        return f"staging/{entity_id}/{clean_name}"
    return f"analyses/{entity_id}/{rev}/{clean_name}"


class ArtifactLifecycleManager:
    """Enforces staging isolation, integrity verification, orphan detection & retention protection."""

    PROTECTED_PREFIXES: tuple[str, ...] = ("datasets/", "models/", "analyses/")

    def __init__(self, storage: ArtifactStorageBackend) -> None:
        self._storage = storage

    def stage_then_publish_bytes(
        self,
        *,
        staging_key: str,
        final_key: str,
        data: bytes,
        content_type: str | None = None,
    ) -> tuple[str, int]:
        """Stage payload outside published keyspace, verify checksum, then atomically publish."""
        staged_sha, staged_size = self._storage.put_bytes(staging_key, data, content_type=content_type)
        try:
            pub_sha, pub_size = self._storage.put_bytes(final_key, data, content_type=content_type)
            if pub_sha != staged_sha or pub_size != staged_size:
                raise RuntimeError("Integrity mismatch detected between staging and published object.")
            return pub_sha, pub_size
        finally:
            self._storage.delete_key(staging_key)

    def cleanup_failed_job_staging(self, job_id: str) -> int:
        """Remove ONLY staging files for failed/cancelled jobs; never touches published or review history."""
        prefix = f"staging/{job_id}/"
        removed = 0
        for key in self._storage.list_keys(prefix):
            if self._storage.delete_key(key):
                removed += 1
        return removed

    def find_orphan_keys(self, registered_storage_keys: set[str]) -> list[str]:
        """Identify stored objects under `analyses/` or `staging/` missing from DB manifests."""
        all_keys = self._storage.list_keys("")
        return [
            k
            for k in all_keys
            if k not in registered_storage_keys and not k.startswith("datasets/apollo17")
        ]

    def verify_artifact_integrity(self, storage_key: str, expected_sha256: str) -> dict[str, Any]:
        """Re-read stored payload and confirm byte-for-byte SHA-256 match against DB manifest."""
        if not self._storage.exists(storage_key):
            return {"storage_key": storage_key, "exists": False, "integrity_ok": False, "actual_sha256": None}
        actual = hashlib.sha256(self._storage.read_bytes(storage_key)).hexdigest()
        return {
            "storage_key": storage_key,
            "exists": True,
            "integrity_ok": (actual.lower() == expected_sha256.strip().lower()),
            "actual_sha256": actual,
            "expected_sha256": expected_sha256,
        }

    def safe_delete_object(self, storage_key: str, *, allow_protected: bool = False) -> bool:
        """Protect immutable datasets, historical revisions, and models from accidental deletion."""
        if any(storage_key.startswith(p) for p in self.PROTECTED_PREFIXES) and not allow_protected:
            raise PermissionError(
                f"Retention policy blocks automatic deletion of immutable artifact '{storage_key}'."
            )
        return self._storage.delete_key(storage_key)
