# LUNARIS V3.1 — Conditional Touchdown Simulation Architecture (`LUNARIS SIMULATION`)

**Stage:** `06D — LUNARIS SIMULATION`  
**Package:** `science/mission/simulation/` (`SIMULATION_ENGINE_VERSION = "06D-v1"`)  
**Upstream Baseline:** Stage 06A–06C Mission Engine (`487cb80`), Stage 06ABC Audit (`a99f46f`)  
**Engine Implementation Commit:** `31bff1e` (`feature/stage06-navigator`)  

---

## 1. Scientific Scope & Strict Gate Honesty

`LUNARIS SIMULATION` extends the deterministic footprint & pathfinding engine into a **conditional touchdown exposure engine**. Given an explicit user-assumed dispersion distribution `TouchdownDistributionSpec` `(mean_x_m, mean_y_m, sigma_x_m, sigma_y_m, rho_xy, orientation_sigma_deg)`, it evaluates realized spacecraft SE(2) touchdown footprints against:

- **Mapped Hazard Evidence (`H`):** Exact rotated spacecraft body, landing feet, and horizontal clearance buffer intersection with mapped obstacle polygons, plus realized DEM slope (`max_slope_deg`) and roughness (`max_roughness_m`) bounds.
- **Spatial Unknown Evidence (`U`):** Exact intersection with pairwise-disjoint `STRtree` spatial `UNKNOWN` rectangles or exits outside valid observed coverage (`outside_observed`).

**Locked Non-Claims (`is_flight_certified = False`):**
- Simulation evaluates mapped obstacle and unknown boundaries **only** under user-assumed landing error models.
- Zero empirical spacecraft guidance, navigation & control (GNC) dispersion telemetry is fabricated or implied.
- Under `screening_mode = "strict_scientific"`, whenever `G1=NOT_PASSED` or `individual_boulder_heights=null`, Stage 06D **abstains cleanly** (`INSUFFICIENT_EVIDENCE` / `UNSUPPORTED`, `candidates = []`) and preserves empty-candidate non-scoring (`p_h = null`, `p_u = null`, `p_h_or_u = null`).
- Under `screening_mode = "exploratory_mapped_only"`, candidates populate `exploratory_candidates` with explicit `LIMITED_MAPPED_OBSTACLE_SCREENING_ONLY` disclaimers.
- Neither conditional simulation nor exploratory screening re-runs Stage 02 YOLO26s-seg AI inference (`ai_inference_reexecuted = False`).

---

## 2. Module Map (`science/mission/simulation/`)

| Module | Responsibility |
| --- | --- |
| [`contracts.py`](../../science/mission/simulation/contracts.py) | Frozen dataclasses: `TouchdownDistributionSpec`, `SampleBatchMetadata`, `WilsonInterval`, `SobolScrambleVariability`, `ClearanceQuantiles`, `ExposureMetricsSummary`, `CandidateSimulationRecord`, `TouchdownSimulationResult` (`SIMULATION_ENGINE_VERSION = "06D-v1"`). |
| [`distributions.py`](../../science/mission/simulation/distributions.py) | `validate_covariance_matrix`, `covariance_cholesky_factor`, `transform_standard_normal_variates`, `compute_dispersion_contours` (`1-sigma`, `95% chi2=5.9915`, `3-sigma`). |
| [`sampling.py`](../../science/mission/simulation/sampling.py) | `generate_touchdown_samples`: seeded `numpy.PCG64` IID Monte Carlo (`1,000` / `10,000`) & power-of-two scrambled `scipy.stats.qmc.Sobol` (`1,024` / `8,192`) with independent scramble replicates. |
| [`geometry_evaluation.py`](../../science/mission/simulation/geometry_evaluation.py) | `evaluate_touchdown_batch_exact`: SE(2) exact Shapely body/foot/buffer collision, pairwise-disjoint `STRtree` `UNKNOWN` overlap, AABB fast prefilter verified bit-for-bit against `force_naive_exact=True`. |
| [`touchdown.py`](../../science/mission/simulation/touchdown.py) | `run_candidate_touchdown_samples`: full batch SE(2) evaluation + deterministic stratified UI sample picker (`max_rendered_samples <= 300`, prioritizing `BOTH`, `H_ONLY`, `U_ONLY`, then strided `NEITHER`). |
| [`intervals.py`](../../science/mission/simulation/intervals.py) | `compute_wilson_interval` (IID Monte Carlo only; strictly nonzero upper bound when `k=0`), `compute_sobol_scramble_variability` (Sobol replicate mean/std/min/max). |
| [`clearance.py`](../../science/mission/simulation/clearance.py) | `summarize_clearance_distribution`: `min_m`, `p05_m`, `median_m`, `p95_m`, `max_m`, `collision_frequency`, disclosing `0.0 m` contact-only semantics. |
| [`exposure.py`](../../science/mission/simulation/exposure.py) | `summarize_exposure_metrics`: mutually exclusive event counts + strict combinatorial identity guards + cause attribution + IID Wilson vs Sobol scramble intervals. |
| [`convergence.py`](../../science/mission/simulation/convergence.py) | `build_convergence_trace`: prefix convergence curves over `[64, 128, 250, 500, 1000, 1024, 2048, 4096, 5000, 8192, 10000, N]` without geometry recomputation. |
| [`ranking.py`](../../science/mission/simulation/ranking.py) | `rank_simulation_candidates`, `risk_rank_sort_key`, `compute_pareto_frontier_ids`. |
| [`sensitivity.py`](../../science/mission/simulation/sensitivity.py) | `run_touchdown_sensitivity_suite`: 6 parameter sweeps reusing identical `z_xy` / `z_theta` standard normal draws without re-running AI inference. |
| [`pipeline.py`](../../science/mission/simulation/pipeline.py) | `TouchdownSimulationEngine` & `build_simulation_cache_key`: two-stage `screening -> finalist` orchestrator, cancellation checks, and warm in-memory cache (`95,691.3x` Apollo 17 speedup). |

---

## 3. Two-Stage Orchestration Flow

```text
CandidateSearch (Stage 06A/06B) -> Spatially Distinct Finalist Poses
  ├── Gate Check: strict_scientific + !full_suitability_supported -> Abstain (candidates=[])
  ├── Stage 1 (Screening): Shared batch (seed, N_scr = 1000 MC or 1024 Sobol) across finalists
  ├── Stage 2 (Finalist): Independent seed (seed + 7919, N_fin = 10000 MC or 8192 Sobol) on finalists
  ├── Summary & Attribution: P(H), P(U), P(H ∪ U), Wilson / Scramble Variability, Quantiles, Contours
  ├── Risk-Aware Ranking + 5-Objective Pareto Frontier
  └── Optional Sensitivity Suite: Reuses shared finalist (z_xy, z_theta) across 6 assumption sweeps
```
