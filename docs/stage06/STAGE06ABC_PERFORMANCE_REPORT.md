# LUNARIS V3.1 — Stage 06A–06C Performance & Memory Benchmark Report

**Benchmark Script:** `bench_stage06_perf.py` (CPU execution in `.venv-ml`, Python `3.11.15`)  
**Dataset:** Apollo 17 Taurus-Littrow (`504 × 504` metric grid at `1.0 m` cells, `237` mapped boulders, `14,648` `UNKNOWN` cells compressed into `2,045` pairwise-disjoint STRtree rectangles)  
**Measurement Rule:** All runtime numbers measured prior to enabling `tracemalloc` so allocation tracing does not distort CPU timings; `tracemalloc` run in a dedicated final pass.

---

## 1. Stage 06A & 06B Landing & Evidence Benchmarks

| Operation | Cold / Uncached (ms) | Warm Cached (ms) | Speedup / Throughput | Key Metric Observed |
| --- | --- | --- | --- | --- |
| Apollo 17 Science Session Load (`research`) | `22,314.192` | — | — | `lunaris_a0001_9e7dc373`, `rev_0000_ai_baseline` |
| `MissionEvidenceBundle` + `STRtree` Build | `10,231.065` | `0.101` | **`101,297.7x`** | `237` boulders, `2,045` disjoint `UNKNOWN` boxes |
| Coarse Grid Generation (`2.0 m` step) | `312.907` | — | — | `63,504` centers (`54,335` survived, `9,169` pruned) |
| Exact Footprint Throughput (`250` checks) | `1,481.648` | — | **`168.7 checks/s`** | Exact body + 4 legs + buffer + `contains_xy` DEM |
| Landing Full Pipeline (`strict_scientific`) | `7,164.979` | — | — | Honest `INSUFFICIENT_EVIDENCE` (`0` poses) |
| Landing Full Pipeline (`standard_lander_4m`, `exploratory`) | `7,604.289` | `32.705` | **`232.5x`** | `800` exact checks (`416` feasible, `5` Top-K poses) |
| Landing Full Pipeline (`heavy_lander_8m`, `exploratory`) | `15,917.969` | — | — | `48,408` coarse survived, `244` exact feasible (`4` poses) |
| Landing Full Pipeline (`micro_lander_2m`, `< 3 px`) | `11,952.027` | — | — | `UNSUPPORTED` (`2.00 px < 3.0 px`) |
| Standalone Baselines Evaluation (`63,504` centers) | `2,047.449` | — | — | Baseline B: `54,371` accepted, `9,787` false accept |

---

## 2. Stage 06C Rover Pathfinder Benchmarks (`standard_rover_illustrative`, `388.6592 m` Span)

| Stage / Search Comparison | Runtime (ms) | Metric / Reduction |
| --- | --- | --- |
| Inflated Obstacles + Traversability + Cost Surface | `191.455` (`164.246` + `6.014` + `21.195`) | `504 × 504` metric grid (`r_eff = 1.1 m`) |
| **8-Connected A\* Search (Octile Heuristic)** | **`616.661`** | **`33,260`** expanded nodes, `total_cost = 428.640979` |
| **8-Connected Dijkstra Parity (`h = 0`)** | `3,019.683` | `182,293` expanded nodes, `total_cost = 428.640979` (**exact `0.000000` gap; `5.48x` node reduction**) |
| Continuous `LineString` Validation + Smoothing | `958.844` | `385` grid cells -> **`4`** waypoints (`100%` segment valid) |
| Exploratory Rover Pipeline (Cold -> Cached) | `1,798.993` -> `0.325` | **`5,535.4x`** speedup (`388.9121 m` route, `1.0007` detour) |
| Strict Rover Pipeline (`strict_scientific`) | `210.665` | Honest `EVIDENCE_LIMITED` abstention |

---

## 3. Peak Traced Python Heap (`tracemalloc`) & Browser Heap

- **Traced Python Mission Heap:** **`20.76 MiB`** peak (`7.25 MiB` retained) across cold uncached `standard_lander_4m` + `standard_rover_illustrative` Apollo 17 runs.
- **Browser JS Heap (`e2e_stage06_navigator.mjs`):** **`27.8 MiB`** usedJSHeapSize after full Landing + Baseline Comparison + Rover + 3D Terrain + Polygon Revision + Export flow.
