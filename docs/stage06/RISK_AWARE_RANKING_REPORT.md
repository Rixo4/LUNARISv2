# LUNARIS V3.1 — Risk-Aware Candidate Ranking & Pareto Frontier Report

**Modules:** [`science/mission/simulation/ranking.py`](../../science/mission/simulation/ranking.py) & [`science/mission/simulation/sensitivity.py`](../../science/mission/simulation/sensitivity.py)  

---

## 1. Lexicographic Tolerance-Quantized Ranking (`risk_rank_sort_key`)

To prevent tiny statistical Monte Carlo jitter from flipping scientifically equivalent finalist sites, `rank_simulation_candidates` quantizes exposure probabilities at `EXPOSURE_RANK_TOL = 1e-3` (`0.1%`) and clearances at `CLEARANCE_RANK_TOL_M = 0.05` (`5 cm`), ordering finalists deterministically:

1. Lowest quantized combined conditional exposure: `P(H or U)`
2. Lowest quantized mapped hazard exposure: `P(H)`
3. Highest quantized `median_m` unbuffered horizontal clearance (`-quantize(median_m, 0.05)`)
4. DEM terrain availability (`0` if `terrain_available` else `1`)
5. Lowest nominal `slope_max_deg`
6. Highest nominal `observed_coverage_fraction`
7. Deterministic tie-breaker: `candidate_id`

---

## 2. Five-Objective Pareto Frontier (`compute_pareto_frontier_ids`)

A finalist belongs to `pareto_frontier_ids` (`pareto_optimal = True`) iff no other candidate strictly dominates it across:
$$\min P(H \cup U), \quad \min P(U), \quad \max \text{median\_clearance\_m}, \quad \min \text{slope\_max\_deg}, \quad \max \text{observed\_coverage\_fraction}$$

Notice the operational behavior observed on **Apollo 17**: candidates Rank 1–4 achieve `P(H) = 0.0, P(U) = 0.0, P(H ∪ U) = 0.0` with high median clearances (`44.16 m` at Rank 1), while Rank 5 sits near the AOI margin where `2,162 / 10,000` simulated touchdowns exit valid coverage (`P(U) = 21.62%`). The risk-aware ranker preserves Ranks 1–4 cleanly above Rank 5 regardless of any raw unperturbed deterministic tie.

---

## 3. Shared-Draw Sensitivity Analysis (`run_touchdown_sensitivity_suite`)

Evaluates **6 explicit assumption variations** on the top-ranked candidate while reusing the exact `(z_xy, z_theta)` standard normal batch (variance reduction without Stage 02 AI rerun):
1. `baseline_assumed`: Nominal parameters
2. `tighter_sigma`: `0.5 * sigma_xy` (min `0.25 m`)
3. `wider_sigma`: `2.0 * sigma_xy` (max `25.0 m`)
4. `orientation_15deg`: `orientation_sigma_deg = 15.0`
5. `expanded_margin`: `horizontal_clearance_margin_m + 1.0 m`
6. `alt_obstacle_threshold`: Alternate `min_hazardous_obstacle_m` (`1.5 m` when baseline $\ge 2.0\text{ m}$, else `3.0 m`) rebuilt from cached `session` evidence (`0` AI inference reruns).
