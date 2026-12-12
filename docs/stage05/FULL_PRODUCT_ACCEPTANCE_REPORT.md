# LUNARIS V3.1 — Full Product Acceptance Report (Stages 01–05)

**Date:** 2026-12-09  
**Branch:** `feature/stage05-command`  
**Reference Script:** `frontend/tests/e2e_stage05g_acceptance.mjs`  
**Metrics Artifact:** `docs/stage05/stage05g_acceptance_metrics.json`

---

## 1. End-to-End Workflows Verified (Chrome `158.0.8127.108` + Edge `158.0.4370.61`)

| Workflow | Scope & Assertions | Status |
| --- | --- | --- |
| **Workflow A — Apollo 17 Exploration** | Entry -> Workspace (`237/237` mapped boulders) -> Discovery Globe (`IAU_2015:30100`) -> 2D Regional -> `orthomosaic_b0001` (`Height = Unavailable`) -> Hazards recalculation -> Mission `Rover (0.5m) -> UNSUPPORTED` -> 6-domain Intel Dashboard -> 3D Terrain (`orthomosaic` & `terrain_slope` WebGL) | **PASS** (`true`) |
| **Workflow B — Fresh Tier B Upload & Inference** | Synthesize & upload `tier_b_demo_crop.png` with manual GSD -> Image-Local Tier B mode -> `quick_scan` / `essential` -> `ANALYZE_REGION` -> live Job Stream reaches `COMPLETED` | **PASS** (`true`) |
| **Workflow C — Human Review & Restore** | Open polygon editor (`14_polygon_editor.png`), cancel cleanly -> submit demonstration `accept` (`expected_parent_revision_id`) -> verify timeline increment -> restore `rev_0000_ai_baseline` non-destructively | **PASS** (`true`) |
| **Workflow D — Scientific Export & ZIP Proof** | Click `Generate Scientific Export` -> wait for `GENERATE_EXPORT` `Phase: COMPLETED` -> fetch `LUNARIS_ANALYSIS.zip` (`4660.8 KiB`, `PK` magic verified) -> confirm `3D Terrain` stays enabled (`postExportTerrain3dEnabled: true`) -> verify `0` `/v1/jobs/` polls over `4,500 ms` (`terminalJobPollingStopped: true`) | **PASS** (`true`) |
| **Workflow E — Disconnect & Recovery + Viewport** | Abort `/health` -> verify recovery banner -> retry -> `API READY` restored; verify Light Theme (`19_light_theme.png`), Presentation Mode (`18_presentation_mode.png`), Command Palette (`Ctrl+K`), 16-step Guided Tour, `1366x768` responsive laptop layout, `http429Count === 0` | **PASS** (`true`) |

## 2. Screenshot Evidence Set (20 Verified Captures)
All 20 screenshots reside in:
`C:\Users\shrih\.gemini\antigravity\brain\d82a0582-9175-4bb4-bfd5-a7e7f25517b1\scratch\stage05g_screenshots\`

- `01_entry.png`, `02_workspace_main.png`, `03_discovery_globe.png`, `04_regional_2d.png`, `05_boulder_inspection.png`, `06_hazard_controls.png`, `07_scientific_intel_dashboard.png`, `08_model_evidence_panel.png`, `09_uncertainty_intelligence.png`, `10_terrain_3d_apollo17.png`, `11_terrain_3d_slope_overlay.png`, `12_analysis_upload_wizard.png`, `13_processing_job_stream.png`, `14_polygon_editor.png`, `15_revision_timeline.png`, `16_scientific_export.png`, `17_command_palette.png`, `18_presentation_mode.png`, `19_light_theme.png`, `20_compact_laptop_1366x768.png`.

Key captures directly inspected via multimodal image verification: `01`, `03`, `04`, `05`, `06`, `07`, `08`, `09`, `10`, `11`, `12`, `13`, `14`, `15`, `16`, `17`, `18`, `19`, `20`.

## 3. Honest Gate Boundaries
- Frontend Engineering & E2E Software Acceptance: **PASS**
- Stage 02 **G1**: **`NOT_PASSED`** (`EXP-C` active provisional fallback pending GPU `E01`/`E05` & 25-tile adjudication)
- Stage 03 **G2**: **`NOT_PASSED`** (height estimation unavailable: `SOLAR_GEOMETRY_UNAVAILABLE`)
- Stage 06 / 07 **G4–G7**: **`NOT_STARTED`**
