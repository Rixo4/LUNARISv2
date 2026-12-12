# LUNARIS V3.1 — Frontend Visual Audit & Defect Resolution (Stage 05G)

**Inspected Views:** Entry Page (`/`), Main Workspace (`1440x900`), Discovery Globe, 2D Regional Canvas, DEM-Derived 3D Terrain (`orthomosaic` & `terrain_slope` textures), Boulder Inspector, Dynamic Hazard Controls, Scientific Intelligence Dashboard, Model Evidence, Uncertainty Registry, Upload Modal, Processing Job Stream, Interactive Polygon Editor, Revision Timeline, Scientific Export Bundles, Command Palette (`Ctrl+K`), Presentation Mode, Light Theme (`19_light_theme.png`), Compact Laptop (`1366x768`).  
**Screenshot Evidence:** `20` full-resolution PNGs inspected visually in `C:\Users\shrih\.gemini\antigravity\brain\d82a0582-9175-4bb4-bfd5-a7e7f25517b1\scratch\stage05g_screenshots\`.

---

## Genuine Defects Found & Fixed

1. **Defect #1 — Presentation Mode Top-Left Overlap (`18_presentation_mode.png`):**
   - **Finding:** When the Left Drawer was collapsed (`Presentation Mode`), the `"Expand left panel"` button rendered at `left-3 top-14` overlapped slightly with the floating `"DISCOVERY MODE • IAU_2015:30100 Spherical Moon ..."` overlay banner in the viewport top-left.
   - **Fix (`frontend/app/workspace/page.tsx`):** Repositioned the collapsed drawer expand button cleanly to `left-3 top-3` above the floating mode badge. Verified zero overlap in regenerated `18_presentation_mode.png`.

2. **Defect #2 — Background `GENERATE_EXPORT` Job Left `analyses.execution_state = "RUNNING"`:**
   - **Finding:** Non-primary worker jobs (`GENERATE_EXPORT`, `APPLY_REVIEW_REVISION`, `RESTORE_REVISION`, `RECALCULATE_HAZARDS`) unconditionally set `analyses.execution_state = "RUNNING"`, and `_run_export_job` did not restore the completed analysis state upon completion—disabling `"3D Terrain"` and `/terrain/metadata` after exports.
   - **Fix (`backend/workers/tasks.py`):** Preserved `prior_execution_state` across non-primary jobs while still tracking `latest_job_id` cleanly. Verified `"3D Terrain"` stays enabled post-export in both Chrome and Microsoft Edge.

3. **Defect #3 — Post-Terminal Job Events Polling & Cross-Browser Burst HTTP 429:**
   - **Finding:** `useJobEventsQuery` continued polling `refetchInterval: 900` unconditionally after a job hit `"COMPLETED"`, and sequential multi-pass runs from `127.0.0.1` exceeded the default `300 req/min` threshold (`429 Too Many Requests` on subsequent Microsoft Edge checks).
   - **Fix (`frontend/hooks/useLunarisQueries.ts`, `frontend/app/workspace/page.tsx`, `scripts/start_offline_demo.ps1`):** Disabled `useJobEventsQuery` polling (`refetchInterval: false`) when `jobStatus` reaches `"COMPLETED" | "SUCCEEDED" | "FAILED" | "CANCELLED"` (verified `postTerminalJobPollCount === 0` over 4.5s post-export), and set `LUNARIS_RATE_LIMIT_REQUESTS_PER_MIN=1200` strictly for `start_offline_demo.ps1` while preserving `300 req/min` in `backend/core/config.py`.

4. **Defect #4 — Repeated Guided Tour Query Parameter Trigger (`?demo=apollo17`):**
   - **Finding:** Deep-linking with `?demo=apollo17` could re-open the tour on React re-renders if the user closed it.
   - **Fix (`frontend/app/workspace/page.tsx`):** Guarded `?demo=apollo17` initialization with a `useRef` single-shot flag.

## Remaining Non-Blocking Minor Polish Notes
- Right/left long model ID strings (`lunaris-v3-exp-c-yolo26s-seg`) clip inside compact `<select>` controls on narrow widths (full identifier remains readable cleanly in tooltips and Model Evidence cards).
- Recharts warns in jsdom unit tests when rendered in zero-sized virtual containers (`components.test.tsx`); live `300x160` layout containers render cleanly with crisp labels in Chromium/Edge (`07_scientific_intel_dashboard.png`).
