# LUNARIS V3.1 — Stage 03F Uncertainty & Conditional Encounter Report

## 1. Spatial Block Bootstrap & Sensitivity (`seed = 42`, `B = 100`)
- **Coarse Spatial Analysis (`3x3` blocks across `253,706.748 m^2`):**
  - Block counts: `[22, 28, 17, 41, 24, 32, 25, 25, 23]`
  - Dispersion index `I = var / mean = 1.7848` (`CSR chi2 p = 0.0748`), Clark-Evans nearest-neighbor `R = 1.0177` -> `CONSISTENT_WITH_CSR`, spatial support retained strictly at **`REGION_LEVEL_ONLY`** (average `26.3` detections/block; never fitted per 1 m hazard cell).
- **Exponential Conditional Model Intervals (`p05 – p95`, model-conditional ONLY):**
  - Conditional density `[0.3, 3.0] m`: `[0.001786, 0.003389] / m^2`
  - Conditional projected area `[0.3, 3.0] m`: `[0.325%, 0.580%]`
  - **`empirically_validated_predictive_interval`:** **`null`**
- **Uncertainty Ledger:**
  - *Quantified:* Coarse spatial block resampling variance, deterministic `+/- 0.5 px + reg` measurement shifts, lower cutoff sensitivity (`3.0 – 4.2 m`), cross-family extrapolation spread (~`0.002 – 0.159 / m^2`).
  - *Unquantified:* Completeness curve below `3–5 px`, potential FP contamination rate, shadow/low-contrast occlusion (`5.752%` + `0.015%`), possible sub-resolution slope break, and missing boulder heights (`height_m = null`).

## 2. Hypothetical Conditional Poisson Encounter Interface (Stage 06 Prep)
Evaluated strictly as **`HYPOTHETICAL_POISSON_ASSUMPTION_ONLY`** (`is_certified_landing_failure_probability = false`, `combined_with_visible_hazards = false`) using `1 - exp(-mu)`:
- Illustrative small rover (`1.5 x 2.0 m` center-only `A_eff = 3.00 m^2`, `r_buf = 0.00 m`, `rho = 0.002292 / m^2`): `mu = 0.006876`, `P(>=1) = 0.006852` (`0.685%`).
- Same rover intersecting circular boulder `D_obs = 0.50 m` (`r_obs = 0.25 m`, `clearance = 0.00 m`, `total_radial_buffer = 0.25 m`, `A_eff = 4.9463 m^2`): `mu = 0.011337`, `P(>=1) = 0.011273` (`1.127%`).
- Same rover with `D_obs = 0.50 m` (`r_obs = 0.25 m`) + `0.25 m` spacecraft clearance (`total_radial_buffer = 0.50 m`, `A_eff = 7.2854 m^2`): `mu = 0.016698`, `P(>=1) = 0.016559` (`1.656%`).
- Circular `4 m` lander pad (`R_pad = 2.0 m`) intersecting `D_obs = 0.50 m` (`r_obs = 0.25 m`, `total_radial_buffer = 0.25 m`, `A_eff = 15.9043 m^2`): `mu = 0.036452`, `P(>=1) = 0.035796` (`3.580%`).
