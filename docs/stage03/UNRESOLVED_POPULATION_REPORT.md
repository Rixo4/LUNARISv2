# LUNARIS V3.1 — Stage 03F Conditional Unresolved Population & Abundance Report

## 1. Status on Apollo 17 (`[0.3, 3.0] m` Interval)
- **Schema Top-Level Output (`validation_status`):** **`DESCRIPTIVE_ONLY`** (`estimated_unresolved_density_per_m2: null`, `estimated_unresolved_abundance: null`).
- **Reason for Abstaining in Official Output:** Empirical detection completeness for `EXP-C` + `regional_scan` is **`COMPLETENESS_UNESTABLISHED`**, Stage 02 **G1** is unpassed, and zero local `< 2 m` / `1-3 px` ground-truth observations exist.

## 2. Exploratory Cross-Model Extrapolation Sensitivity (`[0.3, 3.0] m`, Unvalidated)
For transparency across model specifications over `[0.3, 3.0] m` (`10x` below `d_min_fit = 3.0 m`), conditional unvalidated scenarios vary by **~73x**:

| Model Family | Hypothetical Total Density (`/m^2`) | Hypothetical Projected Area `F_sum` (%) | Poisson Surface Occupation (%) | Caveat |
| --- | --- | --- | --- | --- |
| `exponential` (AIC-best on `>=3 m`) | `0.002292` | `0.4179%` | `0.4170%` | Represents apparent total extrapolation ONLY (not verified incremental unseen). |
| `weibull` | `0.002163` | `0.4045%` | — | Near-exponential behavior. |
| `truncated_power_law` | `0.076546` | `2.4664%` | — | Finite bounded upper tail. |
| `power_law` | `0.158899` | `4.1568%` | — | Diverges if pushed toward `D -> 0` (`b = 2.364 >= 2.0`). |

## 3. Double-Counting, Synthetic Coordinates & Physical Bounds
- **Mapped boulders already inside `[0.3, 3.0] m`:** `62` mapped detections (`306.71 m^2`, `0.1209%`). Because completeness is unknown, incremental unseen density is strictly `null`.
- **Individual Unresolved Coordinates:** Strictly **`fabricated_individual_coordinates = false`**; zero synthetic locations generated.
- **Physical Consistency Guard:** Models predicting summed projected area `> 100%` are rejected cleanly without clipping.
