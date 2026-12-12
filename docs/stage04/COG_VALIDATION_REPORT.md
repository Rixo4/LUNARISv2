# Cloud Optimized GeoTIFF (COG) Validation Report

**Converter:** `.venv-geo` (`rasterio 1.5.2`, GDAL `COG` driver via [geo_bridge.py](../../science/geospatial/geo_bridge.py))  
**Source Data:** [stage04cd_benchmark_results.json](stage04cd_benchmark_results.json)

---

## Verified Apollo 17 COG Conversions (`POST /v1/analyses/{id}/layers/{layer_id}/cog`)

| Layer ID | Layer Kind | Overview Resampling | Compression / Tiling | Overviews | File Size (bytes) | Exact Numeric Match | CRS Preserved (`IAU_2015:30100`) | Duration (ms) |
| --- | --- | --- | --- | --- | ---: | :---: | :---: | ---: |
| `orthomosaic` | continuous (RGB) | `average` | `DEFLATE`, `256x256`, `LAYOUT=COG` | `[2, 4]` | 960,272 | **true** | **true** | 1,357.98 |
| `hazard_classification` | categorical (`uint8`) | **`nearest`** | `DEFLATE`, `256x256`, `LAYOUT=COG` | `[2]` | 7,985 | **true** | **true** | 1,044.13 |
| `dem_elevation` | continuous (`float32`) | `average` | `DEFLATE`, `256x256`, `LAYOUT=COG` | `[2]` | 734,484 | **true** | **true** | 1,343.12 |

All derived COGs are stored alongside authoritative source rasters (never replacing them), tagged `LUNARIS_DERIVED_COG=true`, preserve exact NoData values, and prevent interpolating class or bitmask semantics (`nearest` enforced on categorical & bitmask layers).
