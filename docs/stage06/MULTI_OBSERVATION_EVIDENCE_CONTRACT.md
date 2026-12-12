# LUNARIS V3.1 — Versioned Multi-Observation Evidence Contract (`STAGE 06F`)

**Modules:** [`science/reconstruction/contracts.py`](../../science/reconstruction/contracts.py) & [`science/reconstruction/illumination/observations.py`](../../science/reconstruction/illumination/observations.py)  

---

## 1. Immutable Single-Acquisition Observation Contract (`RepeatedObservationRecord`)

Each independent observation record strictly encapsulates:
- **Acquisition & Geometry:** `observation_id`, `source_image_id`, `dataset_id`, `acquisition_utc`, `solar_incidence_deg`, `solar_azimuth_ccw_deg`, `emission_deg`, `phase_deg`.
- **Geospatial Provenance:** `source_raster_hash`, `native_gsd_m`, `crs_id` (lunar spherical `IAU_2015:30100` or compatible regional AEQD), `transform_list` (6-parameter affine), `bounds_projected_m`, `valid_coverage_fraction`, `registration_quality_note`.
- **Detection Provenance:** `model_id`, `checkpoint_sha256`, `inference_profile`, immutable per-observation `detection_records`, and optional `obscured_regions_xy_m` mask boxes.
- **Anti-Mosaic Guard:** `is_blended_mosaic: bool`.

---

## 2. Hard Validation Rules (`validate_repeated_observation_record`)

1. **`BLENDED_MOSAIC_REJECTED`:** Any record with `is_blended_mosaic = True` is explicitly rejected from impersonating multiple independent acquisitions.
2. **Immutable Provenance Required:** Missing `source_raster_hash`, `crs_id`, `checkpoint_sha256`, `model_id`, or `valid_coverage_fraction <= 0` fails validation immediately.
3. **Apollo 17 Audit:** The bundled Apollo 17 `orthomosaic.tif` blends `6` constituent NAC acquisitions (`M134985003`..`M159746082`) and is not split into separate calibrated constituent CDR strips locally; therefore Apollo 17 real repeated-observation ingestion remains cleanly pending external CDR ingestion.
