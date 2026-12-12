# LUNARIS V3.1 — Apollo 17 Solar Geometry & Provenance Report

**Inspected Product:** `NAC_DTM_APOLLO17_2M_MOSAIC_60CM` (`imagery/orthomosaic.tif`)  
**Source RDR Page:** `https://data.lroc.im-ldi.com/lroc/view_rdr/NAC_DTM_APOLLO17_2M`  
**Authoritative README:** `https://pds.lroc.im-ldi.com/data/LRO-L-LROC-5-RDR-V1.0/LROLRC_2001/DATA/SDP/NAC_DTM/APOLLO17_2M/NAC_DTM_APOLLO17_2M_README.TXT`  

---

## 1. Authoritative Provenance Findings

1. **Multi-Acquisition Controlled Mosaic:** Official ASU/NASA LROC documentation establishes that `NAC_DTM_APOLLO17_2M_MOSAIC_60CM` combines **6 LROC NAC stereo pairs (12 frames)** acquired over ~10 months (`2010-07-28T19:35:36` to `2011-05-11T11:33:38`):

| Strip (`back -> front`) | NAC Pair | Acquisition UTC | CDR Incidence | Sub-Solar / North Az (CCW px) | I/F Multiplier |
| --- | --- | --- | ---: | --- | ---: |
| `NAC_DTM_APOLLO17_1` | `M134985003 L/R`, `M134991788 L/R` | `2010-07-28T19:35:36` | `63.73°` | `195.98°` / `75.23°` | `2.1499` |
| `NAC_DTM_APOLLO17_2` | `M137346262 L/R`, `M137353046 L/R` | `2010-08-25T03:29:54` | `40.56°` | `212.96°` / `76.66°` | `1.2425` |
| `NAC_DTM_APOLLO17_3` | `M144415885 L/R`, `M144422670 L/R` | `2010-11-14T23:16:58` | `50.21°` | `162.16°` / `251.12°` | `0.9869` |
| `NAC_DTM_APOLLO17_4` | `M150314689 L/R`, `M150321473 L/R` | `2011-01-22T05:50:21` | `64.38°` | `194.26°` / `74.59°` | `2.1217` |
| `NAC_DTM_APOLLO17_5` | `M152669024 L/R`, `M152675807 L/R` | `2011-02-18T11:49:16` | `38.97°` | `212.57°` / `73.08°` | `1.3105` |
| `NAC_DTM_APOLLO17_6` | `M159746082 L/R`, `M159752868 L/R` | `2011-05-11T09:40:14` | `49.56°` | `165.23°` / `257.02°` | `0.9843` |

2. **Missing Local Photometric Backplane:**
   - Local GeoTIFF tags contain only `AREA_OR_POINT = Area`; `orthomosaic.tif` has no per-pixel seam/acquisition-ID mask or radiance I/F scale/offset tags (`ORTHOPHOTO NOTE: These orthophotos do not include scale and offset information`).
   - Constituent strips span `38.97°–65.22°` incidence and both afternoon West-sun and morning East-sun azimuths (`2010-07` vs `2010-11`/`2011-05`).
   - Empirical boulder perimeter sampling on `orthomosaic.tif` shows mean darkest neighbors toward West (`270°`: `23.18 DN`; `225°`: `32.28 DN` vs East `90°`: `49.32 DN`), conflicting with assigning `M134985003LC` center angles alone without an explicit mosaic seam mask.

---

## 2. Authoritative Decision

Stage 03E sets **`solar_geometry.status = "SOLAR_GEOMETRY_UNAVAILABLE"`** on `orthomosaic.tif` (`has_pixel_seam_backplane = False`), refusing to apply a single solar vector to a multi-acquisition mosaic or fabricate Apollo 17 boulder heights (`height_m = null` preserved for all `237` boulders).
