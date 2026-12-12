# LUNARIS V3.1 — Remaining Tasks Summary

Aligned to the seven-stage architecture (`Stage 01`–`Stage 07`) in `C:\FILES\LUNARIS`. See [NEXT_DEVELOPMENT_PLAN.md](NEXT_DEVELOPMENT_PLAN.md) and [STAGE02_COMPLETION_REPORT.md](STAGE02_COMPLETION_REPORT.md) for full details.

## Open Work Items
1. **Stage 01 Conflict Closure:** Adjudicate `25` high-priority evaluation conflicts in `scientific_data/manifests/review/disagreement_queue.csv` via an independent tie-breaker reviewer.
2. **Stage 02 GPU Comparator & Mask-Fidelity Runs (Teammate RTX 5070 Priority):** Run `E01` (`yolo26s-seg.pt`, `640`, `mask_ratio=2`), `E05` (`yolo11s-seg.pt` locked comparator), `E02` (`1024`, `mask_ratio=1`), `E04` (low-LR `0.0002`), and `E08` (`yolo26m-seg.pt`).
3. **Stage 02 Validation & Calibration Gate:** Benchmark new GPU checkpoints on `val`, pick calibrated threshold (`Isotonic`/`Platt`), evaluate frozen test once per [ANNOTATION_DISAGREEMENT_REPORT.md](ANNOTATION_DISAGREEMENT_REPORT.md), and formally verify **G1**.
4. **Stage 03 — Geospatial, Hazard & Uncertainty Intelligence:** Combine calibrated physical boulder polygons with Apollo 17 `dtm`/`slope`/`coverage` rasters (`IAU_2015:30100`).
5. **Stage 04 — Backend, APIs & Infrastructure:** Implement API V1 routes in `backend/main.py` + worker pipeline.
6. **Stage 05 — Frontend & Interactive Lunar Mission Control:** Build Next.js + CesiumJS lunar UI in `frontend/`.
7. **Stage 06 — Advanced Landing & Mission Intelligence:** Build lander pose search, Monte Carlo / Sobol risk simulation, and A* rover routing.
8. **Stage 07 — Integration, Scientific Validation & Deployment:** Execute `G2`–`G7` validation, Docker Compose bundling, and final audit.
