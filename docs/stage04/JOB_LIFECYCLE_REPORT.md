# Asynchronous Job Lifecycle & SSE Streaming Report

**Schemas:** `backend/schemas/jobs_api.py`  
**Workers:** `backend/workers/phases.py`, `backend/workers/tasks.py`  
**Endpoints:** `/v1/jobs/{job_id}`, `/v1/jobs/{job_id}/events`, `/v1/jobs/{job_id}/cancel`, `/v1/analyses/{id}/cancel`

---

## 1. Canonical States & Worker Phases

- **Job States:** `PENDING` -> `RUNNING` -> `COMPLETED` | `FAILED` | `CANCELLED`
- **Analysis States:** `PENDING` -> `RUNNING` -> `COMPLETED` | `COMPLETED_WITH_LIMITATIONS` | `FAILED` | `CANCELLED` | `STALE`
- **Ordered Worker Phases (`JobPhaseLiteral`):**
  1. `VALIDATING_INPUT`
  2. `LOADING_MODEL`
  3. `RUNNING_INFERENCE` (when `reuse_cached_detections=False`)
  4. `MEASURING_BOULDERS`
  5. `BUILDING_HAZARD_LAYERS`
  6. `ANALYZING_UNCERTAINTY`
  7. `RUNNING_OPTIONAL_SCIENCE`
  8. `PACKAGING_ARTIFACTS`
  9. Terminal: `COMPLETED` | `FAILED` | `CANCELLED`

Every progress callback from `LunarisScienceEngine` inserts an ordered row into SQLite `job_events(seq, job_id, phase, status, progress_fraction, message, timestamp_utc)`.

## 2. Polling & SSE Delivery

- **Structured JSON Poll:** `GET /v1/jobs/{job_id}/events?after_seq=<n>` returns an ordered list of `JobEventResponse` items since `after_seq`.
- **Server-Sent Events (`text/event-stream`):** `GET /v1/jobs/{job_id}/events?after_seq=<n>&stream=true` yields live `id: <seq>\nevent: job_event\ndata: <json>\n\n` frames until reaching terminal state (`COMPLETED`, `FAILED`, or `CANCELLED`).

## 3. Idempotency & Safe Retries

- `POST /v1/analyses` accepts an optional `idempotency_key`; duplicate submissions return the original `(analysis_id, job_id)` with `"deduplicated": true` (`HTTP 202`), verified across unit tests (`test_05`).
- Mutating review endpoints (`POST /reviews`, `POST /revisions/{rev}/restore`) require matching `expected_parent_revision_id` and fail with `HTTP 409 Conflict` if another client or worker advanced the revision tree concurrently.
