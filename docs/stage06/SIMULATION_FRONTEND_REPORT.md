# LUNARIS V3.1 — Simulation & Comparison Frontend Report

**Frontend Packages:** `frontend/components/mission/`, `frontend/components/viewer/`, `frontend/stores/`, `frontend/hooks/`  
**Static Gate (`task-4450`):** Vitest `5` files, **`23/23`** passed (`9.02 s`), `tsc --noEmit` **`0` errors**, `eslint .` **`0` errors, `0` warnings**, Next.js production build succeeded cleanly (`/` `140 kB`, `/workspace` `208 kB / 345 kB`).  
**Live Browser Acceptance (`e2e_stage06de_simulation.mjs`):** Chrome `158.0.8127.108` **`PASS` (`exit 0`, `2m52s`)**, `usedJSHeapMiB = 37.9`, **`0` console errors**, **`0` failed HTTP responses**, **`0` external network requests**, **`0` post-terminal job polls**.  

---

## 1. Mission Navigator Extensions (`MissionNavigatorPanel.tsx`)

Extended the Navigator mode switcher into 5 tabs: `LANDING | FOOTPRINT | ROVER | SIM | COMPARE`.

### [`SimulationPanel.tsx`](../../frontend/components/mission/SimulationPanel.tsx) (`583` lines)
- **Controls:** Spacecraft preset selector, gate mode (`strict_scientific` vs `exploratory_mapped_only`), dispersion `(sigma_x_m, sigma_y_m, rho_xy, orientation_sigma_deg)`, sampling method (`monte_carlo` vs `sobol`), stage mode (`two_stage` / `screening` / `finalist`), seed, and shared-draw sensitivity toggle.
- **Honest Visualizations:**
  - Strict mode abstention banner (`Strict Scientific Abstention (INSUFFICIENT_EVIDENCE)`).
  - Risk-ranked finalist cards (`P(H)`, `P(U)`, `P(H ∪ U)`, complement `"Neither mapped event observed"`).
  - IID Monte Carlo displays `95% Wilson CI` bounds; Sobol explicitly displays `"IID Wilson intervals omitted for quasi-Monte Carlo Sobol points"` alongside multi-scramble standard deviation.
  - Recharts prefix convergence chart, clearance quantiles bar (`0.0 m contact-only`), event attribution breakdown, sensitivity sweep table, and interactive sample list (`#0..`).

### [`MissionComparePanel.tsx`](../../frontend/components/mission/MissionComparePanel.tsx) (`424` lines)
- **Paired Baseline Mode:** Compares `Baseline A (Fixed-Threshold)`, `Baseline B (Centre-Point)`, and `LUNARIS Exact` cleanly, labeling `Baseline A` as `ABSTAINED` (not `0%`) and rendering paired `LUNARIS - Baseline B` deltas & McNemar discordant counts.
- **Multi-Scenario Mode:** Lets researchers snapshot labeled immutable configurations (`POST /scenarios`), select checkboxes, and run Recharts comparative `P(H ∪ U)` charts + paired deltas across saved configurations without re-running Stage 02 AI.

---

## 2. Synchronized 2D & 3D Touchdown Overlays

- **2D Regional Canvas (`Regional2DCanvas.tsx`):** Draws nested analytical `1-sigma`, `95%`, and `3-sigma` dispersion ellipses plus up to `300` color+shape-coded touchdown scatter markers (`NEITHER`, `H_ONLY`, `U_ONLY`, `BOTH`) and supports clicking any sample dot to highlight its transformed SE(2) hull/foot footprint and inspect `nominal_clearance_m` & `cause_flags`.
- **3D DEM Terrain Viewer (`LunarTerrain3DViewer.tsx`):** Projects the finalist `95%` dispersion contour directly onto the 3D Apollo 17 terrain relief canvas without degrading frame budget (`usedJSHeapMiB = 37.9`).

---

## 3. Live Chrome Acceptance Timings (`stage06de_browser_metrics.json`)

| Verified E2E Action (Chrome `158.0.8127.108`) | Verified Result | Observed Duration (ms) |
| --- | --- | --- |
| Strict Scientific Simulation Abstention | `PASS` (`INSUFFICIENT_EVIDENCE` shown) | `4,289` |
| Exploratory Two-Stage Monte Carlo (`1,000 -> 10,000`) + Touchdown `#0` Click | `PASS` (`Full Simulated N=10,000`, `95% Wilson CI`) | `34,521` |
| Scrambled Sobol Two-Stage (`1,024 -> 8,192`) | `PASS` (`Wilson omitted` disclosure verified) | `55,337` |
| 3D DEM WebGL Terrain `95%` Ellipse Overlay | `PASS` (`terrain-3d-webgl-canvas`) | Rendered smoothly |
| Paired Baseline Audit (`COMPARE` Tab) | `PASS` (`ABSTAINED` Baseline A + Paired Diffs) | `3,559` |
| Multi-Scenario Save (`Standard 4m` & `Heavy 8m`) + Paired Comparison | `PASS` (`Multi-Scenario Comparison Results`) | `6,326` |
