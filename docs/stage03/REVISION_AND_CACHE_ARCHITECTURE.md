# LUNARIS V3.1 — Revision Lineage, Dependency Caching & Lifecycle Architecture

## 1. Execution Lifecycle States & Cooperative Cancellation
`science/integration/cache.py` manages:
- **States:** `PENDING`, `RUNNING`, `COMPLETED`, `COMPLETED_WITH_LIMITATIONS`, `FAILED`, `CANCELLED`, `STALE`.
- **Progress & Cancellation:** `ProgressCallback` emits step-by-step `ExecutionStatusRecord` updates (`0.0..1.0`); `CancellationToken` raises `CancelledExecutionError` cleanly at stage boundaries, recording `CANCELLED` status. Exceptions cleanly record `FAILED` without corrupting prior cached sessions.

## 2. Dependency Graph & Invalidation Rules
Cache keys hash `(source_sha256, dem_sha256, coverage_sha256, checkpoint_sha256, profile_id, confidence_threshold, revision_id, config_hash)`:
1. **Threshold Changes (`recalculate_hazards`):** Reuse cached spatial evidence (`Stage03HazardPipeline`, `Stage03DUncertaintyPipeline`) with `ai_inference_runs = 0`.
2. **Checkpoint Substitution:** Any mismatch in `checkpoint_sha256` misses the baseline cache and blocks inheriting `EXP-C` calibration (`APPLICABLE` -> denied) or empirical detectability benchmarks.
3. **Human Verification Revisions (`apply_review_revision` / `restore_revision`):** Marks `hazards`, `uncertainty`, `photometry`, and `population` stale, re-measures only edited/added polygons, and recomputes downstream layers cleanly without AI re-execution while preserving every prior `DetectionRevision` in append-only history.
4. **Session Snapshot Isolation:** State transitions return updated immutable `AnalysisSession` snapshots via `replace(...)`, preserving callers' prior snapshot references.
