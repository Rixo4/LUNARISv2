# LUNARIS CORE — API Schema & Strict JSON Compliance Report

**OpenAPI Export:** [openapi.json](openapi.json) (`40` paths, `33` Pydantic schemas)

## Key Scientific & Safety Schema Guarantees

1. **Strict Numeric JSON Validation (`StrictApiModel`):**  
   Input models (`AnalysisCreateRequest`, `HazardConfigurationInput`, `MissionRequirementsInput`, `ReviewSubmissionRequest`, `RevisionRestoreRequest`, `ExportCreateRequest`) inherit from `StrictApiModel` (`backend/schemas/common.py`) using a Pydantic `@model_validator(mode="before")` / recursive check to reject non-finite `NaN`, `Infinity`, and `-Infinity` (`422 Unprocessable Content`). Output serialization delegates through `science.integration.contracts.dump_strict_json(..., allow_nan=False)` so non-finite floats never enter stored or served responses.
2. **Planetary Lunar CRS Enforcement:**  
   Georeferenced lunar datasets carry `crs_id: "IAU_2015:30100"` (or source lunar WKT) and `lunar_radius_m: 1737400.0`. Vector exports return `"type": "LunarFeatureCollection"` rather than assuming WGS84 Earth GeoJSON. Un-georeferenced PNG/JPEG uploads remain `coordinate_system_mode: "image_local"` unless external control points are supplied.
3. **Null Physical Measurements & Honest Unavailability:**  
   Unmeasurable physical fields (e.g., Apollo 17 `height_m` under `SOLAR_GEOMETRY_UNAVAILABLE`, `confidence_raw` on human-added boulders, unresolved geological extrapolations) remain explicit JSON `null` (`None`), never coerced to `0.0`.
4. **Scientific Approval Separation:**  
   `RootInfoResponse.scientific_release_approved`, `HealthResponse.g1_detector_passed`, `HealthResponse.g2_scientific_release_passed`, `ReadinessResponse`, and `/v1/models` explicitly report `G1_NOT_PASSED_FALLBACK_ACTIVE` / `false`.
5. **No Workstation Path Leakage:**  
   Internal host filesystem paths (`C:\FILES\LUNARIS\...`) are excluded from public DTOs (`BackendSettings.expose_internal_paths = False`); datasets and artifacts expose server-managed IDs (`apollo17`, `ds_<sha12>`, `art_<sha16>`) and URLs (`/v1/artifacts/{artifact_id}`).
