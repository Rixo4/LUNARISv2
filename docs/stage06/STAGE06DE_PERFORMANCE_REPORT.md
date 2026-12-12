# LUNARIS V3.1 — Stage 06D & 06E Performance & Memory Benchmark Report

**Benchmark Script:** `bench_stage06de_perf.py` (CPU execution in `.venv-ml`, Python `3.11.15`)  
**Region:** Apollo 17 Taurus-Littrow (`504 × 504 m`, `0.6 m/px` ortho, `2.0 m/px` DTM, `237` mapped boulders, `2,045` pairwise-disjoint `UNKNOWN` boxes)  
**Measurement Rule:** CPU timings collected uninstrumented before running a separate `tracemalloc` allocation-tracing pass.  

---

## 1. Python Simulation & Comparison Benchmarks (`stage06de_perf_bench.json`)

| Benchmark Operation | Cold / Uncached (ms) | Warm Cached (ms) | Throughput / Notes |
| --- | --- | --- | --- |
| Monte Carlo `PCG64` Sample Batch (`N = 10,000`) | `1.989` | — | `(10000, 3)` draws + Cholesky transform |
| Scrambled Sobol Sample Batch (`8,192 × 4` replicates) | `10.357` | — | Power-of-two `d = 3` scrambled net + inverse CDF |
| Exact SE(2) Touchdown Batch (`N = 10,000`, Apollo 17) | `1,480.572` | — | **`6,754.1 checks/s`** (Shapely + AABB prefilter + DEM) |
| Strict Scientific Simulation (`standard_lander_4m`) | `0.863` | — | Instant honest `INSUFFICIENT_EVIDENCE` abstention |
| Exploratory MC Screening (`N = 1,000`) | `2,391.777` | — | Stage 1 screening on spatially distinct finalists |
| Exploratory Two-Stage MC (`1,000 -> 10,000` + `6` sensitivity sweeps) | `30,716.915` | **`0.321`** | **`95,691.3x` cache speedup** (`ai_inference_reexecuted = False`) |
| Exploratory Two-Stage Sobol (`1,024 -> 8,192 × 4` scrambles) | `32,783.345` | — | Scramble variability computed (`intervals = None`) |
| Fair Paired Baseline Audit (`15,876` domain centers, `N = 1,000`) | `3,231.553` | — | `Baseline A` abstained; `Baseline B` `2,756` false acceptances; `LUNARIS Exact` `0` |
| Multi-Scenario Comparison (`5` scenarios, `N = 1,000` shared draws) | `10,962.730` | — | `Std 4m` (`sigma = 1/2/4m`), `Heavy 8m`, `Micro 2m` (`UNSUPPORTED`) |

---

## 2. Memory Footprint

- **Traced Python Peak Heap (`tracemalloc`):** **`13.10 MiB`** peak (`1.82 MiB` retained after run).
- **Browser JS Heap (`e2e_stage06de_simulation.mjs`, Chrome `158`):** **`37.9 MiB`** `usedJSHeapSize` after completing strict abstention, `10,000`-sample MC, `8,192`-sample Sobol, 3D WebGL ellipse projection, paired baselines, and multi-scenario comparisons (`0` failed requests, `0` console errors, `0` post-terminal polls).
