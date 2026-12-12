# Apollo 17 Live Vault + Stream Integration Report (Task 19)

**Evidence Source:** [stage04cd_benchmark_results.json](stage04cd_benchmark_results.json) (executed live against `uvicorn backend.main:app --host 127.0.0.1 --port 8000` in offline `LOCAL_DEMO` mode)

## Verified End-to-End Capabilities on `apollo17` (`an_d46a5cfb7dfe`)

1. **Persistent Registration & Analysis:** `apollo17` (`840 x 840` @ `0.6 m/px` + `2.0 m/px` DTM/coverage) processed cleanly through `LunarisScienceEngine` and persisted boulder geometries into SQLite `boulders` spatial table (`5.93 ms` upsert for `237` records, preserving `height_m = null`).
2. **19-Layer Discovery:** `/layers` returned all `19` layers under `IAU_2015:30100`, with honest `MISSING_REQUIRED_DATA` on `shadow_photometry` and `INSUFFICIENT_EVIDENCE` on `population_model`.
3. **COG Generation & Validation:** Generated derived COGs via `.venv-geo` for `orthomosaic`, `hazard_classification` (`nearest`), and `dem_elevation` (`average`), all passing `exact_numeric_match = true` and `crs_preserved = true`.
4. **Tiles, Previews & Inspection:** Verified `256 x 256` region-local tiles (`MISS -> HIT`), transparent partial edge tiles, density previews, `/layers/dem_elevation/inspect` returning `elevation_m`, `slope_deg`, and `null` boulder height, and `/terrain/metadata` + `/terrain/grid`.
5. **Vector Simplification & Spatial Queries:** Verified `/boulders/spatial?geometry_mode=simplified` preserving authoritative area/diameter alongside Shapely bounding-box spatial queries.
6. **Cache Invalidation & Restart Durability:** Hazard threshold refresh invalidated hazard tiles cleanly while orthomosaic tile cache stayed valid across a full Uvicorn server restart (`X-Tile-Cache: HIT`), and HTTP `Range: bytes=0-1023` download returned `206 Partial Content` on the `4,771,442`-byte export ZIP.
7. **Cloud Mode Status:** Remote PostgreSQL/PostGIS, live Supabase JWT service, and live Cloudflare R2 bucket testing were **not executed on this host** due to absent cloud credentials and absent `psql`/`docker`; all cloud adapters are implemented and verified offline with unit/mock/JWT tests.
