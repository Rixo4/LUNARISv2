# LUNARIS V3.1 — Stage 03F Statistical Model Comparison Report

**Reference Fitting Subset:** `equivalent_diameter_m >= 3.00 m` (`N_fit = 175` over `253,706.748 m^2`, descriptive/exploratory only)

## 1. Candidate Family Comparison (Continuous MLE & Spatial CV)

| Distribution Family | Support Regime | MLE Parameters | `Log-Lik` | `AIC` (`ΔAIC`) | `BIC` | `KS Stat` (`p`, `B=120`) | Held-out Spatial LL |
| --- | --- | --- | --- | --- | --- | --- | --- |
| **`exponential`** | `right_unbounded_[3.00, inf)` | `lambda = 0.5422 m^-1` | `-282.1252` | **`566.2503` (`0.0`)** | **`569.4151`** | **`0.06297` (`0.281`)** | **`-1.62250`** |
| `weibull` | `right_unbounded_[3.00, inf)` | `k = 1.0265, scale = 1.9368 m` | `-282.1189` | `568.2378` (`1.9875`) | `574.5674` | `0.06476` (`0.0661`) | `-1.62594` |
| `truncated_power_law` | `data_dependent_bounded_upper_1.05x_maxD` | `b = 2.0302` | `-284.9365` | `573.8729` (`7.6226`) | `580.2025` | `0.08414` (`0.0496`) | `-1.63627` |
| `power_law` | `right_unbounded_[3.00, inf)` | `b = 2.3643` | `-290.6908` | `583.3816` (`17.1313`) | `586.5464` | `0.11417` (`0.0083`) | `-1.66691` |

*Support Comparability Note:* `truncated_power_law` uses a data-dependent bounded interval `[3.0, 14.138] m` whereas the other three families integrate over `[3.0, inf)`; AIC differences against right-unbounded models conflate tail shape with upper-tail truncation. Finite-simulation KS p-values use unbiased `(r + 1) / (B + 1)` across `B = 120` bootstrap replicates.

## 2. Selection Distinctions
- **Best In-Sample AIC / BIC / KS / Held-Out Spatial CV:** `exponential` (`ΔAIC = 0.0`, `KS p = 0.275`, `k_shape ≈ 1.026` in Weibull independently confirms near-exponential tail curvature).
- **Power-Law Rejection:** Unbounded power law is strongly disfavored in sample (`ΔAIC = 17.13`, `KS p = 0.0`) AND exhibits `b = 2.364 >= 2.0` (projected-area divergence as `D -> 0`).
- **Model Validated for Unresolved Populations (`[0.3, 3.0] m`):** **`None`** — good fit over `[3.0, 13.5] m` on incomplete `EXP-C` detections does **not** prove validity below `3.0 m`.
- **Log-Log OLS Caveat:** Unweighted cumulative log-log OLS is reported strictly as a secondary diagnostic due to correlated cumulative counts.
