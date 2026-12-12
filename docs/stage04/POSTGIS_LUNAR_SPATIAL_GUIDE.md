# PostGIS Lunar Spatial Infrastructure Guide (`backend/database/spatial.py`)

**CRITICAL CONSTRAINT:** Lunar geometries NEVER use Earth `EPSG:4326` (WGS84), Earth `EPSG:3857` (Web Mercator), or PostGIS Earth spheroid `geography` types.

---

## 1. Authoritative Custom Lunar SRID (`930100`)

[001_initial_vault.sql](../../backend/database/migrations/001_initial_vault.sql) registers:
- **`srid = 930100`** (`auth_name = 'IAU_2015'`, `auth_srid = 30100`) in `spatial_ref_sys`:
  - Spheroid: `Moon_2015`, radius **`1,737,400 m`**, inverse flattening `0`.
  - Proj4: `+proj=longlat +R=1737400 +no_defs`.
- Dual geometry storage on `boulders`:
  - `geom_lunar_lonlat geometry(Geometry, 930100)` & `centroid_lunar_lonlat geometry(Point, 930100)` (East-positive `[-180, 180)` lon/lat).
  - `geom_projected_local geometry(Geometry, 0)` alongside `proj4_local_metric` (region-local planar AEQD/Equirectangular metres for exact area, clearance, and `ST_DWithin` radius filtering).
  - `GIST` indexes on `geom_lunar_lonlat`, `centroid_lunar_lonlat`, `geom_projected_local`, `datasets.aoi_geom`.

## 2. Spatial Parity & Guardrails

- `assert_lunar_crs_valid(crs_id, coordinate_system_mode)` raises `ValueError` for any `EPSG:4326`, `EPSG:3857`, `WGS84`, `GRS80`, or `WORLD_MERCATOR` identifier.
- `SQLiteBoulderSpatialRepository` (Shapely reference engine using spherical radius `1,737,400.0 m`) and `PostgresBoulderSpatialRepository` (`ST_Intersects`, `ST_MakeEnvelope(..., 930100)`, `ST_DWithin` on metric local projection) share the `BoulderSpatialRepository` contract (`test_c02_lunar_crs_guard_and_spatial_query_parity_with_shapely`).
- **Live Cloud PostgreSQL Status:** `psycopg 3.3.10` + migrations + repositories are complete, and `PostgresDatabase.ping()` handles unreachable servers cleanly; live remote PostgreSQL+PostGIS execution remains **pending user Supabase/Postgres credentials** (host has no `psql` or `docker`).
