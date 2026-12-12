"""Stage 04C (LUNARIS VAULT) Storage Subsystem: Local FS, Cloudflare R2 & Lifecycle Integrity."""
from __future__ import annotations

from backend.storage.base import ArtifactStorageBackend, ObjectMetadata
from backend.storage.integrity import (
    ArtifactLifecycleManager,
    build_logical_storage_key,
    compute_file_sha256,
    verify_sha256,
)
from backend.storage.local import LocalArtifactStorage
from backend.storage.r2 import CloudflareR2Storage, R2StorageStub

__all__ = [
    "ArtifactLifecycleManager",
    "ArtifactStorageBackend",
    "CloudflareR2Storage",
    "LocalArtifactStorage",
    "ObjectMetadata",
    "R2StorageStub",
    "build_logical_storage_key",
    "compute_file_sha256",
    "verify_sha256",
]
