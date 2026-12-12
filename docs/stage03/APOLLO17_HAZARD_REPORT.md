# LUNARIS V3.1 — Apollo 17 Stage 03C Multi-Scenario Hazard Analysis Report

**Pipeline:** `python -m science.pipelines.apollo17_hazard_demo --profile regional_scan`  
**Output Directory:** `C:\FILES\LUNARIS\science\reports\apollo17_hazard_v1\`  
**Provenance Disclaimer:** All three scenarios reuse the identical `237` cached `EXP-C` detections (`G1_NOT_PASSED_FALLBACK_ACTIVE`). Apollo 17 imagery and predictions have now been previously inspected; these outputs are engineering/science demonstrations ONLY and are **NOT** independently validated landing-safety maps.

---

## 1. Threshold Scenario Comparison (`504 x 504 m`, `253,706.748 m²` observed)

| Metric | Scenario A (Default) | Scenario B (Conservative) | Scenario C (Permissive) |
| --- | --- | --- | --- |
| **Diameter Cutoffs (`Feret max`)** | `< 2.0 / > 4.0 m` | `< 1.5 / > 3.0 m` | `< 3.0 / > 6.0 m` |
| **Density Cutoffs (`/100 m²`)** | `< 2.0 / > 5.0` | `< 1.0 / > 3.0` | `< 4.0 / > 8.0` |
| **Slope Cutoffs (`2 m DEM`)** | `< 5.0° / > 10.0°` | `< 3.0° / > 7.0°` | `< 8.0° / > 15.0°` |
| **Clearance Limits (`low / hard high`)** | `None / None` | `4.0 m / 2.0 m` | `None / None` |
| **Cache Hit / AI Re-executed** | Cold / `False` | **`True` / `False`** | **`True` / `False`** |
| **Recalculation Latency** | `14.04 ms` | **`14.53 ms`** | **`13.34 ms`** |
| **`HIGH_MAPPED_HAZARD` Area** | `41,232.21 m²` (**`16.252%`**) | `61,825.94 m²` (**`24.369%`**) | `13,315.74 m²` (**`5.248%`**) |
| **`CAUTION` Area** | `0.00 m²` (`0.0%`) | `0.00 m²` (`0.0%`) | `0.00 m²` (`0.0%`) |
| **`LOW_MAPPED_HAZARD` Area** | `0.00 m²` (`0.0%`) | `0.00 m²` (`0.0%`) | `0.00 m²` (`0.0%`) |
| **`UNKNOWN` Area (safeguard active)** | `212,474.54 m²` (**`83.748%`**) | `191,880.81 m²` (**`75.631%`**) | `240,391.01 m²` (**`94.752%`**) |

---

## 2. Triggered Reason-Code Breakdown (Cell Counts across `254,016` Cells)

| Reason Flag | Scenario A | Scenario B | Scenario C |
| --- | --- | --- | --- |
| `BOULDER_DIAMETER_EXCEEDED` | `16,548` | `20,504` | `5,830` |
| `BOULDER_DENSITY_EXCEEDED` | `0` | `42` | `0` |
| `TERRAIN_SLOPE_EXCEEDED` | `25,998` | `41,878` | `7,561` |
| `CLEARANCE_VIOLATED` | `0` | `13,446` | `0` |
| `BOULDER_DIAMETER_CAUTION` | `6,240` | `2,364` | `14,414` |
| `BOULDER_DENSITY_CAUTION` | `580` | `22,416` | `0` |
| `TERRAIN_SLOPE_CAUTION` | `39,266` | `88,431` | `27,770` |
| `CLEARANCE_CAUTION` | `0` | `23,757` | `0` |
| `MEASUREMENT_NEAR_THRESHOLD` | `0` | `0` | `2,072` |
| `INSUFFICIENT_COVERAGE` | `7,007` | `7,007` | `7,007` |
| `DETECTABILITY_UNSUPPORTED` | `254,016` | `254,016` | `254,016` |
| `NO_MAPPED_BOULDERS_IN_WINDOW` | `224,551` | `224,551` | `224,551` |

---

## 3. Artifacts Generated Per Scenario (`apollo17_hazard_v1/<scenario>/`)

- GeoTIFF layers (`.gitignore`-excluded from Git): `boulder_density.tif`, `maximum_diameter.tif`, `rock_abundance.tif`, `obstacle_occupancy.tif`, `clearance.tif`, `slope.tif`, `coverage.tif`, `hazard_classification.tif`, `hazard_reason_flags.tif`
- Reports & visuals: `hazard_summary.json`, `hazard_configuration.json`, `artifact_manifest.json`, `hazard_classification_map.png`, `evidence_layers_preview.png`, plus top-level `apollo17_scenarios_summary.json` and `scenario_comparison.png`.
