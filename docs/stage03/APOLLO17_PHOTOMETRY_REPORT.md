# LUNARIS V3.1 — Apollo 17 Stage 03E Photometry Demonstration Report

**Pipeline:** `python -m science.pipelines.apollo17_photometry_demo`  
**Output Directory:** `C:\FILES\LUNARIS\science\reports\apollo17_photometry_v1\`  
**Processing Runtime:** `1,055.36 ms` (`1.06 s`, reused cached `237` `EXP-C` detections, zero AI re-inference)  

---

## 1. Executed Findings on Apollo 17 (`orthomosaic.tif`)

- **Authoritative Solar Status:** **`SOLAR_GEOMETRY_UNAVAILABLE`** (`NAC_DTM_APOLLO17_2M_MOSAIC_60CM` blends `6` stereo pairs across `2010-07-28..2011-05-11` without per-pixel acquisition/illumination seam mask).
- **Candidate Dark-Region Extraction:** **`213`** components (`211` compact candidate dark regions, `1` crater/terrain-scale dark region, `1` low-contrast boundary component).
- **Directional Shadow Associations:** `0` (`SOLAR_GEOMETRY_UNAVAILABLE: 237`).
- **Conditional Boulder Heights:** `0` populated; **`237 / 237` preserved strictly as `null` (`height_status = "UNAVAILABLE"`)**.
- **Height-Aware Mission Screening (`max_allowable_height_m = 0.5 m`):** **`ABSTAINED_HEIGHT_UNAVAILABLE`** (`237 / 237` abstained; zero false pass classifications).

## 2. Exported Files

- [boulder_catalogue_stage03e.json](file:///C:/FILES/LUNARIS/science/reports/apollo17_photometry_v1/boulder_catalogue_stage03e.json) (`237` enriched records preserving all Stage 03B measurements)
- [apollo17_photometry_summary.json](file:///C:/FILES/LUNARIS/science/reports/apollo17_photometry_v1/apollo17_photometry_summary.json)
- [apollo17_candidate_dark_regions.png](file:///C:/FILES/LUNARIS/science/reports/apollo17_photometry_v1/apollo17_candidate_dark_regions.png)
- [apollo17_unavailable_height_explanation.png](file:///C:/FILES/LUNARIS/science/reports/apollo17_photometry_v1/apollo17_unavailable_height_explanation.png)
- [synthetic_photometry_validation.png](file:///C:/FILES/LUNARIS/science/reports/apollo17_photometry_v1/synthetic_photometry_validation.png)
