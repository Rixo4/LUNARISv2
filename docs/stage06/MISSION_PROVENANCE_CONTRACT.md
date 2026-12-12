# Stage 06G — Unified Mission Provenance Contract

**Builder:** `science.mission.advanced.provenance.build_unified_mission_provenance`  
**Engine Version Lock:** `ADVANCED_ENGINE_VERSION = "06FG-v1"`  
**Bundle Artifact:** `LUNARIS_ANALYSIS/mission/mission_provenance.json` (plus per-overview `provenance` block in `GET /api/v1/analyses/{analysis_id}/mission-overview`).

---

## Provenance Schema Fields

Every mission provenance payload emitted by `build_unified_mission_provenance` contains the following deterministic keys and seals them with a canonical UTF-8 sorted-JSON **`provenance_sha256`** digest:

| Field | Type | Description |
| --- | --- | --- |
| `dataset_id` | `string \| null` | Active LUNARIS dataset identifier (e.g. `ds_apollo17_demo`) |
| `dataset_hash` | `string \| null` | Immutable SHA-256 fingerprint of input dataset/imagery |
| `analysis_id` | `string \| null` | Parent analysis identifier (`an_7eb731671804`) |
| `model_id` | `string` | Active perception checkpoint ID (currently provisional fallback `EXP-C`) |
| `checkpoint_sha256` | `string \| null` | SHA-256 of the model checkpoint weights file |
| `inference_profile` | `string` | Inference profile (`quick_scan`, `regional_scan`, `precision_scan`) |
| `revision_id` | `string` | Active boulder catalogue revision (`rev_0000_ai_baseline`, etc.) |
| `hazard_version` | `integer` | Monotonic hazard engine version (`h1`, `h2`, ...) incremented on hazard threshold/clearance updates or human edits |
| `evidence_digest` | `string` | SHA-256 digest of mapped boulders, coverage, slope, visibility, and evidence layers |
| `terrain_gsd_m` | `number \| null` | Authoritative DEM grid resolution in metres (2.0 m/px on Apollo 17) |
| `mission_geometry` | `object \| null` | Active lander/rover SE(2) geometry profile parameters |
| `mission_requirements` | `object \| null` | Active slope, clearance, exclusion & detectability constraints |
| `search_configuration` | `object \| null` | Candidate spacing (`position_step_m`, `orientation_step_deg`), search bounds & domain metadata |
| `simulation_distribution` | `object \| null` | Assumed dispersion (`sigma_x_m`, `sigma_y_m`, `rho`, `sigma_theta_deg`, `method`, `seed`) |
| `sample_metadata` | `object \| null` | Stage 1/2 sample counts (`n_coarse`, `n_refined`), Sobol scramble replicate settings |
| `algorithm_versions` | `object` | Version lock across `landing_engine`, `rover_engine`, `simulation_engine`, `comparison_engine`, `advanced_mission_engine` |
| `scientific_limitations` | `string[]` | Active honesty & gate caveats preserved verbatim |
| `is_flight_certified` | `boolean` | Strictly `false` across Stage 06 |
| `recorded_utc` | `string` | UTC ISO-8601 timestamp |
| `provenance_sha256` | `string` | Canonical SHA-256 hex digest computed prior to adding `provenance_sha256` itself |

---

## Dependency Staleness & Invalidation Contract

Implemented in `science/mission/advanced/evidence_gates.py::evaluate_mission_staleness` and applied dynamically by `MissionService`:

1. Whenever a human reviewer accepts, rejects, edits, creates, or restores a boulder polygon, `revision_id` and `hazard_version` advance (`rev_0001_human_edit`, `h2`, ...).
2. Cached or persisted landing, rover, simulation, or scenario-comparison results store their origin `(revision_id, hazard_version, checkpoint_sha256)`.
3. On subsequent reads (`GET /mission/latest`, `GET /mission-overview`, `POST /rover/latest`, `GET /simulations/latest`, `GET /comparisons`), if `result_revision_id != active_revision_id` OR `result_hazard_version != active_hazard_version` OR `result_checkpoint != active_checkpoint`:
   - Response returns `stale: true` and populated `staleness.reasons` (`REVISION_CHANGED`, `HAZARD_VERSION_CHANGED`, `CHECKPOINT_CHANGED`) with `recomputation_required_for_currency: true`.
   - Frontend displays an explicit stale-warning badge and **Recompute Now** trigger without mutating or deleting historical records.
4. Verification test `e2e_stage06fg_final.mjs` & `tests/test_stage06fg_reconstruct_mission.py` verified transition from `stale=false` -> polygon edit -> `stale=true` -> restore `rev_0000_ai_baseline` -> recomputation consistency.
