# LUNARIS V3.1 — Accessibility & Contrast Verification Report (Stage 05G)

## 1. Non-Color Scientific Communication
- All hazard statuses (`LOW_MAPPED_HAZARD`, `CAUTION`, `HIGH_MAPPED_HAZARD`, `UNKNOWN`, `NODATA`) render pairing **color + semantic icon + text badge** in `HazardControlsPanel`, `CellInspectorPanel`, bottom legend bar, and `EvidenceDashboardPanel`.
- Gate statuses (`G1: NOT_PASSED (EXP-C Provisional)`, `G2: PENDING`) and `Height = Unavailable (solar geometry missing)` use monospace/readable text badges without hiding meaning in color alone.

## 2. Keyboard Navigation & Dialog Semantics
- `CommandPalette` (`Ctrl + K`): Uses `role="dialog"`, `aria-modal="true"`, `aria-label="LUNARIS Global Command Palette"`, full ArrowUp/ArrowDown/Enter/Escape keyboard navigation, automatic input focus, and explicit lock icons + reasons on unavailable/gated commands.
- `KeyboardShortcutsModal` (`?`): Uses `role="dialog"`, `aria-modal="true"`, `aria-label="LUNARIS Keyboard Shortcuts"`, clear `<kbd>` focus indicators, and Escape close support.
- `DatasetUploadModal`: Uses `role="dialog"`, `aria-modal="true"`, labeled form fields (`Image File`, `Dataset Label`, `Pixel Scale GSD`), and Escape/Cancel closure.
- `GuidedDemoOverlay`: Uses `role="region"`, `aria-label="Guided Apollo 17 Scientific Demonstration"`, accessible `Back` / `Pause` / `Skip` / `Next Step` / `Exit guided demonstration` controls.
- Single-key hotkeys (`1`, `2`, `3`, `F`, `?`) suspend automatically whenever focus is inside `<input>`, `<textarea>`, `<select>`, or `contentEditable` elements (`workspace/page.tsx`).

## 3. Theme Contrast & Motion Preferences
- Dual verified themes: Obsidian Dark (`#edf2f7` on `#101620`, `--accent-primary: #42d9f5`) and High-Contrast Scientific Light (`#0f172a` on `#ffffff`, `--accent-primary: #0284c7`), verified in screenshots `02_workspace_main.png` and `19_light_theme.png`.
- Reduced Motion toggle (`html[data-reduced-motion="true"]`) suppresses animations across CSS rules and `motion/react` modals (`CommandPalette`).
