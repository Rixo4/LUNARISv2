# LUNARIS V3.1 — Stage 06 Mission Intelligence Architecture

**Stages Covered:** Stage 06A (`LUNARIS LANDING`) · Stage 06B (`LUNARIS FOOTPRINT`) · Stage 06C (`LUNARIS PATHFINDER`)  
**Workspace:** `C:\FILES\LUNARIS` (`feature/stage06-navigator`)  
**Upstream Engines Consumed:** Stage 03G `LunarisScienceEngine`, Stage 04 `LUNARIS CORE` + `LUNARIS VAULT`, Stage 05 `LUNARIS COMMAND`

---

## 1. Architectural Separation & Core Invariants

Stage 06 introduces deterministic landing-site optimization, exact rotated spacecraft footprint & landing-foot clearance verification, and continuous-checked rover pathfinding strictly **downstream** of Stage 02 AI inference and Stage 03 geospatial/hazard/uncertainty quantification:

1. **Zero Stage 02 Re-Execution:** Mission optimization and rover routing read immutable verified/cached boulder catalogues, observation masks, `UNKNOWN` uncertainty rasters, and DEM/slope layers (`ai_inference_reexecuted: false`).
2. **Checkpoint-Agnostic Evidence Contract:** Every Stage 06 query operates on `MissionEvidenceBundle` ([`science/mission/evidence.py`](../../science/mission/evidence.py)), bound to the active `model_id`, `checkpoint_sha256`, `inference_profile`, `revision_id`, `hazard_version`, and SHA-256 `evidence_digest`. Improved Stage 02 checkpoints automatically invalidate mission caches without structural rewrites.
3. **Strict `UNKNOWN` & Scientific Gate Honesty:** Unobserved, low-contrast, shadow-suspected, and unresolved regions are isolated into pairwise-disjoint STRtree rectangles (`unknown_polys_m`). Strict mode (`strict_scientific`) abstains (`INSUFFICIENT_EVIDENCE` / `EVIDENCE_LIMITED`) whenever `G1 != PASSED` or required evidence is absent. No output claims flight certification (`is_flight_certified: false`, `is_traversability_guaranteed: false`).
4. **Deferred Scope Boundaries:** Stage 06D (Monte Carlo / Sobol touchdown uncertainty `P(H)` / `P(U)`), Stage 06E (multi-illumination shadow variability, stereo heights, mission validation), and scientific gates `G4`–`G6` remain unimplemented (`NOT_PASSED`).

---

## 2. Package Layout (`science/mission/`)

| Module | Responsibility | Key Entry Points |
| --- | --- | --- |
| [`contracts.py`](../../science/mission/contracts.py) | Immutable mission dataclasses & status enums | `LandingOptimizationResult`, `LandingCandidateRecord`, `LandingGateAssessment`, `BaselineComparisonRecord`, `RoverRouteResult` |
| [`profiles.py`](../../science/mission/profiles.py) | Versioned spacecraft & rover profile schemas + illustrative presets | `SpacecraftProfile`, `RoverProfile`, `LandingFootSpec`, `micro_lander_profile`, `standard_lander_profile`, `heavy_lander_profile`, `standard_rover_profile`, `small_rover_profile` |
| [`evidence.py`](../../science/mission/evidence.py) | Spatial `STRtree` indexing, disjoint `UNKNOWN` run compression, DEM slope/roughness extraction, session evidence cache | `MissionEvidenceBundle`, `assemble_mission_evidence_from_session` |
| [`compatibility.py`](../../science/mission/compatibility.py) | Resolution limits (`< 3 px` unsupported), `G1` gate policy, height/terrain/coverage abstention logic | `assess_landing_mission_gate`, `assess_rover_mission_gate` |
| [`geometry.py`](../../science/mission/geometry.py) | Exact rotated/translated Shapely 2D body + landing-foot + buffered clearance polygons & coordinate projection | `build_spacecraft_geometry`, `polygon_rings_to_outputs` |
| [`footprint.py`](../../science/mission/footprint.py) | Exact `STRtree` obstacle/foot intersection, `UNKNOWN` exposure, vectorized `contains_xy` DEM sampling | `evaluate_footprint_constraints`, `sample_footprint_terrain_stats` |
| [`candidate_generation.py`](../../science/mission/candidate_generation.py) | Inscribed-bound EDT & coarse raster center screening | `CandidateSearchConfig`, `generate_coarse_candidates` |
| [`optimization.py`](../../science/mission/optimization.py) | Bounded coarse-to-fine pose search & local refinement | `run_coarse_to_fine_landing_optimization`, `OptimizationRunStats` |
| [`ranking.py`](../../science/mission/ranking.py) | Deterministic lexicographic sorting & spatial NMS (`min_separation_m`) | `candidate_sort_key`, `select_spatially_distinct_top_k` |
| [`baselines.py`](../../science/mission/baselines.py) | Fixed-threshold (`Baseline A`) & centre-point (`Baseline B`) audited against exact Shapely checks | `evaluate_landing_baselines` |
| [`explanations.py`](../../science/mission/explanations.py) | Deterministic candidate rationales & abstention failure histograms | `format_candidate_explanation`, `summarize_no_candidate_reason_histogram` |
| [`landing.py`](../../science/mission/landing.py) | Versioned stateful cache wrapper (`MISSION_ENGINE_VERSION = "06AB-v1"`) | `LandingMissionEngine`, `build_landing_mission_cache_key` |
| [`rover/obstacle_inflation.py`](../../science/mission/rover/obstacle_inflation.py) | Exact Minkowski metric obstacle inflation + rasterization | `build_inflated_obstacles` |
| [`rover/traversability.py`](../../science/mission/rover/traversability.py) | Binary traversability + explicit reason codes (`TRAV_*`) | `build_rover_traversability` |
| [`rover/cost_grid.py`](../../science/mission/rover/cost_grid.py) | Physical path-cost penalties (slope, roughness, proximity) | `build_rover_cost_surface` |
| [`rover/astar.py`](../../science/mission/rover/astar.py) | 4/8-neighbor A* with strict corner-cut blocking & Dijkstra toggle (`h=0`) | `run_astar_on_grid` |
| [`rover/segment_validation.py`](../../science/mission/rover/segment_validation.py) | Continuous `LineString` `STRtree` segment verification + safe string-pulling | `validate_route_segments`, `smooth_waypoints_safely` |
| [`rover/route_metrics.py`](../../science/mission/rover/route_metrics.py) | Physical length, clearance, DEM slope/elevation profile, pixel/lon-lat projection | `compute_route_metrics_and_profile` |
| [`rover/pipeline.py`](../../science/mission/rover/pipeline.py) | Stateful Stage 06C orchestrator (`ROVER_ENGINE_VERSION = "06C-v1"`) | `RoverPathfinderEngine`, `build_rover_cache_key` |

---

## 3. Data Flow Diagram

```text
LunarisScienceEngine Session (immutable rev_id + hazard_version + catalogue + DEM + uncertainty)
        │
        ▼ (cached per session_id + revision + hazard_version + min_obstacle_m)
MissionEvidenceBundle (STRtree obstacles + disjoint UNKNOWN rects + 3x3 roughness + EDT)
        ├──► Stage 06A/06B: assess_landing_mission_gate() ──► Strict Abstention OR Bounded Coarse-to-Fine
        │        └─► exact Shapely body/feet/buffer + baselines ──► LandingOptimizationResult
        └──► Stage 06C: assess_rover_mission_gate() ──► Inflated Obstacles + Cost Grid + A* + Segment Check
                 └─► continuous LineString STRtree + DEM elevation profile ──► RoverRouteResult
```
