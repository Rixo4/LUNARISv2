# Theme and Responsive Verification

## Themes Verified
- **Obsidian Dark (`#080a0f`):** Verified via live Playwright capture across Overview, Explorer, Analysis, Hazards, Mission, Simulation, Verification, Reports, Settings, and Presentation Mode.
- **Precision Light (`#f5f7fa`):** Verified via theme switch in Settings and live capture on Overview (`04_overview_light.png`) and Settings (`36_settings_light.png`).

## Responsive Viewports Verified (`verify_ui07_10.mjs`)
| Viewport | Route Sample | Horizontal Overflow | `<main>` Viewport Share |
| :--- | :--- | :--- | :--- |
| `1920 × 1080` | `/` | `false` | `84.1%` |
| `1440 × 900` | `/`, `/explorer`, `/mission`, `/simulation`, `/verification`, `/reports` | `false` | `79.6%` |
| `1366 × 768` | `/`, `/hazards`, `/mission` | `false` | `77.9%` |

- Page secondary tabs (`role="tablist"`) remain inside `<main>` rather than `TopBar`, preventing header truncation at `1366 × 768`.
