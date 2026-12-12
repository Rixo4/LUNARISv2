# LUNARIS V3.1 — Simulation, Scenario & Comparison API Reference

**Router:** [`backend/api/v1/missions.py`](../../backend/api/v1/missions.py)  
**Schemas:** [`backend/schemas/mission_api.py`](../../backend/schemas/mission_api.py)  
**OpenAPI Contract:** [`docs/stage04/openapi.json`](../stage04/openapi.json) & [`docs/stage04/types.ts`](../stage04/types.ts) (**`63` paths**, **`45` schemas**)  
**Migrations:** [`003_sqlite_stage06de_simulation.sql`](../../backend/database/migrations/003_sqlite_stage06de_simulation.sql) & [`003_stage06de_simulation.sql`](../../backend/database/migrations/003_stage06de_simulation.sql)  

---

## 1. Endpoints Added (`STAGE 06D` & `06E`)

| Method | Path | Role | Status | Summary |
| --- | --- | --- | --- | --- |
| `POST` | `/v1/analyses/{analysis_id}/simulations` | `RESEARCHER` | `202` (`400` invalid Sobol/cov) | Enqueue `SIMULATE_TOUCHDOWN` job returning `MissionJobAcceptedResponse` (`mission_kind = "SIMULATION"`). |
| `GET` | `/v1/analyses/{analysis_id}/simulations` | `VIEWER` | `200` | List persisted conditional simulation result summaries (`mission_sim_results`). |
| `GET` | `/v1/analyses/{analysis_id}/simulations/{result_id}` | `VIEWER` | `200` | Fetch full `TouchdownSimulationResult` JSON with SHA-256 integrity. |
| `POST` | `/v1/analyses/{analysis_id}/scenarios` | `RESEARCHER` | `201` | Save immutable `MissionScenarioRecord` pinned to `revision_id`, `checkpoint_sha256`, `hazard_version`. |
| `GET` | `/v1/analyses/{analysis_id}/scenarios` | `VIEWER` | `200` | List persisted mission scenario snapshots (`mission_scenarios`). |
| `POST` | `/v1/analyses/{analysis_id}/comparisons` | `RESEARCHER` | `202` | Enqueue `COMPARE_MISSION_SCENARIOS` (`paired_baselines` or `multi_scenario`) job. |
| `GET` | `/v1/analyses/{analysis_id}/comparisons` | `VIEWER` | `200` | List saved comparison runs (`mission_kind = "COMPARISON"`). |
| `GET` | `/v1/analyses/{analysis_id}/comparisons/{result_id}` | `VIEWER` | `200` | Fetch full paired baseline / cross-scenario delta report. |

---

## 2. Asynchronous Job Semantics & Security Enforcement

- **BOLA / RBAC Guard:** Every route validates identifiers with `validate_safe_identifier`, authenticates project role (`RESEARCHER` for mutations/jobs, `VIEWER` for reads) via `authorize_analysis_access`, and uses `LOCAL_DEMO` rate budget `1200 req/min`.
- **Non-Primary State Preservation:** Running `SIMULATE_TOUCHDOWN` or `COMPARE_MISSION_SCENARIOS` strictly preserves the parent analysis's primary `execution_state` (e.g. `COMPLETED`), verified explicitly by [`tests/test_stage06de_mission_api.py`](../../tests/test_stage06de_mission_api.py).
- **Synchronous Validation Fail-Fast:** Non-power-of-two `sobol` budgets (e.g. `sample_count = 500`), invalid `rho_xy`, or incompatible inputs fail synchronously with HTTP `400` before enqueueing background worker tasks.
- **Persistence Tables (`003_*` Migrations):** `mission_scenarios` and `mission_sim_results` store immutable digests, foreign keys to `analysis_id`, and JSON payloads cleanly across server restarts.
