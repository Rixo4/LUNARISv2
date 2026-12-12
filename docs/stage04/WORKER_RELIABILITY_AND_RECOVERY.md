# LUNARIS V3.1 — Stage 04E Worker Reliability, Heartbeats & Crash Recovery

Modules: [`backend/workers/runner.py`](file:///C:/FILES/LUNARIS/backend/workers/runner.py), [`backend/workers/tasks.py`](file:///C:/FILES/LUNARIS/backend/workers/tasks.py)

## Implemented Reliability Mechanisms
1. **Startup Crash Recovery:** `ScientificWorkerService.__init__` invokes `job_repo.mark_incomplete_running_failed_on_boot()` on both SQLite and Postgres repositories (`test_e06`). Any `PENDING` or `RUNNING` job left behind after an abrupt process kill transitions cleanly to `FAILED` with clear error provenance (`"Worker interrupted before completion (process restart recovery)."`), avoiding orphaned locks.
2. **Worker Heartbeats & Cooperative Cancellation:** Every worker job spawns a daemon heartbeat thread (`lunaris-hb-<job_id>`) polling `cancel_requested` every `LUNARIS_HEARTBEAT_INTERVAL_SEC` (`2.0 s`), updating `jobs.heartbeat_utc`, and recording live worker heartbeats into `BackendMetricsCollector` (`/v1/ops/metrics`).
3. **No Partial Corrupt Artifacts on Cancel or Failure:** If `CancellationToken.check()` trips mid-pipeline or an exception occurs, no baseline/revision/manifest row is updated for the failed mutation, and job state transitions cleanly to `CANCELLED` or `FAILED`.
4. **Strict Queue Depth Protection:** `JobService.enqueue_job` checks `count_active_jobs()` against `LUNARIS_MAX_PENDING_JOBS` (`16`) and `LUNARIS_MAX_CONCURRENT_ANALYSES` (`4`) prior to enqueueing, returning HTTP `429` cleanly when saturated (`test_e02`).
5. **RQ Queue Parity:** Serializes only `(job_id: str,)` cleanly; standalone Redis+RQ worker daemon requires Redis (verified via unit serialization tests in `test_07`; live Redis server is not installed on the local Windows laptop).

