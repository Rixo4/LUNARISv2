# LUNARIS V3.1 — Statistical Uncertainty, Intervals & Scope Limitations Report

**Modules:** [`science/mission/simulation/intervals.py`](../../science/mission/simulation/intervals.py) & [`science/mission/simulation/convergence.py`](../../science/mission/simulation/convergence.py)  

---

## 1. Two Distinct Interval Regimes

Stage 06D enforces statistical discipline by separating **IID finite-sample variance** from **quasi-Monte Carlo discrepancy variability**:

| Regime | When Applied | Formula / Method | Explicitly Excluded Error Sources |
| --- | --- | --- | --- |
| **95% Wilson Score Binomial Interval** (`WilsonInterval`) | `sampling_method == "monte_carlo"` (`PCG64` IID) | Exact Wilson score interval at `confidence_level = 0.95` ($z \approx 1.95996$). | Detector missed boulders (`G1 = NOT_PASSED`), DEM interpolation error, `height_m = null`, unmodeled GNC dispersion. |
| **Scrambled Sobol Replicate Variability** (`SobolScrambleVariability`) | `sampling_method == "sobol"` | `mean_estimate`, sample `std_dev` (`ddof=1`), `min_estimate`, `max_estimate` across independent scrambles (`seed + r * 1009`). | IID Wilson intervals are explicitly omitted (`intervals_applicable = False`, `intervals = None`). |
| **Paired Sample Difference Interval** (`paired_evaluation.py`) | Stage 06E paired `(Method A - Method B)` on shared draws | Normal-approximation CI on samplewise differences $d_i = I_{A,i} - I_{B,i}$ plus McNemar discordant counts (`a_only_discordant`, `b_only_discordant`). | True un-paired deployment variance or independent physical ground-truth accuracy. |

---

## 2. Zero-Event Non-Zero Upper Bound Principle

When `event_count == 0`, a naive Wald interval ($\hat{p} \pm z\sqrt{\hat{p}(1-\hat{p})/N}$) collapses to `[0.0, 0.0]`, falsely implying mathematical impossibility. `compute_wilson_interval(0, N)` instead preserves a strictly positive upper bound:
- At $N = 1{,}000$, $k = 0$: `95% Wilson CI = [0.000000, 0.00382676]` (`0.3827%` upper bound).
- At $N = 10{,}000$, $k = 0$: lower than $1{,}000$-sample upper bound (`[0.00%, 0.0384%]` on Rank 1–4 Apollo 17 runs).
- At $N = 32$, $k = 0$: verified strictly `> 0.0` in `test_task28_analytic_fixtures_zero_error_halfplane_and_fast_parity`.

Every `WilsonInterval` includes the mandatory scope string:  
`"Quantifies IID Monte Carlo finite-sample variance ONLY; does NOT include detector recall, DEM, or dispersion errors."`

---

## 3. Empirical Convergence Traces

`build_convergence_trace` slices a completed finalist array at prefixes `[64, 128, 250, 500, 1000, 1024, 2048, 4096, 5000, 8192, 10000, N]` without re-evaluating any Shapely geometry, surfacing `p_h`, `p_u`, `p_h_or_u`, and shrinking `ci_width` (`monte_carlo` only) for interactive Recharts inspection in [`SimulationPanel.tsx`](../../frontend/components/mission/SimulationPanel.tsx).
