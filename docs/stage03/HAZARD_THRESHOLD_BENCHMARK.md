# LUNARIS V3.1 — Stage 03C Caching & Threshold Recalculation Benchmark

**Test Bed:** `C:\FILES\LUNARIS`, CPU-only laptop, Apollo 17 `504 x 504` metric grid (`1.0 m/cell`, `237` real `EXP-C` detections)  

---

## 1. Measured Latency Comparison

| Pipeline Phase | Cache State | AI Re-executed? | Measured Runtime |
| --- | --- | --- | --- |
| Stage 02 `regional_scan` + Stage 03A/03B (`237` boulders) | Initial run | Yes (once) | **`7,789.65 ms`** (`~7.79 s`) |
| Stage 03C Evidence Layers Build (Grid + Density + `unary_union` Abundance + Size + EDT + DEM Slope) | Cold (`Scenario A`) | **No** | **`656.95 ms`** (`0.66 s`) |
| Classification + Bitmask Flags (`Scenario A` Default) | Cold evidence | **No** | **`14.04 ms`** (total `671.95 ms`) |
| Switch to `Scenario B` (Conservative) | **Cache Hit (`True`)** | **No** | **`14.53 ms`** (total `16.33 ms`) |
| Switch to `Scenario C` (Permissive) | **Cache Hit (`True`)** | **No** | **`13.34 ms`** (total `14.32 ms`) |
| Warm-Cache Explicit Recalculation Check | **Cache Hit (`True`)** | **No** | **`16.67 ms`** (`0.017 s`) |

---

## 2. Target Assessment

- **Technical Lock Goal:** `< 5,000 ms` (`< 5 s`) for small cached hazard recalculation.
- **Measured Result:** **`13.34–16.67 ms`** on Apollo 17 (`504 x 504` grid), roughly **300x faster than the 5-second target** on CPU hardware without repeating AI inference or evidence rasterization.
- **Cache Invalidation Verified (`test_07`):** Editing threshold bounds reuses `_evidence_cache`; modifying `window_width_m` or `min_boulder_diameter_m` invalidates `_evidence_cache` cleanly and rebuilds only dependent spatial layers from the cached Stage 03B boulder catalogue (still zero AI re-inference).
