# UI-08 — STUDIO Completion Report

**Commit:** `b54f9bd` on branch `feature/lunaris-obsidian-ui`
**Routes Implemented:** `/verification` (`frontend/app/verification/page.tsx`), `/reports` (`frontend/app/reports/page.tsx`), `/settings` (`frontend/app/settings/page.tsx`)

## 1. Verification Studio (`/verification`)
- **Side-by-Side Polygon Studio:** Combines a large `Regional2DCanvas` (`h-[460px] lg:h-[680px]`) wired to `polygonDraft`, `setPolygonPoints`, and `setSelectedVertexIndex` with a compact floating Editing Toolbar (`Draw`, `Undo`, `Redo`, `Cancel`, `Fit`).
- **Adjudication Queue & Geometry Extraction:** Queue filter (`all`, `uncertain`, `verified`, `flagged`) across mapped candidates (`237` on Apollo 17 baseline). `HumanVerificationPanel` uses `resolveFeaturePixelGeometry` so selecting `Edit Selected` extracts real pixel ring coordinates onto the canvas.
- **Draft & Revision Safety:** Displays an explicit amber unsaved-draft banner whenever `polygonDraft.mode !== "idle"` and preserves immutable revision history + baseline restore.

## 2. Reports & Exports (`/reports`)
- **Deliverable Library:** Searchable and filterable (`All`, `Analysis & Hazard`, `Mission & Sim`, `ZIP Exports`) library covering Analysis Execution Manifest, Hazard & Uncertainty Summary, SE(2) Landing Deliverable, Rover A* Deliverable, Touchdown Dispersion Deliverable, Unified Mission Bundle, and Sealed ZIP Exports.
- **Structured Preview & Provenance:** Live JSON preview pane with explicit distinction between server-reported SHA-256 checksums (`Available SHA-256`) and browser-side non-recomputation, paired with `JobsAndExportsPanel` for SSE job streaming and ZIP bundle generation.

## 3. Settings (`/settings`)
- Organized into 5 clear sections:
  1. **Appearance & Shell Layout** (Obsidian Dark `#080A0F` and Precision Light `#F5F7FA` visual preview cards).
  2. **Experience Mode** (Guided, Professional, Presentation cards + direct tour/showcase triggers).
  3. **Visualization & Detection Defaults** (default inference profile, polygon/centroid visibility toggles).
  4. **Accessibility & Keyboard Shortcuts** (`reducedMotionPref` + shortcut cheatsheet).
  5. **Local Scientific Environment (Read-Only)** (`IAU_2015:30100`, active detector, Gate G1/G2 status, Offline Network Mode, and preference reset).
