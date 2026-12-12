# Backend Performance & Resource Benchmark Report (Task 20)

**Source Data:** [stage04_apollo17_benchmark_results.json](stage04_apollo17_benchmark_results.json)  
**Test Environment:** Windows 11 host, CPU-only runtime (`.venv-ml` Python 3.11.15, PyTorch `2.15.0+cpu`, `.venv-geo` subprocess bridge), live Uvicorn (`127.0.0.1:8000`).

---

## 1. Synchronous HTTP Latency (`ms`)

| Endpoint | Cold (ms) | Warm Mean (ms) | Warm Median (ms) | Warm p95 (ms) | Samples |
| --- | ---: | ---: | ---: | ---: | ---: |
| `GET /health` | 7.13 | 2.24 | 1.94 | 2.94 | 10 |
| `GET /ready` *(see note 1)* | 1406.22 | 1463.11 | 1453.32 | 1467.27 | 5 |
| `GET /v1/models` | 5.42 | 4.85 | 4.59 | 5.74 | 10 |
| `GET /v1/datasets/apollo17/metadata` | 3.50 | 3.26 | 3.23 | 3.67 | 10 |
| `GET /v1/analyses/{id}/boulders?limit=50` | 14.62 | 14.39 | 14.48 | 14.88 | 10 |
| `GET /v1/analyses/{id}/boulders/spatial` | 5.84 | 4.17 | 4.00 | 4.38 | 5 |
| `GET /v1/analyses/{id}/hazards/inspect?row=10&col=10` | 2.47 | 2.52 | 2.45 | 3.23 | 10 |
| `POST /v1/analyses` (`202` queue accept) | 15.05 | — | — | — | 1 |
| `POST /hazards/recalculate` *(in-memory warm cache, zero AI)* | 91.06 | 65.04 | 61.30 | — | 5 |
| `POST /hazards/recalculate` *(cold after server restart; note 2)* | 17514.75 | — | — | — | 1 |

**Engineering Observations:**
1. **`/ready` latency (~1.46 s):** Driven by two synchronous diagnostics run on every `/ready` hit: spawning the `.venv-geo` verification subprocess (~0.9 s) and a 500 ms Redis TCP probe timeout when Redis is offline. Health probes should target `/health` (`~2.2 ms`), reserving `/ready` for startup/diagnostic checks.
2. **Post-restart cold recalculation (`17.51 s`) vs in-memory cached recalculation (`61.3 ms`):** When an API server restarts cleanly and a caller immediately hits `POST /hazards/recalculate` on an existing `analysis_id`, `ensure_session_loaded` reconstructs `AnalysisSession` layers from SQLite + `.venv-geo` registration once (~17.5 s), after which subsequent cached recalculations drop back to ~65 ms with `0` AI re-runs.

---

## 2. Asynchronous Background Job Throughput

| Operation | End-to-End Wall Time (ms) | Notes |
| --- | ---: | --- |
| Apollo 17 cached `research` analysis (`237` boulders + Stage 03C–03F) | 10,006.88 | Zero AI inference; executes geospatial, hazards, uncertainty, photometry, & population bootstrap |
| Fresh `192 x 192` Tier-B PNG (`quick_scan`, `essential`, live `EXP-C` CPU) | 7,387.06 | Real PyTorch/YOLO26s-seg forward pass + measurement + hazard classification |
| Human verification revision (`POST /reviews`) | 3,095.75 | Recomputes dependent layers cleanly without AI re-execution |
| Verified export packaging (`POST /exports`, `22` files + ZIP) | 14,732.36 | GeoTIFF/JSON/GeoJSON/CSV/provenance + ZIP + SHA-256 ingestion |

---

## 3. Process Memory Footprint (Windows `GetProcessMemoryInfo` across shim + Uvicorn worker)

| Measurement Point | Measured PIDs | Working Set (MiB) | Peak Working Set (MiB) | Private Commit (MiB) |
| --- | --- | ---: | ---: | ---: |
| Process 1 after Apollo 17 + fresh `EXP-C` inference | `[19512, 12340]` | 698.45 | 701.86 | 1583.25 |
| Process 2 after cold restart & `hazards/recalculate` | `[3184, 7228]` | 293.00 | 322.85 | 1032.26 |
