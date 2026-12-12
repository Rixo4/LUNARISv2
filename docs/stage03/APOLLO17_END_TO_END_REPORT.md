# LUNARIS V3.1 — Apollo 17 Unified End-to-End Engine Report

**Command:** `.venv-ml\Scripts\python.exe -m science.pipelines.apollo17_end_to_end_demo`  
**Output Summary:** [apollo17_end_to_end_summary.json](file:///C:/FILES/LUNARIS/science/reports/apollo17_end_to_end_v1/apollo17_end_to_end_summary.json)

## 1. Execution Verification (`ai_inference_runs_executed = 0`)
- **Engine Initialization:** `18.815 ms`
- **`Essential` (`apollo17_essential`):** `9,265.527 ms`, `237` boulders reused, `COMPLETED_WITH_LIMITATIONS` (`G1` pending).
- **`Scientific` (`apollo17_scientific` cold / `apollo17_scientific_warm` warm):** `9,313.912 ms` / `6,762.277 ms`.
- **`Research` (`apollo17_research`):** `13,865.776 ms`, `COMPLETED_WITH_LIMITATIONS` (`SOLAR_GEOMETRY_UNAVAILABLE` graceful abstention, `237` null heights, `DESCRIPTIVE_ONLY` population).
- **Dynamic Threshold Recalculation:** `115.382 ms` (zero AI re-run).
- **Mission Switches:** `small_rover (0.3 m) -> UNSUPPORTED`, `large_lander (4.0 m) -> INSUFFICIENT_EVIDENCE` (`133.653 ms`).
- **Inspections:** `inspect_boulder("orthomosaic_b0001")` (`1.868 ms`), `inspect_cell(100, 100)` (`0.302 ms`).
- **Human Verification Demo (`is_demonstration_only = true`):** Revision `rev_0001_def420cb` (`10,811.339 ms`), restored to `rev_0000_ai_baseline` (`10,937.070 ms`, `baseline_immutable_intact = true`, `invariant_errors = []`, `restored_count = 237`).
- **Export Verification (`LUNARIS_ANALYSIS/` + `.zip`):** `17,190.790 ms`, `24` artifacts exported, **`all_sha256_checksums_verified = true`** (`23` checksum entries).
- **Host Peak Memory (`tracemalloc`):** `269.443 MB` across full multi-mode execution (measured locally on Windows Python host; excludes browser/network overhead).
