# LUNARIS V3.1 — Stage 03E Candidate Shadow Association Report

**Modules:** [shadow_detection.py](file:///C:/FILES/LUNARIS/science/photometry/shadow_detection.py), [shadow_association.py](file:///C:/FILES/LUNARIS/science/photometry/shadow_association.py)  

---

## 1. Native Dark-Component Separation (`orthomosaic.tif`)

Reusing Stage 03D native `0.6 m/px` `CANDIDATE_SHADOW_OBSCURED` segmentation (`27.0` DN dark cutoff, `3x3` morphological open/close, min component `16 px` -> `4 px` morphological descriptors):
- **Total Dark Components Extracted:** **`213`**
  - `211` compact dark regions (`CANDIDATE_COMPACT_SHADOW`, labeled provisional dark components ONLY — NOT verified physical shadows)
  - `1` crater/terrain-scale dark region (`CRATER_OR_TERRAIN_SCALE_DARK`, `pixel_area > 2500 px` in NE crater wall)
  - `1` low-contrast boundary component (`AMBIGUOUS_LOW_CONTRAST`)

---

## 2. Anti-Solar Association States & Observed Counts

- **Apollo 17 (`orthomosaic.tif`):** All **`237 / 237`** mapped boulders cleanly receive **`SOLAR_GEOMETRY_UNAVAILABLE`** (`DIRECTION_CONSISTENT: 0`), with full candidate component provenance preserved for visual inspection.
- **Analytical Synthetic Scenes (`test_02` & `test_03`):** Spatial `STRtree` anti-solar cone search correctly separates:
  - `DIRECTION_CONSISTENT` (isolated clean shadow aligned within anti-solar corridor)
  - `SHADOW_CLIPPED` (when matched shadow touches image border -> height `null`)
  - `MULTIPLE_CANDIDATES` (competing dark blobs inside the same anti-solar cone)
  - `SHADOW_NOT_FOUND` (zero dark components along anti-solar vector).
