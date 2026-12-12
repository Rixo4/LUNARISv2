# LUNARIS V3.1 — Stage 05 Acceptance Criteria

Stage 05 will only be marked complete when ALL criteria below pass cleanly in an automated/live browser check against the Stage 04F backend:
1. Opens Apollo 17 offline demonstration (`scripts/start_offline_demo.ps1`) cleanly with **zero external internet dependencies**.
2. Displays non-dismissible `G1: NOT_PASSED (EXP-C Fallback)` and `G2: NOT_PASSED` provenance banners everywhere scientific metrics appear.
3. Renders all available visualization layers, honors `UNKNOWN` & `NODATA` transparency cleanly, and disables 3D lunar globe mode automatically on Tier B `image_local` uploads.
4. Click-to-inspect returns exact `/layers/{id}/inspect` measurements (`IAU_2015:30100` lon/lat + projected metric coordinates + reason flags + `height_m: null`).
5. Dynamic hazard recalculation sliders update the map interactively via `/hazards/recalculate` in `< 250 ms` warm without losing active zoom/pan state.
6. Human verification submission updates boulder catalogue & revision lineage cleanly, handling `409 Conflict` gracefully.
7. Export bundle generation & download produces verified `LUNARIS_ANALYSIS.zip` cleanly.
8. TypeScript compiles (`tsc --noEmit`) with strict checks against `docs/stage04/types.ts` with zero `any` bypasses on scientific DTOs.
