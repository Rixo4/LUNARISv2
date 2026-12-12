# LUNARIS V3.1 — Stage 03C Density & Rock Abundance Methodology Report

---

## 1. Metric Analysis Grid (`1.0 m` aligned to `0.6 m/px` Apollo 17 Orthomosaic)

- **Dimensions & CRS:** `504 x 504` cells (`cell_size_x = 1.0 m`, `cell_size_y = 1.0 m`) in `IAU_2015:30100` (`Equirectangular Moon`, `standard_parallel_1 = 20°`, `central_meridian = 180°`, `R = 1,737,400 m`), origin `(-4252458.000000199, 612504.0000000291)`.
- **True Surface Cell Area:** Scaled per row by $\cos(\text{lat})/\cos(20^\circ)$, giving `253,706.748 m²` total observed spherical area across the `504 x 504 m` map tile.
- **Scale Integrity:** Explicitly sets `grid_spacing_equals_resolving_capability = False`; `1.0 m` display/analysis cells do NOT create sub-`0.6 m` optical detail or sub-`2.0 m` DEM relief.

---

## 2. Moving-Window Centroid Density (`density.py`)

$$\text{Density}(r, c) = \frac{\sum_{(r', c') \in W(r, c)} \text{accepted\_boulder\_centroids}(r', c')}{\sum_{(r', c') \in W(r, c) \cap \text{observed}} \text{cell\_surface\_area\_m2}(r', c')}$$

- **Algorithm:** Exact 2D float64 summed-area table (`integral_window_sum`) over a `10.0 m x 10.0 m` (`10 x 10` cell) window.
- **Partial Boundary & NoData Windows:** Never divides by nominal `100.0 m²` when window coverage is truncated by image borders or NoData holes. Windows with `window_valid_area_m2 / 100.0 < min_valid_coverage_fraction (0.80)` produce `NaN` (`7,007` border cells on Apollo 17) and flag `INSUFFICIENT_COVERAGE`, leaving `247,009` sufficient cells.
- **Analytical Verification:** Matches brute-force `compute_density_reference_exact` within `< 1e-5 boulders/100m²` with exact valid-cell parity (`test_01`).
- **Apollo 17 Observed Density (`EXP-C`, `237` boulders):**
  - `min = 0.0`, `median = 0.0`, `mean = 0.093615`, `p95 = 1.001217`, **`max = 3.003694 boulders / 100 m²`**.

---

## 3. Union Rock Abundance Engine (`abundance.py`)

- **Algorithm:** Merges all accepted boulder polygons with Shapely `unary_union`, clips cleanly to observed raster bounds, and integrates exact polygon intersection area per metric cell via `STRtree` before applying `integral_window_sum` across `10 x 10 m` moving windows.
- **No Double Counting:** Verified synthetically (`test_02`) that two co-located `4 x 4 m` polygons yield `16.0 m²` union area rather than `32.0 m²`.
- **Scientific Distinction:** Strictly measures **mapped visible rock abundance** from detected outlines (`>= ~1.6 m` equivalent diameter on `EXP-C`); **NOT total true geological rock abundance** (omits unresolved/sub-5px and occluded boulders).
- **Apollo 17 Mapped Abundance (`237` boulders):**
  - **Mapped Union Rock Area:** `3,989.3341 m²` out of `253,706.7482 m²` observed terrain
  - **Global Mapped Rock Abundance:** **`1.5724%`** (`0.015724`)
  - **10 x 10 m Moving-Window Abundance:** `median = 0.0%`, `p95 = 10.34%`, `max = 99.44%`
