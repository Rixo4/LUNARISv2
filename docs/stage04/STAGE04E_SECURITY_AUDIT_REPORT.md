# LUNARIS V3.1 — Stage 04E Security Audit Report (`LUNARIS SHIELD`)

**Branch:** `feature/stage04-core` | **Checkpoint:** `3650ca5`  
**Honesty Statement:** Automated security & authorization tests (`backend/tests/test_stage04e_shield.py`) pass across our FastAPI test matrix, which verifies implemented controls against tested threat cases. Passing unit/integration tests does **not** constitute third-party penetration-test certification.

---

## 1. Audit Findings & Remediations Applied

| ID | Surface | Pre-04E Finding | Severity | Remediation Implemented (Commit `3650ca5`) |
|---|---|---|---|---|
| **SEC-01** | `boulders.py`, `hazards.py`, `missions.py`, `jobs.py`, `reviews.py`, `artifacts.py`, `analyses.py`, `datasets.py` | Object-level authorization (`authorize_project_resource`) was enforced only on `GET /v1/datasets/{id}`, `GET /v1/analyses/{id}`, `/v1/artifacts/{id}`, and `visualization.py`. Sub-resources (`/boulders`, `/hazards`, `/missions`, `/jobs`, `/reviews`, `/exports`, `/datasets/{id}/preview`) lacked explicit project/ownership checks (`BOLA`). | **HIGH** | Added shared `authorize_dataset_access`, `authorize_analysis_access`, `authorize_job_access`, and `resolve_upload_project_scope` in `backend/api/dependencies.py` and wired them across **all 100%** of `/v1/*` resource/sub-resource routes. |
| **SEC-02** | `GET /v1/datasets`, `GET /v1/analyses` | List endpoints returned all rows regardless of `project_id`/`owner_user_id` when running in multi-tenant `supabase` mode. | **MEDIUM** | Filtered `list_datasets` and `list_analyses` in `supabase` mode to `is_public_demo` / `is_demonstration`, owned records, or explicit `project_roles` memberships. |
| **SEC-03** | `POST /v1/datasets/upload` | Cross-tenant SHA-256 deduplication (`get_by_sha256`) could return another project's `dataset_id` when identical imagery was uploaded by two separate projects. | **MEDIUM** | Scoped deduplication to matching `(project_id, owner_user_id)` or public `apollo17`; separate projects receive distinct project-scoped `ds_<sha12>_<scope6>` identifiers. |
| **SEC-04** | `POST /v1/analyses` (`resolve_upload_project_scope`) | `VIEWER` without `RESEARCHER` role in `project_roles` needed an explicit global `require_minimum_role(actor, "RESEARCHER")` guard at function entry before falling back to personal scope. | **HIGH** | Enforced `require_minimum_role(actor, minimum_role)` unconditionally at entry of `resolve_upload_project_scope` and `create_analysis`. |
| **SEC-05** | `POST /v1/analyses/{id}/reviews` | Schema accepts an optional display field (`client_reviewer_label`), creating risk if caller labels were confused with identity. | **LOW** | Confirmed & regression-tested (`test_e01`) that `reviewer_id` on persisted revisions always uses server-verified `actor["actor_id"]`, never `client_reviewer_label`. |
| **SEC-06** | `GET /v1/ops/metrics` | New operational metrics route could leak internals or runtime paths if exposed to unauthenticated/non-owner callers. | **MEDIUM** | Gated `/v1/ops/metrics` on `require_read_access` + `require_minimum_role(actor, "OWNER")`; telemetry strips filesystem paths and secrets (`test_e01`). |
| **SEC-07** | Raw uploads & polygon inputs | Missing hard server-side caps on raster band counts (raw RGBA PNGs), max pixel dimension per axis, excessive polygon vertices, and unbounded pending queues. | **MEDIUM** | Enforced `max_raster_dimension_px`, `max_raster_bands` (on raw PIL channels before RGB conversion and Rasterio load), `max_polygon_vertices`, `max_pending_jobs`, `max_concurrent_analyses`, and `max_export_bytes`. |
| **SEC-08** | SSRF / Remote URL ingestion | Remote URL download endpoints requested caution for private-network SSRF. | **LOW (Mitigated by design)** | No arbitrary URL-fetch ingestion endpoint exists; all uploads arrive strictly via size-bounded multipart streams or registered server-side identifiers. |

