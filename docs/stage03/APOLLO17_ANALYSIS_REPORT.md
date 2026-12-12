# LUNARIS V3.1 — Live Apollo 17 Taurus-Littrow Geospatial Analysis Report

**Pipeline:** `python -m science.pipelines.apollo17_demo --profile regional_scan`  
**Output Bundle:** `C:\FILES\LUNARIS\science\reports\apollo17_exp_c_regional_v1\`  
**Execution Device:** CPU (`runtime_sec = 7.26 s`; Stage 02 detector inference latency `4,188.1 ms`)  

---

## 1. Provenance & Operating Caveats

- **Model Used:** `lunaris-v3-exp-c-yolo26s-seg` (`runs/stage02b/EXP-C_yolo26s-seg_20261208T133624Z/stage2_manual/weights/best.pt`, SHA-256 `373073d0b41b710206278d541d7edc17d552c3fdaf4989c537058fa4ea9ff645`)
- **Profile:** `regional_scan` (`overlapping_tiled_native`, raw pre-dedup candidates `367`, post-dedup kept `237`, suppressed `130`, duplicate rate `35.42%`)
- **Stage 02 Gate Status:** **`G1_NOT_PASSED_FALLBACK_ACTIVE`** (`scientifically_optimized = false`) — Apollo 17 is used strictly for out-of-domain Stage 03 geospatial/measurement demonstration and was NEVER used for training, threshold selection, or calibration.

---

## 2. Quantitative Apollo 17 Physical Summary (`504 m x 504 m`)

| Metric | Observed Value |
| --- | --- |
| **True Lunar Survey Area (AEQD)** | `253,706.748 m²` (`0.2537 km²`) |
| **Total Boulder Detections** | `237` |
| **Mapped Boulder Density** | `0.093415 boulders / 100 m²` (`934.15 / km²`) |
| **Below 5 px (`3.0 m`) Floor** | `37` (`15.6%`, flagged `BELOW_5PX_PROVISIONAL_DETECTABILITY_FLOOR`) |
| **Boundary-Clipped Detections** | `1` (flagged `CLIPPED_BY_IMAGE_BOUNDARY`) |
| **Repaired Self-Intersections** | `0` |
| **Equivalent Diameter (m)** | min `1.5868` \| median **`3.7368`** \| mean `4.2252` \| p90 `6.7663` \| max `13.4645` |
| **Max Feret Diameter (m)** | min `2.1616` \| median **`5.0881`** \| mean `5.4699` \| p90 `8.5234` \| max `17.7244` |
| **Raw Detection Confidence** | min `0.2506` \| median `0.3906` \| mean `0.4037` \| p90 `0.5300` \| max `0.6600` |
| **DEM Elevation at Boulders (m)** | min `-2650.1674` \| median `-2625.8281` \| mean `-2626.5712` \| max `-2619.3309` |
| **DEM-Derived Slope at Boulders (°)** | min `0.2798°` \| median `2.8367°` \| mean `3.8828°` \| p90 `9.0686°` \| max `17.8489°` |
| **Height Values Populated (`height_m`)** | **`0 / 237`** (strictly `null`, zero fabricated heights) |

---

## 3. Generated Artifacts (`science/reports/apollo17_exp_c_regional_v1/`)

- `boulder_catalogue.json` (`237` schema-validated records)
- `boulder_catalogue.csv`
- `boulder_features.lunar.geojson` (`LunarFeatureCollection`, `crs = IAU_2015:30100`, `lat_ts = 20°`, `lon_0 = 180°`)
- `metadata_and_quality_report.json`
- `apollo17_run_manifest.json`
- `apollo17_detection_overlay.png`
- `apollo17_georeferenced_map.png`
- `apollo17_distributions_uncertainty.png`
