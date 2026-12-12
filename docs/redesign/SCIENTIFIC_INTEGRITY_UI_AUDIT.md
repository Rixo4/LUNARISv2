# Scientific Integrity UI Audit

## Verified Scientific Invariants
1. **G1 / G2 Gate Honesty:** Top-level sidebar status, `/mission`, `/simulation`, `/settings`, and `PresentationShowcase` explicitly show Gate G1 as `Provisional` / `NOT_PASSED` and never display flight-certified or guaranteed-safe badges.
2. **Missing Height Abstention (`height_m = null`):** `/mission` (`3D Height Gate` KPI + `3D Underbody Height Clearance Gate` card), `/analysis`, and `PresentationShowcase` Scene 04 preserve `height_m = null` when acquisition-specific solar geometry is unavailable.
3. **Unknown vs Safe Separation:** `/hazards` and `/simulation` preserve `UNKNOWN` terrain and separate `P(H)` (mapped obstacle), `P(U)` (unknown / outside AOI), `P(H ∩ U)` (overlap), and `P(H ∪ U)` (combined exposure).
4. **Draft vs Computed Separation:** `/mission?tab=footprint` explicitly labels local SVG geometry previews as `DRAFT PREVIEW (LOCAL SVG)` until backed by a `COMPUTED SE(2) RESULT`.
5. **No Fabricated Interpolation:** `/simulation?tab=sensitivity` and `/mission?tab=rover` render strictly discrete evaluated candidate bars and actual `segment_checks` slope points.
6. **Checksum Honesty:** `/reports` distinguishes server-reported `SHA-256` from local browser non-recomputation.
