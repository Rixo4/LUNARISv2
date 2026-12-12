# Science Worker & Execution Architecture (Stage 04B)

## 1. Execution Model (`backend/workers/`)

Heavy AI perception and geospatial/statistical processing NEVER runs inside HTTP request handlers (`POST /v1/analyses`, `/reviews`, `/revisions/{id}/restore`, `/exports` return `HTTP 202` with a `job_id`).

- **Serializable Task Entrypoint:** `backend/workers/tasks.py::execute_job_entrypoint(job_id: str)` accepts ONLY a primitive `job_id` string, loading full job configuration, dataset storage keys, model selection, and revision state from SQLite. Live PyTorch models, numpy arrays, and GeoTIFF handles are NEVER pickled across queue boundaries.
- **Supported Job Types:**
  - `ANALYZE_REGION` (`cached` reuse OR live detector inference via `LunarisScienceEngine.analyze_region`)
  - `RECALCULATE_HAZARDS` (triggered automatically as async `202` only when grid/window/buffer evidence inputs differ; pure threshold changes execute synchronously in ~65 ms via cache)
  - `APPLY_REVIEW_REVISION` (applies human actions, recalculates affected boulder metrics & dependent hazard/uncertainty layers without rerunning AI)
  - `RESTORE_REVISION` (appends/restores historical revision cleanly without losing audit history)
  - `GENERATE_EXPORT` (packages Stage 03G verified bundle + SHA-256 ZIP into `ArtifactService`)

## 2. Queue Adapters (`backend/infrastructure/queue_adapter.py`)

| Backend | Class | Environment | Status on Host |
| --- | --- | --- | --- |
| **`local` (Default)** | `LocalPersistentQueueAdapter` | Offline Windows 11 & `.venv-ml` `ThreadPoolExecutor` (`ScientificWorkerService`) | **Verified active** (live Uvicorn + pytest) |
| **`redis` (Optional)** | `RedisRQQueueAdapter` | Linux / Docker Redis + RQ (`scripts/start_worker.ps1`) | Adapter & primitive serialization verified with mocked RQ; **live Redis server not present on host** (`is_available()` cleanly reports unreachable) |

## 3. Concurrency, Heartbeat & Cancellation

- **Per-Analysis Reentrant Locks:** `ScienceCoordinatorService.lock_for(analysis_id)` serializes competing mutations (`ANALYZE_REGION`, `recalculate_hazards`, `assess_mission`, `APPLY_REVIEW_REVISION`, `RESTORE_REVISION`) cleanly per analysis ID while permitting parallel reads/work across distinct analyses.
- **Heartbeat & Cooperative Cancellation:** Worker tasks spawn a daemon heartbeat thread (`heartbeat_interval_sec = 2.0`) updating `jobs.heartbeat_utc` and polling `cancel_requested` to trip `CancellationToken` before writing any partial artifacts or advancing revisions.
- **Restart Recovery:** `ScientificWorkerService.__init__` invokes `job_repo.mark_incomplete_running_failed_on_boot()` on server startup so crashes never leave zombie `RUNNING` jobs behind. `ScienceCoordinatorService.ensure_session_loaded(analysis_id)` reconstructs in-memory `AnalysisSession` objects seamlessly from SQLite + `baseline_catalogue.json` + stored revisions after process restart.
