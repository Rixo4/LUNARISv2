# LUNARIS V3.1 — Stage 04C Database Architecture (`LUNARIS VAULT`)

**Migrations:** [001_initial_vault.sql](../../backend/database/migrations/001_initial_vault.sql) (PostgreSQL + PostGIS) & [001_sqlite_vault_ext.sql](../../backend/database/migrations/001_sqlite_vault_ext.sql) (SQLite parity)  
**ORM / Metadata Models:** [models.py](../../backend/database/models.py)  
**Connection Managers:** [connection.py](../../backend/database/connection.py)  
**Repositories:** [sqlite_repos.py](../../backend/repositories/sqlite_repos.py), [vault_repos.py](../../backend/repositories/sqlite/vault_repos.py), [postgres_repos.py](../../backend/repositories/postgres/postgres_repos.py)

---

## 1. Dual Deployment Profiles (`LOCAL_DEMO` vs `CLOUD`)

| Mode | Persistence | Auth | Storage | Queue | Live Verification on Host |
| --- | --- | --- | --- | --- | --- |
| **`LOCAL_DEMO`** *(default)* | SQLite WAL + parity tables | `local_demo` (or `token`) | `LocalArtifactStorage` | `local` ThreadPool | **VERIFIED LIVE** |
| **`CLOUD`** | PostgreSQL + PostGIS | `supabase` JWT/RLS (or `token`) | `CloudflareR2Storage` (S3) | `redis` + RQ | Schema, migrations & adapters verified offline via tests/mocks; **live remote cloud services pending external credentials** |

`CLOUD` mode fails closed on boot (`BackendSettings._resolve_paths_and_security_guards`) if `local_demo` auth is selected or if `LUNARIS_DATABASE_URL`, `LUNARIS_SUPABASE_*`, or `LUNARIS_R2_*` credentials are missing.

---

## 2. Implemented 17-Table Vault Schema

1. `users` (`user_id`, `email`, `display_name`, `auth_provider`, `created_utc`)
2. `projects` (`project_id`, `name`, `owner_user_id`, `is_public_demo`)
3. `project_memberships` (`project_id`, `user_id`, `role IN ('OWNER','RESEARCHER','REVIEWER','VIEWER')`)
4. `datasets` (source imagery & terrain storage keys, `tier`, `coordinate_system_mode`, `crs_id`, `lunar_radius_m=1737400.0`, `aoi_geom`, `coverage_geom` — NEVER stores full rasters as DB rows)
5. `model_checkpoints` (`model_checkpoints` / `models` view in SQLite)
6. `model_evaluations` (dataset fingerprint, split metrics, `box_map50`, `mask_map50`, `ece`)
7. `hazard_configurations` (`config_hash`, `config_version`, `mode`, `config_json`)
8. `mission_requirements` (`mission_hash`, `mission_id`, `requirements_json`)
9. `analyses` (`analysis_id`, `project_id`, `owner_user_id`, `idempotency_key`, `active_revision_id`, `hazard_version`, `manifest_json`, `evidence_json`)
10. `processing_jobs` (`processing_jobs` / `jobs` view in SQLite)
11. `job_events` (`seq`, `job_id`, `phase`, `status`, `progress_fraction`, `message`)
12. `revisions` (`analysis_id`, `revision_id`, `parent_revision_id`, `catalogue_digest`, `records_storage_key`)
13. `review_events` (`event_id`, `action`, `target_boulder_id`, `reason`, `review_geom_px_json`)
14. `boulders` (authoritative pixel + projected + `IAU_2015:30100` geometry, strict `height_m NULL`, `confidence_raw NULL` for manual additions, `review_status`)
15. `hazard_versions` (`analysis_id`, `hazard_version`, `revision_id`, `config_json`, `hazard_summary_json`)
16. `artifacts` (`artifact_id`, `sha256`, `storage_key`, `is_immutable`)
17. `provenance_manifests` (`manifest_id`, `schema_version`, `manifest_sha256`, `manifest_json`)
