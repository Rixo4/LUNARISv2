# LUNARIS V3.1 — Repository Comparison (`C:\FILES\LUNARIS` vs `C:\FILES\LUNARIS_SYNC`)

- Generated on `2026-12-08` in active repository **`C:\FILES\LUNARIS`** (branch `integration/stage02-sync`).
- Consolidated from `C:\FILES\LUNARIS_SYNC` (branched off `origin/main` @ `88a6ebb`), local `backup/local-idxy-stage02` (`63cf6c6`), and common ancestor `c0790bf192cb5906adf21a5730fe38324a96df05`.

## 1. File Count Summary (Excluding `.venv*`, `.git`, Caches, Ignored Raw/Prepared Archives)

| Category | Count | Notes |
| --- | ---: | --- |
| Identical byte-for-byte | 34 | Shared Stage 01 core, metadata, base tests |
| Shared paths with different SHA-256 | 29 | 14 CRLF/LF line-ending-only diffs at `c0790bf`; 4 Stage 02 module name collisions; 11 files modified differently on both sides |
| Only in Local (`C:\FILES\LUNARIS`) | 86 | Stage 02 inference/SAHI/U07/U09, `E00`–`E12` configs, Colab bundle & notebook, `E00` smoke run, cached `yolo26n-seg.pt`, `requirements-{colab,gpu,ml,lock}.txt` |
| Only in GitHub Sync (`C:\FILES\LUNARIS_SYNC`, `88a6ebb`) | 265 | Teammate's RTX 5070 Stage 02A/02B engine/evaluator/metrics/registry, `auth.py`/`corrections.py`, `ml/environment/*`, `docs/stage02a/*`, `docs/stage02b/*`, `runs/stage02b/*` (207 files including `EXP-C` `best.pt`) |

---

## 2. Three-Way Classification of All Significant Differences

### A. Keep Teammate's Implementation (`C:\FILES\LUNARIS_SYNC` `88a6ebb`)
- **`ml/training/{engine.py, runner.py, evaluator.py, metrics.py, experiment_manager.py, model_registry.py, preflight.py, readiness.py, stage02a_audit.py}`** — Safety-gated RTX 5070 CUDA 12.8 training/evaluation pipeline with split isolation (`validate_split_policy`), audit suite, and `READY_FOR_STAGE_02B` enforcement.
- **`ml/review_app/{auth.py, corrections.py, app.py, static/index.html}` & `ml/datasets/stage01c.py`** — PBKDF2 reviewer auth (`ReviewerAuthManager`), append-only decision log, versioned polygon correction overlays (`corrected_labels/M104827900_0637_image_v1.txt`, `_v2.txt`), second-reviewer rule, and `review_audit_log.jsonl`.
- **`ml/configs/{training_baseline.yaml, experiment_a.yaml, experiment_b.yaml, experiment_c.yaml, dataset_manual.yaml, dataset_mixed.yaml, dataset_finetune.yaml}`** — Teammate's `EXP-A/B/C` configs matching completed RTX 5070 runs.
- **`ml/environment/{environment.yml, requirements.in, requirements.txt, setup_training.ps1, verify_environment.py, environment_report.json}`** — Verified Windows RTX 5070 PyTorch `2.11.0+cu128` environment.
- **`scientific_data/manifests/review/*`, `scientific_data/manifests/{experiment_dataset_manifest.json, source_review.csv, g0_readiness_report.json}`** — Authoritative review state (`192/192` approved by `rix`/`oxo`) matching the committed `EXP-C` model's training and evaluation fingerprint (`9285211dbf30e3620b5e2aa7594d8bbf77f8e48c8859381720d17e01d063b407`).
- **`runs/stage02b/*`, `docs/stage02a/*`, `docs/stage02b/*`** — Real training logs, curve PNGs, `eval_checks/` plots, `final_model_record.json`, and `EXP-C` `best.pt`.
- **`tests/{test_review_app.py, test_stage01c.py, test_stage02a.py, test_stage02a_remediation.py, test_training_pipeline.py}`** — Existing Stage 01C / Stage 02A / Stage 02B test suite.

### B. Preserve Local Implementation (Retained Safe-Touched in `C:\FILES\LUNARIS`)
- **Local `idxy` Human Review Track & Exported Datasets (`C:\FILES\LUNARIS\scientific_data\prepared\*`)** — `192` decisions by `idxy` (`153` approved, `39` rejected -> `val=35`, `test=39`, `lunar_manual_v1/train=553`, `lunar_mixed_v1/train=4,564`). Preserved untouched in `C:\FILES\LUNARIS`; **not** merged onto `integration/stage02-sync` to avoid invalidating the teammate's `shared_evaluation_v1` fingerprint (`44/54` tiles).
- **`C:\FILES\LUNARIS\scientific_data\sample_regions\apollo17\` & `extracted\` & `downloads\`** — Preserved untouched in `C:\FILES\LUNARIS`; Apollo 17 `0.6 m/px` orthomosaic verified read-only during Phase 08 validation.
- **`C:\FILES\LUNARIS\COLAB_READY\` & `ml/dist/lunaris_colab_bundle.zip` & `ml/runs/E00_smoke_test_yolo26n/` & `ml/weights/yolo26n-seg.pt`** — Preserved in `C:\FILES\LUNARIS`; binary `.pt`/`.zip` archives excluded from Git commits in `LUNARIS_SYNC`.

### C. Integrate Both (Merged onto `integration/stage02-sync` in `C:\FILES\LUNARIS_SYNC`)
- **U03 / U07 / U09 Perception & Inference Stack:** `ml/inference/{__init__.py, tiled_inference.py, measurement.py, region_refinement.py}` — Standard YOLO, native overlapping tiling, SAHI (`sahi>=0.14.0`), `STRtree` polygon IoU/IOS duplicate suppression preserving dense neighbors, `apply_head_max_det`, physical metre sizing (`Feret` & `equivalent_diameter`), missing-GSD warnings, and U09 ROI selection.
- **U07/Calibration Scientific Evaluation Suite:** `ml/evaluation/{__init__.py, metrics.py, benchmark.py}` — Size-stratified recall (`<=5`, `5-10`, `10-20`, `>20 px` and `<1`, `1-2`, `2-4`, `>4 m`), diameter MAE/bias, ECE/Brier calibration, and latency/RAM/VRAM benchmarking.
- **Registry, Experiments `E00`–`E12`, Utils, Colab Runner:** `ml/configs/experiments/{experiment_registry.json, E00..E12.yaml}`, `ml/configs/models/*`, `ml/configs/augmentations/*`, `ml/utils/{env.py, provenance.py, seeding.py}`, `ml/training/{checkpoint_manager.py, experiment_runner.py, train.py, smoke_test.py, colab_bundle.py, build_colab_ready.py}`, `ml/notebooks/LUNARIS_Stage02_Training.ipynb`, `ml/requirements-{colab,gpu,ml}.txt`, plus package `__init__.py` files.
- **Collision Resolution Adapters:** Renamed local `ml/training/preflight.py` -> `ml/training/colab_preflight.py`, local `ml/training/readiness.py` -> `ml/training/colab_readiness.py`, and local Stage 02 tests -> `tests/test_stage02_perception.py` + `tests/test_stage02_registry_colab.py`.
- **`.gitignore`:** Merged exclusions (`.venv-ml/`, `.venv-train/`, `ml/runs/`, `ml/weights/`, `ml/dist/`, `COLAB_READY/*.zip`, `*.onnx`, `*.pt`, `*.pth`, `*.tif`, `*.tiff`, `*.zip`) while preserving already-tracked `runs/stage02b/EXP-C.../best.pt`.

### D. Obsolete / Excluded from Synced Git Branch
- **`ml/requirements-lock.txt` (Windows CPU-only lockfile)** — Intentionally NOT imported into GPU/Colab requirements or synced GPU repo so CUDA dependencies are never clobbered with `+cpu` wheels.
- **`LUNARIS_AUDIT.zip`** — Local audit archive excluded.
- **14 Windows CRLF/LF line-ending differences** — Identical source content in ancestor `c0790bf`.

### E. Conflict Requiring Resolution (Documented; Not Silently Overwritten)
1. **Two Divergent Human Review Baselines (`192/192 approved` vs `153 approved / 39 rejected`)** — Cannot be blended blindly; see `DATASET_COMPATIBILITY_REPORT.md`.
2. **Stage 02B Hyperparameter Split (`EXP-A/B/C` at `imgsz=512, mask_ratio=4, scratch YAML` vs `E01–E06` at `imgsz=640/1024, mask_ratio=2/1, pretrained .pt`)** — Metrics across these two experimental protocols are not directly equivalent baselines without matched re-runs on the same `shared_evaluation_v1`.
3. **Teammate's `tests/test_training_pipeline.py` & `tests/test_review_app.py` Dependencies on Ignored Local Files** — 10 tests fail on a fresh GitHub clone until `scientific_data/extracted/`, `scientific_data/prepared/`, and `EXP-B` `best.pt` are restored or tests are guarded.

### F. Remaining Missing Artifacts in `C:\FILES\LUNARIS`
- `EXP-A` (`20261207T154401Z`, `20261207T154808Z`) and `EXP-B` (`20261207T172232Z`) `.pt` weights (excluded by `*.pt` in `.gitignore`; reside on teammate's RTX 5070 workstation).
- Locked Stage 02 comparator `yolo11s-seg` (`E05`) & improved pretrained/higher-res Stage 02 runs (`E01`, `E02`, `E04`, `E08`).
- Stage 03 (`Geospatial, Hazard & Uncertainty Intelligence`), Stage 04 (`Backend APIs` — `backend/main.py` is currently a `/health` stub), Stage 05 (`Next.js + CesiumJS Frontend`), Stage 06 (`Advanced Landing & Mission Intelligence`), and Stage 07 (`Integration, Validation & Deployment`).
