# LUNARIS V3.1 — Model & Scientific Artifact Inventory (`C:\FILES\LUNARIS`)

Generated `2026-12-08`. Only directly observed paths, byte sizes, and SHA-256 checksums are listed.

## 1. Model Weights (`C:\FILES\LUNARIS`)

| Artifact Path | Size (bytes) | SHA-256 | Architecture / Config | Git Status (`integration/stage02-sync`) | Notes |
| --- | ---: | --- | --- | --- | --- |
| `runs/stage02b/EXP-C_yolo26s-seg_20261208T133624Z/stage2_manual/weights/best.pt` | 23,317,085 | `373073D0B41B710206278D541D7EDC17D552C3FDAF4989C537058FA4EA9FF645` | `SegmentationModel`, `Segment26` (`max_det=365`), `11,434,463` params, `nc=1` (`boulder`) | **Tracked (from `origin/main` `88a6ebb`)** | Primary fallback model (`lunaris-v3-exp-c-yolo26s-seg`). CPU `val` & Apollo 17 benchmarked. |
| `ml/weights/yolo26n-seg.pt` | 6,719,965 | `361fbfabab285c3237700b6bb91d7ecfa602cd945fffda8dbe1242829b71e73f` | Official Ultralytics `yolo26n-seg` | Ignored (`.gitignore`) | Used locally for `E00` smoke test. |
| `ml/runs/E00_smoke_test_yolo26n/weights/best.pt` | 6,563,165 | `8453589b57962e090a35d479372e0427b88f0e0858aea0468766aec706701dee` | `E00` synthetic 1-epoch smoke test | Ignored (`.gitignore`) | Pipeline smoke verification only; no scientific accuracy. |
| `ml/runs/E00_smoke_test_yolo26n/weights/last.pt` | 6,563,165 | `753fa5b9c2f711a50ccd318f65dbee3ddeae571a89680e37e41e2c2d3656c1f6` | `E00` synthetic 1-epoch smoke test | Ignored (`.gitignore`) | Local `E00` checkpoint only. |
| `runs/stage02b/EXP-A_yolo26s-seg_20261207T154401Z/train/weights/{best,last}.pt` | — | — | `yolo26s-seg.yaml` (2 ep) | **Missing** (excluded by `*.pt`) | Resides on teammate RTX 5070 machine. |
| `runs/stage02b/EXP-A_yolo26s-seg_20261207T154808Z/train/weights/{best,last}.pt` | — | — | `yolo26s-seg.yaml` (100 ep) | **Missing** (excluded by `*.pt`) | Resides on teammate RTX 5070 machine. |
| `runs/stage02b/EXP-B_yolo26s-seg_20261207T172232Z/train/weights/{best,last}.pt` | — | `65582c20f692c0007599350702d0c79d277012a43dc88ab686ec6eefdd44d473` (`best.pt` in `EXP-C` metadata) | `yolo26s-seg.yaml` (100 ep) | **Missing** (excluded by `*.pt`) | `test_11` explicitly skips when absent; transfer from RTX 5070 workstation if needed locally. |

---

## 2. Scientific Datasets, Apollo 17 Assets & Verified Backups (`C:\FILES\LUNARIS`)

- **Reconstructed Teammate Datasets (`scientific_data/prepared/`, `.gitignore`d):**
  - `lunar_manual_v1`: `651` PNG + `651` TXT, `manifest.csv` SHA-256 `e20a5cc714c8c1296c09eaaddc0a8d548dcc1984f5f1d6fbc70365a33a58df50`
  - `lunar_mixed_v1` & `lunar_finetune_v1`: `4,677` PNG + `4,677` TXT each, `manifest.csv` SHA-256 `80ad793bc406f1c24744e709f3b152475f5cf07dee7241518951a846f276e120`
  - `shared_evaluation_v1`: `98` PNG + `98` TXT (`44` val, `54` test), fingerprint `9285211dbf30e3620b5e2aa7594d8bbf77f8e48c8859381720d17e01d063b407`
- **Preserved `idxy` Track (`scientific_data/prepared_local_idxy/`, `.gitignore`d):** `35` val / `39` test / `553` manual / `4,564` mixed, plus manifests in `scientific_data/manifests/tracks/local_idxy/`.
- **Extracted Zenodo 14250874 (`scientific_data/extracted/`, `.gitignore`d):** `9,960` files intact (`4,976` source images/labels).
- **Apollo 17 Reference Imagery & DEM (`scientific_data/sample_regions/apollo17/`, `.gitignore`d):**
  - `imagery/orthomosaic.tif`: `532,202` bytes, SHA-256 `0cb4a4ce8ad3fc9deda0bdcee0a672d711834d878737aed92e51bae711cddaf3` (`840x840` px, `uint8`, `0.6 m/px`, `504x504 m`, `IAU_2015:30100`).
  - `dem/` (`dtm`, `coverage`, `slope` `.tif` files at `2.0 m/px`, `252x252` px) + `validation_report.json` (`valid: true`, disjoint from Bouldering2024).
- **Verified Local Backup ZIPs (`testzip() == None`):**
  - `LUNARIS_AUDIT.zip`: `452,607` bytes, `3` files
  - `COLAB_READY/LUNARIS_TRAINING_BUNDLE.zip`: `76,728,967` bytes, `1,516` files (pre-sync `idxy` track; rebuild via `python -m ml.training.build_colab_ready` if needed for Colab fallback)
  - `ml/dist/lunaris_colab_bundle.zip`: `732,131` bytes, `103` files

---

## 3. Colab Support Modules (`C:\FILES\LUNARIS`)

- `ml/notebooks/LUNARIS_Stage02_Training.ipynb` & `ml/training/{colab_bundle.py, build_colab_ready.py}` — Updated to import `ml.training.colab_preflight` and verified via clean ZIP build & unpack test (`tests/test_stage02_registry_colab.py`).
