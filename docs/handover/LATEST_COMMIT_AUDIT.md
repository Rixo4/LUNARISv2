# LUNARIS V3.1 — Latest GitHub Commit Audit (`88a6ebb`)

## 1. Commit Metadata

- **Remote:** `https://github.com/SHRIHARI1509/Lunaris.git`
- **Branch:** `main` (`origin/main`, sole branch in remote)
- **Latest Commit SHA:** `88a6ebb801b134ee080ec68f58b94f62d8dcf3d4`
- **Parent Commit SHA:** `c0790bf192cb5906adf21a5730fe38324a96df05` (`stage 1 finished`, `2026-12-01 23:59:09 +0530`)
- **Author:** `SHRIHARI1509 <shrihari.gvt15@gmail.com>`
- **Author Timestamp:** `2026-12-08 20:51:41 +0530`
- **Commit Message:** `Complete Stage 02A/02B pipeline, EXP-C training, and live model`
- **Diff Size vs `c0790bf`:** `281` files changed (`269` added, `12` modified, `0` deleted)
- **Git LFS Status:** No `.gitattributes` present (`False`), `git lfs ls-files` returned empty. The `EXP-C` weight file (`23,317,085` bytes) is stored directly as a standard Git blob, not an LFS pointer.

---

## 2. Inventory of Commit `88a6ebb` Changes

### Modified Files (12)
- `.gitignore` (added `.venv-train/`, removed `ml/dist` patterns; added `*.pt`, `*.pth`, `*.tif`, `*.tiff`, `*.zip`)
- `ml/datasets/stage01c.py` (added append-only `append_review_decision`, timestamp-ordered `load_review_decisions`, `approved_no_change` record loading, correction overlay SHA-256 verification)
- `ml/review_app/app.py` & `ml/review_app/static/index.html` (added session auth integration, `evaluation_val`/`evaluation_test`/`correction_val`/`correction_test` queue filters, polygon correction & no-change adjudication endpoints)
- `scientific_data/manifests/experiment_dataset_manifest.json` (updated with `192/192` approved state)
- `scientific_data/manifests/source_review.csv`
- `scientific_data/manifests/review/annotation_corrections.json` (64 records: 62 historical/no-change-like notes + 2 `polygon_correction` entries for `M104827900_0637_image.png`)
- `scientific_data/manifests/review/review_decisions.csv` (192 rows, all `approved`, `rix=129`, `oxo=63`)
- `scientific_data/manifests/review/review_progress.json`
- `scientific_data/manifests/review/review_queue.csv`
- `tests/test_stage01c.py`
- `tests/test_stage02a.py`

### Added Code, Env, Configs, and Tests
- **Stage 02A/02B Python Modules:** `ml/training/{__init__.py, engine.py, runner.py, evaluator.py, metrics.py, experiment_manager.py, model_registry.py, preflight.py, readiness.py, stage02a_audit.py}`
- **Review Security/Corrections:** `ml/review_app/{auth.py, corrections.py}`
- **Configs:** `ml/configs/{dataset_manual.yaml, dataset_mixed.yaml, dataset_finetune.yaml, training_baseline.yaml, experiment_a.yaml, experiment_b.yaml, experiment_c.yaml}`
- **Environment:** `ml/environment/{environment.yml, requirements.in, requirements.txt, setup_training.ps1, verify_environment.py, environment_report.json}`
- **Tests:** `tests/{test_review_app.py, test_stage02a_remediation.py, test_training_pipeline.py}`

### Added Documentation & Training Run Artifacts
- `docs/stage02a/` (24 files: leakage audit, provenance verification, evaluation fingerprint, G0 remediation & verification, readiness report)
- `docs/stage02b/` (3 files: `TRAINING_PIPELINE.md`, `implementation_report.json`, `final_model_record.json`)
- `scientific_data/manifests/review/{corrected_labels/M104827900_0637_image_v1.txt, corrected_labels/M104827900_0637_image_v2.txt, evaluation_correction_queue.csv, evaluation_correction_report.json, review_audit_log.jsonl, reviewers.json}`
- `runs/stage02b/` (207 files across `EXP-A_yolo26s-seg_20261207T154401Z`, `EXP-A_yolo26s-seg_20261207T154808Z`, `EXP-B_yolo26s-seg_20261207T172232Z`, `EXP-C_yolo26s-seg_20261208T133624Z`, and `eval_checks/*` PNGs)
- **Single Committed Checkpoint Blob:** `runs/stage02b/EXP-C_yolo26s-seg_20261208T133624Z/stage2_manual/weights/best.pt` (`23,317,085` bytes; SHA-256 `373073D0B41B710206278D541D7EDC17D552C3FDAF4989C537058FA4EA9FF645`)

---

## 3. Audit Findings & Discrepancies in `88a6ebb`

1. **`readiness.py` Destructive Side Effect on Fresh Clone:** Running `python -m ml.training.readiness` (default `run_audits=True`) overwrites 7 committed JSON files in `docs/stage02a/` with `BLOCKED` status on any checkout lacking git-ignored `scientific_data/prepared/`. (Detected and restored cleanly during sync.)
2. **`EXP-B` `best.pt` Referenced in Code & Tests but Omitted from Commit:** `ml/configs/experiment_c.yaml` and `tests/test_training_pipeline.py::test_11_exp_c_checkpoint_reuse_and_skipped_stage1` read `runs/stage02b/EXP-B_yolo26s-seg_20261207T172232Z/train/weights/best.pt`, which was ignored by `*.pt` and not force-committed.
3. **`checkpoint_manifest.json` Epoch Field Bug in `engine.py`:** `engine.py` line 329 writes `epoch=cfg.epochs` (`100`) unconditionally rather than reading best/completed epochs (`EXP-C` stopped early at epoch `21`, best fitness at epoch `1`). This is accurately noted in `docs/stage02b/final_model_record.json`.
4. **Evaluator Module Unused in Official `eval_checks/`:** `ml/training/evaluator.py` and `ml/training/metrics.py` implement Shapely polygon mAP and boulder-size/geographic stratification, but `final_model_record.json` metrics came from Ultralytics `model.val()` (`runs/stage02b/eval_checks/`) rather than `EvaluationEngine` size-stratified JSON outputs (no `metrics.json` or size-band CSVs were committed inside `runs/stage02b/`).
