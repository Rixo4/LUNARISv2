# LUNARIS V3.1 — Scrambled Sobol Quasi-Monte Carlo Validation Report

**Sampler:** `scipy.stats.qmc.Sobol(d=3, scramble=True, seed=...)` mapped via `scipy.stats.norm.ppf(clip(u, 1e-12, 1-1e-12))`  
**Module:** [`science/mission/simulation/sampling.py`](../../science/mission/simulation/sampling.py)  

---

## 1. Mathematical & Statistical Guardrails

1. **Strict Power-of-Two Sample Budget Enforcement:**  
   Scrambled Sobol net uniformity properties require $N = 2^m$. `TouchdownDistributionSpec` and `generate_touchdown_samples` strictly reject any non-power-of-two $N$ with `ValueError` (HTTP `400` in API, verified by `test_stage06de_mission_api.py`).
   - Canonical Stage 1 screening budget: **`SOBOL_SCREENING_SAMPLES = 1,024`** ($2^{10}$)
   - Canonical Stage 2 finalist budget: **`SOBOL_FINALIST_SAMPLES = 8,192`** ($2^{13}$)
2. **Prohibition on Naive IID Binomial Confidence Intervals:**  
   Quasi-Monte Carlo points exhibit negative correlation by construction (low discrepancy), violating the IID assumption behind binomial Wilson intervals. Therefore, whenever `sampling_method == "sobol"`, `summarize_exposure_metrics` explicitly sets:
   - `intervals_applicable = False`
   - `intervals = None`
   - Computes **`sobol_variability`** instead across **`sobol_scramble_replicates`** (default `4` independent scrambled replicates with seeds `seed + rep_idx * 1009`), reporting `replicate_count`, `mean_estimate`, `std_dev`, `min_estimate`, and `max_estimate`.

---

## 2. Empirical & Apollo 17 Verification Results

- **Analytic Half-Plane Benchmark (`test_task28_analytic_fixtures_zero_error_halfplane_and_fast_parity`):**  
  Sobol $N = 2,048$ matched analytical $\Phi(-1.0) = 0.15865525$ cleanly, with `intervals_applicable = False` (`intervals = None`) and populated `sobol_variability` (`std_dev >= 0`).
- **Apollo 17 Exploratory `standard_lander_4m` Two-Stage Sobol (`N = 1,024 -> 8,192`, `4` scrambles, `stage06de_perf_bench.json`):**
  - Sampling time (`8,192 × 4` replicates): **`10.357 ms`**.
  - End-to-end two-stage Sobol simulation runtime: **`32,783.345 ms`**.
- **Live Chrome UI Verification (`e2e_stage06de_simulation.mjs`, `exit 0`):**  
  Verified Sobol (`1024 -> 8192`) executes via `/v1/analyses/{aid}/simulations`, renders `"IID Wilson intervals omitted for quasi-Monte Carlo Sobol points"`, and displays scramble variability cleanly (`55,337 ms` E2E round-trip).
