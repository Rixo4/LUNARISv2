"""Three-tier geospatial & non-geospatial imagery ingestion engine.

Tiers:
- **Tier A (`tier_a_geotiff`)**: Georeferenced planetary GeoTIFF read via `.venv-geo`
  `rasterio`/`pyproj` bridge (or direct in-process `rasterio`). Validates lunar CRS,
  non-singular affine transform, NoData, and finite values.
- **Tier B (`tier_b_nongeoreferenced`)**: Non-georeferenced PNG/JPEG/BMP/WebP image.
  Uses explicit **image-local** pixel coordinate mode by default unless a valid sidecar
  world file + Lunar CRS OR `>= 3` non-collinear GCP control points + Lunar CRS are supplied.
  Never fabricates fake lunar lon/lat coordinates!
- **Tier C (`tier_c_raw_planetary_unsupported`)**: Raw PDS/ISIS EDR/CDR/IMG/CUB products
  fail cleanly with `UnsupportedRawPlanetaryProductError` documenting exact ISIS3 + SPICE
  + GDAL preprocessing commands.
"""
from __future__ import annotations

import hashlib
import math
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, Sequence

import numpy as np
from PIL import Image

from science.geospatial.coordinates import (
    AffineTransform2D,
    compute_roundtrip_metadata,
    fit_affine_from_gcps,
)
from science.geospatial.crs import (
    LunarCRSDefinition,
    parse_lunar_crs_wkt,
    validate_lunar_crs,
)
from science.geospatial.geo_bridge import call_geo_bridge
from science.geospatial.metadata import (
    classify_raster_semantic_role,
    find_sidecar_world_file,
    parse_pds3_lbl,
    parse_world_file,
)

IngestionTier = Literal[
    "tier_a_geotiff",
    "tier_b_nongeoreferenced",
    "tier_c_raw_planetary_unsupported",
]

TIER_A_EXTENSIONS = {".tif", ".tiff"}
TIER_B_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".webp"}
TIER_C_EXTENSIONS = {".img", ".cub", ".edr", ".cdr", ".lbl", ".dat"}


class UnsupportedRawPlanetaryProductError(ValueError):
    """Raised when Tier C raw PDS/ISIS imagery is supplied without map-projection conversion."""


@dataclass(frozen=True)
class RasterProduct:
    """Unified verified container for Tier A GeoTIFFs and Tier B imagery."""

    path: Path
    sha256: str
    tier: IngestionTier
    georeferenced: bool
    coordinate_system_mode: Literal["lunar_georeferenced", "image_local"]
    width: int
    height: int
    count: int
    dtypes: tuple[str, ...]
    data: np.ndarray  # shape (count, height, width)
    valid_mask: np.ndarray  # bool shape (height, width) across valid pixels
    nodata: float | str | None
    crs: LunarCRSDefinition | None
    transform: AffineTransform2D | None
    gsd_x_m_per_px: float | None
    gsd_y_m_per_px: float | None
    bounds_projected_m: tuple[float, float, float, float] | None
    semantic_role: str
    numeric_physical_values: bool
    tags: dict[str, str] = field(default_factory=dict)
    stats: dict[str, Any] = field(default_factory=dict)
    lbl_metadata: dict[str, Any] | None = None
    gcp_rmse_m: float | None = None
    roundtrip_report: dict[str, Any] | None = None
    warnings: tuple[str, ...] = ()

    @property
    def nominal_gsd_m_per_px(self) -> float | None:
        if self.gsd_x_m_per_px is None or self.gsd_y_m_per_px is None:
            return None
        return float(0.5 * (self.gsd_x_m_per_px + self.gsd_y_m_per_px))

    def to_rgb_uint8(self) -> np.ndarray:
        """Convert underlying raster array safely into `(H, W, 3)` uint8 for Stage 02 inference."""
        if self.count >= 3:
            rgb = np.transpose(self.data[:3], (1, 2, 0))
            if rgb.dtype == np.uint8:
                return rgb
            rmin, rmax = float(np.nanmin(rgb)), float(np.nanmax(rgb))
            if rmax > rmin:
                return np.clip((rgb - rmin) / (rmax - rmin) * 255.0, 0, 255).astype(np.uint8)
            return np.zeros((self.height, self.width, 3), dtype=np.uint8)
        band = self.data[0]
        if band.dtype != np.uint8:
            valid = band[self.valid_mask]
            if valid.size == 0:
                u8 = np.zeros((self.height, self.width), dtype=np.uint8)
            else:
                bmin, bmax = float(valid.min()), float(valid.max())
                scaled = (band - bmin) / (bmax - bmin) * 255.0 if bmax > bmin else np.zeros_like(band, dtype=np.float32)
                u8 = np.where(self.valid_mask, np.clip(scaled, 0, 255), 0).astype(np.uint8)
        else:
            u8 = band
        return np.stack([u8, u8, u8], axis=-1)


def _format_tier_c_guidance(path: Path) -> str:
    return (
        f"Tier C raw planetary PDS/ISIS/EDR product '{path.name}' is unsupported directly in Stage 03. "
        "Required ISIS3 / SPICE / GDAL calibration & map-projection workflow before LUNARIS ingestion:\n"
        f"  1. lronac2isis from={path.name} to=raw.cub\n"
        "  2. spiceinit from=raw.cub\n"
        "  3. lronaccal from=raw.cub to=cal.cub\n"
        "  4. cam2map from=cal.cub to=proj.cub map=lunar_iau2015_equirectangular.map\n"
        "  5. gdal_translate -of GTiff -a_srs '+proj=eqc +R=1737400 +units=m' proj.cub georef_lunar.tif"
    )


def inspect_raster_product(
    path: str | Path,
    *,
    repo_root: str | Path | None = None,
) -> dict[str, Any]:
    """Inspect GeoTIFF metadata via `.venv-geo` without loading full pixel arrays if large."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Raster file not found: {p}")
    ext = p.suffix.lower()
    if ext in TIER_C_EXTENSIONS:
        raise UnsupportedRawPlanetaryProductError(_format_tier_c_guidance(p))
    if ext in TIER_A_EXTENSIONS:
        resp = call_geo_bridge(
            "inspect_geotiff",
            {"path": str(p), "include_array_npz": False},
            repo_root=repo_root,
        )
        if not resp.ok:
            raise ValueError(f"Failed inspecting GeoTIFF '{p}': {resp.error}")
        return resp.result
    raise ValueError(f"inspect_raster_product supports Tier A GeoTIFFs; got '{ext}' for {p}")


def _validate_positive_gsd(gsd: float | None, label: str = "gsd_m_per_px") -> float | None:
    if gsd is None:
        return None
    val = float(gsd)
    if not math.isfinite(val) or val <= 0:
        raise ValueError(f"Invalid non-positive/non-finite {label}: {gsd}")
    return val


def load_raster_product(
    path: str | Path,
    *,
    repo_root: str | Path | None = None,
    expected_role: str | None = None,
    lbl_path: str | Path | None = None,
    assumed_gsd_m_per_px: float | None = None,
    world_file: str | Path | None = None,
    crs_wkt_or_id: LunarCRSDefinition | str | None = None,
    control_points: Sequence[dict[str, float]] | None = None,
    require_georeferenced: bool = False,
) -> RasterProduct:
    """Ingest a planetary raster following Tier A / Tier B / Tier C contracts."""
    p = Path(path)
    if not p.exists():
        raise FileNotFoundError(f"Raster file not found: {p}")
    ext = p.suffix.lower()
    if ext in TIER_C_EXTENSIONS:
        raise UnsupportedRawPlanetaryProductError(_format_tier_c_guidance(p))

    assumed_gsd = _validate_positive_gsd(assumed_gsd_m_per_px, "assumed_gsd_m_per_px")
    lbl_info = parse_pds3_lbl(lbl_path) if lbl_path and Path(lbl_path).exists() else None

    if ext in TIER_A_EXTENSIONS:
        resp = call_geo_bridge(
            "inspect_geotiff",
            {"path": str(p), "include_array_npz": True},
            repo_root=repo_root,
        )
        if not resp.ok:
            raise ValueError(f"Corrupt or unreadable GeoTIFF '{p}': {resp.error}")
        meta = resp.result
        npz_path = meta.get("array_npz_path")
        try:
            with np.load(npz_path) as npz:
                arr = npz["array"].copy()
                valid_raw = npz["valid_mask"].astype(bool)
        finally:
            if npz_path and os.path.exists(npz_path):
                os.remove(npz_path)

        crs_wkt = meta.get("crs_wkt")
        if not crs_wkt:
            if crs_wkt_or_id is not None:
                crs = validate_lunar_crs(crs_wkt_or_id)
            else:
                raise ValueError(
                    f"Tier A GeoTIFF '{p.name}' lacks embedded CRS metadata; cannot project onto Moon."
                )
        else:
            crs = parse_lunar_crs_wkt(crs_wkt)

        transform = AffineTransform2D.from_sequence(meta["transform"])
        valid_2d = np.all(valid_raw, axis=0) if valid_raw.ndim == 3 else valid_raw
        if int(meta["valid_pixel_count"]) == 0:
            raise ValueError(f"Raster '{p.name}' contains zero valid pixels (100% NoData/NaN).")

        role, numeric_valid, notes = classify_raster_semantic_role(
            path=p,
            count=int(meta["count"]),
            dtypes=list(meta["dtypes"]),
            lbl_info=lbl_info,
            explicit_role=expected_role,
        )
        rt = compute_roundtrip_metadata(transform, crs, int(meta["width"]), int(meta["height"]))
        bounds = tuple(float(v) for v in meta["bounds"])
        return RasterProduct(
            path=p,
            sha256=str(meta["sha256"]),
            tier="tier_a_geotiff",
            georeferenced=True,
            coordinate_system_mode="lunar_georeferenced",
            width=int(meta["width"]),
            height=int(meta["height"]),
            count=int(meta["count"]),
            dtypes=tuple(str(d) for d in meta["dtypes"]),
            data=arr,
            valid_mask=valid_2d,
            nodata=meta.get("nodata"),
            crs=crs,
            transform=transform,
            gsd_x_m_per_px=transform.pixel_size_x,
            gsd_y_m_per_px=transform.pixel_size_y,
            bounds_projected_m=(bounds[0], bounds[1], bounds[2], bounds[3]),
            semantic_role=role,
            numeric_physical_values=numeric_valid,
            tags=dict(meta.get("tags") or {}),
            stats={
                "min": meta.get("min_val"),
                "max": meta.get("max_val"),
                "mean": meta.get("mean_val"),
                "std": meta.get("std_val"),
                "valid_pixel_count": meta.get("valid_pixel_count"),
                "valid_fraction": meta.get("valid_fraction"),
                "nan_count": meta.get("nan_count"),
                "inf_count": meta.get("inf_count"),
            },
            lbl_metadata=lbl_info,
            roundtrip_report=rt,
            warnings=tuple(notes),
        )

    if ext in TIER_B_EXTENSIONS:
        raw_bytes = p.read_bytes()
        sha256 = hashlib.sha256(raw_bytes).hexdigest()
        try:
            with Image.open(p) as im:
                im.load()
                arr_hw = np.asarray(im)
        except Exception as exc:
            raise ValueError(f"Corrupt or unreadable Tier B image '{p}': {exc}") from exc
        if arr_hw.ndim == 2:
            arr = arr_hw[np.newaxis, :, :]
        elif arr_hw.ndim == 3:
            arr = np.transpose(arr_hw[:, :, :3], (2, 0, 1)) if arr_hw.shape[2] >= 3 else np.transpose(arr_hw, (2, 0, 1))
        else:
            raise ValueError(f"Unsupported image rank {arr_hw.ndim} in '{p}'")
        count, height, width = arr.shape
        valid_mask = np.ones((height, width), dtype=bool)
        warnings_list: list[str] = []

        wf_path = Path(world_file) if world_file is not None else find_sidecar_world_file(p)
        transform: AffineTransform2D | None = None
        crs: LunarCRSDefinition | None = None
        gcp_rmse: float | None = None
        georef = False

        if control_points is not None:
            if crs_wkt_or_id is None:
                raise ValueError("control_points georeferencing requires explicit lunar `crs_wkt_or_id`.")
            crs = validate_lunar_crs(crs_wkt_or_id)
            transform, gcp_rmse = fit_affine_from_gcps(control_points)
            georef = True
            warnings_list.append(
                f"Tier B upgraded via {len(control_points)} GCP affine fit (RMSE={gcp_rmse:.4f} m)."
            )
        elif wf_path is not None and wf_path.exists():
            if crs_wkt_or_id is None:
                raise ValueError(
                    f"World file '{wf_path.name}' found for '{p.name}', but explicit lunar CRS metadata (`crs_wkt_or_id`) is required."
                )
            crs = validate_lunar_crs(crs_wkt_or_id)
            transform = parse_world_file(wf_path)
            georef = True
            warnings_list.append(f"Tier B georeferenced from sidecar world file '{wf_path.name}'.")

        if require_georeferenced and not georef:
            raise ValueError(
                f"Tier B image '{p.name}' lacks georeferencing (world file/GCP + lunar CRS); cannot satisfy require_georeferenced=True."
            )

        if not georef:
            warnings_list.append(
                "Tier B image ingested in image-local coordinate mode (lunar lon/lat withheld; never fabricated)."
            )
            if assumed_gsd is None:
                warnings_list.append("No assumed_gsd_m_per_px supplied: metric physical units will remain null.")

        gsd_x = transform.pixel_size_x if transform is not None else assumed_gsd
        gsd_y = transform.pixel_size_y if transform is not None else assumed_gsd
        bounds = transform.bounds(width, height) if transform is not None else None
        rt = compute_roundtrip_metadata(transform, crs, width, height) if (transform and crs) else None
        role, numeric_valid, notes = classify_raster_semantic_role(
            path=p,
            count=count,
            dtypes=[str(arr.dtype)] * count,
            lbl_info=lbl_info,
            explicit_role=expected_role,
        )
        warnings_list.extend(notes)

        return RasterProduct(
            path=p,
            sha256=sha256,
            tier="tier_b_nongeoreferenced",
            georeferenced=georef,
            coordinate_system_mode="lunar_georeferenced" if georef else "image_local",
            width=int(width),
            height=int(height),
            count=int(count),
            dtypes=tuple(str(arr.dtype) for _ in range(count)),
            data=arr,
            valid_mask=valid_mask,
            nodata=None,
            crs=crs,
            transform=transform,
            gsd_x_m_per_px=gsd_x,
            gsd_y_m_per_px=gsd_y,
            bounds_projected_m=bounds,
            semantic_role=role,
            numeric_physical_values=numeric_valid,
            stats={
                "min": float(arr.min()),
                "max": float(arr.max()),
                "mean": float(arr.mean()),
                "std": float(arr.std()),
                "valid_pixel_count": int(valid_mask.sum()),
                "valid_fraction": 1.0,
                "nan_count": 0,
                "inf_count": 0,
            },
            lbl_metadata=lbl_info,
            gcp_rmse_m=gcp_rmse,
            roundtrip_report=rt,
            warnings=tuple(warnings_list),
        )

    raise ValueError(f"Unsupported file extension '{ext}' for '{p.name}'.")
