# LUNARIS V3.1 — Lunar Coordinate Reference System Report

**Reference Body:** Moon (`IAU_2015:30100`, Sphere Radius $R = 1{,}737{,}400.0\text{ m}$, flattening $= 0$)  
**Coordinate Convention:** Planetocentric East Longitude (`[-180, 180)` external API convention, with `normalize_lon_east_360` helper) & Planetocentric Latitude (`[-90, 90]`)  

---

## 1. Inspected Apollo 17 CRS Discovery (`standard_parallel_1 = 20°`)

Direct `rasterio`/`pyproj` inspection of `scientific_data/sample_regions/apollo17/` revealed a critical parameter that differs from default equatorial Equirectangular assumptions (`standard_parallel_1 = 0°`):

- **WKT Projection:** `Equirectangular` (`PROJCS["EQUIRECTANGULAR_MOON", ...]`)
- **Spheroid:** `MOON_localRadius`, $R = 1{,}737{,}400\text{ m}$, inverse flattening $= 0$
- **`standard_parallel_1`:** **`20.0°`** (secant at $20^\circ\text{ N}$ matching `CENTER_LATITUDE = 20.0 <DEG>` in `NAC_DTM_APOLLO17_2M.LBL`)
- **`central_meridian`:** **`180.0°`** (`false_easting = 0`, `false_northing = 0`, unit = metre)
- **Area/Point Tag:** `AREA_OR_POINT = Area` (pixel `(0, 0)` upper-left corner is the affine origin `(c, f)`, and pixel index center is `(col + 0.5, row + 0.5)`)

Because `ml/geometry/lunar_crs.py`'s `LunarEquirectangularCRS` defaulted to `standard_parallel_1_deg = 0.0`, Stage 03A (`science/geospatial/crs.py`) parses actual `standard_parallel_1`, `central_meridian`, `false_easting`, and `false_northing` dynamically from WKT metadata and verifies exact mathematical parity against `pyproj 3.8.0`.

---

## 2. Quantitative `pyproj` & Round-Trip Verification

Verified on Apollo 17 `orthomosaic.tif` (`840 x 840`, `0.6 m/px`):
- **Center pixel `(420.5, 420.5)` (`offset='corner'`):**  
  - Projected `(Easting, Northing)`: `(-4,252,205.7000 m, 612,251.7000 m)`  
  - Lunar `(lon_east_deg, lat_planetocentric_deg)`: **`(30.7716750741°, 20.1907668986°)`**  
  - Difference vs `pyproj 3.8.0`: **`< 1e-8 deg`** (`< 1e-6 m`)
- **25-point Grid Round-Trip (`pixel -> projected -> lon/lat -> projected -> pixel`):**
  - `max_pixel_error_px`: `1.58e-09 px`
  - `max_projected_error_m`: `9.39e-10 m`
  - `max_surface_error_m`: `9.64e-11 m`
  - **Result:** `PASSED`

---

## 3. True Surface Metric Distortion Handling (`LunarLocalAEQD`)

In Equirectangular projection with $\phi_1 = 20^\circ$, the East–West map scale distortion factor at latitude $\phi$ is $\cos(20^\circ)/\cos(\phi)$. Across Apollo 17 ($20.1825^\circ\text{–}20.1991^\circ\text{ N}$), map metres differ slightly from true lunar spherical surface metres (`504.0 m x 504.0 m` map box corresponds to **`253,706.748 m²`** true lunar surface area vs `254,016.000 m²` flat square). Across higher latitudes ($\pm 60^\circ$ or polar regions), naive Equirectangular planar calculations would distort distances and areas by `2x+`.

Stage 03B resolves this uniformly everywhere on the Moon by projecting each boulder ring into a local **Spherical Azimuthal Equidistant (`LunarLocalAEQD`)** tangent frame centered on its lunar centroid (`+proj=aeqd +R=1737400`), guaranteeing sub-millimetre fidelity for rotated affines, non-square pixels, polar stereographic tiles, and antimeridian-crossing features.

---

## 4. Safety Invariants

- **Earth CRS Rejection:** `EarthCRSRejectedError` explicitly blocks `EPSG:4326`, `EPSG:3857`, `WGS84`, `GRS 80`, `NAD83`, and Earth UTM EPSG codes (`326xx`/`327xx`).
- **Non-Earth Spatial Output Format:** Spatial vector exports use `type = "LunarFeatureCollection"` with `planetary_body = "moon"`, `rfc7946_earth_geojson = false`, and explicit `crs` + `coordinate_order = ["lon_east_deg", "lat_planetocentric_deg"]`.
