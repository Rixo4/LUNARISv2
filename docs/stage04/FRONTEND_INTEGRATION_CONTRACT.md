# Stage 05 Interactive Frontend Integration Contract (Task 18)

**Generated Schemas:** [openapi.json](openapi.json) (`51` paths, `33` schemas) & [types.ts](types.ts)  
**Target Consumer:** Future Stage 05 Next.js + CesiumJS Dual-Mode Lunar Mission Control (NOT started yet)

---

## Integration Rules for Future Frontend Clients

1. **Auth Header Workflow:**
   - In `LOCAL_DEMO` (`127.0.0.1:8000`), loopback reads/mutations succeed with optional `X-Lunaris-Demo-User`.
   - In `CLOUD` (`supabase` mode), attach `Authorization: Bearer <supabase_access_token>`; unauthorized requests fail `401`/`403` cleanly.
2. **Distinguish Product Kinds (`layer_type` + `availability_status`):**
   - `scientific_raster`: physical measurement array (query exact values via `/layers/{id}/inspect`).
   - `rendered_overlay` / `preview` / `tiles/{z}/{x}/{y}`: RGBA visualization styled strictly from underlying values (never infer physical units from PNG RGB!).
   - `vector`: `LunarFeatureCollection` from `/boulders/spatial` (never pass raw Earth WGS84 GeoJSON assumptions; display-simplified polygons carry `geometry_precision: "simplified_display_only"` alongside `authoritative_area_m2` and `authoritative_equivalent_diameter_m`).
   - `terrain_elevation`: `/terrain/metadata` & `/terrain/grid` explicitly carry `resolves_individual_boulders: false` and `lunar_reference_radius_m: 1737400.0`; render Cesium globe with spherical lunar ellipsoid `R=1,737,400 m` and display vertical exaggeration clearly labeled.
   - Unavailable capabilities (`MISSING_REQUIRED_DATA`, `NOT_AVAILABLE`, `INSUFFICIENT_EVIDENCE`): show explicit scientific caveat banner — never hide gaps or turn `UNKNOWN` grey cells green!
3. **Fast Hazard Recalculation & Review Flow:**
   - Threshold sliders call `POST /v1/analyses/{id}/hazards/recalculate`: threshold-only updates complete synchronously (~`65–132 ms`) and advance `hazard_version` without rerunning AI.
   - Review mutations (`POST /reviews`) pass `expected_parent_revision_id` and handle `HTTP 409` conflicts cleanly before polling `GET /v1/jobs/{job_id}/events?stream=true`.
   - Artifact downloads call `GET /v1/artifacts/{artifact_id}/download` supporting `Range` headers and `X-Lunaris-Sha256` verification.
