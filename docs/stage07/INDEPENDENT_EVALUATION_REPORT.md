# Stage 07B — Independent Held-Out Evaluation Readiness Audit

**Audit Date:** 2026-12-10 (`Task 13`)  
**Primary Manifests:** `scientific_data/manifests/split_validation_report_v2.json`, `scientific_data/prepared/shared_evaluation_v1/split_report.json`, `scientific_data/sample_regions/apollo17/validation_report.json`.

---

## 1. Current Geographic Group Distribution (`v2` Leakage-Free Split)

- **Total Lunar Sources:** `58` sources across **`55` geographic groups** (`leakage_free: true`, `0` cross-split leaks, `0` coldspots in `val`/`test`).
- **Manual-Only Track (`EXP-A` / `shared_evaluation_v1`):**
  - `train`: `7` groups (`485` tiles, `18,295` instances), GSD `0.4836–1.1893 m/px`, lat `-35.84°` to `+20.17°`.
  - `val`: `3` groups (`moon_crater0031`, `moon_crater0488`, `moon_crater0559` — `44` tiles, `2,803` instances), GSD `0.6210–1.5559 m/px`, lat `-53.11°` to `+52.87°`.
  - `test`: `3` groups (`moon_crater0335`, `moon_crater0472`, `moon_fresh3` — `54` tiles, `3,536` instances), GSD `0.6000–1.0198 m/px`, lat `-30.90°` to `+4.71°`.

---

## 2. Untouched Blind Test & Held-Out Terrain Gap Assessment

| Candidate Region | Geographic Independence | Human Reviewed Ground Truth | Previous Inspection / Consumption | Eligible as Untouched Blind Test for `G1` / `G5`? |
| --- | --- | --- | --- | --- |
| `shared_evaluation_v1/test` (`54` tiles, `3` groups) | Disjoint from train/val | Yes (`192/192` `rix`/`oxo`, but `15` test tiles disputed by `local_idxy`) | **Already evaluated once by `EXP-C`** (`evaluation_count: 1`) | **NO** for post-`EXP-C` models (`E01`, `E05`, `E02`, `E04`, `E08`) without exploratory caveat |
| **Apollo 17 AOI (`504 x 504 m`)** | Disjoint (`629.33 km` from nearest `train` source `M139694087LE`) | **NO** (`0` human GT polygons; repeated demonstration telemetry) | Inspected throughout Stages 01–07 | **NO** (Demo AOI only) |
| **Zenodo `22054032` / `23232738` / New LROC NAC Strip** | Pending download & overlap check | Pending download, license audit, & human annotation | Untouched | **Required Prerequisite** before formally passing **`G1`** and **`G5`** |

**Conclusion:** **No untouched human-annotated blind test region currently exists in `C:\FILES\LUNARIS`.** All post-`EXP-C` and comparative `G5` terrain claims remain explicitly constrained until an independent non-overlapping reviewed region is ingested and annotated.
