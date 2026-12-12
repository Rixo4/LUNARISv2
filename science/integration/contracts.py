"""Unified strict JSON contracts, Pydantic-compatible specs & evidence dashboard summary (Tasks 06 & 09)."""
from __future__ import annotations

import json
import math
from typing import Any

from science.schemas.contracts import EARTH_CRS_PATTERNS, LOCKED_LUNAR_CRS


class StrictContractError(ValueError):
    """Raised when NaN/Inf, forbidden Earth CRS, or unvalidated contract leakage is detected."""


def sanitize_strict_json(obj: Any, *, allow_replace_nan: bool = False) -> Any:
    """Validate/sanitize data structures for strict RFC 8259 JSON (`allow_nan=False`)."""
    if isinstance(obj, float):
        if math.isfinite(obj):
            return obj
        if allow_replace_nan:
            return None
        raise StrictContractError(f"Non-finite float {obj!r} forbidden in strict scientific JSON.")
    if isinstance(obj, dict):
        return {str(k): sanitize_strict_json(v, allow_replace_nan=allow_replace_nan) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [sanitize_strict_json(v, allow_replace_nan=allow_replace_nan) for v in obj]
    return obj


def dump_strict_json(payload: Any, *, indent: int = 2) -> str:
    """Serialize payload enforcing `allow_nan=False` and Lunar CRS safety checks."""
    clean = sanitize_strict_json(payload, allow_replace_nan=False)
    assert_no_earth_crs(clean)
    return json.dumps(clean, indent=indent, allow_nan=False)


def assert_no_earth_crs(payload: Any, *, path: str = "root") -> None:
    """Recursively verify no Earth CRS identifier appears in CRS fields."""
    if isinstance(payload, dict):
        for k, v in payload.items():
            kl = str(k).lower()
            if kl in ("crs", "crs_id", "crs_wkt", "projcs", "geogcs") and isinstance(v, str):
                up = v.upper()
                for pat in EARTH_CRS_PATTERNS:
                    if pat in up:
                        raise StrictContractError(f"Forbidden Earth CRS '{pat}' found at {path}.{k}: {v}")
            else:
                assert_no_earth_crs(v, path=f"{path}.{k}")
    elif isinstance(payload, (list, tuple)):
        for idx, item in enumerate(payload):
            assert_no_earth_crs(item, path=f"{path}[{idx}]")


def pydantic_schema_compatibility_specs() -> dict[str, Any]:
    """Return Pydantic v2 / FastAPI compatible structural field contracts without requiring pydantic runtime import."""
    return {
        "schema_version": "1.0",
        "lunar_crs_default": LOCKED_LUNAR_CRS,
        "strict_json_rules": {
            "allow_nan": False,
            "missing_numeric_as_null": True,
            "forbid_earth_crs": list(EARTH_CRS_PATTERNS),
        },
        "models": {
            "AnalysisRequest": ["source_imagery_path", "dem_path", "coverage_path", "mode", "inference_profile", "hazard_config", "mission_requirements"],
            "AnalysisManifest": [
                "schema_version", "analysis_id", "source", "model", "inference",
                "geospatial", "survey", "boulder_catalogue", "hazards", "uncertainty",
                "photometry", "population", "mission_compatibility", "review_revision",
                "capabilities", "artifacts", "scientific_validation", "quality_flags", "provenance",
            ],
            "EvidenceDashboardSummary": [
                "source_evidence", "ai_evidence", "physical_evidence",
                "hazard_evidence", "advanced_scientific_evidence", "mission_evidence",
                "combined_accuracy_or_safety_pct",
            ],
            "ReviewRevisionRequest": ["reviewer_id", "summary_reason", "actions", "is_demonstration_only"],
        },
    }


def build_evidence_dashboard_summary(
    *,
    manifest: dict[str, Any],
) -> dict[str, Any]:
    """Construct the 6-domain Stage 03G frontend evidence contract (never fabricates combined scores)."""
    src = manifest.get("source") or {}
    mod = manifest.get("model") or {}
    inf = manifest.get("inference") or {}
    geo = manifest.get("geospatial") or {}
    surv = manifest.get("survey") or {}
    cat = manifest.get("boulder_catalogue") or {}
    haz = manifest.get("hazards") or {}
    unc = manifest.get("uncertainty") or {}
    phot = manifest.get("photometry") or {}
    pop = manifest.get("population") or {}
    mis = manifest.get("mission_compatibility") or {}
    sci = manifest.get("scientific_validation") or {}

    return sanitize_strict_json(
        {
            "analysis_id": manifest.get("analysis_id"),
            "execution_mode": inf.get("mode"),
            "source_evidence": {
                "imagery_source": src.get("image_id"),
                "source_sha256": src.get("source_sha256"),
                "crs_id": geo.get("crs_id"),
                "native_resolution_m_per_px": src.get("gsd_m_per_px"),
                "observed_area_m2": surv.get("observed_area_m2"),
                "terrain_dem_available": src.get("dem_available"),
                "coverage_mask_available": src.get("coverage_available"),
                "acquisition_metadata": src.get("acquisition_metadata"),
            },
            "ai_evidence": {
                "model_id": mod.get("model_id"),
                "checkpoint_sha256": mod.get("checkpoint_sha256"),
                "inference_profile": inf.get("profile_id"),
                "g1_status": mod.get("g1_status"),
                "scientifically_optimized": mod.get("scientifically_optimized"),
                "calibration_status": unc.get("calibration_applicability"),
                "detectability_supported": unc.get("detectability_supported"),
            },
            "physical_evidence": {
                "mapped_boulder_count": cat.get("active_count"),
                "baseline_ai_count": cat.get("baseline_ai_count"),
                "equivalent_diameter_summary_m": cat.get("equivalent_diameter_summary_m"),
                "feret_max_summary_m": cat.get("feret_max_summary_m"),
                "mapped_polygon_area_sum_m2": cat.get("summed_polygon_area_m2"),
                "unioned_occupied_rock_area_m2": haz.get("unioned_mapped_rock_area_m2"),
                "boulder_heights_available_count": cat.get("heights_available_count", 0),
                "measurement_limitations": cat.get("limitations", []),
            },
            "hazard_evidence": {
                "hazard_class_areas": haz.get("area_stats"),
                "density_summary": haz.get("density_summary"),
                "clearance_summary": haz.get("clearance_summary"),
                "unknown_reason_counts": unc.get("unknown_reason_counts"),
            },
            "advanced_scientific_evidence": {
                "photometry_status": phot.get("solar_geometry_status"),
                "valid_conditional_height_count": phot.get("conditional_heights_computed", 0),
                "population_validation_status": pop.get("validation_status"),
                "population_completeness_status": pop.get("completeness_model_status"),
                "population_distribution_fit": pop.get("distribution_type"),
                "experimental_unresolved_density_per_m2": pop.get("estimated_unresolved_density_per_m2"),
            },
            "mission_evidence": {
                "mission_id": mis.get("mission_id"),
                "overall_compatibility_status": mis.get("overall_status"),
                "unsupported_requirements": mis.get("reasons", []),
                "missing_evidence": unc.get("missing_evidence", []),
            },
            "gate_statuses": sci,
            "combined_accuracy_or_safety_pct": None,  # Strictly NEVER invented
            "scientific_disclaimer": (
                "Outputs reflect mapped evidence, physical geometry, and conditional statistical diagnostics; "
                "no combined safety score or unvalidated landing certification is reported."
            ),
        },
        allow_replace_nan=False,
    )
