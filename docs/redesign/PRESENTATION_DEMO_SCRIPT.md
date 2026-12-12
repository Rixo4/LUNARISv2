# STARFORGE Finals Presentation Demo Script (10-Scene Showcase)

Launch **Presentation Mode** via TopBar `Present`, Settings `Enter Presentation`, or `Ctrl/Cmd + K` → `Enter 10-Scene Presentation Mode`. Navigate with `ArrowRight` / `ArrowLeft` and exit with `Escape`.

| Scene | Title | Key Talking Point | Live Route Jump |
| :--- | :--- | :--- | :--- |
| `01` | The Moon — Apollo 17 Taurus–Littrow | `IAU_2015:30100` (`R = 1,737,400 m`), 504 × 504 m AOI | `/` |
| `02` | High-Resolution Orthomosaic & DEM | `0.6 m/px` LROC NAC imagery + `2.0 m/px` DEM without upsampling | `/explorer?mode=regional2d` |
| `03` | AI Boulder Segmentation (EXP-C) | `237` mapped candidates (`regional_scan`), provisional fallback | `/analysis` |
| `04` | Physical Measurements & Null Honesty | Metric diameter/area with explicit `height_m = null` abstention | `/analysis?tab=catalogue` |
| `05` | Dynamic Lunar Hazard Mapping | `10 × 10 m` moving-window density & polygon-union rock abundance | `/hazards` |
| `06` | Quantitative Uncertainty Intelligence | Coverage, visibility, detectability & G1/G2 gate transparency | `/hazards?tab=uncertainty` |
| `07` | SE(2) Footprint Landing Screening | Exact Shapely body + footpad + margin geometry vs centre-point | `/mission?tab=landing` |
| `08` | Rover A* Terrain Navigation | Continuous segment clearance & slope validation | `/mission?tab=rover` |
| `09` | Touchdown Dispersion Simulation | Monte Carlo & Sobol QMC separating `P(H)`, `P(U)`, and `P(H ∪ U)` | `/simulation` |
| `10` | Human Verification & Sealed Exports | Immutable polygon revisions & SHA-256 export manifests | `/reports` |
