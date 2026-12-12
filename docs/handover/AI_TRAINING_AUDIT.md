# LUNARIS V3.1 — AI Training Scientific & Engineering Audit

## 1. Execution Environment Verified in Run Metadata

- **GPU:** NVIDIA GeForce RTX 5070 Laptop GPU (`8,123.44 MiB` / `8123` MB VRAM)
- **Software Stack (`ml/environment/environment_report.json`):** Windows, Python `3.11.9`, PyTorch `2.11.0+cu128`, torchvision `0.26.0+cu128`, Ultralytics `8.4.226`, rasterio `1.4.4`, shapely `2.2.0`
- **Seeds & Determinism:** `seed=42`, `deterministic=true`, `amp=true`, `cache=false`, `workers=4`, `batch=4`, `imgsz=512`, `mask_ratio=4`, `optimizer=auto` (`AdamW`, `lr0=0.002` in `args.yaml`)

---

## 2. Training Runs Completed (`runs/stage02b/`)

| Run ID | Dataset (`path`) | Init Mode | Planned / Ran Epochs | Duration (s) | Peak Val `box mAP50` (CSV) | Peak Val `mask mAP50` (CSV) | Last Ep `box/mask mAP50` | Checkpoint Present in Git |
| --- | --- | --- | --- | ---: | ---: | ---: | --- | --- |
| `EXP-A_yolo26s-seg_20261207T154401Z` | `lunar_manual_v1` (553 train) | `from_scratch_yaml` (`yolo26s-seg.yaml`) | 2 / 2 | 70.04 | 0.00018 @ ep2 | 0.00083 @ ep2 | 0.00018 / 0.00083 | No |
| `EXP-A_yolo26s-seg_20261207T154808Z` | `lunar_manual_v1` (553 train) | `from_scratch_yaml` (`yolo26s-seg.yaml`) | 100 / 100 | 2,136.46 | 0.47145 @ ep70 | 0.23816 @ ep34 | 0.45647 / 0.18177 | No |
| `EXP-B_yolo26s-seg_20261207T172232Z` | `lunar_mixed_v1` (4,579 train) | `from_scratch_yaml` (`yolo26s-seg.yaml`) | 100 / 100 | 34,233.30 (~9.51 h) | 0.62184 @ ep92 | 0.24054 @ ep73 | 0.61243 / 0.23183 | No |
| `EXP-C_yolo26s-seg_20261208T133624Z` (`stage2_manual`) | `lunar_manual_v1` (553 train) | `pretrained_local_weights` (`EXP-B best.pt`) | 100 / 21 (EarlyStop) | 451.05 | 0.60228 @ ep1 | 0.28829 @ ep6 | 0.56733 / 0.22535 | **Yes (`best.pt`)** |

*Note:* `EXP-C` set `skip_stage1_pretrain: true`, reusing `EXP-B`'s `best.pt` (`sha256: 65582c20f692c0007599350702d0c79d277012a43dc88ab686ec6eefdd44d473`), matching the intended Stage 1 mixed -> Stage 2 manual curriculum.

---

## 3. Frozen Validation Comparison & One-Time Test Results (`docs/stage02b/final_model_record.json`)

Evaluated on `shared_evaluation_v1` (`val`: `44` images / `2,803` instances; `test`: `54` images / `3,536` instances), `FP32`, `imgsz=512`, `batch=4`, `max_det=709`, `conf=0.001`, `iou=0.7`.

### Validation Split (`val`, 44 images / 2,803 instances — Used for Model Selection)

| Experiment | Box Precision | Box Recall | Box mAP50 | Box mAP50-95 | Mask Precision | Mask Recall | Mask mAP50 | Mask mAP50-95 | Fitness |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `EXP-A` | — | — | 0.47772 | 0.16572 | — | — | 0.19899 | 0.04744 | 0.21316 |
| `EXP-B` | — | — | **0.62801** | 0.22753 | — | — | 0.21310 | 0.04183 | 0.26936 |
| `EXP-C` (**Selected**) | 0.60548 | 0.62310 | 0.60900 | **0.23607** | 0.42159 | 0.36354 | **0.26841** | **0.05714** | **0.29320** |

### Held-Out Test Split (`test`, 54 images / 3,536 instances — Evaluated Once on Selected `EXP-C` Only)

| Model | Box P / R | Box mAP50 | Box mAP50-95 | Mask P / R | Mask mAP50 | Mask mAP50-95 | Fitness |
| --- | --- | ---: | ---: | --- | ---: | ---: | ---: |
| `lunaris-v3-exp-c-yolo26s-seg` | 0.61419 / 0.58888 | 0.59298 | 0.21648 | 0.40840 / 0.37245 | 0.28664 | 0.07110 | 0.28758 |

---

## 4. Direct Inspection of `EXP-C` `best.pt` (`C:\FILES\LUNARIS_SYNC` CPU Check)

- **File:** `runs/stage02b/EXP-C_yolo26s-seg_20261208T133624Z/stage2_manual/weights/best.pt`
- **Size:** `23,317,085` bytes
- **SHA-256:** `373073D0B41B710206278D541D7EDC17D552C3FDAF4989C537058FA4EA9FF645` (matches `final_model_record.json`)
- **Architecture:** `SegmentationModel`, `Segment26` head (module idx `302`), `11,434,463` parameters, `nc=1`, `names={0: 'boulder'}`.
- **Embedded Head Limit Observed:** `head.max_det == 365`, `end2end == False` inside `best.pt`. Passing `apply_head_max_det(model, 1000)` raises `Segment26.max_det` cleanly to `1000`.

---

## 5. Scientific Strengths & Limitations Observed

1. **Test Isolation Maintained:** `EXP-C` test evaluation was performed once (`evaluation_count: 1`, `used_for_selection: false`, `used_for_training: false`). No test-leakage in `EXP-A/B/C` selection.
2. **Large Box-vs-Mask Gap (`0.593` Box mAP50 vs `0.287` Mask mAP50 on test):** Three hyperparameter choices directly explain this gap and remain untested improvements:
   - `EXP-A` & `EXP-B` trained **from scratch (`yolo26s-seg.yaml`)** rather than COCO-pretrained `yolo26s-seg.pt`.
   - **`mask_ratio=4`** yields a `128x128` mask prototype grid at `imgsz=512`, coarsening `<=5 px` small boulders (`E01` specifies `mask_ratio=2`; `E02` specifies `imgsz=1024, mask_ratio=1`).
   - **`EXP-C` Stage 2 used `AdamW` with default `lr0=0.002`**, peaking immediately at Epoch 1 (`0.60228` box mAP50) and degrading thereafter until EarlyStopping at Epoch 21 (`patience=20`). Fine-tuning requires a much lower `lr0` (e.g. `1e-4` to `3e-4`) and warmup adjustment.
3. **Missing Comparative & Stratified Evaluations:** Neither `yolo11s-seg` (locked `TECHNICAL_LOCK.md` comparator) nor size-band recall (`<=5`, `5-10`, `10-20`, `>20 px`) / geographic-group breakdown / ECE calibration (`ml/evaluation/metrics.py` & `ml/training/evaluator.py`) have recorded numerical outputs in `runs/stage02b/`.
4. **Tiling Multiplier Verified on Apollo 17 (`0.6 m/px`, `conf=0.25`):** Single-pass `standard_yolo` (`512`) detected **`85`** boulders (`209.95 ms` CPU), whereas overlapping tiled (`512`, 25% overlap) detected **`237`** (`367` raw, `130` duplicates suppressed) and **SAHI** detected **`249`** boulders — confirming tiling/SAHI is essential for full-tile/orthomosaic recall.
