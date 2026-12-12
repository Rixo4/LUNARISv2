# LUNARIS V3.1 — Stage 03B Physical Measurement & Uncertainty Engine Report

**Modules:** `science/measurements/{geometry.py, uncertainty.py, boulder.py, catalogue.py}`  

---

## 1. Geometric Algorithms (`geometry.py`)

Each Stage 02 instance polygon in image-pixel coordinates is transformed cleanly into both pixel metrics and lunar surface metres:
1. **Validity & Repair:** Checks Shapely `.is_valid`, applies deterministic `make_valid` / largest-polygon extraction if self-intersecting, and sets `geometry_valid_raw` and `geometry_repaired` transparently.
2. **Boundary Clipping Flag:** Any polygon within `<= 0.5 px` of the raster border `[0..W, 0..H]` receives `CLIPPED_BY_IMAGE_BOUNDARY`.
3. **True Lunar Surface Metric Frame:** Transforms vertices `pixel (6-param affine) -> projected XY -> lunar (lon, lat) -> centroid-centered AEQD (m)`. Accounts natively for affine rotation, shear, reflection, non-square pixels (`gsd_x != gsd_y`), secant Equirectangular scale factors, and Polar Stereographic distortion. (When running in Tier B `image_local` mode with supplied GSD, orthogonally scales pixel coordinates by GSD without fabricating lunar coordinates.)
4. **Morphometry:**
   - **Area (`area_m2`):** Exact planar AEQD polygon area in $\text{m}^2$.
   - **Equivalent Diameter (`equivalent_diameter_m`):** $D_{\text{eq}} = 2\sqrt{A / \pi}$.
   - **Feret Diameters (`feret_max_m`, `feret_min_m`):** Exact convex hull vertex pairwise maximum distance (`feret_max`) and rotating-calipers minimum convex hull width (`feret_min`).
   - **Major/Minor Axes & Aspect Ratio:** Derived from `minimum_rotated_rectangle` (`aspect_ratio = major_axis / minor_axis`).

---

## 2. Physical Honesty & Uncertainty Quantification (`uncertainty.py`)

- **No Fabricated Heights (`height_m: null`):** Monocular Nadir/off-nadir imagery + a `2.0 m/px` regional DEM cannot resolve individual meter-scale boulder heights. `height_m` is strictly `null` (`HEIGHT_M_UNAVAILABLE_NOT_FABRICATED`).
- **Confidence vs. Physical Uncertainty Separation:** Stage 02 `confidence_raw` (and optional `confidence_calibrated`) is explicitly tagged as a detection score, never boulder existence probability or terrain hazard probability.
- **Boundary Quantization Sensitivity:** Computes conservative diameter uncertainty bounds $[D_{-\frac{1}{2}\text{px}}, D_{+\frac{1}{2}\text{px}}]$ from shifting the perimeter $P$ inward/outward by $\pm 0.5 \times \text{GSD}$: $\Delta A = \pm 0.5\cdot \text{GSD}\cdot P$.
- **Provisional 5-Pixel Detectability Floor:** At `0.6 m/px`, the provisional `5 px` detectability floor is **`3.0 m`**. Detections below `5 px` (`bbox_max_dim_px < 5.0`) are explicitly preserved and tagged `BELOW_5PX_PROVISIONAL_DETECTABILITY_FLOOR`.

---

## 3. Output Catalogue Formats (`catalogue.py`)

1. **`boulder_catalogue.json`**: Full Task 11 structured schema per boulder + aggregate statistics + run provenance.
2. **`boulder_catalogue.csv`**: Analysis-ready tabular summary (`boulder_id`, centroids, `lon_east_deg`, `lat_planetocentric_deg`, `area_m2`, `feret_max_m`, `feret_min_m`, `equivalent_diameter_m`, `half_pixel_diameter_uncertainty_m`, `dem_elevation_m`, `dem_slope_deg`, `coverage_valid`, `height_m` empty/`null`, `uncertainty_flags`).
3. **`boulder_features.lunar.geojson`**: `LunarFeatureCollection` declaring Moon body, CRS WKT, axis order, units, and `rfc7946_earth_geojson: false`.
4. **`metadata_and_quality_report.json`** & PNG maps (`overlay`, `georeferenced_map`, `distributions_uncertainty`).
