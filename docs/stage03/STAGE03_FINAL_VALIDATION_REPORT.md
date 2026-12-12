# LUNARIS V3.1 — Final Stage 03 Scientific & Engineering Audit (`03A–03G`)

## 1. Independent Substage Status Matrix

| Substage | Name | Status | Scope, Evidence & Key Limitations |
| --- | --- | --- | --- |
| **03A** | Lunar Geospatial Engine & CRS | **`COMPLETE_AND_VERIFIED`** | Strict `IAU_2015:30100` (`R=1,737,400 m`), Earth CRS guard, `.venv-geo` bridge, per-boulder AEQD, numeric DEM finite-difference slope (rejects color slope browse), cross-layer alignment. |
| **03B** | Physical Boulder Measurements | **`COMPLETE_AND_VERIFIED`** | Convex-hull Feret calipers, equivalent circular diameter, oriented axes, `+/-0.5 px + registration` sensitivity, zero fabricated heights (`height_m: null`). Bounded by `2.0 m/px` DEM coarseness vs `0.6 m/px` imagery. |
| **03C** | Dynamic Hazard Intelligence | **`IMPLEMENTED_WITH_LIMITATIONS`** | 4-class hazard mapping (`LOW/CAUTION/HIGH/UNKNOWN`), `unary_union` rock abundance (`3,989.3341 m^2`), EDT clearance (`MAE 0.241 m`), safeguard blocking false `LOW` terrain before **G1** passes. |
| **03D** | Uncertainty & Mission Compatibility | **`IMPLEMENTED_WITH_LIMITATIONS`** | Coverage, radiometric visibility proxy (`5.752%` shadow-suspect), empirical Stage 02 detectability registry + Wilson CIs (unadjusted for cluster correlation), OOF calibration guards, mission checks (`UNSUPPORTED`/`INSUFFICIENT_EVIDENCE`); provisional `5 px` criterion not empirically proven limit. |
| **03E** | Conditional Shadow Photometry (`PHOTON`) | **`IMPLEMENTED_NOT_SCIENTIFICALLY_VALIDATED`** | Correctly identified Apollo 17 `NAC_DTM_APOLLO17_2M_MOSAIC_60CM` as a 6-strip multi-orbit mosaic without seam backplane (`SOLAR_GEOMETRY_UNAVAILABLE`, `237` null heights); geometric/slope math verified on analytical synthetic scenes only (`max err 0.307 m`), lacking real single-frame NAC truth validation. |
| **03F** | Experimental Population (`HORIZON`) | **`IMPLEMENTED_NOT_SCIENTIFICALLY_VALIDATED`** | Verified observed SFDs (`N=237`, `1.5728%` summed / `1.5724%` unioned), `COMPLETENESS_UNESTABLISHED`, unbiased `(r+1)/(B+1)` KS p-values, spatial `REGION_LEVEL_ONLY` block bootstrap, abundance & double-counting guards, `DESCRIPTIVE_ONLY` official Apollo 17 status (`null` unresolved density); analytical synthetic recovery verified (`<=0.0341`), zero local external `<0.3 m/px` ground truth. |
| **03G** | Unified Integration & Verification (`VERIFY`) | **`COMPLETE_AND_VERIFIED`** *(engineering integration)* | `LunarisScienceEngine`, `Essential`/`Scientific`/`Research` modes, capabilities, strict JSON / Lunar CRS sanitization, append-only verification & restore, SHA-256 export packaging, model substitution guards, cooperative cancellation. |

## 2. Formal Gate Decisions & Authorization
- **Stage 02 Gate G1:** **`NOT_PASSED`** (`EXP-C` remains fallback; GPU `E01`/`E05` & `25`-tile adjudication pending separately).
- **Stage 03 Gate G2 (Scientific Release Approval):** **`NOT_PASSED`** (pending **G1**, empirical detectability >= target, and external verification where required).
- **Stage 04 Software Handover Authorization:** **AUTHORIZED FOR BACKEND INTEGRATION** strictly against `science/integration/` & `science/exports/` contracts without claiming scientific release approval.
