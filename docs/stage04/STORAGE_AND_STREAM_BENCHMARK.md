# Stage 04C + 04D Storage, Database & Stream Performance Benchmark Report (Task 20)

**Source Data:** [stage04cd_benchmark_results.json](stage04cd_benchmark_results.json)  
**Environment:** Windows 11 local workstation, offline `LOCAL_DEMO` (`SQLite WAL` + local atomic FS + `.venv-geo` subprocess bridge + live Uvicorn `127.0.0.1:8000`).

---

## 1. Local API & Visualization Stream Latency (`ms`)

| Operation | Cold (ms) | Warm Mean (ms) | Warm Median (ms) | Warm p95 (ms) | Notes |
| --- | ---: | ---: | ---: | ---: | --- |
| `GET /layers` (`19` layers) | 18.89 | 17.55 | 16.51 | 20.58 | Complete metadata + legends + URLs |
| `GET /layers/orthomosaic/tiles/2/0/0` (`256px`) | 180.93 | 11.07 | 9.46 | 13.57 | Disk-cached PNG HITs after restart too |
| `GET /layers/hazard_classification/tiles/0/0/0` | 22.36 | 11.15 | 9.70 | 10.77 | Auto-invalidated when `hazard_version` advances |
| `GET /layers/boulder_density/preview?max_dim=256` | 47.75 | 8.38 | 6.50 | 8.56 | Styled RGBA PNG cache |
| `GET /layers/dem_elevation/inspect` | 5.41 | 4.35 | 4.25 | 4.81 | Multi-layer physical point lookup |
| `GET /boulders/spatial` (`full`, `237` boulders) | 50.44 | 61.50 | 52.69 | 68.81 | Full lunar polygon GeoJSON |
| `GET /boulders/spatial` (`simplified`, `237`) | 63.25 | 79.22 | 66.96 | 134.50 | Server-side Shapely topology-preserving simplification |
| `GET /terrain/metadata` | 6.27 | 5.33 | 4.83 | 6.24 | Lunar `R=1,737,400 m` + 2 m DEM metadata |
| `GET /terrain/grid?stride=2` | 18.89 | 19.00 | 18.87 | 19.67 | Elevation grid JSON (`null` NoData) |
| `POST /hazards/recalculate` (refresh) | 132.41 | — | — | — | Cached recalculation + version bump |
| `GET /artifacts/{zip}/download` (`4.55 MiB`) | 83.50 | — | — | — | Local streaming transfer |

## 2. Database, Concurrency, Storage & Memory Metrics

- **SQLite Vault Spatial Ops (`237` boulders):** Upsert = `5.93 ms`; Shapely spatial bbox query mean = `14.58 ms` (`10` runs).
- **Parallel Concurrency (`8` simultaneous GETs across layers, tiles, boulders, terrain, ZIP):** All `8` returned HTTP `200` cleanly in `141.24 ms` wall time.
- **Storage Footprint (live Apollo 17 Vault+Stream session):** Total artifact store = `16,074,984 bytes` (`~15.33 MiB`), including `1,702,741 bytes` derived COGs (`3` files) and `117,242 bytes` cached tiles. Main SQLite DB header `4,096 bytes` (WAL uncommitted frames prior to checkpoint).
- **Uvicorn Process Memory (`[1680, 5660]`):** `256.62 MiB` Working Set (`317.30 MiB` Peak Working Set, `994.48 MiB` Private Commit).
- **Remote Cloud Latency:** Not measured (pending external Supabase Postgres & Cloudflare R2 credentials).
