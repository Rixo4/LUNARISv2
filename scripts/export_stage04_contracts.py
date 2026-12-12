"""Export verified Stage 04A–04D OpenAPI JSON and TypeScript frontend interfaces (Task 18)."""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.core.config import BackendSettings
from backend.main import create_app


def _json_schema_to_ts(prop: dict[str, Any]) -> str:
    if "$ref" in prop:
        return prop["$ref"].rsplit("/", 1)[-1]
    if "anyOf" in prop:
        parts = [_json_schema_to_ts(p) for p in prop["anyOf"]]
        return " | ".join(dict.fromkeys(parts))
    if "enum" in prop:
        return " | ".join(json.dumps(v) for v in prop["enum"])
    t = prop.get("type")
    if t == "null":
        return "null"
    if t in ("integer", "number"):
        return "number"
    if t == "boolean":
        return "boolean"
    if t == "string":
        return "string"
    if t == "array":
        item_ts = _json_schema_to_ts(prop.get("items") or {})
        return f"Array<{item_ts}>"
    if t == "object":
        return "Record<string, unknown>"
    return "unknown"


def main() -> int:
    with tempfile.TemporaryDirectory() as tmp:
        cfg = BackendSettings(runtime_data_dir=Path(tmp))
        app = create_app(cfg, start_worker=False)
        spec = app.openapi()

    docs_dir = REPO_ROOT / "docs" / "stage04"
    docs_dir.mkdir(parents=True, exist_ok=True)
    openapi_path = docs_dir / "openapi.json"
    openapi_path.write_text(json.dumps(spec, indent=2), encoding="utf-8")

    # Emit clean TypeScript DTO definitions directly from OpenAPI + Stream contracts
    ts_lines = [
        "// GENERATED FROM LUNARIS V3.1 OpenAPI Schema (Stage 04A-04F) — DO NOT EDIT MANUALLY",
        "// NOTE: Stage 02 G1 and Stage 03 G2 gates remain NOT_PASSED; do not present as certified safety scores.",
        "",
        'export type LunarCrsId = "IAU_2015:30100" | string;',
        'export type CoordinateSystemMode = "lunar_georeferenced" | "image_local";',
        'export type LayerType = "scientific_raster" | "rendered_overlay" | "vector" | "terrain_elevation" | "diagnostic";',
        'export type AvailabilityStatus = "AVAILABLE" | "AVAILABLE_WITH_LIMITATIONS" | "MISSING_REQUIRED_DATA" | "NOT_AVAILABLE" | "EXPERIMENTAL" | "INSUFFICIENT_EVIDENCE";',
        'export type HazardClass = "LOW_MAPPED_HAZARD" | "CAUTION" | "HIGH_MAPPED_HAZARD" | "UNKNOWN";',
        "",
    ]

    schemas = (spec.get("components") or {}).get("schemas") or {}
    for name, schema in sorted(schemas.items()):
        props = schema.get("properties") or {}
        req = set(schema.get("required") or [])
        ts_lines.append(f"export interface {name} {{")
        for pname, pdef in props.items():
            opt = "" if pname in req else "?"
            ts_lines.append(f"  {pname}{opt}: {_json_schema_to_ts(pdef)};")
        ts_lines.append("}")
        ts_lines.append("")

    # Explicit Stage 04D Stream Contracts consumed by Stage 05 Cesium/Map Frontend
    ts_lines.extend(
        [
            "export interface VisualizationLayerDescriptor {",
            "  layer_id: string;",
            "  title: string;",
            "  layer_type: LayerType;",
            '  raster_kind: "continuous" | "categorical" | "bitmask" | "vector" | "report";',
            "  availability_status: AvailabilityStatus;",
            "  units: string;",
            "  crs_id: LunarCrsId | null;",
            "  coordinate_system_mode: CoordinateSystemMode;",
            "  native_resolution_m: number | null;",
            "  visualization_resolution_m: number | null;",
            "  width_px: number;",
            "  height_px: number;",
            "  bounds_projected_m: [number, number, number, number];",
            "  bounds_lonlat_deg: [number, number, number, number] | null;",
            "  zoom_range: [number, number] | null;",
            "  tile_scheme_id: string;",
            "  artifact_version: string;",
            "  nodata_value: number | null;",
            "  cog_available: boolean;",
            "  cog_artifact_id: string | null;",
            "  legend: Record<string, unknown>;",
            "  limitations: string[];",
            "  provenance: Record<string, unknown>;",
            "  urls: Record<string, string>;",
            "}",
            "",
            "export interface VisualizationLayerRegistryResponse {",
            "  analysis_id: string;",
            "  revision_id: string;",
            "  hazard_version: number;",
            "  crs_id: LunarCrsId;",
            "  coordinate_system_mode: CoordinateSystemMode;",
            "  tile_scheme_id: string;",
            "  total_layers: number;",
            "  layers: VisualizationLayerDescriptor[];",
            "}",
            "",
            "export interface PointInspectionResponse {",
            "  analysis_id: string;",
            "  layer_id: string;",
            "  artifact_version: string;",
            "  grid_cell: { row: number; col: number };",
            "  imagery_pixel: { col: number; row: number };",
            "  projected_m: [number, number] | null;",
            "  lunar_lon_lat_deg: [number, number] | null;",
            "  crs_id: string;",
            "  focused_value: number | number[] | null;",
            "  units: string;",
            "  native_resolution_m: number | null;",
            "  sampling_method: string;",
            "  measurements: {",
            "    hazard_classification: HazardClass;",
            "    boulder_density_per_100m2: number | null;",
            "    max_mapped_diameter_m: number | null;",
            "    rock_abundance_fraction: number | null;",
            "    mapped_clearance_m: number | null;",
            "    obstacle_occupancy: boolean | null;",
            "    elevation_m: number | null;",
            "    slope_deg: number | null;",
            "    coverage_valid: boolean;",
            "    visibility_status: number | null;",
            "    detectability_status: number | null;",
            "    mission_compatibility: number | null;",
            "  };",
            "  unknown_reason_flags: string[];",
            "  quality_flags: string[];",
            "  caveat: string;",
            "}",
            "",
            "export interface TerrainMetadataResponse {",
            "  analysis_id: string;",
            "  available: boolean;",
            "  lunar_reference_radius_m: number;",
            "  vertical_datum?: string;",
            "  crs_id: LunarCrsId;",
            "  coordinate_system_mode?: CoordinateSystemMode;",
            "  native_dem_dimensions_px?: [number, number];",
            "  native_dem_resolution_m: number | null;",
            "  bounds_projected_m?: [number, number, number, number];",
            "  bounds_lonlat_deg?: [number, number, number, number] | null;",
            "  elevation_bounds_m?: [number | null, number | null];",
            "  max_slope_deg?: number | null;",
            "  vertical_exaggeration_default?: number;",
            "  resolves_individual_boulders: boolean;",
            "  boulder_heights_fabricated?: boolean;",
            "  limitations: string[];",
            "}",
            "",
            "export interface ReadinessCacheMeta {",
            "  cache_hit: boolean;",
            "  checked_at_utc: string;",
            "  cache_age_sec: number;",
            "  ttl_sec: number;",
            "  stale: boolean;",
            "  last_probe_duration_ms: number;",
            "}",
            "",
            "export interface OpsMetricsSnapshot {",
            "  started_utc: string;",
            "  uptime_sec: number;",
            "  counters: Record<string, number>;",
            "  http_status_counts: Record<string, number>;",
            "  timings_ms: Record<string, { count: number; avg_ms: number; max_ms: number; p95_ms: number }>;",
            "  worker_heartbeat: { last_heartbeat_utc: string | null; age_sec: number | null; last_job: Record<string, unknown> | null };",
            "  queue_active_jobs: number;",
            "  queue_active_analyses: number;",
            "  model_lifecycle: Record<string, unknown>;",
            "}",
        ]
    )

    types_path = docs_dir / "types.ts"
    types_path.write_text("\n".join(ts_lines), encoding="utf-8")
    print(
        f"Exported OpenAPI ({len(spec.get('paths', {}))} paths, {len(schemas)} schemas) -> {openapi_path.name} and {types_path.name}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
