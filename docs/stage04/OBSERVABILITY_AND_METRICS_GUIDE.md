# LUNARIS V3.1 — Stage 04E Observability & Telemetry Guide

Module: [`backend/core/observability.py`](file:///C:/FILES/LUNARIS/backend/core/observability.py) (`BackendMetricsCollector`)  
Endpoint: `GET /v1/ops/metrics` (`OWNER` role required)

## Collected Signals
- **Counters:** `http_requests_total`, `http_5xx_total`, `http_auth_denied_total`, `http_rate_limited_total`, `jobs_enqueued_total`, `jobs_completed_total`, `jobs_failed_total`, `jobs_cancelled_total`, `raster_cache_hits`, `raster_cache_misses`, `evidence_cache_hits`, `evidence_cache_misses`, `worker_heartbeats_total`.
- **Timing Histograms (rolling 200-sample `avg_ms`, `p95_ms`, `max_ms`):** `http_request_ms`, `worker_job_ms`.
- **Queue & Lifecycle Gauges:** `queue_active_jobs`, `queue_active_analyses`, `model_lifecycle` (`cache_capacity`, `active_slot_count`, `total_loads`, `total_evictions`).
- **Worker Heartbeat:** `last_heartbeat_utc`, `age_sec`, `last_job` (`job_id`, `phase`, `timestamp_utc`).

## Security Controls on `/v1/ops/metrics`
- Enforces `require_read_access` + `require_minimum_role(actor, "OWNER")` (`401` unauthenticated, `403` for `VIEWER`/`REVIEWER`/`RESEARCHER`).
- Never includes host filesystem paths, database URLs, JWT secrets, or R2 keys (`test_e01`).
- HTTP middleware injects `X-Correlation-ID` (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`) and emits structured JSON logs per request cleanly.

