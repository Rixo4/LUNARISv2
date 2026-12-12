# Stage 07B — Consolidated Performance & Memory Evidence Register

**Audit Date:** 2026-12-10 (`Task 24`)  
**Host Environment:** Windows development laptop, Python `3.11.15` (`.venv-ml` / `.venv-geo`), CPU inference (`no NVIDIA CUDA GPU locally`), Next.js `15.5.29`, Google Chrome `158.0.8127.108` (`SwiftShader WebGL`), **offline local SQLite + filesystem demo**.  
**Scope Disclaimer:** Measurements reflect observed runs on this hardware only and do **not** claim universal GPU, multi-km scale, or cloud latency guarantees.

---

## 1. Stage 07 Fresh Measurements (`verify_stage07_fresh_and_perf.py` & `verify_stage07_browser.mjs`)

| Operation | Hardware / Dataset | Samples (`n`) | Cache / State | Median / Observed (ms) | p95 (ms) | Payload / Notes |
| --- | --- | --- | --- | --- | --- | --- |
| **API `/ready`** | Localhost FastAPI | `5` | Warm readiness cache (`30 s` TTL) | `~11.5–12` ms | `~29.4` ms | `998 B` JSON |
| **Boulder Catalogue (`limit=500`)** | Apollo 17 (`237` boulders) | `5` | Warm DB / session | `~197` ms | `~212` ms | `836,066 B` |
| **Visualization Layers (`/layers`)** | Apollo 17 (`19` layers) | `5` | Warm registry | `~62.8` ms | `~94.5` ms | `32,368 B` |
| **Landing Results (`/landing?limit=10`)** | Apollo 17 persisted | `5` | Persisted SQLite + store | `24.63` ms | `36.60` ms | `117,147 B` |
| **Touchdown Simulations (`/simulations?limit=10`)** | Apollo 17 persisted | `5` | Persisted SQLite + store | `62.62` ms | `84.22` ms | `483,740 B` |
| **Scenario Comparisons (`/comparisons?limit=10`)** | Apollo 17 persisted | `5` | Persisted SQLite + store | `28.64` ms | `31.12` ms | `12,512 B` |
| **Mission Capabilities (`/mission-capabilities`)** | Apollo 17 | `5` | Live dependency probe | `231.78` ms | `343.02` ms | `8,727 B` |
| **Mission Overview (`/mission-overview`)** | Apollo 17 | `5` | Persisted bundle assembly | `296.78` ms | `382.89` ms | `632,651 B` |
| **Mission Report (`/mission-report`)** | Apollo 17 | `5` | Persisted bundle assembly | `284.17` ms | `1,066.22` ms | `621,704 B` |
| **Dynamic Hazard Recalculation (Chrome E2E)** | Apollo 17 (`2.0 -> 2.2 m`) | `1` UI round-trip | Warm evidence cache (`0` AI runs) | **`489`** ms | — | `verify_stage07_browser.mjs` |
| **Workspace Initialization (Chrome E2E)** | Apollo 17 (`237` boulders, `2D`/`3D`) | `1` | Warm server | `8,632` ms | — | Full initial load + hydrate |
| **Browser Memory (`usedJSHeapSize`)** | Chrome `158` after 15-step workflow | `1` | Production Next.js build | **`37.4 MiB`** | — | `0` console errors, `0` failed HTTP |
| **Fresh Image Upload (`POST /v1/datasets/upload`)** | `Fresh3` (`500x500` PNG, Tier B) | `1` | Cold Tier B ingest | `307.06` ms | — | `ds_2f7968bebe06` |
| **Fresh Image End-to-End (`EXP-C` `quick_scan`)** | `Fresh3` (`500x500` `0.60 m/px`) | `1` | Cold (`reuse_cached_detections=False`) | `27,624.32` ms | — | `56` boulders detected (`CPU`) |
| **Fresh Image Hazard Recalc (`boulder_only`)** | `Fresh3` (`56` boulders) | `1` | Warm (`ai_inference_reexecuted=False`) | **`106.36`** ms | — | `hazard_version: 2` |

---

## 2. Reusable Baseline Benchmarks Observed Across Verified Reports

- **Model Inference (`docs/stage02b/exp_c_validation_benchmark.json`, `EXP-C` CPU, `44` `val` tiles):**
  - `standard_yolo` (`512`, `quick_scan`): mean `331.1 ms` (`p50 = 211.38 ms`, `p95 = 390.33 ms`)
  - `adaptive_multiscale` (`precision_scan`): mean `2,093.6 ms`
  - Apollo 17 `840x840`: `standard_yolo` `210 ms`, `overlapping_tiled_native` (`regional_scan`, `237` dets) `835 ms`
- **Unified Science Engine (`docs/stage03/STAGE03G_READINESS.json`, Apollo 17):**
  - `engine_init_ms`: `18.815 ms`; `essential_cold_ms`: `9,265.5 ms`; `scientific_warm_cache_ms`: `6,762.3 ms`; `boulder_inspect_ms`: `1.868 ms`; `cell_inspect_ms`: `0.302 ms`; `threshold_recalculation_ms`: `115.382 ms`; Python `tracemalloc` peak `269.443 MB`.
- **Stage 06 Simulation & Comparison (`docs/stage06/STAGE06DE_PERFORMANCE_REPORT.md` & `STAGE06FG_READINESS.json`):**
  - `PCG64` `N=10,000`: `1.989 ms`; Scrambled `Sobol` `8,192 x 4`: `10.357 ms`; Exact SE(2) batch (`N=10,000`): `1,480.572 ms` (`6,754.1 checks/s`).
  - Exploratory two-stage MC (`1.0 m / 15°` `STAGE06FG_READINESS.json` live run): `94,237.773 ms` cold two-stage / `2,187 ms` warm cached UI reload; `tracemalloc` peak `13.10 MiB`.

---

## 3. Full Python Pytest Collection Timing Analysis (`Task 00 / Task 25` Investigation)

- Running `.venv-ml\Scripts\python.exe -m pytest tests/ science/tests/ backend/tests/` collects **`220` items** (~35 minutes on CPU in baseline `task-5008`) because `10` thin re-export wrapper files inside `tests/test_stage03*.py` and `tests/test_stage04*.py` mirror `science/tests/` and `backend/tests/`, causing those tests to run twice when all three paths are passed together.
- Per Stage 07 Task 25 strict non-weakening rules, all `220` items remain intact (no tests deleted or weakened). Note that running `pytest tests/` alone covers all unique suites + wrapper modules once, whereas passing all three directories reproduces the full `220`-item baseline.
