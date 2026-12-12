# LUNARIS V3.1 — Apollo 17 Cross-Layer Raster Registration Report

**Dataset Location:** `C:\FILES\LUNARIS\scientific_data\sample_regions\apollo17`  
**Region ID:** `apollo17_taurus_littrow_504m` (`disjoint_from_bouldering2024_training = true`)  

---

## 1. Inspected GeoTIFF Product Inventory

All 4 GeoTIFF files and sidecar PDS3 `.LBL` labels were inspected directly with `rasterio 1.5.2`:

| File | SHA-256 (prefix) | Size / Bands / Dtype | Native GSD | Bounds `(minx, miny, maxx, maxy)` m | NoData & Valid Fraction | Semantic Role |
| --- | --- | --- | --- | --- | --- | --- |
| `imagery/orthomosaic.tif` | `0cb4a4ce8ad3...` | `840x840`, 1-band `uint8` | `0.6 x 0.6 m/px` | `(-4252458.000000, 612000.000000, -4251954.000000, 612504.000000)` | `0.0` / `100.0%` (`705,600/705,600`), DN `1..222` | Orthomosaic imagery |
| `terrain/dem.tif` | `0bc33b8976b8...` | `252x252`, 1-band `float32` | `2.0 x 2.0 m/px` | `(-4252458.000001, 612000.000000, -4251954.000001, 612504.000000)` | `-3.4028227e+38` / `100.0%` (`63,504/63,504`), `-2650.56..-2618.76 m` | Numeric DEM elevation (ref: lunar sphere `1737.4 km`) |
| `masks/coverage.tif` | `7759cb90e490...` | `252x252`, 1-band `uint8` | `2.0 x 2.0 m/px` | `(-4252458.000001, 612000.000000, -4251954.000001, 612504.000000)` | `0.0` / `100.0%` (`63,504/63,504`), DN `1..255` | Discrete coverage confidence mask |
| `terrain/slope.tif` | `e289d00c567c...` | `252x252`, 3-band `uint8` | `2.0 x 2.0 m/px` | `(-4252458.000001, 612000.000000, -4251954.000001, 612504.000000)` | `None` / `100.0%` (`190,512`), RGB `0..249` | **3-band RGB color slope browse ONLY** |

---

## 2. Critical Scientific Finding: `terrain/slope.tif`

Inspection of `labels/NAC_DTM_APOLLO17_2M_SLOPE.LBL` and GeoTIFF band headers confirmed that `terrain/slope.tif` (`NAC_DTM_APOLLO17_2M_SLOPE`) is an **8-bit 3-channel RGB color visualization**, NOT numeric terrain slope in degrees! Using raw `0..249` uint8 RGB channels as degrees would corrupt downstream hazard calculations.

Accordingly, Stage 03A (`science/geospatial/metadata.py` and `registration.py`):
1. Automatically classifies `slope.tif` as `color_slope_visualization` (`numeric_physical_values = False`).
2. Computes true physical terrain slope in degrees analytically (`arctan(hypot(dz/dx, dz/dy))`) from the native `2.0 m/px` float32 `terrain/dem.tif` gradients, with strict `NaN` propagation around any NoData neighbor.

---

## 3. Alignment & Resampling Rules

- **CRS Equivalence:** `True` across all 4 layers (`IAU_2015:30100`, `standard_parallel_1 = 20.0°`, `central_meridian = 180.0°`).
- **Measured Origin Offset (`orthomosaic` vs `dem`/`coverage`/`slope`):**  
  - `origin_dx_m = -1.097e-06 m`, `origin_dy_m = +1.556e-07 m`  
  - Euclidean `origin_offset_m = 1.108e-06 m` (~1.1 micrometres; well inside `0.05 m` tolerance).
- **Footprint Overlap:** `504.00 m x 504.00 m` (`99.99999975%` overlap).
- **Resolution Ratio:** `dem` (`2.0 m/px`) to `orthomosaic` (`0.6 m/px`) = `3.3333 : 1`.
- **Interpolation Discipline:** Continuous DEM elevation uses bilinear interpolation solely for spatial terrain context; discrete `coverage.tif` strictly requires `nearest` neighbor (continuous resampling raises `ValueError`). `terrain_supports_boulder_height = False` and `upsampling_adds_terrain_resolution = False` remain explicitly recorded in all outputs.
