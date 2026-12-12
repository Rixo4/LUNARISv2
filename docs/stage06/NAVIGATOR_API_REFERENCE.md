# LUNARIS V3.1 — Stage 06 Navigator API & Persistence Reference

**Routes Module:** [`backend/api/v1/missions.py`](../../backend/api/v1/missions.py)  
**Pydantic Contracts:** [`backend/schemas/mission_api.py`](../../backend/schemas/mission_api.py)  
**Service & Repository:** [`backend/services/mission_service.py`](../../backend/services/mission_service.py), [`backend/repositories/mission_repo.py`](../../backend/repositories/mission_repo.py)  
**DB Migrations:** [`002_sqlite_stage06_mission.sql`](../../backend/database/migrations/002_sqlite_stage06_mission.sql), [`002_stage06_mission.sql`](../../backend/database/migrations/002_stage06_mission.sql)  
**Frozen Contract Totals:** **`58` OpenAPI paths, `41` schemas** in [`docs/stage04/openapi.json`](../stage04/openapi.json) & [`docs/stage04/types.ts`](../stage04/types.ts)

---

## 1. Endpoints Exposed

| Method & Path | Role / Auth | Status | Behavior |
| --- | --- | --- | --- |
| `GET /v1/mission-profiles` | `VIEWER+` | `200` | Lists built-in illustrative lander & rover profiles |
| `GET /v1/mission-profiles/{profile_id}` | `VIEWER+` | `200` | Returns single preset detail with `validate_safe_identifier` |
| `POST /v1/analyses/{analysis_id}/landing` | `RESEARCHER+` + BOLA | `202` | Queues async `OPTIMIZE_LANDING` job returning `{job_id, result_id?, poll_url}`; never reruns Stage 02 AI |
| `GET /v1/analyses/{analysis_id}/landing` | `VIEWER+` + BOLA | `200` | Lists persisted `LANDING` optimization runs (`limit` `1..100`) |
| `GET /v1/analyses/{analysis_id}/landing/{result_id}` | `VIEWER+` + BOLA | `200` | Retrieves full immutable `LandingOptimizationResult` payload |
| `POST /v1/analyses/{analysis_id}/rover` | `RESEARCHER+` + BOLA | `202` | Queues async `PLAN_ROVER_ROUTE` job supporting projected metres, pixel `(px, py)`, or lunar `(lon_deg, lat_deg)` inputs via `CoordinatePointInput` |
| `GET /v1/analyses/{analysis_id}/rover` | `VIEWER+` + BOLA | `200` | Lists persisted `ROVER` pathfinding runs |
| `GET /v1/analyses/{analysis_id}/rover/{result_id}` | `VIEWER+` + BOLA | `200` | Retrieves full immutable `RoverRouteResult` payload |

---

## 2. Persistence & Worker Guarantees

1. **`mission_results` Table (`SQLite` & `PostgreSQL`):** Persists `(result_id, analysis_id, revision_id, hazard_version, result_kind ['LANDING'|'ROVER'], mission_cache_key, outcome_status, profile_id, payload_json, created_utc)` with indexed lookups by `(analysis_id, result_kind, revision_id, hazard_version)` and `(mission_cache_key)`.
2. **Cache Short-Circuit & Non-Primary `execution_state` Preservation:** `OPTIMIZE_LANDING` and `PLAN_ROVER_ROUTE` preserve the parent analysis `execution_state` in `backend/workers/tasks.py` so 3D terrain remains enabled (`postExportTerrain3dEnabled = true` verified in Playwright), and DB-persisted identical `(analysis_id, revision_id, hazard_version, cache_key)` hits avoid recomputation.
3. **Authentication & Security Hardening:** All routes reuse Stage 04E `authorize_analysis_access`, `require_minimum_role`, `validate_safe_identifier`, and strict Pydantic range validation (`max_exact_checks in [50, 10000]`, `position_step_m in [0.5, 20.0]`).
