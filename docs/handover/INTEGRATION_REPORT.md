# LUNARIS V3.1 — Integration Report (`C:\FILES\LUNARIS`)

## 1. Consolidation Summary
- **Active Development Workspace:** `C:\FILES\LUNARIS` (all development consolidated here).
- **Backup Preservation:** Local pre-sync `idxy` work committed to `backup/local-idxy-stage02` (`63cf6c6`); original `main` untouched at `c0790bf`; local `idxy` manifests saved under `scientific_data/manifests/tracks/local_idxy/`; local `idxy` prepared datasets preserved at `scientific_data/prepared_local_idxy/`.
- **Active Integration Branch:** `integration/stage02-sync` branched directly from fetched `origin/main` (`88a6ebb801b134ee080ec68f58b94f62d8dcf3d4`).
- **Synchronization Source (`C:\FILES\LUNARIS_SYNC`):** Transferred verified Stage 02 inference, evaluation, registry, notebook, utility, and handover files into `C:\FILES\LUNARIS`. `C:\FILES\LUNARIS_SYNC` preserved untouched pending explicit deletion approval.

## 2. Dataset Reconstruction & Checksum Fix
- Fixed Windows CRLF checkout corruption on `scientific_data/manifests/review/corrected_labels/M104827900_0637_image_v2.txt` by restoring exact LF bytes from `origin/main` blob and adding `.gitattributes` (`text eol=lf` for `corrected_labels/*.txt`).
- Re-exported teammate's exact `192/192` datasets into `C:\FILES\LUNARIS\scientific_data\prepared\` from `extracted/`:
  - `lunar_manual_v1` `manifest.csv` SHA-256: `e20a5cc714c8c1296c09eaaddc0a8d548dcc1984f5f1d6fbc70365a33a58df50` (exact match to `EXP-A`/`EXP-C` `run_metadata.json`).
  - `lunar_mixed_v1` & `lunar_finetune_v1` `manifest.csv` SHA-256: `80ad793bc406f1c24744e709f3b152475f5cf07dee7241518951a846f276e120` (exact match to `EXP-B` `run_metadata.json`).
  - `shared_evaluation_v1` fingerprint: `9285211dbf30e3620b5e2aa7594d8bbf77f8e48c8859381720d17e01d063b407` (exact match to `docs/stage02a/evaluation_fingerprint.json`).

## 3. Code & Bug Fixes Applied Inside `C:\FILES\LUNARIS`
1. **Checkpoint Manifest Epoch Bug (`ml/training/engine.py`, `ml/training/experiment_manager.py`):** Fixed `record_checkpoint_manifest` so `_inspect_stage_epochs()` parses `results.csv` to record actual `completed_epochs` (`epoch`), `best_epoch`, and `configured_epochs`, instead of unconditionally writing configured `cfg.epochs`. Verified with `test_12_checkpoint_manifest_records_actual_completed_epochs`.
2. **Non-Destructive Readiness Check (`ml/training/readiness.py`):** Stopped `evaluate_training_readiness` and `python -m ml.training.readiness` from overwriting historical `READY_FOR_STAGE_02B` reports in `docs/stage02a/` when external datasets are absent (`--run-audits` and `--write` opt-in flags added). Verified with `test_13_readiness_preserves_verified_report_when_external_artifacts_missing`.
3. **Justified Fixture Skip (`tests/test_training_pipeline.py`):** Updated `test_11_exp_c_checkpoint_reuse_and_skipped_stage1` to skip explicitly only when uncommitted `EXP-B` `best.pt` is absent from disk, rather than failing with `FileNotFoundError`.
4. **RTX 5070 GPU Experiment Parameters (`ml/training/experiment_runner.py`, `ml/configs/experiments/E01,E02,E04,E05,E08.yaml`):** Added `lr0`, `lrf`, `cos_lr`, and `warmup_epochs` translation support and configured `batch=4`/`2` defaults prioritizing teammate's RTX 5070 Laptop GPU (`8123` MB VRAM).
