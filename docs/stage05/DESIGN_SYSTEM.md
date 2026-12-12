# LUNARIS V3.1 — Scientific UI Design System (`LUNARIS GENESIS`)

## Color Tokens & Surface Hierarchy (`frontend/app/globals.css`)
LUNARIS implements an aerospace mission-control palette in both a default **Dark Theme** (`data-theme="dark"`) and an accessible **Light Theme** (`data-theme="light"`).

| Token | Dark Theme | Light Theme | Purpose |
| --- | --- | --- | --- |
| `--bg-canvas` | `#080B12` | `#F2F5F9` | Viewport / application outer canvas |
| `--bg-surface` | `#101620` | `#FFFFFF` | Primary panels, command bars, inspector cards |
| `--bg-elevated` | `#161E2B` | `#E8EEF6` | Inputs, secondary buttons, nested rows |
| `--border-subtle` | `#263344` | `#CBD5E1` | Panel dividers and card strokes |
| `--border-strong` | `#35475E` | `#94A3B8` | Active interactive borders & NODATA key swatch |
| `--text-primary` | `#EDF2F7` | `#0F172A` | Primary headings, labels, telemetry values |
| `--text-secondary` | `#93A4B8` | `#475569` | Secondary labels, caveats, metadata |
| `--accent-primary` | `#42D9F5` | `#0284C7` | Active controls, primary CTAs, scale bar accent |
| `--accent-secondary` | `#9275FF` | `#6D28D9` | Gate G2 indicator, secondary scientific fills |
| `--status-green-text` | `#5AD4C4` | `#0F6B5E` | High-contrast positive / `API READY` / `AVAILABLE` badge text |
| `--status-amber-text` | `#F2D27F` | `#8C5303` | High-contrast `CAUTION` / `G1 NOT_PASSED` / limitations text |
| `--status-red-text` | `#FF8A8A` | `#B41818` | High-contrast `HIGH HAZARD` / offline error text |

## Non-Color Hazard Semantics (`HazardClassBadge`)
All hazard statuses always pair distinct color tokens, explicit uppercase text labels, and dedicated iconography (`lucide-react`) so meaning never relies on hue alone:
- **`LOW_MAPPED_HAZARD`**: Green tone + `CheckCircle2` + `LOW MAPPED`
- **`CAUTION`**: Amber tone + `AlertTriangle` + `CAUTION`
- **`HIGH_MAPPED_HAZARD`**: Red tone + `ShieldAlert` + `HIGH HAZARD`
- **`UNKNOWN`**: Neutral grey (`#6C757D`) + `HelpCircle` + `UNKNOWN`
- **`NODATA`**: Cross-hatched `.nodata-pattern` CSS swatch + `NODATA`

## Offline Local Typography
Fonts load exclusively from local bundled npm Fontsource packages (zero Google Fonts CDN calls):
- Display headings (`.font-display`): `@fontsource/space-grotesk` (`500`, `600`, `700`)
- UI prose (`body`): `@fontsource/inter` (`400`, `500`, `600`)
- Numeric telemetry & tabular readouts (`.font-mono-tech`, `.tabular-nums`): `@fontsource/jetbrains-mono` (`400`, `500`)

## Accessibility & Motion Discipline
- Explicit `2px solid var(--accent-primary)` `:focus-visible` outlines across keyboard navigation.
- `prefers-reduced-motion: reduce` disables CSS transitions/animations globally and sets Cesium `camera.flyTo({ duration: 0 })` cleanly inside `LunarCesiumViewer.tsx`.
- Every floating HUD, camera control toolbar, and coordinate readout inside the central `<main>` viewport uses explicit non-overlapping anchors (`top-3 right-3` for camera actions, `top-14 left-3` for mode/CRS badges, `bottom-3 left-3` for 2D metric scale bar, `bottom-3 right-3` for camera/cursor readouts).
