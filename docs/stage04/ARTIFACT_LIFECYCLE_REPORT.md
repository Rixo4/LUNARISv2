# Artifact Lifecycle, Publication & Integrity Report (`backend/storage/integrity.py`)

- **Immutable Source & Published Versions:** Uploaded datasets (`ds_<sha12>`) and published analysis/revision/hazard artifacts (`art_<sha16>`) are write-once with content SHA-256 verification.
- **Atomic Staged Publication:** `LocalArtifactStorage` uses temp-file + `os.replace`; `ArtifactLifecycleManager.stage_then_publish_bytes` writes staging payload first under `staging/{job_id}/`, validates SHA-256/byte count, promotes atomically, and cleans staging.
- **Failed-Job Cleanup vs Retention Policy:** `cleanup_failed_job_staging(job_id)` deletes only orphaned staging prefixes (`staging/`), while `safe_delete_object(...)` raises `PermissionError` against automatic deletion of `datasets/`, `models/`, or `analyses/` historical revision/export artifacts.
- **Orphan & Checksum Audit:** `find_orphan_keys(registered_keys)` and `verify_artifact_integrity(storage_key, expected_sha256)` verify disk/bucket contents byte-for-byte against database records (`test_c04`).
- **HTTP Range & Download:** `/v1/artifacts/{id}/download` supports `Range: bytes=<start>-<end>` (`HTTP 206 Partial Content`) with `X-Lunaris-Sha256` integrity response headers.
