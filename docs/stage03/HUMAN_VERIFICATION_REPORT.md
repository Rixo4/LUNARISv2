# LUNARIS V3.1 — Stage 03G Human Verification & Audit Report

## 1. Workflow Isolation
`science/verification/` implements **post-analysis human review & catalogue correction** for lunar hazard mapping. It is strictly separate from Stage 02 dataset annotation adjudication (`ml/review_app/`, `disagreement_queue.csv`).

## 2. Supported Verification Actions & Non-Fabrication Rules
- `accept_detection` — flags acceptance (`HUMAN_ACCEPTED_NOT_INDEPENDENT_GROUND_TRUTH`)
- `reject_false_positive` — removes from active hazard catalogue while preserving immutable baseline AI snapshot
- `edit_polygon` — re-computes `LunarLocalAEQD` geometry & DEM attributes; preserves `original_ai_polygon_px` and `original_ai_confidence_raw`
- `add_missed_boulder` — computes exact physical geometry with **`confidence_raw = null`** and **`confidence_calibrated = null`** (`HUMAN_ADDED_NO_AI_CONFIDENCE`) — never fabricates AI scores
- `mark_uncertain`, `mark_unusable_area`, `add_note`, `restore_revision`

## 3. Apollo 17 Demonstration Verification Audit
Executed clearly tagged `is_demonstration_only = true` batch (`rev_0001_def420cb`, 7 actions covering all action classes), verified downstream abundance recalculation (`3,989.3341 m^2 -> 4,142.3221 m^2` with zero AI inference runs), and restored cleanly back to `rev_0000_ai_baseline` (`baseline_immutable_intact = true`, `invariant_errors = []`, `restored_count = 237`). Canonical Apollo 17 files remain completely unaltered.
