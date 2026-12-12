# Stage 04D Visualization & Stream API Reference (`/v1`)

**Router:** [visualization.py](../../backend/api/v1/visualization.py), [boulders.py](../../backend/api/v1/boulders.py), [artifacts.py](../../backend/api/v1/artifacts.py)  
**OpenAPI:** [openapi.json](openapi.json) (`51` total API paths)

| Endpoint | Method | Response | Purpose |
| --- | --- | --- | --- |
| `/v1/analyses/{id}/layers` | `GET` | JSON (`19` layers) | Unified layer discovery with availability, units, CRS, zoom bounds, legends, limitations |
| `/v1/analyses/{id}/layers/{layer_id}` | `GET` | JSON | Single layer descriptor |
| `/v1/analyses/{id}/layers/{layer_id}/metadata` | `GET` | JSON | Full metadata including `lunaris-local-pyramid-v1` level bounds |
| `/v1/analyses/{id}/layers/{layer_id}/legend` | `GET` | JSON | Structured categorical/bitmask/continuous color legend |
| `/v1/analyses/{id}/layers/{layer_id}/preview` | `GET` | `image/png` | Dependency-cached styled RGBA overlay (`palette`, `vmin`, `vmax`, `opacity`, `highlight_min/max`, `X-Preview-Cache`) |
| `/v1/analyses/{id}/layers/{layer_id}/tiles/{z}/{x}/{y}` | `GET` | `image/png` | `256x256` RGBA lunar pyramid tile (`ETag`, `X-Tile-Cache: HIT\|MISS`) |
| `/v1/analyses/{id}/layers/{layer_id}/inspect` | `GET` | JSON | Multi-layer physical point inspection by `(row,col)`, `(lon_deg,lat_deg)`, or `(px_x,px_y)` (`null` where missing) |
| `/v1/analyses/{id}/layers/{layer_id}/cog` | `POST` | JSON (`201`) | Generates & validates derived Cloud Optimized GeoTIFF via `.venv-geo` |
| `/v1/analyses/{id}/boulders/spatial` | `GET` | `LunarFeatureCollection` | Filtered spatial query (`full`, `centroid`, `simplified` display geometry) preserving authoritative metrics |
| `/v1/analyses/{id}/terrain/metadata` | `GET` | JSON | Lunar sphere radius (`1,737,400 m`), native 2 m DEM honesty flags, elevation/slope bounds |
| `/v1/analyses/{id}/terrain/grid` | `GET` | JSON | Stride-sampled elevation grid with explicit `null` NoData cells |
| `/v1/artifacts/{artifact_id}/download` | `GET` | Stream / `206` / `307` | Supports HTTP `Range` requests & short-lived R2 presigned redirect (`?presigned=true`) |
