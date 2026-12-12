"""Immutable Stage 03 boulder catalogue loader & diameter/area validator (Task 03)."""
from __future__ import annotations

import json
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Sequence

import numpy as np

from science.schemas.contracts import BoulderCatalogueRecord

DiameterDefinition = Literal["equivalent_diameter_m", "feret_max_m"]
ALLOWED_DIAMETER_DEFINITIONS: tuple[str, ...] = ("equivalent_diameter_m", "feret_max_m")


@dataclass(frozen=True)
class PopulationRecord:
    """Immutable boulder record normalized for Stage 03F population statistics."""

    boulder_id: str
    source_image: str
    model_id: str
    checkpoint_sha256: str
    profile_id: str
    gsd_m_per_px: float | None
    confidence_raw: float | None
    confidence_calibrated: float | None
    equivalent_diameter_m: float | None
    feret_max_m: float | None
    area_m2: float | None
    perimeter_m: float | None
    projected_x_m: float | None
    projected_y_m: float | None
    lunar_lon_deg: float | None
    lunar_lat_deg: float | None
    dem_slope_deg: float | None
    coverage_valid: bool | None
    below_5px_provisional_floor: bool
    boundary_clipped: bool
    geometry_repaired: bool
    uncertainty_flags: tuple[str, ...]
    half_pixel_diameter_uncertainty_m: float | None
    registration_uncertainty_m: float | None
    height_m: float | None
    height_status: str | None


@dataclass(frozen=True)
class PopulationCatalogue:
    """Immutable survey-normalized Stage 03 boulder population catalogue."""

    source_id: str
    model_id: str
    checkpoint_sha256: str
    profile_id: str
    g1_status: str
    scientifically_optimized: bool
    gsd_m_per_px: float | None
    survey_area_m2: float
    nominal_raster_area_m2: float | None
    crs_id: str
    records: tuple[PopulationRecord, ...]
    rejected_invalid_records: tuple[dict[str, Any], ...] = ()
    provenance: dict[str, Any] = field(default_factory=dict)

    @property
    def total_records(self) -> int:
        return len(self.records)

    def extract_diameters(
        self,
        diameter_definition: DiameterDefinition = "equivalent_diameter_m",
        *,
        min_confidence: float | None = None,
        valid_coverage_only: bool = True,
        min_diameter_m: float | None = None,
        max_diameter_m: float | None = None,
    ) -> tuple[np.ndarray, tuple[PopulationRecord, ...], dict[str, int]]:
        """Extract strictly positive finite diameters of a single physical definition without mixing definitions."""
        if diameter_definition not in ALLOWED_DIAMETER_DEFINITIONS:
            raise ValueError(
                f"Unsupported diameter_definition '{diameter_definition}'. "
                f"Must choose explicitly between {ALLOWED_DIAMETER_DEFINITIONS}; never mix definitions."
            )
        if min_confidence is not None and not (0.0 <= min_confidence <= 1.0):
            raise ValueError(f"Invalid min_confidence: {min_confidence}")

        values: list[float] = []
        accepted: list[PopulationRecord] = []
        excluded = {
            "invalid_or_missing_diameter": 0,
            "excluded_invalid_coverage": 0,
            "below_min_confidence": 0,
            "outside_diameter_bounds": 0,
        }

        for rec in self.records:
            if valid_coverage_only and rec.coverage_valid is False:
                excluded["excluded_invalid_coverage"] += 1
                continue
            if min_confidence is not None:
                c = rec.confidence_calibrated if rec.confidence_calibrated is not None else rec.confidence_raw
                if c is None or not math.isfinite(c) or c < min_confidence:
                    excluded["below_min_confidence"] += 1
                    continue
            val = rec.equivalent_diameter_m if diameter_definition == "equivalent_diameter_m" else rec.feret_max_m
            if val is None or not math.isfinite(val) or val <= 0.0:
                excluded["invalid_or_missing_diameter"] += 1
                continue
            fval = float(val)
            if min_diameter_m is not None and fval < min_diameter_m:
                excluded["outside_diameter_bounds"] += 1
                continue
            if max_diameter_m is not None and fval > max_diameter_m:
                excluded["outside_diameter_bounds"] += 1
                continue
            values.append(fval)
            accepted.append(rec)

        return np.asarray(values, dtype=np.float64), tuple(accepted), excluded


def _safe_float(v: Any) -> float | None:
    if v is None:
        return None
    try:
        fv = float(v)
    except (TypeError, ValueError):
        return None
    return fv if math.isfinite(fv) else None


def _coerce_raw_record(raw: BoulderCatalogueRecord | dict[str, Any]) -> tuple[PopulationRecord | None, str | None]:
    if isinstance(raw, BoulderCatalogueRecord):
        d = raw.to_dict()
    elif isinstance(raw, dict):
        d = raw
    else:
        return None, f"Unsupported record type: {type(raw).__name__}"

    bid = str(d.get("boulder_id") or "").strip()
    if not bid:
        return None, "Missing boulder_id"

    unc = d.get("uncertainty") or {}
    prov = d.get("provenance") or {}
    flags = tuple(str(x) for x in (d.get("uncertainty_flags") or []))
    proj = d.get("projected_centroid_m")
    lonlat = d.get("lunar_lon_lat_deg")

    px_x = _safe_float(proj[0]) if isinstance(proj, (list, tuple)) and len(proj) >= 2 else None
    px_y = _safe_float(proj[1]) if isinstance(proj, (list, tuple)) and len(proj) >= 2 else None
    lon = _safe_float(lonlat[0]) if isinstance(lonlat, (list, tuple)) and len(lonlat) >= 2 else None
    lat = _safe_float(lonlat[1]) if isinstance(lonlat, (list, tuple)) and len(lonlat) >= 2 else None

    eq_d = _safe_float(d.get("equivalent_diameter_m"))
    fer_d = _safe_float(d.get("feret_max_m"))
    area = _safe_float(d.get("area_m2"))

    # Explicitly reject records whose reported sizes are physically non-positive
    if eq_d is not None and eq_d <= 0.0:
        return None, f"Non-positive equivalent_diameter_m={eq_d}"
    if fer_d is not None and fer_d <= 0.0:
        return None, f"Non-positive feret_max_m={fer_d}"
    if area is not None and area <= 0.0:
        return None, f"Non-positive area_m2={area}"
    if eq_d is None and fer_d is None:
        return None, "Both equivalent_diameter_m and feret_max_m are missing/non-finite"

    # Extract optional Stage 03E height status cleanly without inventing height
    phot = d.get("photometry") or {}
    h_val = _safe_float(d.get("height_m"))
    h_status = phot.get("height_status") or unc.get("height_status")

    rec = PopulationRecord(
        boulder_id=bid,
        source_image=str(d.get("source_image") or ""),
        model_id=str(d.get("model_id") or prov.get("model_id") or "unknown_model"),
        checkpoint_sha256=str(d.get("checkpoint_sha256") or prov.get("checkpoint_sha256") or ""),
        profile_id=str(d.get("profile_id") or prov.get("profile_id") or "unknown_profile"),
        gsd_m_per_px=_safe_float(d.get("gsd_m_per_px")),
        confidence_raw=_safe_float(d.get("confidence_raw")),
        confidence_calibrated=_safe_float(d.get("confidence_calibrated")),
        equivalent_diameter_m=eq_d,
        feret_max_m=fer_d,
        area_m2=area,
        perimeter_m=_safe_float(d.get("perimeter_m")),
        projected_x_m=px_x,
        projected_y_m=px_y,
        lunar_lon_deg=lon,
        lunar_lat_deg=lat,
        dem_slope_deg=_safe_float(d.get("dem_slope_deg")),
        coverage_valid=d.get("coverage_valid") if isinstance(d.get("coverage_valid"), bool) else None,
        below_5px_provisional_floor=bool(unc.get("below_5px_provisional_floor", False)),
        boundary_clipped="CLIPPED_BY_IMAGE_BOUNDARY" in flags,
        geometry_repaired="GEOMETRY_SELF_INTERSECTION_REPAIRED" in flags,
        uncertainty_flags=flags,
        half_pixel_diameter_uncertainty_m=_safe_float(unc.get("half_pixel_diameter_uncertainty_m")),
        registration_uncertainty_m=_safe_float(unc.get("registration_uncertainty_m")),
        height_m=h_val,
        height_status=str(h_status) if h_status is not None else None,
    )
    return rec, None


def load_population_catalogue(
    records_or_path: str | Path | Sequence[BoulderCatalogueRecord | dict[str, Any]],
    *,
    survey_area_m2: float,
    source_id: str | None = None,
    nominal_raster_area_m2: float | None = None,
    crs_id: str = "IAU_2015:30100",
    provenance: dict[str, Any] | None = None,
) -> PopulationCatalogue:
    """Load an immutable Stage 03 boulder catalogue normalized by valid surveyed area (m²)."""
    if not math.isfinite(survey_area_m2) or survey_area_m2 <= 0.0:
        raise ValueError(
            f"Valid surveyed area must be finite and strictly positive (got {survey_area_m2}); "
            "cannot normalize densities."
        )
    if nominal_raster_area_m2 is not None and (not math.isfinite(nominal_raster_area_m2) or nominal_raster_area_m2 <= 0.0):
        raise ValueError(f"Invalid nominal_raster_area_m2: {nominal_raster_area_m2}")

    raw_items: list[BoulderCatalogueRecord | dict[str, Any]]
    meta_prov: dict[str, Any] = dict(provenance or {})
    if isinstance(records_or_path, (str, Path)):
        p = Path(records_or_path)
        payload = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(payload, dict) and "records" in payload:
            raw_items = list(payload["records"])
            meta_prov.setdefault("catalogue_file", str(p))
            if "illumination_observation" in payload:
                meta_prov.setdefault("stage03e_illumination_status", payload["illumination_observation"].get("solar_geometry", {}).get("status"))
        elif isinstance(payload, list):
            raw_items = list(payload)
            meta_prov.setdefault("catalogue_file", str(p))
        else:
            raise ValueError(f"Unrecognized catalogue JSON structure in {p}")
    else:
        raw_items = list(records_or_path)

    accepted: list[PopulationRecord] = []
    rejected: list[dict[str, Any]] = []
    for idx, item in enumerate(raw_items):
        rec, err = _coerce_raw_record(item)
        if rec is None:
            rejected.append({"index": idx, "reason": err})
        else:
            accepted.append(rec)

    if accepted:
        first = accepted[0]
        src = source_id or first.source_image or "unknown_source"
        model_id = first.model_id
        ckpt = first.checkpoint_sha256
        prof = first.profile_id
        gsd = first.gsd_m_per_px
        raw_item_prov = (raw_items[0].to_dict().get("provenance") if isinstance(raw_items[0], BoulderCatalogueRecord) else raw_items[0].get("provenance")) or {}
        g1_status = str(raw_item_prov.get("g1_status", meta_prov.get("g1_status", "UNKNOWN")))
        sci_opt = bool(raw_item_prov.get("scientifically_optimized", meta_prov.get("scientifically_optimized", False)))
    else:
        src = source_id or meta_prov.get("source_id", "empty_source")
        model_id = str(meta_prov.get("model_id", "unknown_model"))
        ckpt = str(meta_prov.get("checkpoint_sha256", ""))
        prof = str(meta_prov.get("profile_id", "unknown_profile"))
        gsd = _safe_float(meta_prov.get("gsd_m_per_px"))
        g1_status = str(meta_prov.get("g1_status", "UNKNOWN"))
        sci_opt = bool(meta_prov.get("scientifically_optimized", False))

    return PopulationCatalogue(
        source_id=src,
        model_id=model_id,
        checkpoint_sha256=ckpt,
        profile_id=prof,
        g1_status=g1_status,
        scientifically_optimized=sci_opt,
        gsd_m_per_px=gsd,
        survey_area_m2=float(survey_area_m2),
        nominal_raster_area_m2=float(nominal_raster_area_m2) if nominal_raster_area_m2 is not None else None,
        crs_id=crs_id,
        records=tuple(accepted),
        rejected_invalid_records=tuple(rejected),
        provenance=meta_prov,
    )
