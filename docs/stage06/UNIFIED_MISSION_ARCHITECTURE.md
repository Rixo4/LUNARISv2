# Stage 06G — Unified Mission Architecture (`LUNARIS MISSION READY`)

## Package Layout

```text
science/
├── reconstruction/                      # Stage 06F capability & prerequisite contracts
│   ├── contracts.py                     # StereoPairInput, StereoDEMContract, RepeatedObservationRecord, Capability dataclasses
│   ├── capabilities.py                  # discover_advanced_capabilities (6 capabilities)
│   ├── stereo/adapter.py                # detect_stereo_stack, assess_stereo_pair_eligibility, validate_stereo_dem_output
│   └── illumination/
│       ├── observations.py              # validate_repeated_observation (blocks blended mosaics)
│       ├── registration.py              # validate_observation_pair_registration (CRS/GSD/residual checks)
│       └── fusion.py                    # fuse_repeated_observations (6-state visibility-aware association)
└── mission/
    ├── candidate_generation.py          # Locked starter search config (1.0 m, 15.0 deg) & NumPy vectorized SE(2) grid
    ├── landing.py                       # Exact Shapely landing optimization (explicit search_configuration & domain)
    ├── simulation/                      # Stage 06D: PCG64 MC (1,000->10,000), Sobol QMC (1,024->8,192), P(H union U), P(H|U)
    ├── comparison/                      # Stage 06E: Immutable scenarios & shared-draw Baseline A/B vs LUNARIS Exact
    ├── rover/                           # Stage 06C: Circumscribed half-diagonal inflation, A*, slope/segment screening
    └── advanced/                        # Stage 06F–06G unification
        ├── height_clearance.py          # assess_height_aware_underbody_clearance (strict abstention on null heights)
        ├── residual_exposure.py         # build_residual_population_exposure_summary (official null preservation)
        ├── evidence_gates.py            # evaluate_mission_staleness, build_unified_mission_explanation, audit_g3_to_g6_gates
        └── provenance.py                # build_unified_mission_provenance (SHA-256 fingerprint across pipeline)
```

---

## Unified Dataflow (`Analysis -> Mission -> Exports`)

```text
[Stage 01/02/03] Dataset + EXP-C Model + Review Revision + Hazard Map vN
         │
         ▼  mission_service.get_unified_mission_overview(analysis_id)
┌────────────────────────────────────────────────────────────────────────────┐
│  1. Evidence & Capability Audit (discover_advanced_capabilities, G3–G6)   │
│  2. Landing Optimizer (SE(2) 1.0 m / 15° vectorized coarse + exact union)  │
│  3. Rover Pathfinder (circumscribed envelope + A* + slope/segment checks)  │
│  4. Touchdown Simulator (PCG64 MC / Scrambled Sobol, P(H), P(U), P(H∪U))   │
│  5. Scenario Registry & Shared-Draw Comparator (clone, delta, 6-point)     │
│  6. Staleness Tracker (detects revision_id / hazard_version / ckpt drift)  │
│  7. Provenance Sealer (provenance_sha256, ADVANCED_ENGINE_VERSION=06FG-v1) │
└────────────────────────────────────────────────────────────────────────────┘
         │
         ▼  science/exports/packager.py (build_export_bundle)
   LUNARIS_ANALYSIS.zip -> mission/*.json + mission/mission_report.md + checksums.sha256
```

---

## Backend & Frontend Integration Points

- **Backend API (`backend/api/v1/missions.py` & `backend/services/mission_service.py`):**
  - Exposes `68` OpenAPI paths and `47` schemas (`docs/stage04/openapi.json` & `docs/stage04/types.ts`).
  - Stage 06G additions: `GET /mission-capabilities`, `POST /mission-height-check`, `POST /scenarios/{scenario_id}/duplicate`, `GET /mission-overview`, `GET /mission-report`.
  - Attaches `stale` boolean & `staleness` diagnostic object dynamically whenever `result.revision_id != active_revision_id` or `result.hazard_version != active_hazard_version`.
- **Worker Orchestration (`backend/workers/tasks.py`):**
  - Dedicated background tasks for `LANDING_OPTIMIZATION`, `ROVER_ROUTE`, `SIMULATE_TOUCHDOWN`, `COMPARE_MISSION_SCENARIOS` preserve primary analysis `execution_state` and avoid resetting existing hazard/analysis UI state.
- **Frontend Mission Workstation (`frontend/components/mission/` & `frontend/app/workspace/page.tsx`):**
  - `MissionNavigatorPanel.tsx`: 5 tabs (`LANDING`, `FOOTPRINT`, `ROVER`, `SIM`, `COMPARE`) + **Recompute Now** stale banner (`Stale against active revision/hazard`), **Overview / Report JSON & MD** drawer, `AdvancedCapabilitiesCard.tsx`, and height-check status badge.
  - `SimulationPanel.tsx`: Exact `P(H ∪ U)` union labels, optional conditional `P(H|U)` diagnostic, Wilson/Sobol interval warnings, 2D contour + 300-sample scatter overlay, 3D WebGL 95% ellipse projection.
  - `MissionComparePanel.tsx`: One-click **`Clone`** (`duplicateScenario`), Baseline `A/B` vs `LUNARIS Exact`, paired shared-draw delta bars, and **6-Point Executive Findings** summary.
