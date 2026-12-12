"""Atomic Local Filesystem Storage Backend with range reads, streaming & strict confinement (Tasks 06-07)."""
from __future__ import annotations

import hashlib
import mimetypes
import os
import tempfile
from pathlib import Path
from typing import BinaryIO

from backend.core.security import resolve_safe_child_path
from backend.storage.base import ArtifactStorageBackend, ObjectMetadata


class LocalArtifactStorage(ArtifactStorageBackend):
    """Atomic local filesystem storage strictly enforcing root boundary confinement."""

    def __init__(self, root_dir: str | Path) -> None:
        self._root = Path(root_dir).resolve()
        self._root.mkdir(parents=True, exist_ok=True)

    @property
    def backend_name(self) -> str:
        return "local"

    @property
    def root_dir(self) -> Path:
        return self._root

    def _safe_target(self, storage_key: str) -> Path:
        clean_key = storage_key.lstrip("/\\")
        return resolve_safe_child_path(self._root, clean_key)

    def put_bytes(self, storage_key: str, data: bytes, *, content_type: str | None = None) -> tuple[str, int]:
        target = self._safe_target(storage_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        digest = hashlib.sha256(data).hexdigest()
        fd, tmp = tempfile.mkstemp(prefix=".lunaris_put_", dir=str(target.parent))
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(data)
            os.replace(tmp, target)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        return digest, len(data)

    def copy_from_file(self, src_path: Path, storage_key: str, *, content_type: str | None = None) -> tuple[str, int]:
        target = self._safe_target(storage_key)
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix=".lunaris_cp_", dir=str(target.parent))
        os.close(fd)
        h = hashlib.sha256()
        size = 0
        try:
            with src_path.open("rb") as src, open(tmp, "wb") as dst:
                for chunk in iter(lambda: src.read(65536), b""):
                    h.update(chunk)
                    dst.write(chunk)
                    size += len(chunk)
            os.replace(tmp, target)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        return h.hexdigest(), size

    def read_bytes(self, storage_key: str) -> bytes:
        target = self._safe_target(storage_key)
        if not target.is_file():
            raise FileNotFoundError(f"Missing artifact in storage: {storage_key}")
        return target.read_bytes()

    def read_range(self, storage_key: str, start: int, end_inclusive: int | None = None) -> bytes:
        target = self._safe_target(storage_key)
        if not target.is_file():
            raise FileNotFoundError(f"Missing artifact in storage: {storage_key}")
        file_size = target.stat().st_size
        if start < 0 or start >= file_size:
            raise ValueError(f"Byte range start {start} out of bounds for size {file_size}.")
        end = file_size - 1 if end_inclusive is None else min(file_size - 1, int(end_inclusive))
        if end < start:
            raise ValueError(f"Invalid byte range [{start}, {end}].")
        length = (end - start) + 1
        with target.open("rb") as fh:
            fh.seek(start)
            return fh.read(length)

    def open_stream(self, storage_key: str) -> BinaryIO:
        target = self._safe_target(storage_key)
        if not target.is_file():
            raise FileNotFoundError(f"Missing artifact in storage: {storage_key}")
        return target.open("rb")

    def head_metadata(self, storage_key: str) -> ObjectMetadata | None:
        target = self._safe_target(storage_key)
        if not target.is_file():
            return None
        h = hashlib.sha256()
        with target.open("rb") as fh:
            for chunk in iter(lambda: fh.read(65536), b""):
                h.update(chunk)
        mt, _ = mimetypes.guess_type(target.name)
        return ObjectMetadata(
            storage_key=storage_key,
            size_bytes=target.stat().st_size,
            sha256=h.hexdigest(),
            content_type=mt,
        )

    def list_keys(self, prefix: str = "") -> list[str]:
        clean_prefix = prefix.lstrip("/\\")
        out: list[str] = []
        for path in self._root.rglob("*"):
            if path.is_file():
                rel = path.relative_to(self._root).as_posix()
                if not rel.startswith(".lunaris_") and rel.startswith(clean_prefix):
                    out.append(rel)
        return sorted(out)

    def delete_key(self, storage_key: str) -> bool:
        target = self._safe_target(storage_key)
        if target.is_file():
            target.unlink()
            return True
        return False

    def generate_presigned_download_url(self, storage_key: str, *, ttl_sec: int = 300) -> str | None:
        return None  # Local storage uses authorized backend download/streaming routes

    def resolve_local_path(self, storage_key: str) -> Path:
        return self._safe_target(storage_key)

    def exists(self, storage_key: str) -> bool:
        return self._safe_target(storage_key).is_file()

    def ping(self) -> bool:
        return self._root.is_dir() and os.access(self._root, os.W_OK)
