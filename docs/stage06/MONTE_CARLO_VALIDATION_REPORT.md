# LUNARIS V3.1 — Monte Carlo Validation Report (`PCG64`)

**Sampler Module:** [`science/mission/simulation/sampling.py`](../../science/mission/simulation/sampling.py)  
**Test Verification:** [`tests/test_stage06de_simulation_science.py`](../../tests/test_stage06de_simulation_science.py)  
**Latest Pytest Status (`task-4492`):** All Stage 06DE tests **PASSED** inside full suite (`215 passed, 1 skipped`, `0 failed`)  

---

## 1. Seeded IID Monte Carlo Specification

- **Generator:** `numpy.random.Generator(numpy.random.PCG64(seed))` generating `(N, 3)` float64 IID standard normal variates `(z_x, z_y, z_theta)`.
- **Canonical Budgets:** `MC_SCREENING_SAMPLES = 1,000`, `MC_FINALIST_SAMPLES = 10,000` (API cap `[16, 20,000]`).
- **Two-Stage Independence:** Stage 06D enforces an independent seed for Stage 2 finalist evaluation (`seed + 7919`) so Stage 1 screening variance cannot subtly bias Stage 2 finalist estimates.
- **Reproducibility Provenance:** `SampleBatchMetadata` records exact SHA-256 digests (`standard_normal_digest`, `sample_array_digest`) alongside `seed` and `generator="numpy.PCG64"`.

---

## 2. Analytical Verification Results (`test_stage06de_simulation_science.py`)

| Analytic Verification Fixture | Exact Analytical Value | Observed PCG64 Monte Carlo Result | Status |
| --- | --- | --- | --- |
| Zero-Error Deterministic Clear Center `(17, 15)` | $P(H) = 0.0, P(U) = 0.0$ | Exact `0.0` with nonzero 95% Wilson CI upper bound | **PASS** |
| Zero-Error Deterministic Wall Hit `(10.5, 15)` | $P(H) = 1.0$, `body_collision = N` | Exact `1.0` (`32/32` hits) | **PASS** |
| Zero-Error Deterministic Unknown Overlap `(23.5, 15)` | $P(U) = 1.0$ | Exact `1.0` (`32/32` hits) | **PASS** |
| 1D / 2D Half-Plane Gaussian Exceedance ($\sigma_x = 2.0\text{ m}$, $1\sigma$ margin) | $\Phi(-1.0) = 0.15865525$ | Matched within $3\sigma$ binomial bound (`N = 10,000`), `Wilson CI` brackets exact `0.15865525` | **PASS** |
| Fast NumPy AABB Prefilter vs Naive Exact Loop | Identical boolean vectors & continuous clearances | Bit-for-bit identical (`force_naive_exact=True` parity test) | **PASS** |
| Correlated / Non-PSD / Invalid Inputs (`rho = 0.85`, `rho = 1.2`) | Sample covariance matches target; invalid rejected | Verified within sampling tolerance; invalid `rho` raises `ValueError` | **PASS** |
| Seed Determinism & Cache Invalidation | Same seed = exact identical digest; new seed = new digest | Verified deterministic + cache-key sensitivity | **PASS** |

---

## 3. Apollo 17 Sampling Performance (`stage06de_perf_bench.json`)

- `N = 10,000` `PCG64` sample draw + Cholesky transform: **`1.989 ms`**.
- Full exact SE(2) evaluation batch (`N = 10,000`, Apollo 17 `237` boulders + `2,045` disjoint `UNKNOWN` boxes + DEM `contains_xy` checks): **`1,480.572 ms`** (**`6,754.1 checks/s`**).
