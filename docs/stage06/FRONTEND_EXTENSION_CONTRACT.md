# LUNARIS V3.1 — Stage 06 Frontend Extension Contract

**Target Client:** `frontend/` (`Next.js 15` App Router, `TypeScript`, `Tailwind v4`, `Zustand`, `TanStack Query`)

## 1. Planned Non-Destructive Extension Points
- **Types (`frontend/types/lunaris.ts`) & API Client (`frontend/lib/api/client.ts`):**
  - Add typed contracts for `/v1/analyses/{id}/landing-sites`, `/v1/analyses/{id}/monte-carlo`, and `/v1/analyses/{id}/rover-paths` under backend Stage 06 routes without altering existing Stage 04 `/v1/*` contracts (`docs/stage04/openapi.json`).
- **Central Spatial Viewports (`frontend/components/viewer/`):**
  - `Regional2DCanvas.tsx` and `LunarTerrain3DViewer.tsx` support additive vector overlay props (lander ellipse / leg footpads, A* traverse polylines, uncertainty heatmap rasters) using the existing region-local metric (`x_m, y_m`) & `IAU_2015:30100` coordinate bridge.
- **Inspector Tabs (`frontend/app/workspace/page.tsx`) & Command Palette (`CommandPalette.tsx`):**
  - Enable gated Stage 06 commands cleanly once Stage 06 backend capability flags report `AVAILABLE` (do not expose stubbed landing score guarantees prior to backend readiness).
- **Mandatory UI Invariants:**
  - Keep `P(H)` (mapped hazard risk) visually and numerically separate from `P(U)` (epistemic/unobserved uncertainty).
  - Never disable `G1: NOT_PASSED` or `G2: NOT_PASSED` gate notices on Stage 06 widgets while underlying detector/photometry gates remain unpassed.
