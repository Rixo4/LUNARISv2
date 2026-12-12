# API Security Baseline Report (`backend/core/security.py`, `backend/core/config.py`)

**Verification:** Covered by `tests/test_stage04_backend.py::test_01..test_04` and live rate-limiter check.

---

## Implemented Controls

| Control | Implementation & Verified Behavior |
| --- | --- |
| **Deployment Guard** | `BackendSettings` raises `ValueError` at startup if `environment="production"` or `host` is outside `("127.0.0.1", "localhost", "::1")` without `auth_mode="token"` and a strong `api_token` (>= 12 chars). Verified in `test_02_deployment_guard_and_secret_redaction`. |
| **Bearer Token Auth (`token` mode)** | `require_read_access` / `require_mutation_access` enforce `Authorization: Bearer <token>` on `/v1/*` routes (`401`/`403` when missing/invalid); `/health` remains public for health probes. |
| **CORS Explicit Origin Policy** | `CORSMiddleware` restricts origins explicitly to `BackendSettings.cors_origins` (`localhost:3000`, `127.0.0.1:3000`, `localhost:8000`, `127.0.0.1:8000` by default — never wildcard `["*"]`). |
| **HTTP Security Headers** | Every response sets `X-Correlation-ID`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, and `Cache-Control: no-store`. |
| **Upload Abuse & Bomb Guards** | `DatasetService.upload_imagery` validates magic bytes before raster load, limits byte size to `64 MiB` (`max_upload_bytes`), enforces `16,000,000` decoded pixel cap (`Image.MAX_IMAGE_PIXELS` + post-load raster cap), rejects corrupt files (`422`), rejects Earth CRS / Tier C uncalibrated files, and stores uploads solely under hashed server keys (`ds_<sha12>`). |
| **Identifier & Path Traversal Defense** | `validate_safe_identifier()` and `resolve_safe_child_path()` block `..`, `/`, `\`, and non-allowlisted identifier strings on dataset, analysis, revision, and artifact endpoints (`400`/`404`). |
| **Strict Model & Path Isolation** | No user-supplied filesystem paths accepted (`expose_internal_paths = False`). Only registered models (`lunaris-v3-exp-c-yolo26s-seg`, unavailable pending `e01`/`e05`) can be selected (`404`/`409`). |
| **In-Memory Rate Limiting** | `InMemoryRateLimiter` (`300 req/min` default per host) enforces `HTTP 429 Too Many Requests` cleanly (observed live when polling >300 req/min). |
| **Log & Error Secret Redaction** | `redact_secrets()` and `sanitize_error_detail()` scrub Bearer tokens, `redis://user:pass@`, API keys, and workstation host paths (`C:\FILES\...`) before logging or returning `ErrorEnvelope`. |
