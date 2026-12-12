# LUNARIS V3.1 — Keyboard Shortcuts & Command Palette Guide

**Source Implementation:** `frontend/components/command/KeyboardShortcutsModal.tsx`, `frontend/components/command/CommandPalette.tsx`, `frontend/app/workspace/page.tsx`

---

## Global Hotkeys

| Shortcut | Action |
| --- | --- |
| `Ctrl + K` | Open global fuzzy **Command Palette** (`LUNARIS Global Command Palette`) |
| `1` | Switch central viewport to **Lunar Globe** (`IAU_2015:30100`, `R = 1,737,400 m`) |
| `2` | Switch central viewport to **2D Regional Canvas** |
| `3` | Switch central viewport to **DEM-Derived 3D Terrain** (disabled cleanly when DEM unavailable / Tier B image-local mode) |
| `F` | Fit active lunar region / reset regional camera |
| `Ctrl + Z` | Undo last vertex change inside **Polygon Editor** |
| `Ctrl + Shift + Z` | Redo vertex change inside **Polygon Editor** |
| `Escape` | Close active modals (`Command Palette`, `Shortcuts`, `Upload`), or cancel active polygon edit draft |
| `?` | Toggle **Keyboard Shortcuts** reference modal |

> **Input Safety:** Single-key shortcuts (`1`, `2`, `3`, `F`, `?`) are automatically paused whenever focus is inside `<input>`, `<textarea>`, `<select>`, or `contentEditable` elements, and never submit destructive review mutations silently.
