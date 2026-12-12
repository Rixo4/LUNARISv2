"""Unified Artifact Storage Interface supporting streaming, byte-ranges & presigned downloads (Task 06)."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO


@dataclass(frozen=True)
class ObjectMetadata:
    """Normalized metadata for local & S3/R2 stored objects (ETag is NOT assumed to equal SHA-256)."""

    storage_key: str
    size_bytes: int
    sha256: str | None
    etag: str | None = None
    content_type: str | None = None


class ArtifactStorageBackend(ABC):
    """Storage interface enabling offline local FS runs & Cloudflare R2 object persistence."""

    @property
    def backend_name(self) -> str:
        return "unknown"

    @abstractmethod
    def put_bytes(self, storage_key: str, data: bytes, *, content_type: str | None = None) -> tuple[str, int]:
        """Persist bytes atomically under `storage_key`; return `(sha256, size_bytes)`."""

    @abstractmethod
    def copy_from_file(self, src_path: Path, storage_key: str, *, content_type: str | None = None) -> tuple[str, int]:
        """Copy local file atomically into managed storage (multipart for large R2 uploads); return `(sha256, size_bytes)`."""

    @abstractmethod
    def read_bytes(self, storage_key: str) -> bytes:
        """Read full payload bytes from `storage_key`."""

    @abstractmethod
    def read_range(self, storage_key: str, start: int, end_inclusive: int | None = None) -> bytes:
        """Read inclusive byte slice `[start, end_inclusive]` for range-capable streaming."""

    @abstractmethod
    def open_stream(self, storage_key: str) -> BinaryIO:
        """Return a readable binary stream for chunked HTTP responses."""

    @abstractmethod
    def head_metadata(self, storage_key: str) -> ObjectMetadata | None:
        """Return object metadata or None when absent."""

    @abstractmethod
    def list_keys(self, prefix: str = "") -> list[str]:
        """List stored object keys matching prefix cleanly."""

    @abstractmethod
    def delete_key(self, storage_key: str) -> bool:
        """Delete `storage_key` (used strictly for staging/failed-job cleanup, never unapproved audit history)."""

    @abstractmethod
    def generate_presigned_download_url(self, storage_key: str, *, ttl_sec: int = 300) -> str | None:
        """Return a short-lived private download URL on S3/R2, or None for server-mediated local download."""

    @abstractmethod
    def resolve_local_path(self, storage_key: str) -> Path:
        """Resolve local filesystem path inside managed store (or download cached local staging file on R2)."""

    @abstractmethod
    def exists(self, storage_key: str) -> bool:
        """Return True if `storage_key` exists."""

    @abstractmethod
    def ping(self) -> bool:
        """Verify storage backend availability."""
