"""Cloudflare R2 S3-compatible Storage Backend with multipart, range reads & presigned URLs (Task 06)."""
from __future__ import annotations

import hashlib
import mimetypes
import tempfile
from pathlib import Path
from typing import Any, BinaryIO

from backend.storage.base import ArtifactStorageBackend, ObjectMetadata


class R2StorageStub(ArtifactStorageBackend):
    """Fail-closed placeholder used when R2 storage is selected without configured credentials."""

    @property
    def backend_name(self) -> str:
        return "r2_unconfigured"

    def _not_configured(self) -> RuntimeError:
        return RuntimeError(
            "Cloudflare R2 credentials missing (require LUNARIS_R2_ENDPOINT_URL, LUNARIS_R2_ACCESS_KEY_ID, "
            "LUNARIS_R2_SECRET_ACCESS_KEY, LUNARIS_R2_BUCKET)."
        )

    def put_bytes(self, storage_key: str, data: bytes, *, content_type: str | None = None) -> tuple[str, int]:
        raise self._not_configured()

    def copy_from_file(self, src_path: Path, storage_key: str, *, content_type: str | None = None) -> tuple[str, int]:
        raise self._not_configured()

    def read_bytes(self, storage_key: str) -> bytes:
        raise self._not_configured()

    def read_range(self, storage_key: str, start: int, end_inclusive: int | None = None) -> bytes:
        raise self._not_configured()

    def open_stream(self, storage_key: str) -> BinaryIO:
        raise self._not_configured()

    def head_metadata(self, storage_key: str) -> ObjectMetadata | None:
        return None

    def list_keys(self, prefix: str = "") -> list[str]:
        return []

    def delete_key(self, storage_key: str) -> bool:
        raise self._not_configured()

    def generate_presigned_download_url(self, storage_key: str, *, ttl_sec: int = 300) -> str | None:
        raise self._not_configured()

    def resolve_local_path(self, storage_key: str) -> Path:
        raise self._not_configured()

    def exists(self, storage_key: str) -> bool:
        return False

    def ping(self) -> bool:
        return False


class CloudflareR2Storage(ArtifactStorageBackend):
    """S3-compatible Cloudflare R2 client storing private objects & retaining authoritative SHA-256 checksums.

    Never treats S3/R2 `ETag` (especially multipart ETags `-N`) as cryptographic SHA-256.
    Computes & stores `lunaris-sha256` custom S3 object metadata alongside DB provenance.
    """

    def __init__(
        self,
        *,
        endpoint_url: str,
        access_key_id: str,
        secret_access_key: str,
        bucket: str,
        region: str = "auto",
        presign_ttl_sec: int = 300,
        local_cache_dir: str | Path | None = None,
        client: Any | None = None,
    ) -> None:
        if not (endpoint_url and access_key_id and secret_access_key and bucket):
            raise ValueError("CloudflareR2Storage requires non-empty endpoint_url, credentials, and bucket.")
        self._endpoint_url = endpoint_url
        self._bucket = bucket
        self._presign_ttl_sec = max(30, min(3600, int(presign_ttl_sec)))
        self._cache_dir = Path(local_cache_dir or tempfile.gettempdir()) / "lunaris_r2_cache"
        self._cache_dir.mkdir(parents=True, exist_ok=True)

        if client is not None:
            self._client = client
        else:
            import boto3
            from botocore.config import Config

            cfg = Config(
                region_name=region,
                signature_version="s3v4",
                retries={"max_attempts": 4, "mode": "standard"},
            )
            self._client = boto3.client(
                "s3",
                endpoint_url=endpoint_url,
                aws_access_key_id=access_key_id,
                aws_secret_access_key=secret_access_key,
                config=cfg,
            )

    @property
    def backend_name(self) -> str:
        return "r2"

    @staticmethod
    def _clean_key(storage_key: str) -> str:
        clean = storage_key.lstrip("/\\").replace("\\", "/")
        if not clean or ".." in clean.split("/"):
            raise ValueError(f"Unsafe R2 object key rejected: {storage_key}")
        return clean

    def put_bytes(self, storage_key: str, data: bytes, *, content_type: str | None = None) -> tuple[str, int]:
        key = self._clean_key(storage_key)
        sha = hashlib.sha256(data).hexdigest()
        ctype = content_type or mimetypes.guess_type(key)[0] or "application/octet-stream"
        self._client.put_object(
            Bucket=self._bucket,
            Key=key,
            Body=data,
            ContentType=ctype,
            Metadata={"lunaris-sha256": sha},
        )
        return sha, len(data)

    def copy_from_file(self, src_path: Path, storage_key: str, *, content_type: str | None = None) -> tuple[str, int]:
        key = self._clean_key(storage_key)
        h = hashlib.sha256()
        size = 0
        with src_path.open("rb") as fh:
            for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                h.update(chunk)
                size += len(chunk)
        sha = h.hexdigest()
        ctype = content_type or mimetypes.guess_type(key)[0] or "application/octet-stream"

        # Use boto3 S3 TransferConfig multipart upload for files > 8 MiB
        if hasattr(self._client, "upload_file"):
            from boto3.s3.transfer import TransferConfig

            tcfg = TransferConfig(multipart_threshold=8 * 1024 * 1024, multipart_chunksize=8 * 1024 * 1024)
            self._client.upload_file(
                str(src_path),
                self._bucket,
                key,
                ExtraArgs={"ContentType": ctype, "Metadata": {"lunaris-sha256": sha}},
                Config=tcfg,
            )
        else:
            self._client.put_object(
                Bucket=self._bucket,
                Key=key,
                Body=src_path.read_bytes(),
                ContentType=ctype,
                Metadata={"lunaris-sha256": sha},
            )
        return sha, size

    def read_bytes(self, storage_key: str) -> bytes:
        key = self._clean_key(storage_key)
        resp = self._client.get_object(Bucket=self._bucket, Key=key)
        return resp["Body"].read()

    def read_range(self, storage_key: str, start: int, end_inclusive: int | None = None) -> bytes:
        key = self._clean_key(storage_key)
        range_hdr = f"bytes={int(start)}-" if end_inclusive is None else f"bytes={int(start)}-{int(end_inclusive)}"
        resp = self._client.get_object(Bucket=self._bucket, Key=key, Range=range_hdr)
        return resp["Body"].read()

    def open_stream(self, storage_key: str) -> BinaryIO:
        key = self._clean_key(storage_key)
        resp = self._client.get_object(Bucket=self._bucket, Key=key)
        return resp["Body"]

    def head_metadata(self, storage_key: str) -> ObjectMetadata | None:
        key = self._clean_key(storage_key)
        try:
            resp = self._client.head_object(Bucket=self._bucket, Key=key)
        except Exception:
            return None
        meta = resp.get("Metadata") or {}
        return ObjectMetadata(
            storage_key=key,
            size_bytes=int(resp.get("ContentLength", 0)),
            sha256=meta.get("lunaris-sha256"),
            etag=(resp.get("ETag") or "").strip('"') or None,
            content_type=resp.get("ContentType"),
        )

    def list_keys(self, prefix: str = "") -> list[str]:
        clean = prefix.lstrip("/\\").replace("\\", "/")
        resp = self._client.list_objects_v2(Bucket=self._bucket, Prefix=clean)
        return sorted(item["Key"] for item in resp.get("Contents") or [])

    def delete_key(self, storage_key: str) -> bool:
        key = self._clean_key(storage_key)
        self._client.delete_object(Bucket=self._bucket, Key=key)
        return True

    def generate_presigned_download_url(self, storage_key: str, *, ttl_sec: int = 300) -> str | None:
        key = self._clean_key(storage_key)
        ttl = min(int(ttl_sec), self._presign_ttl_sec)
        return self._client.generate_presigned_url(
            ClientMethod="get_object",
            Params={"Bucket": self._bucket, "Key": key},
            ExpiresIn=ttl,
        )

    def resolve_local_path(self, storage_key: str) -> Path:
        key = self._clean_key(storage_key)
        local_target = self._cache_dir / key
        if not local_target.is_file():
            local_target.parent.mkdir(parents=True, exist_ok=True)
            data = self.read_bytes(key)
            local_target.write_bytes(data)
        return local_target

    def exists(self, storage_key: str) -> bool:
        return self.head_metadata(storage_key) is not None

    def ping(self) -> bool:
        try:
            self._client.head_bucket(Bucket=self._bucket)
            return True
        except Exception:
            return False
