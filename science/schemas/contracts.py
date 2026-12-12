"""Versioned Stage 02 <-> Stage 03 and `.venv-ml` <-> `.venv-geo` data contracts.

Defines:
- `Stage02DetectionsInterchange`: checkpoint-agnostic raw Stage 02 payload preservation.
- `GeoBridgeRequest` / `GeoBridgeResponse`: subprocess JSON contract bridging
  `.venv-geo` (`rasterio`, `pyproj`) and `.venv-ml` (`torch`, `shapely`, `scipy`, `cv2`).
- `BoulderCatalogueRecord`: Task 11 exact boulder record schema (never fabricates heights).
- `make_lunar_feature_collection`: Lunar-explicit spatial JSON output (explicitly NOT
  standard Earth RFC 7946 WGS84 GeoJSON).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

STAGE03_SCHEMA_VERSION = "3.1.0"
LOCKED_LUNAR_CRS = "IAU_2015:30100"
LOCKED_LUNAR_RADIUS_M = 1_737_400.0
EARTH_CRS_PATTERNS = (
    "EPSG:4326",
    "EPSG:3857",
    "WGS 84",
    "WGS84",
    "WGS_1984",
    "GRS 1980",
    "GRS80",
    "NAD83",
    "NAD27",
    "ETRS89",
    "WORLD_MERCATOR",
    "PSEUDO_MERCATOR",
)

REQUIRED_CATALOGUE_FIELDS = (
    "boulder_id",
    "source_image",
    "model_id",
    "checkpoint_sha256",
    "profile_id",
    "confidence_raw",
    "confidence_calibrated",
    "bbox_px",
    "polygon_px",
    "pixel_centroid",
    "projected_centroid_m",
    "lunar_lon_lat_deg",
    "crs",
    "gsd_m_per_px",
    "pixel_area",
    "area_m2",
    "feret_max_px",
    "feret_max_m",
    "feret_min_px",
    "feret_min_m",
    "equivalent_diameter_px",
    "equivalent_diameter_m",
    "major_axis_m",
    "minor_axis_m",
    "aspect_ratio",
    "perimeter_m",
    "height_m",
    "dem_elevation_m",
    "dem_slope_deg",
    "coverage_valid",
    "uncertainty_flags",
    "detectability_note",
    "provenance",
)


@dataclass(frozen=True)
class GeoBridgeRequest:
    """Versioned request contract sent from `.venv-ml` to `.venv-geo`."""

    action: str
    payload: dict[str, Any]
    schema_version: str = STAGE03_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class GeoBridgeResponse:
    """Versioned response contract returned by `.venv-geo`."""

    ok: bool
    action: str
    result: dict[str, Any] = field(default_factory=dict)
    error: str | None = None
    schema_version: str = STAGE03_SCHEMA_VERSION
    geo_env: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "GeoBridgeResponse":
        return cls(
            ok=bool(data.get("ok", False)),
            action=str(data.get("action", "")),
            result=dict(data.get("result") or {}),
            error=data.get("error"),
            schema_version=str(data.get("schema_version", STAGE03_SCHEMA_VERSION)),
            geo_env=dict(data.get("geo_env") or {}),
        )


@dataclass(frozen=True)
class Stage02DetectionsInterchange:
    """Normalized, immutable snapshot of Stage 02 detections before Stage 03 metrics."""

    source_image: str
    model_id: str
    checkpoint_path: str
    checkpoint_sha256: str
    profile_id: str
    method: str
    gsd_m_per_px: float | None
    latency_ms: float | None
    head_max_det: int | dict[str, Any] | None
    scientifically_optimized: bool
    g1_status: str
    detections: tuple[dict[str, Any], ...]
    dedup_stats: dict[str, Any] = field(default_factory=dict)
    warnings: tuple[str, ...] = ()
    schema_version: str = STAGE03_SCHEMA_VERSION

    @classmethod
    def from_detector_output(
        cls,
        output: dict[str, Any],
        *,
        source_image: str,
        gsd_m_per_px: float | None,
        g1_status: str = "G1_NOT_PASSED_FALLBACK_ACTIVE",
    ) -> "Stage02DetectionsInterchange":
        """Build an immutable Stage 02 interchange record from `LunarBoulderDetector.predict`."""
        profile_info = output.get("profile") or {}
        profile_id = str(
            profile_info.get("profile_id")
            if isinstance(profile_info, dict)
            else profile_info or "unknown"
        )
        raw_dets = tuple(dict(det) for det in (output.get("detections") or []))
        return cls(
            source_image=str(source_image),
            model_id=str(output.get("model_id", "unknown_model")),
            checkpoint_path=str(output.get("checkpoint_path", "")),
            checkpoint_sha256=str(output.get("checkpoint_sha256", "")),
            profile_id=profile_id,
            method=str(output.get("method", "unknown")),
            gsd_m_per_px=float(gsd_m_per_px) if gsd_m_per_px is not None else None,
            latency_ms=float(output["latency_ms"]) if output.get("latency_ms") is not None else None,
            head_max_det=output.get("head_max_det"),
            scientifically_optimized=bool(output.get("scientifically_optimized", False)),
            g1_status=str(g1_status),
            detections=raw_dets,
            dedup_stats=dict(output.get("dedup_stats") or {}),
            warnings=tuple(str(w) for w in (output.get("warnings") or ())),
        )


@dataclass(frozen=True)
class BoulderCatalogueRecord:
    """Authoritative Stage 03 boulder measurement record schema."""

    boulder_id: str
    source_image: str
    model_id: str
    checkpoint_sha256: str
    profile_id: str
    confidence_raw: float | None
    confidence_calibrated: float | None
    bbox_px: list[float]
    polygon_px: list[list[float]]
    pixel_centroid: list[float]
    projected_centroid_m: list[float] | None
    lunar_lon_lat_deg: list[float] | None
    crs: str | None
    gsd_m_per_px: float | None
    pixel_area: float
    area_m2: float | None
    feret_max_px: float
    feret_max_m: float | None
    feret_min_px: float
    feret_min_m: float | None
    equivalent_diameter_px: float
    equivalent_diameter_m: float | None
    major_axis_m: float | None
    minor_axis_m: float | None
    aspect_ratio: float | None
    perimeter_m: float | None
    height_m: float | None
    dem_elevation_m: float | None
    dem_slope_deg: float | None
    coverage_valid: bool | None
    uncertainty_flags: list[str]
    detectability_note: str
    provenance: dict[str, Any]
    polygon_projected_m: list[list[float]] | None = None
    polygon_lunar_lon_lat_deg: list[list[float]] | None = None
    uncertainty: dict[str, Any] = field(default_factory=dict)
    raw_detection_snapshot: dict[str, Any] = field(default_factory=dict)
    schema_version: str = STAGE03_SCHEMA_VERSION

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def validate_boulder_catalogue_record(record: dict[str, Any]) -> list[str]:
    """Validate a boulder catalogue dictionary against Task 11 schema requirements."""
    errors: list[str] = []
    for key in REQUIRED_CATALOGUE_FIELDS:
        if key not in record:
            errors.append(f"Missing required field: {key}")
    if "height_m" in record and record["height_m"] is not None:
        errors.append("height_m must be None (null) unless valid shadow/stereo height inversion exists.")
    crs_val = record.get("crs")
    if isinstance(crs_val, str):
        upper = crs_val.upper()
        for pat in EARTH_CRS_PATTERNS:
            if pat in upper:
                errors.append(f"Earth CRS detected in boulder record: {pat}")
    return errors


def make_lunar_feature_collection(
    *,
    features: list[dict[str, Any]],
    crs_info: dict[str, Any],
    provenance: dict[str, Any],
    coordinate_system_mode: str = "lunar_georeferenced",
) -> dict[str, Any]:
    """Construct a lunar-explicit `LunarFeatureCollection` spatial JSON object.

    Explicitly declares `planetary_body="moon"`, `rfc7946_earth_geojson=false`,
    axis order `[lon_east_deg, lat_planetocentric_deg]`, and lunar sphere radius so
    downstream consumers never interpret coordinates as Earth WGS84 GeoJSON.
    """
    return {
        "type": "LunarFeatureCollection",
        "schema_version": STAGE03_SCHEMA_VERSION,
        "planetary_body": "moon",
        "rfc7946_earth_geojson": False,
        "coordinate_system_mode": coordinate_system_mode,
        "crs": crs_info,
        "coordinate_order": ["lon_east_deg", "lat_planetocentric_deg"],
        "longitude_domain": "[-180, 180)",
        "units": {"planar": "m", "angles": "deg", "elevation": "m_above_lunar_sphere_1737400m"},
        "provenance": provenance,
        "feature_count": len(features),
        "features": features,
    }


def validate_lunar_feature_collection(payload: dict[str, Any]) -> list[str]:
    """Validate structural and planetary invariants of a `LunarFeatureCollection`."""
    errors: list[str] = []
    if payload.get("type") != "LunarFeatureCollection":
        errors.append("type must be 'LunarFeatureCollection' (not standard Earth GeoJSON FeatureCollection).")
    if payload.get("planetary_body") != "moon":
        errors.append("planetary_body must be 'moon'.")
    if payload.get("rfc7946_earth_geojson") is not False:
        errors.append("rfc7946_earth_geojson must be explicitly false.")
    crs = payload.get("crs") or {}
    if float(crs.get("radius_m", 0.0)) != LOCKED_LUNAR_RADIUS_M:
        errors.append(f"crs.radius_m must equal {LOCKED_LUNAR_RADIUS_M}.")
    if "coordinate_order" not in payload:
        errors.append("coordinate_order is required.")
    if "provenance" not in payload:
        errors.append("provenance is required.")
    return errors
