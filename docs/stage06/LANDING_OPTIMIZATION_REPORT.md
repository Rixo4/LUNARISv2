# LUNARIS V3.1 — Stage 06A/06B Deterministic Landing Optimization Report

**Modules:** [`optimization.py`](../../science/mission/optimization.py), [`ranking.py`](../../science/mission/ranking.py), [`landing.py`](../../science/mission/landing.py)  
**Benchmark Artifact:** `bench_stage06_perf.py` executed on Apollo 17 (`lunaris_a0001_9e7dc373`, `rev_0000_ai_baseline`, `504 x 504 m`, `1.0 m` cells, `237` boulders)

---

## 1. Coarse-to-Fine Bounded Search Strategy

`run_coarse_to_fine_landing_optimization` separates heuristic candidate ranking from global exhaustive optimality (`is_exhaustive_global_optimum: false`):

1. **Coarse Center Screening:** Generates regularly spaced `(x_m, y_m)` centers at `position_step_m` (`1.0 m` default; `2.0 m` benchmarked) and rejects provably infeasible centers via inscribed footprint radius, unobserved boundary, `UNKNOWN` overlap, and coarse slope tolerance.
2. **Boundary-Aware Prioritization:** Surviving centers are ordered by descending $\min(d_{\text{obstacle}}, d_{\text{unknown}})$ so exact Shapely budget (`max_exact_checks`) inspects interior clear regions first.
3. **Orientation Sweep & Local Refinement:** Evaluates `orientations_deg` at coarse centers, picks spatially separated seeds (`>= 0.5 * max(min_separation_m, body_length_m)`), and refines around top seeds at `(refinement_position_step_m, refinement_orientation_step_deg)` (`0.5 m`, `5.0 deg`).
4. **Deterministic Lexicographic Ranking & Spatial NMS (`ranking.py`):** Ranks feasible poses strictly before infeasible poses, preferring:
   - zero boundary/leg/unknown violations (`0` unknown overlap first)
   - higher `buffered_clearance_m` and `nominal_clearance_m`
   - lower `slope_max_deg` and `roughness_max_m`
   - deterministic tie-break on `(round(x_m, 4), round(y_m, 4), round(theta_deg, 2))`
   Final Top-K selection applies spatial Non-Maximum Suppression enforcing minimum pairwise center distance `>= min_separation_m`.

---

## 2. Observed Apollo 17 Landing Optimization Telemetry

| Scenario (`standard_lander_4m`, `2.0 m` step, `30°` orient, `max_exact_checks=800`) | Outcome Status | Returned Poses | Runtime (ms) | Notes |
| --- | --- | --- | --- | --- |
| `strict_scientific` | `INSUFFICIENT_EVIDENCE` | `0` official (`0` exploratory) | `7,164.979` | Honest abstention: `G1=NOT_PASSED` (`EXP-C`), `height_m=null` |
| `exploratory_mapped_only` (Cold) | `LIMITED_SCREENING_ONLY` | `5` exploratory (`0` official) | `7,604.289` (`search 4,893.275`) | `63,504` generated -> `54,335` coarse survived -> `416 / 800` exact feasible (`384` edge `OUTSIDE_OBSERVED_REGION`) |
| `exploratory_mapped_only` (Cached) | `LIMITED_SCREENING_ONLY` | `5` exploratory | **`32.705`** (`232.5x`) | Zero AI re-execution (`ai_inference_reexecuted: false`) |
| `heavy_lander_8m` Exploratory | `LIMITED_SCREENING_ONLY` | `4` exploratory | `15,917.969` (`search 4,400.04`) | `48,408` survived (`7,164` clearance, `4,281` slope rejections); `244 / 800` exact feasible (`556` slope limit) |
| `micro_lander_2m` (`1.2 m` obstacle) | `UNSUPPORTED` | `0` | `11,952.027` | `1.2 m / 0.6 m/px = 2.00 px < 3.0 px` detection boundary |

**Rank-1 Exploratory Pose (`standard_lander_4m`, Apollo 17):**
- `candidate_id`: `cand_-4252109.00_612195.00_0.0` (`581.667 px, 515.0 px`, `20.1888971° N, 30.7750687° E`)
- Exact metrics: `nominal_clearance_m = 46.433 m` (to `orthomosaic_b0166`), `buffered_clearance_m = 45.4348 m`, `mapped_obstacle_intersection_m2 = 0.0`, `unknown_exposure_fraction = 0.0`, `observed_coverage_fraction = 1.0`, `slope_mean_deg = 5.9°`, `slope_max_deg = 6.961°`, `roughness_max_m = 0.102 m` (at `2.0 m/px` DEM only).

---

## 3. Mission Cache Key Invalidation

`build_landing_mission_cache_key` hashes `MISSION_ENGINE_VERSION ("06AB-v1")`, `evidence_digest`, `checkpoint_sha256`, `inference_profile`, `revision_id`, `hazard_version`, `profile.canonical_digest()`, `search` parameters, and `screening_mode`. Verified in tests: changing spacecraft dimensions or orientation/profile invalidates ONLY mission caches (`cache_hit=False`) while leaving Stage 02 detections untouched (`ai_inference_reexecuted=False`).
