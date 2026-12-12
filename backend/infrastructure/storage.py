"""Compatibility shim re-exporting Stage 04C Storage Subsystem from `backend.storage`."""
from __future__ import annotations

from backend.storage import (
    ArtifactLifecycleManager,
    ArtifactStorageBackend,
    CloudflareR2Storage,
    LocalArtifactStorage,
    ObjectMetadata,
    R2StorageStub,
)

__all__ = [
    "ArtifactLifecycleManager",
    "ArtifactStorageBackend",
    "CloudflareR2Storage",
    "LocalArtifactStorage",
    "ObjectMetadata",
    "R2StorageStub",
]
