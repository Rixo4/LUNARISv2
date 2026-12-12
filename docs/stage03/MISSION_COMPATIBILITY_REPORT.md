# LUNARIS V3.1 — Stage 03D Mission Compatibility Report

**Module:** [compatibility.py](file:///C:/FILES/LUNARIS/science/uncertainty/compatibility.py) (`MissionRequirements` schema + illustrative presets — **NOT certified spacecraft specs**)  

---

## 1. Compatibility Classification Model

Separates three independent pillars per mission (`SUPPORTED`, `LIMITED`, `UNSUPPORTED`, `INSUFFICIENT_EVIDENCE`):
1. **Geometric Feasibility (`geometry_feasible`):** Does `source_gsd` resolve `min_hazardous_diameter_m` above `>= 5 px` (`3.0 m` at `0.6 m/px`)?
2. **Empirical Model Support (`empirical_performance_supported`):** Has Gate G1 passed and does the Stage 02 empirical Wilson-validated recall in that exact pixel band meet `min_required_recall`?
3. **Evidence Availability (`evidence_products_available` & `height_requirement_satisfied`):** Are imagery, numeric DEM slope, clear visibility, and required boulder heights (`height_m` unavailable) present?

---

## 2. Observed Apollo 17 Mission Comparison (`0.6 m/px` Orthomosaic, `EXP-C`)

| Illustrative Profile | Required Size | Nominal px | `geometry_feasible` | `empirical_recall_supported` | Compatibility Result | Primary Reason |
| --- | ---: | ---: | --- | --- | --- | --- |
| **Scenario A — General Screening** | `2.0 m` | `3.33 px` | **`False`** | `False` | **`UNSUPPORTED`** (`100%`) | `3.33 px < 5.0 px` (`3.0 m`) floor + `G1` pending |
| **Scenario B — Small Rover** | `0.3 m` | `0.50 px` | **`False`** | `False` | **`UNSUPPORTED`** (`100%`) | Subpixel (`0.50 px < 1 px`) at `0.6 m/px` |
| **Scenario C — Large Lander** | `4.0 m` | `6.67 px` | **`True`** | **`False`** | **`INSUFFICIENT_EVIDENCE`** (`100%`) | Geometrically resolved (`6.67 px`), but `EXP-C` lacks G1 / `regional_scan` empirical validation |

Notice: Zero-detection open patches NEVER produce `SUPPORTED` unless geometric scale, empirical model performance, clear visibility, and terrain requirements are all verified simultaneously (`test_01` & `test_03`).
