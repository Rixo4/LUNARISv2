# LUNARIS V3.1 — RTX 5070 GPU Workstation Training Guide

**Active Repository:** `C:\FILES\LUNARIS` (`integration/stage02-sync`)  
**Target GPU:** NVIDIA GeForce RTX 5070 Laptop GPU (`8,123` MB VRAM, CUDA `12.8`)  
**Policy:** Keep `test` isolated (`val`-only selection). Never launch full-scale training on CPU. Google Colab (`ml/notebooks/LUNARIS_Stage02_Training.ipynb`) remains an optional fallback only.

---

## 1. Repository Synchronization (`RTX 5070 Workstation`)
```powershell
cd C:\FILES\LUNARIS
git fetch origin
git checkout integration/stage02-sync
git pull origin integration/stage02-sync
git log -n 3 --oneline
```

## 2. Environment & Dependencies (`Preserve Torch 2.11+cu128`)
```powershell
.\ml\environment\setup_training.ps1
.\.venv-train\Scripts\python.exe -m pip install "sahi>=0.14.0,<0.16.0" "scikit-image>=0.24.0" "scikit-learn>=1.5.0" "pandas>=2.2.0" "tensorboard>=2.18.0" "pytest>=8.0.0"
.\.venv-train\Scripts\python.exe ml\environment\verify_environment.py
```

## 3. Dataset Preparation & Checksum Verification
If `scientific_data\prepared\` is not yet populated on the workstation (or needs verification):
```powershell
# Reconstruct exact 192/192 approved YOLO datasets from extracted/
.\.venv-train\Scripts\python.exe -m ml.datasets.stage01c --export-only
.\.venv-train\Scripts\python.exe -m ml.training.readiness
```
Verify SHA-256 matches `docs/stage02a/evaluation_fingerprint.json`:
- `lunar_manual_v1/manifest.csv`: `e20a5cc714c8c1296c09eaaddc0a8d548dcc1984f5f1d6fbc70365a33a58df50`
- `lunar_mixed_v1/manifest.csv`: `80ad793bc406f1c24744e709f3b152475f5cf07dee7241518951a846f276e120`
- `shared_evaluation_v1`: `9285211dbf30e3620b5e2aa7594d8bbf77f8e48c8859381720d17e01d063b407`

## 4. Pre-Launch GPU & Gate Verification
```powershell
.\.venv-train\Scripts\python.exe -m ml.training.train --exp E01 --preflight-only
.\.venv-train\Scripts\python.exe -m ml.training.train --exp E05 --preflight-only
```

## 5. Priority 1 Experiments (Run First — Required for G1 Comparator & Baseline)
Every run automatically saves `weights/{best,last}.pt`, `resolved_config.yaml`, `dataset_fingerprint.json`, `validation_results.json` (`split='val'` ONLY), `checkpoint_state.json`, and `provenance.json` inside `ml/runs/<exp>/`, leaving historical `runs/stage02b/EXP-A/B/C` untouched:

```powershell
# E01: COCO-pretrained YOLO26s-seg on manual-only (imgsz=640, mask_ratio=2, max_det=1000, seed=42, batch=4)
.\.venv-train\Scripts\python.exe -m ml.training.train --exp E01 --device 0

# E05: Locked YOLO11s-seg comparator under identical budget/seed/dataset
.\.venv-train\Scripts\python.exe -m ml.training.train --exp E05 --device 0
```

## 6. Subsequent Experiments (`After E01 & E05 Validate Cleanly on val`)
```powershell
# E02: High-res scale & mask-ratio ablation (imgsz=1024, mask_ratio=1, batch=2 w/ OOM backoff)
.\.venv-train\Scripts\python.exe -m ml.training.train --exp E02 --device 0

# E04: Two-stage low-LR curriculum fine-tuning (Stage 2 lr0=0.0002, cos_lr=true, warmup_epochs=1.0)
.\.venv-train\Scripts\python.exe -m ml.training.train --exp E04 --device 0

# E08: Higher-capacity challenger (YOLO26m-seg, imgsz=640, mask_ratio=2, batch=2)
.\.venv-train\Scripts\python.exe -m ml.training.train --exp E08 --device 0
```

*Strict Rule:* Compare all candidates using `validation_results.json` + vector polygon evaluation (`ml/evaluation/metrics.py`) on `val` ONLY. Do not evaluate `test` until final single-winner selection per [INDEPENDENT_EVALUATION_PROTOCOL.md](INDEPENDENT_EVALUATION_PROTOCOL.md).
