# LUNARIS V3.1 — Fair Paired Baseline Comparison Report

**Modules:** [`science/mission/comparison/baselines.py`](../../science/mission/comparison/baselines.py) & [`science/mission/comparison/paired_evaluation.py`](../../science/mission/comparison/paired_evaluation.py)  
**Benchmark Data:** Apollo 17 (`stage06de_perf_bench.json`, `standard_lander_4m`, `4.0 m` search step, `15,876` observed domain centers, `N = 1,000` shared `PCG64` samples, seed `42`)  

---

## 1. Fair Comparison Invariants

To eliminate the domain-mismatch bias audited in Task 00, `run_fair_paired_baseline_comparison`:
1. Evaluates **Baseline A (Fixed-Threshold Raster Grid)**, **Baseline B (Centre-Point Only)**, and **LUNARIS Exact SE(2) Footprint** on the **exact same `domain_coords`** (`15,876` observed centers at `4.0 m` step) and explicit `positions_examined` vs `poses_examined` denominators.
2. Evaluates the top selected pose of each method against the **exact same shared `(dx_m, dy_m, dtheta_deg)` batch**.
3. Sets `independent_false_low_hazard_rate = None` whenever independent held-out ground-truth labels are unavailable (`independent_reference_note = "UNAVAILABLE: Demo/self-evaluated terrain lacks independent held-out reference labels; cannot measure true false-low-hazard rate."`).

---

## 2. Observed Apollo 17 Paired Results (`standard_lander_4m`, `N = 1,000`)

| Selection Method | Domain (`positions_examined` / `poses`) | Nominal Accepted | Mapped False Acceptances | `P(H)` | `P(U)` | `P(H ∪ U)` | Paired `delta_p_h_or_u` (vs Baseline) |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **Baseline A (Fixed-Threshold)** | `15,876` / `15,876` | `0` (**`ABSTAINED`**) | `0` | `null` | `null` | `null` | `comparable = false` (`METHOD_ABSTAINED_NO_CANDIDATES`) |
| **Baseline B (Centre-Point)** | `15,876` / `15,876` | `13,553` | **`2,756`** (incl. `609` slope violations) | `0.000` | **`0.798`** (`798/1000` `U` hits) | **`0.798`** | Reference for Baseline B diff |
| **LUNARIS Exact SE(2)** | `67` unique / `800` poses (`13,560` coarse survivors) | `5` distinct finalists | **`0`** (exact SE(2) guarantee vs mapped) | **`0.000`** | **`0.000`** (`[0.00%, 0.38%]` 95% Wilson CI) | **`0.000`** | **`-0.7980`** (`95% CI [-0.8229, -0.7731]`, `798` B-only discordant) |

---

## 3. Methodological Significance

1. **Non-Reward for Abstention:** Baseline A rejected every single raster cell in the strictly propagated hazard map (100% mapped non-LOW coverage under `G1 = NOT_PASSED` uncertainty). Scoring its abstention as `0%` exposure would artificially tie it with LUNARIS Exact; Stage 06E explicitly records `comparable = false` instead.
2. **Centre-Point Edge Illusion Exposed:** Baseline B selected an edge-adjacent pixel that passed a naive single-point check (`nominal_clearance_m` ignored envelope overhang), resulting in **`2,756` mapped false acceptances** domain-wide and **`79.8%` conditional `P(U)` unknown/out-of-bounds exposure** (`798` discordant samples where Baseline B failed while LUNARIS Exact suffered `0` events).
3. **Clearance Distribution of LUNARIS Rank 1:** `min = 38.202 m`, `p05 = 41.4692 m`, `median = 44.1591 m`, `p95 = 45.8964 m`, `max = 46.7658 m` (runtime `1,611.898 ms`).
