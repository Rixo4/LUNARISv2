# LUNARIS V3.1 — Stage 03C Clearance & Geometry Validation Report

**Module:** [clearance.py](file:///C:/Users/shrih/../../C:/FILES/LUNARIS/science/hazards/clearance.py) (SciPy `distance_transform_edt` screening vs. exact Shapely `STRtree` vector distances)  

---

## 1. Two-Layer Clearance Architecture

1. **`obstacle_occupancy` (`uint8`):**  
   - `0`: clear of **mapped** obstacles within observed footprint  
   - `1`: occupied by mapped boulder (optionally buffered by `obstacle_buffer_m`)  
   - `2`: mission-specific forbidden geometry overlap  
   - `255`: outside observed area / invalid coverage
2. **Boundary-Aware Clearance:**  
   - `distance_to_obstacle_m`: Euclidean distance (metres) via `scipy.ndimage.distance_transform_edt` to nearest mapped/forbidden cell (`~any_obstacle`).  
   - `distance_to_unknown_m`: Distance to nearest unobserved hole or raster outer edge (`pad(observed_mask, 1, False)`).  
   - `available_clearance_m`: $\min(\text{distance\_to\_obstacle\_m}, \text{distance\_to\_unknown\_m})$, keeping unknown boundaries distinct so Stage 06 pose & rover planners cannot clip across unmapped borders.
   - `proven_obstacle_free_terrain`: **`False`** when Stage 02 detector lacks Gate G1 validation (`EXP-C`).

---

## 2. Quantitative Raster EDT vs. Exact Shapely `STRtree` Benchmark

Measured across `n = 250` random observed metric cell centers on **Apollo 17** (`1.0 m` grid, `237` real boulder polygons) and verified on analytical buffered squares in `test_03`:

| Metric | Measured Error (Apollo 17) | Theoretical Discretization Bound |
| --- | --- | --- |
| Sample Count (`STRtree` exact vs EDT) | `250` cells | — |
| Mean Absolute Error (MAE) | **`0.2407 m`** | `< 0.5 * cell_size = 0.50 m` |
| Root Mean Square Error (RMSE) | **`0.2916 m`** | — |
| P95 Absolute Error | **`0.5288 m`** | — |
| Maximum Absolute Error | **`0.7062 m`** | **`0.7071 m`** ($\frac{1}{2}\sqrt{1^2+1^2}$) |

Raster EDT clearance stays strictly inside the analytical half-pixel diagonal bound (`0.7071 m`) across every tested point, confirming `clearance.tif` as a fast Stage 06 screening surface prior to exact Shapely footprint intersection verification.
