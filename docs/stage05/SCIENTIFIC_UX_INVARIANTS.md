# LUNARIS V3.1 — Stage 05 Scientific UX Invariants (Non-Negotiable Rules)

1. **Provisional AI Status Disclosure:** Never hide or minimize `g1_detector_passed=false` or `g2_scientific_release_passed=false`. Fallback model `EXP-C` must display `"Provisional Research Mode (G1 Pending)"`.
2. **UNKNOWN ≠ Safe Terrain:** Unobserved regions, low-contrast/dark-obscured terrain (`visibility_proxy`), and sub-detectability-floor pixels (`< ~3.0 m` at `0.6 m/px` with 5 px cutoff) must visibly render as `UNKNOWN` with reason flags — NEVER interpolate or paint them green!
3. **Strict Confidence vs. Hazard Separation:** Label raw/calibrated AI confidence strictly as *"Boulder Detection Confidence"* and never relabel it as *"Safety Probability"* or *"Landing Risk Score"*.
4. **Null Heights Preserved Verbatim:** Never replace `height_m: null` with `0.0 m` or infer vertical height from DEM slope/diameter. Display *"Unavailable (acquisition solar geometry missing)"* when Apollo 17 heights are null.
5. **Verified Reproducibility vs. Ground Truth:** Label manual human review revisions (`rev_0001+`) clearly as *"Human Adjudicated Working Catalogue (Not Independent Ground Truth)"*.
6. **Population Model Honesty:** Clearly label Stage 03F outputs on Apollo 17 as *Descriptive / Experimental Poisson Screen* (`unresolved_population_official_estimate: null`), never hiding deterministic `HIGH_MAPPED_HAZARD` exclusions.
7. **Earth Datum Prohibition:** Never label coordinates as `WGS84`, `GPS`, or `EPSG:4326`; always display `IAU_2015:30100 (Planetocentric East [-180°, 180°), R=1,737.4 km)` when georeferenced.

