# LUNARIS V3.1 — Final Unified Design System (Stage 05G)

**Application:** LUNARIS V3.1 Finals Edition — Lunar Boulder Hazard Mapper Workstation  
**Source of Truth:** `frontend/app/globals.css`, `frontend/components/ui/Primitives.tsx`

---

## 1. Color & Semantic Surface Tokens

| Token | Obsidian Dark (`html[data-theme="dark"]`) | High-Contrast Scientific Light (`html[data-theme="light"]`) | Usage |
| --- | --- | --- | --- |
| `--bg-canvas` | `#080b12` | `#f2f5f9` | Viewport frame, behind sidebars & viewers |
| `--bg-surface` | `#101620` | `#ffffff` | Primary panels, top command bar, inspector drawers |
| `--bg-elevated` | `#161e2b` | `#e8eef6` | Nested cards, keyboard cap badges, console logs |
| `--border-subtle` | `#263344` | `#cbd5e1` | Panel dividers, subtle card frames |
| `--border-strong` | `#35475e` | `#94a3b8` | Interactive button outlines, modals |
| `--text-primary` | `#edf2f7` | `#0f172a` | Primary headings, labels, metric readouts |
| `--text-secondary` | `#93a4b8` | `#475569` | Captions, axis metadata, secondary hints |
| `--accent-primary` | `#42d9f5` | `#0284c7` | Active controls, primary CTA, selected polygon ring |
| `--accent-secondary` | `#9275ff` | `#6d28d9` | Active edit vertex, secondary mode accents |

### Scientific Hazard Semantics (Never Color-Alone)
Every hazard badge pairs color with an icon (`CheckCircle2`, `AlertTriangle`, `ShieldAlert`, `HelpCircle`) and explicit category label:

| Semantic Class | Dark Fill | Dark Text | Light Fill | Light Text |
| --- | --- | --- | --- | --- |
| `LOW_MAPPED_HAZARD` | `#2a9d8f` | `#5ad4c4` | `#1f8a7d` | `#0f6b5e` |
| `CAUTION` | `#e9c46a` | `#f2d27f` | `#c68a14` | `#8c5303` |
| `HIGH_MAPPED_HAZARD` | `#d62828` | `#ff8a8a` | `#c92020` | `#b41818` |
| `UNKNOWN` | `#6c757d` | `#edf2f7` | `#5c6570` | `#0f172a` |
| `NODATA` | Transparent | `—` | Transparent | `—` |

---

## 2. Offline Typography Stack (Zero CDN Requests)
All fonts load locally from bundled `@fontsource/*` npm assets:
- **Display Headers (`h1..h4`, `.font-display`):** `Space Grotesk` (`500`, `600`, `700`), `-0.015em` tracking.
- **UI Body:** `Inter` (`400`, `500`, `600`), antialiased.
- **Telemetry & Scientific Numbers (`.font-mono-tech`):** `JetBrains Mono` (`400`, `500`), tabular spacing for coordinates, hazard versions (`hN`), SHA-256 hashes, GSD scales, and timings.

---

## 3. Workspace Ergonomics & Progressive Disclosure
- **Collapsible & Drag-Resizable Drawers:** Left workspace drawer (`260–460 px`, default `320 px`) and Right scientific inspector drawer (`310–580 px`, default `400 px`) capped cleanly at `max-w-[85vw]` for `1366x768` laptop displays.
- **Presentation Mode:** Collapses both chrome sidebars seamlessly to isolate the 3D/2D canvas and bottom scientific legend bar while preserving a non-overlapping `left-3 top-3` restore button.
- **Reduced Motion:** `html[data-reduced-motion="true"]` zeroes animation/transition durations; Motion dialogs (`CommandPalette`) honor `reducedMotion`.
