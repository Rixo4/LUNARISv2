# LUNARIS V3.1 — Stage 03F Population Model Architecture (`LUNARIS HORIZON`)

## 1. Overview
`science/population/` implements statistical boulder size-frequency analysis, completeness integration, candidate distribution fitting, abundance conservation, block-bootstrap uncertainty, conditional Stage 06 encounter interfacing, and Stage 03C/03D safety-preserving integration.

## 2. Module Map
- [literature.py](file:///C:/FILES/LUNARIS/science/population/literature.py): Verified planetary SFD literature registry (`Watkins2019`, `Bandfield2011`, `Wang/Wu2018`, `Bart&Melosh2010/Shoemaker1969`) and cross-region transfer guards.
- [catalogue.py](file:///C:/FILES/LUNARIS/science/population/catalogue.py): Immutable Stage 03 boulder loader strictly separating `equivalent_diameter_m` and `feret_max_m`, enforcing positive physical sizes and valid surveyed-area normalization.
- [size_frequency.py](file:///C:/FILES/LUNARIS/science/population/size_frequency.py): Non-parametric descriptive SFDs, logarithmic bin histograms, cumulative number density `N(>=D)`, and cumulative mapped fractional area.
- [completeness.py](file:///C:/FILES/LUNARIS/science/population/completeness.py): Integrates Stage 02 `DetectabilityRegistry`, G1 validation status, visibility proxy, and the 5-category detection taxonomy without fabricating missing curves.
- [distributions.py](file:///C:/FILES/LUNARIS/science/population/distributions.py): Parameterized Power-Law, Exponential, Truncated Power-Law, and Weibull models explicitly decoupling cumulative number density from fractional projected area.
- [fitting.py](file:///C:/FILES/LUNARIS/science/population/fitting.py): Continuous MLE, bounded/truncated MLE, completeness-weighted MLE, parametric KS Monte Carlo GOF, lower-cutoff sensitivity sweeps, and diagnostic OLS warnings.
- [model_selection.py](file:///C:/FILES/LUNARIS/science/population/model_selection.py): AIC/AICc/BIC, KS, leave-one-spatial-block-out CV, and separation of in-sample fit vs conditional extrapolation vs unresolved validity.
- [spatial_strata.py](file:///C:/FILES/LUNARIS/science/population/spatial_strata.py): Coarse `3x3` spatial heterogeneity, dispersion index `I`, Clark-Evans nearest-neighbor `R`, slope stratification, and `REGION_LEVEL_ONLY` safeguards.
- [extrapolation.py](file:///C:/FILES/LUNARIS/science/population/extrapolation.py): Bounded `[d_low_m, d_high_m]` conditional scenario calculator preventing double-counting and strictly prohibiting coordinate fabrication.
- [abundance.py](file:///C:/FILES/LUNARIS/science/population/abundance.py): Projected circular area integration and Poisson overlap fraction rejecting unphysical `>100%` blowups without silent clipping.
- [uncertainty.py](file:///C:/FILES/LUNARIS/science/population/uncertainty.py): Seeded spatial block bootstrap, deterministic `+/- 0.5 px + reg` perturbations, cutoff/model spans, and quantified vs unquantified uncertainty ledger.
- [encounter.py](file:///C:/FILES/LUNARIS/science/population/encounter.py): Numerically stable (`-expm1(-mu)`) homogeneous Poisson encounter interface with Minkowski obstacle-radius intersection and CSR violation guards.
- [validation.py](file:///C:/FILES/LUNARIS/science/population/validation.py): External reference provenance audit + analytical synthetic population recovery verification.
- [schema.py](file:///C:/FILES/LUNARIS/science/population/schema.py): Versioned `3.1.0-stage03f` output record with explicit `validation_status` enum.
- [pipeline.py](file:///C:/FILES/LUNARIS/science/population/pipeline.py): End-to-end orchestrator + Stage 03C ([science/hazards/pipeline.py](file:///C:/FILES/LUNARIS/science/hazards/pipeline.py)) & Stage 03D ([science/uncertainty/pipeline.py](file:///C:/FILES/LUNARIS/science/uncertainty/pipeline.py)) integration.
