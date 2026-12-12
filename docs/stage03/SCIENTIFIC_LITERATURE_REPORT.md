# LUNARIS V3.1 — Stage 03F Scientific Literature & Provenance Report

## 1. Verified Planetary Science References

| ID | Study | DOI | Model Families & Physical Scope | Explicit Limitations & Transfer Rules |
| --- | --- | --- | --- | --- |
| `watkins_2019` | Watkins et al. (2019), *JGR: Planets*, 124(11) | `10.1029/2019JE005963` | Power-law / steepened crater-ejecta BSFDs on `<1 km`, `<200 Ma` craters using manual `0.5–2 m/px` NAC counts | Crater ejecta slopes do NOT transfer blindly to intercrater mare/regolith without local geological & completeness validation. |
| `bandfield_2011` | Bandfield et al. (2011), *JGR: Planets*, 116(E12) | `10.1029/2011JE003866` | Two-component nighttime thermal radiometer rock abundance (RA) at ~`120–240 m/px` Diviner scale | Measures sub-pixel thermal areal fraction ONLY; **never** usable as individual rock ground truth. |
| `wang_wu_2018` | Wang / Di / Wu et al. (2018), *JGR: Planets* | `10.1029/2017JE005496` | Exponential cumulative **fractional area** `F(>=D) = k * exp(-q*D)` combining Chang'e-3 descent (`0.02–0.17 m/px`) & NAC (`0.3–1.5 m/px`) | Cumulative fractional area `F(>=D)` is mathematically distinct from cumulative number density `N(>=D)`; gradient sensitivity depends on solar incidence. |
| `fragmentation_mechanics` | Shoemaker (1969), Melosh (1989), Bart & Melosh (2010) | `10.1016/j.icarus.2010.03.007` | Single-event brittle fragmentation (power-law) vs micrometeorite gardening steepening/truncation | Scale invariance fails as `D -> 0` (infinite area divergence for `b >= 2`); requires finite integration bounds. |

## 2. Provenance Guardrails
- `check_parameter_transfer_validity(...)` enforces `transfer_allowed_without_local_fit = False` for cross-region parameter imports.
- Apollo 17 Taurus-Littrow intercrater terrain (`orthomosaic.tif`) cannot inherit young crater-rim power-law exponents or Chang'e-3 descent parameters as calibrated truth.
