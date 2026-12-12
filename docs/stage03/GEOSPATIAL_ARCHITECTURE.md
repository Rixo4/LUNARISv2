# LUNARIS V3.1 — Stage 03A & 03B Geospatial Architecture

**Branch:** `feature/stage03-geospatial` (branched from `integration/stage02-sync` @ `60c9113`)  
**Workspace:** `C:\FILES\LUNARIS`  
**Schema Version:** `3.1.0`  

---

## 1. Environment Isolation & Versioned Interchange Design

Auditing the local environments established an intentional capability split between the geospatial and deep-learning Python stacks:

- **`.venv-geo`** (`C:\FILES\LUNARIS\.venv-geo\Scripts\python.exe`): `rasterio 1.5.2`, `pyproj 3.8.0`, `numpy 2.5.5`, `PIL 13.0.0` (no `torch`, `ultralytics`, `shapely`, `scipy`, `cv2`, or `pytest`).
- **`.venv-ml`** (`C:\FILES\LUNARIS\.venv-ml\Scripts\python.exe`): `torch 2.15.0+cpu`, `ultralytics 8.4.230`, `sahi 0.14.2`, `shapely 2.2.0`, `scipy 1.17.1`, `cv2 5.1.0`, `matplotlib 3.11.2`, `pytest 9.2.0` (no `rasterio`, `pyproj`, `osgeo.gdal`, or `geopandas`).

Rather than forcing brittle cross-installation of GDAL wheels into `.venv-ml`, `science/geospatial/geo_bridge.py` provides a clean versioned contract (`GeoBridgeRequest` / `GeoBridgeResponse`):
1. When called inside `.venv-geo`, `rasterio` and `pyproj` actions run **in-process**.
2. When called from `.venv-ml`, `call_geo_bridge(...)` dispatches JSON/NPZ commands cleanly to `.venv-geo -m science.geospatial.geo_bridge` over `stdin`/`stdout`.

This preserves complete dependency stability for Stage 02 GPU training while using real `rasterio 1.5.2` + `pyproj 3.8.0` for all Tier A GeoTIFF parsing, CRS verification, and reprojection.

---

## 2. Three-Tier Ingestion Model (`science/geospatial/raster.py`)

| Tier | Supported Inputs | Coordinate Behavior | Safeguards |
| --- | --- | --- | --- |
| **Tier A** (`tier_a_geotiff`) | `.tif` / `.tiff` GeoTIFFs | `lunar_georeferenced` via embedded WKT + 6-param GDAL affine | Rejects missing/Earth CRS, non-finite GSD, degenerate affine, 100% NoData |
| **Tier B** (`tier_b_nongeoreferenced`) | `.png`, `.jpg`, `.jpeg`, `.bmp`, `.webp` | Default `image_local`; upgrades via World file or `>=3` non-collinear GCPs + Lunar CRS | NEVER fabricates lunar lon/lat; missing GSD sets metric fields to `null` |
| **Tier C** (`tier_c_raw_planetary_unsupported`) | `.img`, `.cub`, `.edr`, `.cdr`, `.lbl`, `.dat` | Fails explicitly (`UnsupportedRawPlanetaryProductError`) | Emits exact ISIS3 / SPICE / GDAL calibration & `cam2map` workflow |

---

## 3. Package Map (`science/`)

```text
science/
├── __init__.py
├── schemas/
│   ├── __init__.py
│   └── contracts.py          # Stage02DetectionsInterchange, GeoBridge*, BoulderCatalogueRecord, LunarFeatureCollection
├── geospatial/
│   ├── __init__.py
│   ├── crs.py                # IAU_2015:30100, Equirectangular, PolarStereographic, LocalAEQD, Earth CRS rejection
│   ├── coordinates.py        # 6-param AffineTransform2D, GCP least-squares fit, pixel<->proj<->lonlat round-trip
│   ├── geo_bridge.py         # .venv-geo <-> .venv-ml rasterio/pyproj worker & client
│   ├── metadata.py           # PDS3 .LBL parser, ESRI world file parser, semantic role classifier
│   ├── raster.py             # Tier A/B/C loader & RasterProduct container
│   ├── validation.py         # RasterValidationReport & Apollo 17 4-layer bundle check
│   └── registration.py       # Cross-layer overlap/offset checks, DEM slope computation, discrete vs continuous resampling
├── measurements/
│   ├── __init__.py
│   ├── geometry.py           # Rotating-calipers Feret min/max, rotated MBR axes, self-intersection repair, AEQD metrics
│   ├── uncertainty.py        # +/-0.5 px boundary sensitivity, 5 px floor, height_m=null enforcement
│   ├── boulder.py            # Checkpoint-agnostic LunarBoulderMeasurementEngine
│   └── catalogue.py          # JSON, CSV, LunarFeatureCollection & Matplotlib/PIL visualizations
├── pipelines/
│   ├── __init__.py
│   └── apollo17_demo.py      # End-to-end Apollo 17 Taurus-Littrow runner
├── reports/
│   └── apollo17_exp_c_regional_v1/
└── tests/
    ├── __init__.py
    └── test_stage03_geospatial.py
```

---

## 4. Stage 02 Checkpoint Independence

`LunarBoulderMeasurementEngine` consumes `Stage02DetectionsInterchange` produced by `ml.inference.engine.LunarBoulderDetector` (`quick_scan`, `regional_scan`, `precision_scan`). Swapping `EXP-C` for `E01`, `E05`, or any future Stage 02 checkpoint requires only passing `checkpoint_path=...`; raw Stage 02 polygons and raw confidence scores are preserved immutably in `raw_detection_snapshot` and never tuned on Apollo 17. Stage 02 scientific gate **G1 remains `NOT_PASSED`** (`G1_NOT_PASSED_FALLBACK_ACTIVE`).
