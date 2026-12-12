# LUNARIS V3.1 — Stage 04A + 04B Backend Architecture (`LUNARIS CORE`)

**Stage:** Stage 04A + 04B (`LUNARIS CORE`)  
**Branch:** `feature/stage04-core` (branched from verified Stage 03G `67ae6fd`)  
**Scope:** HTTP transport, application services, strict API contracts, durable SQLite/filesystem persistence, background worker lifecycle, and baseline API security wrapping `science.integration.LunarisScienceEngine`.  
**Gate Honesty:** Stage 02 **G1** and Stage 03 **G2** remain **`NOT_PASSED`**. Stage 04C (Next.js integration) has NOT begun.

---

## 1. Layered Package Layout

```text
backend/
├── __init__.py
├── main.py                      # FastAPI factory create_app(), lifespan, CORS, X-Correlation-ID & security headers
├── requirements.txt             # Pinned Stage 04A/04B deps verified alongside .venv-ml Torch/NumPy/SciPy
├── api/
│   ├── __init__.py
│   ├── dependencies.py          # AppContainer, build_app_container(), require_read_access, require_mutation_access
│   ├── errors.py                # Centralized HTTP/Validation/Unhandled handlers returning ErrorEnvelope
│   └── v1/
│       ├── __init__.py
│       ├── router.py            # Aggregates root health + 9 /v1 sub-routers
│       ├── health.py            # /, /health, /ready
│       ├── models.py            # /v1/models, /v1/models/{model_id}, /capabilities
│       ├── datasets.py          # /v1/datasets, /upload, /{id}/metadata, /{id}/preview
│       ├── analyses.py          # /v1/analyses lifecycle, /status, /capabilities, /cancel
│       ├── boulders.py          # /v1/analyses/{id}/boulders paginated filter/sort, /statistics, /spatial
│       ├── hazards.py           # /v1/analyses/{id}/hazards summary, /inspect, /recalculate
│       ├── missions.py          # /v1/analyses/{id}/missions/assess, /compatibility, /evidence, /uncertainty, /photometry, /population
│       ├── reviews.py           # /v1/analyses/{id}/reviews, /revisions, /{rev}/restore
│       ├── artifacts.py         # /v1/analyses/{id}/layers, /artifacts, /exports, /v1/artifacts/{id}
│       └── jobs.py              # /v1/jobs/{id}, /events (JSON poll + SSE stream), /cancel
├── core/
│   ├── config.py                # BackendSettings (LUNARIS_* env prefix, localhost/token guard, size/pixel limits)
│   ├── logging.py               # CorrelationJsonFormatter + redact_secrets()
│   └── security.py              # Safe ID validation, traversal defense, InMemoryRateLimiter, caller identity
├── infrastructure/
│   ├── database.py              # Thread-safe SQLite WAL manager (8 tables)
│   ├── storage.py               # Atomic LocalArtifactStorage + R2StorageStub interface
│   └── queue_adapter.py         # JobQueueBackend ABC, LocalPersistentQueueAdapter, RedisRQQueueAdapter
├── repositories/
│   ├── base.py                  # Abstract repository protocols (future Stage 04C PostgreSQL-swappable)
│   └── sqlite_repos.py          # Durable SQLite repositories for all 7 entity families
├── schemas/                     # Strict Pydantic v2 contracts (forbidding NaN/Infinity on inputs & outputs)
├── services/                    # Clean application orchestration (zero direct scientific math inside routes)
├── workers/                     # Background phases, serializable execute_job_entrypoint(), boot recovery
└── tests/
    └── test_stage04_backend.py  # Automated Stage 04 suite (mirrored at tests/test_stage04_backend.py)
```

---

## 2. Clean Separation of Concerns

1. **HTTP Transport (`backend/api/`):** Validates URL params, headers, rate limits, caller auth, and delegates strictly to `AppContainer` services. Contains zero scientific math or raw file path construction.
2. **Application Services (`backend/services/`):** Translate REST/JSON requests into validated `science.integration` / `science.hazards` / `science.verification` inputs (`hazard_config_from_api_payload`), enforce idempotency and optimistic revision locking (`409 Conflict`), and never leak host paths (`C:\FILES\...`).
3. **Scientific Engine (`science/`):** Immutable Stage 03A–03G core (`LunarisScienceEngine`) invoked via `ScienceCoordinatorService` with per-analysis `RLock` concurrency isolation and `.venv-geo` bridge support (`science/geospatial/geo_bridge.py`).
4. **Persistence & Storage (`backend/infrastructure/`, `backend/repositories/`):** Durable SQLite WAL database (`models`, `datasets`, `analyses`, `revisions`, `hazard_versions`, `jobs`, `job_events`, `artifacts`) plus atomic server-managed artifact store (`backend/runtime_data/`, gitignored).
5. **Background Execution (`backend/workers/`):** Dispatches only serializable `(job_id,)` references across `LocalPersistentQueueAdapter` (default offline Windows mode) or `RedisRQQueueAdapter`.

---

## 3. Environment Compatibility

Backend runtime packages were installed directly into `C:\FILES\LUNARIS\.venv-ml\Scripts\python.exe` (Python 3.11.15) with `pip check` passing cleanly and zero modification to Torch (`2.15.0+cpu`), NumPy (`2.4.6`), or SciPy. `.venv-geo` (`rasterio 1.5.2`, `pyproj 3.8.0`) continues to execute GeoTIFF/CRS actions cleanly across `science.geospatial.geo_bridge`.
