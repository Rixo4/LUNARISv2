# Stage 06G — Mission Export & CRS Verification Report

**Exporter Module:** `science/exports/packager.py::build_export_bundle` & `science/integration/engine.py`  
**Service Layer:** `backend/services/artifact_service.py`, `backend/services/mission_service.py`  
**Manifest Verification:** Every file in `LUNARIS_ANALYSIS.zip` (including all `mission/*` artifacts) is hashed into `checksums.sha256` and verified during export tests.

---

## `LUNARIS_ANALYSIS/mission/` Contents

When mission artifacts are available for an analysis, the unified export bundle packages a dedicated `mission/` subtree:

| Exported File | Format & CRS Contract | Contents |
| --- | --- | --- |
| `mission/landing_candidates_lunar.json` | **`LunarFeatureCollection`** (`IAU_2015:30100`, **non-RFC-7946 explicit CRS**) | Exact SE(2) landing candidate center points, rectangular/footpad metric footprints, compatibility status, slope/clearance metrics, and `search_configuration` provenance |
| `mission/rover_routes_lunar.json` | **`LunarFeatureCollection`** (`IAU_2015:30100`, **non-RFC-7946 explicit CRS**) | Circumscribed A* waypoint polylines, segment verification flags, traversed slopes, unknown-zone flags, and total distance/clearance summaries |
| `mission/touchdown_simulations.json` | JSON | Latest persisted Monte Carlo (`PCG64`) / Scrambled Sobol QMC touchdown dispersion summary (`P(H)`, `P(U)`, `P(H ∪ U)`, `P(H \| U)`, Wilson/scramble uncertainty, assumptions, staleness metadata) |
| `mission/scenario_comparisons.json` | JSON | Registered immutable mission scenarios + paired shared-draw comparison deltas (`LUNARIS Exact` vs `Baseline A` & `Baseline B`) |
| `mission/advanced_capabilities.json` | JSON | Full 6-entry Stage 06F capability matrix (`shadow_photometry`, `height_aware_clearance`, `repeated_observation_registration`, `multi_illumination_fusion`, `stereo_reconstruction`, `residual_population_estimation`) |
| `mission/mission_provenance.json` | JSON | Sealed `provenance_sha256`, `dataset_hash`, `model_id`, `revision_id`, `hazard_version`, `evidence_digest`, `algorithm_versions`, `scientific_limitations` |
| `mission/mission_report.json` | JSON | Structured mission readiness report (`executive_summary`, `landing_findings`, `rover_findings`, `simulation_findings`, `comparison_findings`, `gate_audit`) |
| `mission/mission_report.md` | Markdown | Human-readable mission assessment report containing full limitations, gate table (`G0–G6`), and paired baseline interpretation |

---

## Coordinate Reference System Safeguards

- Spatial JSON mission exports explicitly declare `"type": "LunarFeatureCollection"` and `"crs": {"type": "name", "properties": {"name": "IAU_2015:30100"}, "radius_m": 1737400.0}` alongside planar local metric coordinates in metres rather than silently mislabeling lunar geometry as Earth WGS84 RFC 7946 GeoJSON.
- Verified in `tests/test_stage06fg_reconstruct_mission.py` (mission export files + SHA-256 checksum parity) and verified live in `frontend/tests/e2e_stage06fg_final.mjs` (`missionZipExportReady: true`, HTTP 200 ZIP download containing `mission/` entries and `checksums.sha256`).
