# LUNARIS V3.1 — Stage 05 Final Performance & Benchmark Report

**Source:** `docs/stage05/stage05g_acceptance_metrics.json` (Production Build `next start` + Offline FastAPI Backend, Chrome `158.0.8127.108`)

---

## Latency Benchmarks (`n = 3` Samples per Workflow Navigation Action)

| Metric | `n` | Samples (ms) | Median (ms) | p95 (ms) |
| --- | --- | --- | --- | --- |
| Entry Page Load (`/` + `API READY`) | 3 | `2837, 3612, 2712` | **`2,837 ms`** | **`3,612 ms`** |
| Workspace Init (`/workspace` -> `237/237` loaded) | 3 | `1174, 1147, 566` | **`1,147 ms`** | **`1,174 ms`** |
| Switch to 2D Regional Canvas (`2`) | 3 | `1100, 733, 764` | **`764 ms`** | **`1,100 ms`** |
| Switch to DEM 3D WebGL Terrain (`3`) | 3 | `1049, 1016, 1013` | **`1,016 ms`** | **`1,049 ms`** |
| Select Boulder (`orthomosaic_b0001` inspection) | 1 | `349` | **`349 ms`** | — |
| Dynamic Hazard Threshold Recalculation UI | 1 | `457` | **`457 ms`** | — |
| Generate `LUNARIS_ANALYSIS.zip` (`4,660.8 KiB`) | 1 | `25540` | **`25,540 ms`** | — |

## Memory & Bundle Footprint
- **Chrome Heap After Full E2E Session:** `62.5 MiB` used / `82.1 MiB` total (`performance.memory`)
- **Production Bundle Sizes:** `/` `3 kB` (`140 kB` First Load), `/workspace` `190 kB` (`326 kB` First Load), shared chunks `103 kB`
- **Post-Terminal Job Polling Overhead:** `0` HTTP `/v1/jobs/` requests in `4,500 ms` after export completion
- **HTTP 429 Errors:** `0` across sequential multi-pass Chrome + Microsoft Edge runs (`LUNARIS_RATE_LIMIT_REQUESTS_PER_MIN=1200` for `LOCAL_DEMO`)
