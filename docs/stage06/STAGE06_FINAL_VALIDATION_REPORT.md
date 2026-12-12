# Stage 06F–06G Final Engineering & Scientific Validation Report

**Active Workspace:** `C:\FILES\LUNARIS`  
**Active Branch:** `feature/stage06-navigator`  
**Implementation Checkpoints:** Audit `a5dc27e` -> Stage 06F `513ee07` -> Stage 06G `891c9bb`

---

## 1. Full Python Regression Verification

Executed cleanly across all three test roots (`tests/`, `science/tests/`, `backend/tests/`) on `.venv-ml\Scripts\python.exe` after Stage 06F–06G implementation:

- **Command:** `.venv-ml\Scripts\python.exe -m pytest tests/ science/tests/ backend/tests/ -v --tb=short`
- **Collected:** **`220` tests**
- **Result:** **`219 passed, 1 skipped, 0 failed`** (`2115.03s` / `35m24s`; `1` existing fixture-dependent skip)
- **Stage 06FG Suite Highlights (`tests/test_stage06fg_reconstruct_mission.py` — `4` test methods):**
  - Audited `P(H ∪ U)` union probability vs `P(H | U)` conditional diagnostic and locked `1.0 m / 15°` candidate spacing provenance across API, simulation, and comparison contracts.
  - Verified `discover_advanced_capabilities` (`0 / 6` active on Apollo 17), `assess_height_aware_underbody_clearance` abstention (`HEIGHT_EVIDENCE_UNAVAILABLE`) on null heights + all 7 synthetic fixtures + immutable landing-foot 2D exclusion.
  - Verified `fuse_repeated_observations` across all 6 explicit association states while blocking blended mosaics, CRS mismatches, >2x GSD upsampling, and unverified registration.
  - Verified `detect_stereo_stack`, `assess_stereo_pair_eligibility` rejection of same-orbit NAC pairs, and `validate_stereo_dem_output` block of unverified RMSE.
  - Verified `build_residual_population_exposure_summary` preservation of `official_unresolved_exposure = null` alongside isolated experimental Poisson encounter metrics.
  - Verified FastAPI `/mission-capabilities`, `/mission-height-check`, `/scenarios/{id}/duplicate`, `/mission-overview`, `/mission-report`, `stale` flag transitions on human edit, and `LUNARIS_ANALYSIS/mission/*` ZIP export inside `checksums.sha256`.

---

## 2. Frontend Build, Static Checks & Live Chrome (`158`) Verification

- **Unit Tests (`npm test`):** `5` Vitest files, **`24 / 24 passed`** (`tests/stage06Navigator.test.tsx` + prior suites).
- **TypeScript (`npx tsc --noEmit`):** **`0` errors**.
- **ESLint (`npm run lint`):** **`0` warnings/errors**.
- **Production Next.js Build (`npm run build`):** `/` **`140 kB`**, `/workspace` **`210 kB`** (`348 kB` first-load JS).
- **OpenAPI Spec:** **`68` paths**, **`47` schemas** (`docs/stage04/openapi.json` & `docs/stage04/types.ts`).
- **Live Browser E2E (`frontend/tests/e2e_stage06fg_final.mjs` on Chrome `158.0.8127.108`):**
  - `advancedCapabilitiesMatrixShown`: `true` (`0 / 6` active displayed cleanly)
  - `heightEvidenceUnavailableShown`: `true`
  - `syntheticHeightLabeled`: `true`
  - `unionNotationVerified`: `true` (`P(H ∪ U)` rendered, zero `P(H|U)` confusion for union)
  - `scenarioCloned`: `true` (`Clone` via `POST /scenarios/{id}/duplicate`)
  - `sixPointFindingsAndReportGenerated`: `true` (*"Baseline B accepted 12835 centers with 5091 mapped footprint violations while LUNARIS Exact recorded 0 false acceptances"*)
  - `staleResultBannerAfterHumanEdit`: `true` (boulder review edit -> stale alert -> `rev_0000_ai_baseline` restored cleanly)
  - `missionZipExportReady`: `true` (`HTTP 200` bundle download)
  - `zeroExternalRequestsOffline`: `true`, `consoleErrors`: `0`, `failedHttpResponses`: `0`, `postTerminalJobPollCount`: `0`, `usedJSHeapMiB`: `36.5`, `simRuntimeMs`: `2187` ms warm cached (`94237.773 ms` cold two-stage MC run under `1.0 m / 15°`).

---

## 3. Honest Scientific Boundary

All formal gates **`G1–G7` remain `NOT_PASSED`** (`G0` is `PASSED` for data integrity only; `is_flight_certified = false`). No synthetic heights, stereo DEMs, single-acquisition illumination angles, or unresolved boulder coordinates were generated for Apollo 17.
