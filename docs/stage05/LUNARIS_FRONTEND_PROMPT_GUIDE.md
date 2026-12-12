# LUNARIS V3.1 — Stage 05 Development Execution Prompt Guide

When launching Stage 05 frontend development inside `C:\FILES\LUNARIS\frontend`:
1. Keep Stage 04 backend running cleanly via:
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\start_offline_demo.ps1 -Background
   ```
2. Read the frozen contract specs before scaffolding UI components:
   - `docs/stage04/openapi.json` and `docs/stage04/types.ts`
   - `docs/stage04/VISUALIZATION_API_REFERENCE.md` and `docs/stage04/FRONTEND_INTEGRATION_CONTRACT.md`
   - `docs/stage05/SCIENTIFIC_UX_INVARIANTS.md`
   - `docs/stage05/MAP_AND_3D_VISUALIZATION_SPEC.md`
   - `docs/stage05/UI_WORKFLOWS_SPECIFICATION.md`
3. Start with Next.js + TypeScript inside `frontend/`, configure `NEXT_PUBLIC_API_URL=http://127.0.0.1:8000`, wire read-only Apollo 17 Mission Control first, then interactive threshold sliders (`POST /hazards/recalculate`), Mission Compatibility Studio (`POST /missions/assess`), Human Verification Workbench (`POST /reviews`), and Export Center (`POST /exports`).
4. Preserve all scientific caveats (`EXP-C` fallback status, `G1`/`G2` NOT_PASSED, `UNKNOWN` != zero hazard, null boulder heights).

