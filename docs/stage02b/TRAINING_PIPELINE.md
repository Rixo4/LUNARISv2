# LUNARIS V3.0 — Stage 02B Training Pipeline Architecture

**Status:** `PIPELINE_IMPLEMENTED_TRAINING_LOCKED`  
**Safety Gate:** Requires `READY_FOR_STAGE_02B` from `python -m ml.training.readiness` before any live training.

---

## 1. Module Overview

- `ml/training/model_registry.py` — Defines `yolo26s-seg` (primary), `yolo11s-seg` (comparison), and `bouldernet_mask_rcnn` (optional research comparator), and checks Ultralytics compatibility without downloading weights.
- `ml/training/preflight.py` — Enforces `READY_FOR_STAGE_02B`, verifies dataset YAML (`nc=1`, `0: boulder`), and blocks training if `correction_requested`, `unresolved`, or `pending` evaluation tiles exist.
- `ml/training/engine.py` — Orchestrates `EXP-A`, `EXP-B`, and two-stage `EXP-C` with configurable hyperparameters, deterministic seeding, GPU/VRAM monitoring, and hard safety-gate enforcement.
- `ml/training/runner.py` — CLI entrypoint (`python -m ml.training.runner --experiment EXP-A --model yolo26s-seg --dry-run`).
- `ml/training/metrics.py` — Computes Precision, Recall, F1, `mAP@0.50`, `mAP@0.50:0.95`, mask/polygon IoU, confusion matrices, boulder-size bands, and geographic-group metrics.
- `ml/training/evaluator.py` — Produces validation and held-out test reports while prohibiting `split="test"` during `tuning_mode=True`.
- `ml/training/experiment_manager.py` — Manages unique run directories, resolved configs, dataset fingerprints, checkpoint manifests, metrics, and cross-run comparisons.

---

## 2. Dry-Run Verification (No Training / No Weight Downloads)

```powershell
.\.venv-train\Scripts\python.exe -m ml.training.runner --experiment EXP-A --model yolo26s-seg --dry-run
.\.venv-train\Scripts\python.exe -m unittest discover -s tests -v
```
