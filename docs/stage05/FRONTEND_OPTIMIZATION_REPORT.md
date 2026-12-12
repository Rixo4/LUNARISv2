# LUNARIS V3.1 — Frontend Performance & Network Optimization Report (Stage 05G)

## 1. Production Bundle Metrics (`next build`, Next.js `15.5.29`)
- `/` (Entry): **`3 kB`** page bundle, **`140 kB`** First Load JS
- `/workspace` (Mission Control): **`190 kB`** page bundle, **`326 kB`** First Load JS
- `/_not-found`: **`997 B`** page bundle, **`104 kB`** First Load JS
- Shared framework chunks: **`103 kB`** (`chunks/255` `46.3 kB`, `chunks/4bd1b696` `54.2 kB`)

## 2. Targeted Optimizations Implemented
1. **Terminal-Aware Job Polling (`frontend/hooks/useLunarisQueries.ts`, `frontend/app/workspace/page.tsx`):**
   - `useJobStatusQuery` already halted at `COMPLETED | SUCCEEDED | FAILED | CANCELLED`, but `useJobEventsQuery` previously polled `/v1/jobs/{id}/events` every `900 ms` unconditionally.
   - Passed `isJobTerminal` into `useJobEventsQuery(..., isJobTerminal)` (`refetchInterval: isTerminal ? false : 900`), verified by Playwright `pollSpy` (`0` `/v1/jobs/` requests observed over `4,500 ms` post-export).
2. **Dynamic Hazard Recalculation Abort & Sequence Guard:**
   - Threshold recalculation mutations use `AbortController` + monotonic sequence IDs (`useHazardRecalculateMutation`), avoiding stale out-of-order hazard flashes cleanly (`457 ms` live UI round-trip).
3. **WebGL Buffer & Texture Resource Cleanup (`LunarTerrain3DViewer.tsx`):**
   - Clean `gl.deleteBuffer`, `gl.deleteTexture`, `gl.deleteProgram`, and shader disposal on DEM stride/overlay swap and component unmount.
   - Measured Chromium JS Heap after full Workflows A–E + WebGL 3D Terrain + Guided Tour + 1366x768 check: **`62.5 MiB` used / `82.1 MiB` total** (`performance.memory`).
4. **Offline Local-Demo Rate Limit Alignment (`scripts/start_offline_demo.ps1`):**
   - Configured `$env:LUNARIS_RATE_LIMIT_REQUESTS_PER_MIN = "1200"` for local `LOCAL_DEMO` sessions only (preserving `300 req/min` default in `backend/core/config.py`), eliminating `HTTP 429` bursts during rapid tile + UI navigation (`http429Count === 0`).
