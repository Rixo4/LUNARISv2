# Cloudflare R2 Storage Integration Guide (`backend/storage/r2.py`)

**Live Cloud Status:** Full `boto3` S3-compatible R2 adapter implemented and verified against a stateful mock S3 client (`test_c04_r2_storage_lifecycle_integrity_and_byte_ranges`); live remote bucket verification is **pending** Cloudflare R2 credentials.

---

## Required Environment Variables (Variable Names Only)

- `LUNARIS_STORAGE_BACKEND=r2`
- `LUNARIS_R2_ENDPOINT_URL`
- `LUNARIS_R2_ACCESS_KEY_ID`
- `LUNARIS_R2_SECRET_ACCESS_KEY`
- `LUNARIS_R2_BUCKET`
- `LUNARIS_R2_REGION` (`auto`)
- `LUNARIS_R2_PRESIGN_TTL_SEC` (`300`, clamped `[30, 3600]`)

## Key Storage & Scientific Integrity Properties

- **Logical Server Keys:** `datasets/{dataset_id}/sources/...`, `analyses/{analysis_id}/{revision_id}/h{hazard_version}/...`, `models/{model_id}/{sha_prefix}/...` (`build_logical_storage_key`).
- **ETag != SHA-256 Guard:** Never confuses S3/R2 ETag (especially multipart `-N` ETags) with cryptographic SHA-256. Authoritative SHA-256 is computed locally, stored in `lunaris-sha256` custom S3 metadata and SQLite/PostgreSQL `artifacts.sha256`, and verified on reads.
- **Multipart, Streaming & Byte-Ranges:** Uses `boto3.s3.transfer.TransferConfig` (8 MiB multipart threshold), supports `read_range(start, end_inclusive)`, HTTP `206 Partial Content`, short-lived presigned URLs (`/v1/artifacts/{id}/download?presigned=true`), and `botocore` standard retries (`max_attempts=4`).
