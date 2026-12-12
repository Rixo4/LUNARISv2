# Stage 06F — Advanced Scientific Capability Matrix (`LUNARIS RECONSTRUCT`)

**Implementation Scope:** `science/reconstruction/` (`contracts.py`, `capabilities.py`, `stereo/adapter.py`, `illumination/`) & `science/mission/advanced/` (`height_clearance.py`, `residual_exposure.py`)  
**API Surface:** `GET /v1/analyses/{analysis_id}/mission-capabilities` (`discover_advanced_capabilities`)  
**Apollo 17 Summary:** **`0 / 6` advanced reconstruction capabilities operational on the blended offline Apollo 17 dataset** (all implemented as deterministic, fail-closed contracts with synthetic validation only).

---

## Capability Status Matrix

| Capability ID | Display Name | Engineering Status | Apollo 17 Validation Status | Present Inputs | Missing Prerequisites | Synthetic Tests |
| --- | --- | --- | --- | --- | --- | --- |
| `shadow_photometry` | Solar Shadow Photometry | `IMPLEMENTED_STAGE03E` | `MISSING_REQUIRED_DATA` | DEM terrain & Stages `03D`/`03E` visibility geometry | Acquisition-specific solar incidence & azimuth backplanes (blended 6-strip NAC mosaic detected -> `SOLAR_GEOMETRY_UNAVAILABLE`) | Passed |
| `height_aware_clearance` | Height-Aware Underbody Clearance | `IMPLEMENTED_STAGE06F` | `MISSING_REQUIRED_DATA` | Conservative 2D horizontal exclusion geometry + 7 synthetic test fixtures | Validated individual boulder heights (`height_m != null`), `height_lower_m` / `height_upper_m` uncertainty bounds | Passed (7 fixtures) |
| `repeated_observation_registration` | Repeated Observation Registration | `IMPLEMENTED_STAGE06F` | `MISSING_REQUIRED_DATA` | Versioned `RepeatedObservationRecord` contract, cross-layer geospatial residual checker | >= 2 non-mosaic single-orbit LROC CDR/RDR source observations with tie-point residuals | Passed |
| `multi_illumination_fusion` | Visibility-Aware Multi-Illumination Fusion | `IMPLEMENTED_STAGE06F` | `MISSING_REQUIRED_DATA` | Visibility-aware 6-state association & conflict flagger | >= 2 independently processed source strips with per-strip detections and shadow masks | Passed |
| `stereo_reconstruction` | Calibrated Stereo DEM Reconstruction (ASP / ISIS) | `IMPLEMENTED_CAPABILITY_AND_CONTRACTS` | `UNSUPPORTED_PREREQUISITES` | `StereoPairInput`, `StereoDEMContract`, runtime host dependency probe (`detect_stereo_stack`) | NASA ASP `stereo`, USGS ISIS `ISISROOT`/`spiceinit`, SPICE kernels / `spiceypy`, isolated Linux worker, calibrated distinct-orbit stereo pair | Passed |
| `residual_population_estimation` | Residual Unresolved Population Exposure | `IMPLEMENTED_STAGE03F_06F` | `INSUFFICIENT_EVIDENCE` | Observed equivalent & Feret SFDs, descriptive experimental Poisson encounter helpers | Empirically established size-dependent detection completeness + co-located `<0.3 m/px` independent validation | Passed |

---

## Mandatory Scientific Safeguards

1. **No Synthetic Fabrication:** Neither `StereoDEMContract` nor `assess_height_aware_underbody_clearance` generates surrogate boulder heights, unresolved coordinates, or synthetic DEMs to simulate capability readiness on Apollo 17.
2. **Height Abstention (`HEIGHT_EVIDENCE_UNAVAILABLE`):** When `height_m` is `None` (as on all 237 Apollo 17 mapped candidates), `assess_height_aware_underbody_clearance` abstains (`status = "HEIGHT_EVIDENCE_UNAVAILABLE"`, `fallback_policy = "CONSERVATIVE_2D_EXCLUSION_RETAINED"`) and retains strict 2D horizontal exclusion. Even with synthetic heights, landing footpad polygons remain strictly excluded in 2D regardless of boulder height.
3. **Stereo Rejection Guardrails (`assess_stereo_pair_eligibility` & `validate_stereo_dem_output`):**
   - Rejects same-orbit / same-observation NAC Left/Right pairs (`SAME_OBSERVATION_NAC_PAIR_NOT_ELIGIBLE`).
   - Enforces `[5.0, 45.0]` deg convergence angle, `<= 25.0` deg illumination incidence difference, and `>= 0.15` overlap.
   - Blocks reporting `rmse_vs_reference_m` whenever `reference_comparison_performed = False`.
4. **Multi-Illumination Integrity (`fuse_repeated_observations`):**
   - Rejects blended mosaics (`is_blended_mosaic = True`), CRS mismatches, >2x GSD mismatches (`RESAMPLE_UP_LIMIT_EXCEEDED`), and unverified registration.
   - Preserves all 6 explicit association states (`matched`, `unique_supported_observation`, `missing_due_to_obscuration`, `genuine_disappearance_candidate`, `ambiguous_conflict`, `registration_insufficient`) without averaging detector confidences into probabilities or deleting occluded detections.
5. **Residual Exposure Isolation (`build_residual_population_exposure_summary`):**
   - Preserves `official_unresolved_exposure = null` unless `population_validation_status == "INDEPENDENTLY_VALIDATED"` and `completeness_established == True`.
   - Separates descriptive experimental Poisson encounter baselines (`baseline_observed_only`, `exploratory_conservative_sfd`) from authoritative hazard/touchdown decisions.
