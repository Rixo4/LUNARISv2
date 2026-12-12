# LUNARIS V3.1 — Guided Apollo 17 Scientific Demonstration Guide

**Entry Action:** Click **`Guided Tour (16 Steps)`** on `/` (launches `/workspace?demo=apollo17`) or click **`Tour`** in the top command bar.  
**Component:** `frontend/components/demo/GuidedDemoOverlay.tsx` & `guidedSteps` in `frontend/app/workspace/page.tsx`.

---

## 16-Step Verified Scientific Walkthrough

1. **LUNARIS V3.1 Objective & Honest Gates** — Frames G1/G2 gate transparency (`NOT_PASSED` fallback) in Discovery Mode.
2. **Locate Apollo 17 Taurus-Littrow on the Moon Sphere** — Positions offline CesiumJS spherical Moon (`IAU_2015:30100`, `R = 1,737,400 m`) at `20.19 deg N, 30.77 deg E`.
3. **Open Registered 0.6 m/px Regional Imagery** — Switches to 2D Regional Canvas (`lunaris-local-pyramid-v1`, `840x840 px`, true metric scale bar).
4. **Inspect Mapped Boulder Polygons** — Overlays mapped footprints sortable by Feret/circular diameter and raw confidence.
5. **Select an Individual Boulder Candidate** — Selects `orthomosaic_b0001` across 2D Canvas and Inspector.
6. **Audit Measurements & Missing Vertical Height** — Shows calibrated horizontal metrics alongside `Unavailable (solar geometry missing)` (`height_m = null`).
7. **Enable Hazard Classification Layer** — Activates crisp categorical nearest-neighbor `hazard_classification` raster overlay.
8. **Adjust Illustrative Hazard Thresholds** — Opens `Hazards` tab (`Conservative` / `Default` / `Permissive` presets; non-certified).
9. **Observe Fast Backend Cache Recalculation** — Shows synchronous cache-hit update (`Version hN`) with zero AI detector re-execution.
10. **Explain UNKNOWN & Unsupported Detectability** — Focuses `unknown_reason_mask`, proving `LOW_MAPPED_HAZARD = 0%` under G1 safeguard.
11. **Switch to DEM-Derived 3D Apollo 17 Terrain** — Launches native `2.0 m/px` WebGL terrain mesh with draped textures and adjustable visual exaggeration (`1x–5x`).
12. **Compare Illustrative Rover vs Lander Screening** — Demonstrates `Rover (0.5 m)` -> `UNSUPPORTED` at `0.60 m/px` GSD.
13. **Demonstrate Audited Human Verification** — Opens Review & Polygon Editor with `is_demonstration_only` explicitly checked.
14. **Restore Baseline Revision Cleanly** — Inspects `expected_parent_revision_id` lineage & non-destructive baseline restore (`rev_0000_ai_baseline`).
15. **Inspect 6-Domain Scientific Evidence Dashboard** — Shows SFD histogram bins, model registry (`EXP-C`), UNKNOWN breakdown, and `combined_accuracy_or_safety_pct = null`.
16. **Generate SHA-256 Verified Scientific Export** — Triggers `LUNARIS_ANALYSIS.zip` export packaging & checksum verification.
