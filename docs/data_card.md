# LUNARIS V3 | Stage 01B Dataset Curation Report & Data Card

**G0 Gate Status:** `REVIEW_REQUIRED` (`g0_passed=False`)

## 1. Planetary Classification

| Body / Collection | Sources | Tiles | Clean Tiles | Valid Polygons | Empty Labels |
|---|---:|---:|---:|---:|---:|
| Moon (Total) | 58 | 4678 | 4677 | 153107 | 10 |
| - `moon_manual` (QGIS) | 16 | 652 | 651 | 28250 | 0 |
| - `coldspots` (mixed manual + DL) | 42 | 4026 | 4026 | 124857 | 10 |
| Mars (HiRISE, excluded) | 4 | 50 | 43 | 7944 | 0 |
| Earth (UAS, excluded) | 3 | 248 | 247 | 13018 | 0 |

## 2. Annotation Quality & Quarantine

- Original extracted dataset modified: `False`
- Clean usable lunar tiles: `4677` (`152935` boulder polygons)
- Quarantined lunar tiles: `1` (`M139694087LE_1130_image.png`, line 144 `Ring Self-intersection`; `buffer(0)` diagnostic passes as 2-part MultiPolygon with identical area `0.000272`)
- Empty-label lunar tiles flagged for completeness review: `10` (all in `coldspots`)

## 3. Geographic Grouping & Leakage-Free Split (Seed 42)

- Lunar geographic groups: `55` (merged 3 overlapping `moon`+`coldspots` crater pairs: `cpcrater1648`, `cpcrater1701`, `cpcrater1880`)
- Cross-split spatial leaks: `0`
- Proposed clean tile split: `train=4094` (87.53%), `val=342` (7.31%), `test=241` (5.15%)

## 4. Lunar Analytics Summary

- Projected tile GSD range: `0.3635` to `1.5559` m/px (median `0.5031` m/px)
- Instances per clean lunar tile: min `0.0`, median `13.0`, mean `32.6994`, max `709.0`
- Bounding-box max dimension (px): median `6.0` px (p95 `14.0` px)
- Equivalent boulder diameter (m): median `2.977` m (p95 `6.8241` m)

## 5. Remaining G0 Blockers

- Independent human review of validation/test labels is required before marking provenance=manual_reviewed.
- Coverage completeness review (including 10 empty cold-spot tiles and cold-spot model-assisted labels) is pending.
- YOLO export (scientific_data/prepared/lunar_v1) is intentionally blocked by stage01.py prepare until review sign-off.
- Apollo 17 demo metadata is verified, but local GeoTIFF download and 500 m crop in scientific_data/sample_regions/ are pending.
