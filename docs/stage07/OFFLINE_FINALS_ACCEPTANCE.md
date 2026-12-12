# Stage 07 — Offline Finals Acceptance Protocol (`STARFORGE Finals`)

Use this deterministic checklist when verifying LUNARIS in an offline or air-gapped STARFORGE demonstration environment (`C:\FILES\LUNARIS`).

---

## 1. Pre-Flight Startup (`Zero External Network`)

1. Start local persistent offline backend & Next.js production server (or use `scripts/start_lunaris.ps1` / `scripts/start_offline_demo.ps1`).
2. Confirm backend health at `GET http://127.0.0.1:8000/health` and OpenAPI spec exposes **`68` paths** and **`47` schemas**.
3. Open `http://127.0.0.1:3000/workspace` in Chrome/Edge with network offline throttling (or verify zero external network requests):
   - Zero requests to `fonts.googleapis.com`, external CDNs, or public Cesium Ion servers.
   - Zero `4xx`/`5xx` HTTP failures and zero console errors.

## 2. Core + Mission Intelligence Live Walkthrough (`Apollo 17`)

- [ ] **Spatial Views:** Verify both **Lunar Globe (`IAU_2015:30100`)** and **Regional 2D Canvas** render the `504 x 504 m` orthomosaic, `19` scientific layers, and `237` mapped boulders cleanly; switch **3D DEM Terrain** (`126 x 126` mesh) on and confirm WebGL canvas renders cleanly.
- [ ] **Honesty & Capabilities (`Stage 06F`):** Open **`Mission Navigator`** and inspect **`AdvancedCapabilitiesCard`**: confirm **`0 / 6` active on Apollo 17**, displaying **`HEIGHT_EVIDENCE_UNAVAILABLE`**, **`SOLAR_GEOMETRY_UNAVAILABLE`**, **`INSUFFICIENT_EVIDENCE`** (residual population), and **`UNSUPPORTED_PREREQUISITES`** (ASP/ISIS stereo).
- [ ] **Landing & Footprint (`Stage 06A–06B`):** Confirm starter candidate spacing displays **`1.0 m / 15°`** (`build_candidate_search_config`) and strict policy cleanly separates abstentions from exploratory candidates without claiming flight certification (`is_flight_certified: false`).
- [ ] **Touchdown Simulation (`Stage 06D` + Audit Fix):** Trigger or load simulation; confirm **`P(H ∪ U)`** set-union notation everywhere (zero `P(H|U)` confusion for union), verify `1-sigma`/`95%`/`3-sigma` contours + 300-point sample scatter in 2D and `95%` ellipse on 3D WebGL terrain, and verify terminal polling stops (`0` post-terminal job polls).
- [ ] **Scenario Clone & Paired Compare (`Stage 06E` + `06G`):** Click **`Clone`** on an existing scenario (`POST /scenarios/{id}/duplicate`), run paired comparison, verify **6-Point Executive Findings** and baseline false-acceptance count (`Baseline B` vs `LUNARIS Exact`).
- [ ] **Stale Invalidation & Restore (`Stage 06G`):** Make a temporary human review edit on one boulder -> verify stale-warning banner (`stale = true`) appears in `MissionNavigatorPanel` -> click **`Restore rev_0000_ai_baseline`** to leave demo state clean.
- [ ] **Unified Overview, Report & Export (`Stage 06G`):** Open `Overview` / `Report` (`GET /mission-overview`, `GET /mission-report`), then export **`LUNARIS_ANALYSIS.zip`** and confirm it downloads cleanly (`HTTP 200`) containing `mission/*.json`, `mission/mission_report.md`, and `checksums.sha256`.

## 3. Automated Verification Gate (Reference Baseline)

- Python Full Suite: `.venv-ml\Scripts\python.exe -m pytest tests/ science/tests/ backend/tests/ -v --tb=short`
- Frontend Suite: `cd frontend; npm test; npx tsc --noEmit; npm run lint`
- Live Browser E2E: `node frontend/tests/e2e_stage05g_acceptance.mjs`, `node frontend/tests/e2e_stage06_navigator.mjs`, `node frontend/tests/e2e_stage06de_simulation.mjs`, `node frontend/tests/e2e_stage06fg_final.mjs`
