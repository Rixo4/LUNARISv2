# LUNARIS V3.1 — Unified Stage 03 Scientific Integration Architecture (`LUNARIS VERIFY`)

## 1. Consolidated Package Map
```text
science/
├── geospatial/      # Stage 03A: Lunar CRS (IAU_2015:30100), RasterProduct, AEQD, terrain registration
├── measurements/    # Stage 03B: Convex-hull Feret calipers, equivalent diameter, DEM sampling, uncertainty bounds
├── hazards/         # Stage 03C: MetricAnalysisGrid, O(H*W) density, unary_union abundance, EDT clearance, 4-class hazards
├── uncertainty/     # Stage 03D: Coverage, visibility proxy, DetectabilityRegistry, OOF calibration, interval propagation, compatibility
├── photometry/      # Stage 03E: Solar provenance, shadow association, slope-corrected conditional height estimation
├── population/      # Stage 03F: Observed SFDs, MLE fitting, model comparison, completeness audit, abundance & encounter interface
├── verification/    # Stage 03G: Revisions, manual corrections/remeasurement, audit trail, baseline immutability validation
├── integration/     # Stage 03G: LunarisScienceEngine, ExecutionModes, Capabilities, strict JSON contracts, dependency cache, manifests
├── exports/         # Stage 03G: SHA-256 verified LUNARIS_ANALYSIS/ & ZIP bundle packager
└── pipelines/       # End-to-end demonstrations & benchmarks (no FastAPI routes implemented yet)
```

## 2. Execution Modes (`Essential` / `Scientific` / `Research`)
- **`essential`**: Ingestion, registration, physical measurements, density, abundance, clearance, and dynamic 4-class hazard classification (`Stage 03A–03C`).
- **`scientific`**: Adds Stage 03D observation coverage, radiometric visibility proxy, Stage 02 detectability, confidence calibration guards, measurement bounds, mission compatibility, and interval propagation.
- **`research`**: Adds optional Stage 03E conditional shadow photometry and Stage 03F statistical population modeling without modifying `HIGH_MAPPED_HAZARD` or `UNKNOWN` classes on unvalidated outputs.

Optional subsystem failures or missing data (`SOLAR_GEOMETRY_UNAVAILABLE`, missing DEM) degrade gracefully into explicit capability codes (`MISSING_REQUIRED_DATA`, `EXPERIMENTAL`, `INSUFFICIENT_EVIDENCE`) without halting essential hazard pipelines.
