# LUNARIS V3.1 — Apollo 17 Touchdown Simulation & Multi-Scenario Screening Report

**Region:** Apollo 17 Taurus-Littrow (`504 × 504 m`, `0.6 m/px` ortho, `2.0 m/px` DTM, `237` mapped boulders)  
**Active Detector:** `lunaris-v3-exp-c-yolo26s-seg` (`G1 = NOT_PASSED`, provisional fallback)  
**Evidence Limitation:** `individual_boulder_heights = null`, independent held-out terrain reference unavailable  

---

## 1. Strict Scientific Mode vs Exploratory Mapped-Only Mode

- **Strict Scientific Mode (`strict_scientific`, `standard_lander_4m`):**  
  Executes in **`0.863 ms`** (cached evidence) and cleanly **ABSTAINS** (`outcome_status = "INSUFFICIENT_EVIDENCE"`, `candidates = []`, `p_h = null`, `p_u = null`, `p_h_or_u = null`) because `G1 = NOT_PASSED` and `individual_boulder_heights` are `null`.
- **Exploratory Mapped-Only Mode (`exploratory_mapped_only`, `standard_lander_4m`, Two-Stage `1,000 -> 10,000` `PCG64`, `sigma_xy = 2.0 m`):**  
  Populates `exploratory_candidates` labeled strictly `"LIMITED_MAPPED_OBSTACLE_SCREENING_ONLY"`:
  - **Ranks 1–4 (Spatially Distinct Interior Finalists):** Observed **`P(H) = 0.0%`**, **`P(U) = 0.0%`**, **`P(H ∪ U) = 0.0%`** with **nonzero** `95% Wilson CI = [0.00%, 0.0384%]` (`"Neither mapped event observed under the assumed scenario"` — never claiming physical `0%` failure probability).
  - **Rank 5 (Boundary-Adjacent Finalist):** Suffered **`2,162 / 10,000`** simulated touchdowns stepping into unobserved border/unknown regions (`P(U) = 21.62%`), automatically demoted below Ranks 1–4 by Stage 06D risk-aware ranking.

---

## 2. Multi-Scenario Paired Comparison (`5` Scenarios, `N = 1,000` Shared Standard Normals)

| Scenario | Profile | Assumed $\sigma_{xy}$ | Outcome Status | Selected Pose `(x_m, y_m, theta_deg)` | Nominal Clearance | Median Sim Clearance | Min Sim Clearance | `P(H ∪ U)` | Runtime (ms) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `Std 4m (sigma=1m)` | `standard_lander_4m` | `1.0 m` | `LIMITED_SCREENING_ONLY` | `[-4252112, 612194, 150°]` | `45.4237 m` | `44.7963 m` | `41.8287 m` | `0.0` (`[0, 0.38%]` Wilson) | `2,208.705` |
| `Std 4m (sigma=2m)` | `standard_lander_4m` | `2.0 m` | `LIMITED_SCREENING_ONLY` | `[-4252112, 612194, 150°]` | `45.4237 m` | `44.1591 m` | `38.2020 m` | `0.0` (`[0, 0.38%]` Wilson) | `2,391.445` |
| `Std 4m (sigma=4m)` | `standard_lander_4m` | `4.0 m` | `LIMITED_SCREENING_ONLY` | `[-4252112, 612194, 150°]` | `45.4237 m` | `42.7439 m` | `30.9782 m` | `0.0` (`[0, 0.38%]` Wilson) | `2,411.906` |
| `Heavy 8m (sigma=4m)` | `heavy_lander_8m` | `4.0 m` | `LIMITED_SCREENING_ONLY` | `[-4252120, 612158, 150°]` | `60.4199 m` | `57.6493 m` | `47.6046 m` | `0.0` (`[0, 0.38%]` Wilson) | `2,261.027` |
| `Micro 2m (<3px)` | `micro_lander_2m` | `1.0 m` | **`UNSUPPORTED`** (`abstained`) | `null` | `null` | `null` | `null` | `null` (`comparable=false`) | `0.786` |

- Notice how increasing landing dispersion from `1.0 m -> 2.0 m -> 4.0 m` strictly shrinks tail (`min_m`) clearance from `41.8287 m -> 38.2020 m -> 30.9782 m` under identical standard normal draws, while `Micro 2m` cleanly refuses evaluation (`UNSUPPORTED`) because `1.2 m / 0.6 m/px = 2.00 px < 3.0 px`.
