# LUNARIS V3.1 — Independent Evaluation Protocol (Post-`EXP-C`)

**Workspace:** `C:\FILES\LUNARIS`  
**Effective Date:** `2026-12-08`  
**Status:** **GOVERNANCE LOCKED — Unseen Independent Test Required Before Final G1 Sign-Off**

---

## 1. Current Evaluation Exposure & Honest Limitations

1. **Historical `shared_evaluation_v1/test` (`54` tiles, `3,536` GT) Already Observed Once:**
   - `lunaris-v3-exp-c-yolo26s-seg` was evaluated once on `shared_evaluation_v1/test` (`box mAP50 = 0.59298`, `mask mAP50 = 0.28664`, `docs/stage02b/final_model_record.json`).
   - Any reuse of `shared_evaluation_v1/test` to tune hyperparameters, select architectures, pick confidence thresholds, or choose inference profiles would leak test knowledge.
2. **`25` High-Priority Annotation Disagreements Across `val`/`test`:**
   - Local review (`idxy`) vs GitHub review (`rix`/`oxo`) disagree on `9` `val` tiles and `15` `test` tiles plus `1` label edit (`disagreement_queue.csv`).
3. **Apollo 17 GeoTIFF Crop (`scientific_data/sample_regions/apollo17/`) Separation & Gap:**
   - **Geographically Independent:** Centered at `20.19° N, 30.77° E`, **`629.33 km`** away from the nearest Bouldering2024 source (`M139694087LE` in `moon_censorinus`, `train`) under `IAU_2015:30100` (`R=1,737,400 m`).
   - **Limitation:** Apollo 17 currently provides orthomosaic (`0.6 m/px`, `840x840`) + DTM/slope/coverage (`2.0 m/px`, `252x252`) only and has **no human ground-truth boulder polygons** yet.
4. **External Research Candidates Not Yet Audited:**
   - `Zenodo 22054032` (harmonized 46-region database) and `Zenodo 23232738` (circumpolar inventory) listed in `TECHNICAL_LOCK.md` §2 have not yet been downloaded, license-verified, or checked for footprint overlap against Bouldering2024.

---

## 2. Mandatory Multi-Tier Evaluation Protocol (`E01`, `E02`, `E04`, `E05`, `E08`)

### Tier 1 — Development, Selection & Calibration (`val` Only, Zero `test` Access)
- **Dataset:** `shared_evaluation_v1/val` (`44` tiles) and its non-conflicting consensus core (`34` unanimous identical tiles).
- **Enforced Guard:** `ml/training/experiment_runner.py` blocks `split="test"` during training/model selection and saves `validation_results.json` strictly from `split="val"`. `ml/training/runner.py --mode train` prohibits `--eval-split test`.
- **Use For:** Architecture comparison (`E01` vs `E05` vs `E08`), resolution (`E01` `640` vs `E02` `1024`), fine-tuning LR (`E04` `0.0002`), out-of-fold Isotonic/Platt calibration, and profile choice (`quick_scan` / `regional_scan` / `precision_scan`).

### Tier 2 — Controlled Re-Comparison Against Historical `EXP-C` Baseline
- Only AFTER selecting the single best `E01`/`E02`/`E04`/`E05`/`E08` candidate on `val`, run **identical evaluation methodology** (`ml/evaluation/metrics.py` continuous vector polygon IoU + Ultralytics frozen `val/test` settings `max_det=1000, conf=..., imgsz=...`, plus unified `val` size-band recall `1–3`, `>3–5`, `>5–10`, `>10 px` & ECE) on `shared_evaluation_v1/test` (`54` tiles + `39`-tile unanimous core) strictly as a historical benchmark comparison against `EXP-C`.
- **Must explicitly disclose** that `shared_evaluation_v1/test` was previously observed once by `EXP-C`.

### Tier 3 — True Unexposed Independent Final Evaluation (`shared_evaluation_v2` / Independent Manual AOI)
Before declaring unconditional **G1** release generalization:
1. Complete independent third-reviewer adjudication of the `25` conflicted tiles in `http://127.0.0.1:8765/?queue=disagreement_eval` -> version separately under `scientific_data/manifests/tracks/reconciled_v2/` without overwriting `EXP-C` `shared_evaluation_v1/`.
2. Acquire & human-annotate at least one geographically disjoint unexposed evaluation crop (e.g., manual boulder polygon annotation on the `629.33 km`-separated Apollo 17 `504x504 m` orthomosaic, or an audited non-overlapping subset of `Zenodo 22054032` / PDS LROC NAC verified against `geographic_groups_v2.csv`).
3. Evaluate the single frozen post-`EXP-C` winner **once** on that unexposed test set without further tuning.
