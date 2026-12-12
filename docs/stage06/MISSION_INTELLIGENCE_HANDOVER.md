# LUNARIS V3.1 — Stage 06 Mission & Landing Intelligence Handover

**Target Stage:** Stage 06 (`Advanced Landing & Mission Intelligence` — **Not Yet Started**)  
**Predecessor:** Stage 05 (`LUNARIS COMMAND` offline workstation engineering complete on `feature/stage05-command`)

---

## 1. Scientific & Engineering Baseline Available for Stage 06
- **Coordinate System (`IAU_2015:30100`):** Spherical Moon (`R = 1,737,400 m`, planetocentric latitude, east longitude `[-180, 180)`), local AEQD metric projection implemented in `science/geospatial/` and mirrored in `frontend/lib/lunar/coordinates.ts`.
- **Stage 03 Hazard & Clearance Outputs (`LunarisScienceEngine`):**
  - Registered `orthomosaic` (`0.60 m/px`, `840x840 px`), native `2.0 m/px` DEM & slope (`252x252 px`), valid coverage mask, obstacle clearance rasters (`clearance_m`), Minkowski expansion buffers, dynamic hazard classification, and pixel-level `unknown_reason_mask`.
- **Honest Scientific Constraints Stage 06 Must Preserve:**
  - `G1 = NOT_PASSED` (`EXP-C` active fallback checkpoint; `E01`/`E05` pending RTX 5070 GPU validation).
  - `height_m = null` on Apollo 17 (`SOLAR_GEOMETRY_UNAVAILABLE`). Do NOT invent boulder heights during Stage 06 touchdown simulations; model vertical clearance uncertainty explicitly via bounded sensitivity ranges or wait for Stage 02/photometry updates.
  - `UNKNOWN` terrain boundaries must propagate conservatively into landing footprint optimization & A* rover routing (`P(U)` unexplained terrain probability).

## 2. Planned Stage 06 Scope (`F01`–`F13`)
- Lander footprint pose search (`P1`–`P3`) respecting `clearance_m`, `slope_deg`, and `UNKNOWN` terrain coverage constraints.
- Monte Carlo / Sobol landing risk evaluation separating mapped boulder hazard probability `P(H)` from unexplained/epistemic uncertainty `P(U)`.
- A* / weighted terrain rover traverse planning using verified `0.6 m/px` hazard/clearance and `2.0 m/px` DEM slope cost layers.
- Multi-illumination / stereo ingestion extensions if acquired lunar datasets supply solar geometry backplanes.
