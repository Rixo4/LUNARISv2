# Feature Parity Verification (LUNARIS OBSIDIAN vs Legacy `/workspace`)

| Capability | Legacy `/workspace` | Dedicated OBSIDIAN Route | Parity Status |
| :--- | :--- | :--- | :--- |
| Overview & Quick Launch | Top summary | `/` | Upgraded |
| Global 3D Lunar Globe | `CesiumLunarGlobe` | `/explorer?mode=global` | Preserved + Expanded |
| Regional 2D Orthomosaic & Layers | `Regional2DCanvas` | `/explorer?mode=regional2d` | Preserved + Expanded |
| 3D DEM Terrain | `LunarTerrain3DViewer` | `/explorer?mode=terrain3d` | Preserved + Expanded |
| Analysis Creation & Profiles | Left/Right panels | `/analysis` (Wizard + Catalogue + History) | Upgraded |
| Hazard Mapping & Thresholds | Hazard tab | `/hazards` (Mapping, Terrain, Uncertainty, Evidence) | Upgraded |
| SE(2) Landing & Footprint | Navigator panel | `/mission?tab=landing`, `?tab=footprint` | Upgraded (+ SVG preview) |
| Rover A* Planning | Navigator panel | `/mission?tab=rover` | Upgraded (+ slope chart) |
| Touchdown Dispersion (MC/Sobol) | Simulation panel | `/simulation?tab=touchdown`, `?tab=sensitivity`, `?tab=rankings` | Upgraded |
| Scenario Comparison | Compare panel | `/simulation?tab=compare` | Preserved |
| Human Verification & Polygon Edit | Review tab + 2D canvas | `/verification` | Upgraded (side-by-side studio) |
| Scientific Exports & Jobs | Jobs/Exports tab | `/reports` | Upgraded (+ library & preview) |
| Preferences & Theme | Top bar toggles | `/settings` | Upgraded (5 structured sections) |
| Legacy Fallback Route | `/workspace` | `/workspace` (untouched) | Preserved intact |
