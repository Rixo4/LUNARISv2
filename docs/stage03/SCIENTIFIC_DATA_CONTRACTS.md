# LUNARIS V3.1 — Unified Scientific Data Contracts & Manifest Schema

## 1. Strict Serialization Invariants (`contracts.py`)
- **RFC 8259 Strict JSON (`allow_nan = False`):** `sanitize_strict_json` and `dump_strict_json` explicitly forbid `NaN`, `Infinity`, and `-Infinity` everywhere (`StrictContractError`). Missing numeric fields must be `null`, never coerced to `0.0`.
- **Planetary CRS Guard (`assert_no_earth_crs`):** Explicitly rejects Earth CRS tags (`EPSG:4326`, `EPSG:3857`, `WGS84`, `NAD83`, etc.) across manifests, catalogues, and GeoJSON exports (`LunarFeatureCollection`, `rfc7946_earth_geojson = false`, Moon sphere `R = 1,737,400 m`).
- **Pydantic v2 / FastAPI Compatibility (`pydantic_schema_compatibility_specs`):** Structural schemas mirror Stage 04 Pydantic models cleanly while maintaining zero runtime `pydantic` dependency inside Stage 03 scientific workers.

## 2. Versioned Analysis Manifest (`schema_version: "1.0"`)
`build_unified_analysis_manifest` emits:
- `schema_version`, `analysis_id`, `execution_state`
- `source`, `model`, `inference`, `geospatial`, `survey`
- `boulder_catalogue`, `hazards`, `uncertainty`, `photometry`, `population`, `mission_compatibility`
- `review_revision`, `capabilities`, `artifacts`
- `scientific_validation` (`g1_detector_optimization_passed`, `g2_stage03_scientific_acceptance_passed: false`, `certified_landing_safety_score: null`)
- `quality_flags`, `provenance` (hashes, config hash, software versions, runtimes)

## 3. Six-Domain Evidence Dashboard Contract
`build_evidence_dashboard_summary` structures `source_evidence`, `ai_evidence`, `physical_evidence`, `hazard_evidence`, `advanced_scientific_evidence`, and `mission_evidence` while holding `combined_accuracy_or_safety_pct = null` strictly.
