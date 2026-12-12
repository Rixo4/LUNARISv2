# Stage 06G — Apollo 17 Final End-to-End Mission Demonstration

**Dataset:** `ds_apollo17_demo` (`504 x 504 m`, Orthomosaic `840 x 840 px @ 0.6 m/px`, DEM `252 x 252 px @ 2.0 m/px`, `IAU_2015:30100`)  
**Analysis:** `an_7eb731671804` (`regional_scan`, `EXP-C` provisional fallback, `237` mapped boulder candidates)  
**Verified Browser Runtime:** Google Chrome `158.0.8127.108` (`http://127.0.0.1:3000` + `http://127.0.0.1:8000` offline demo, `zeroExternalRequestsOffline = true`)

---

## Observed End-to-End Mission Behavior on Apollo 17

1. **Vectorized SE(2) Candidate Search & Exact Footprint Optimization (Locked Starter Config):**
   - `build_candidate_search_config` operates on `position_step_m = 1.0`, `orientation_step_deg = 15.0` across `254,016` coarse grid centers (`254,016 * 24` orientations) via NumPy vectorized pre-filtering prior to exact Shapely SE(2) evaluation (`is_exhaustive_global_optimum = false`).
   - Strict policy (`require_zero_unknown = true`) continues to abstain (`INSUFFICIENT_EVIDENCE` / `NO_COMPATIBLE_POSE`) wherever scene-wide detectability/height/solar prerequisites remain unestablished, while exploratory screening explicitly isolates valid poses with `is_flight_certified = false`.
2. **Conservative Rover Traversal (`Stage 06C`):**
   - Circumscribed half-diagonal vehicle envelope inflation prevents width-only corner clipping across A* cells, continuous Shapely segment checking, and slope/clearance constraints.
   - Deliberate routing across unknown terrain triggers explicit blocked / unknown abstention.
3. **Touchdown Dispersion Simulation (`Stage 06D` & Audit Fixes):**
   - Corrected exposure metrics cleanly separate `P(H)` (mapped hazard), `P(U)` (unknown), `P(H ∪ U)` (either hazard or unknown — union probability displayed identically in API, charts, UI, and exports), `P(H ∩ U)`, and optional conditional `P(H | U)`.
   - Live browser run triggered `SIMULATE_TOUCHDOWN` (`job_3b705e20d76e4b`) under `1.0 m / 15°` defaults (`94.24 s` uncached cold run; `2.19 s` warm cached reload in verification).
   - 2D Regional Canvas renders `1-sigma`, `95%`, and `3-sigma` contours alongside `300`-point touchdown sample inspection; 3D DEM WebGL projects the `95%` dispersion ellipse cleanly onto the `126 x 126` lunar terrain mesh.
4. **Scenario Registry & Fair Paired Comparison (`Stage 06E` + Clone Workflow):**
   - Cloned immutable mission scenario via `POST /api/v1/scenarios/{id}/duplicate`, verified shared random draws (`PCG64`) across `Baseline A` (fixed thresholds), `Baseline B` (center-point), and `LUNARIS Exact` (full SE(2) footprint + unknown partition).
   - Live UI **6-Point Findings** banner displayed: *"Baseline B accepted 12835 centers with 5091 mapped footprint violations while LUNARIS Exact recorded 0 false acceptances."*
5. **Advanced Reconstruction Capability Check (`Stage 06F`):**
   - Live `AdvancedCapabilitiesCard` reported **`0 / 6` active on Apollo 17**, displaying **`HEIGHT_EVIDENCE_UNAVAILABLE`** (`height_m = null`, conservative 2D exclusion retained), **`SOLAR_GEOMETRY_UNAVAILABLE`**, and **`UNSUPPORTED_PREREQUISITES`** for ASP/ISIS stereo without fabrication.
6. **Staleness & Revision Restoration (`Stage 06G`):**
   - Editing/reviewing a boulder candidate in the workspace incremented `revision_id` and flagged cached mission outputs as **`stale = true`**, rendering the **Stale Result Banner** in `MissionNavigatorPanel`.
   - Restoring `rev_0000_ai_baseline` cleanly returned the demonstration dataset to baseline integrity (`MissionReport` + `LUNARIS_ANALYSIS.zip` export with `mission/*` artifacts verified HTTP `200`).
7. **Live Browser Telemetry (`e2e_stage06fg_final.mjs`):**
   - `usedJSHeapMiB`: `36.5` MiB
   - `postTerminalJobPollCount`: `0`
   - `consoleErrors`: `0`, `failedHttpResponses`: `0`, `zeroExternalRequestsOffline`: `true`
