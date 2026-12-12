"""Geospatial raster & Apollo 17 dataset integrity validation."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from science.geospatial.crs import validate_lunar_crs
from science.geospatial.raster import RasterProduct, load_raster_product


@dataclass(frozen=True)
class RasterValidationReport:
    """Audit outcome for a single ingested raster product."""

    path: str
    valid: bool
    checks: dict[str, bool]
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def validate_raster_product(
    product: RasterProduct,
    *,
    require_georeferenced: bool = False,
) -> RasterValidationReport:
    """Validate raster geometry, CRS, GSD, valid pixel coverage, and numerical integrity."""
    errors: list[str] = []
    warnings: list[str] = list(product.warnings)
    checks: dict[str, bool] = {}

    checks["non_empty_dimensions"] = product.width > 0 and product.height > 0 and product.count > 0
    if not checks["non_empty_dimensions"]:
        errors.append(f"Invalid raster dimensions: {product.count}x{product.height}x{product.width}")

    valid_px = int(product.valid_mask.sum())
    checks["has_valid_pixels"] = valid_px > 0
    if not checks["has_valid_pixels"]:
        errors.append("Raster has 0 valid pixels (100% NoData/NaN).")

    if np.issubdtype(product.data.dtype, np.floating):
        valid_arr = product.data[:, product.valid_mask]
        finite_ok = bool(valid_arr.size > 0 and np.all(np.isfinite(valid_arr)))
        checks["finite_valid_values"] = finite_ok
        if not finite_ok:
            errors.append("Floating-point raster contains non-finite values inside valid mask.")
    else:
        checks["finite_valid_values"] = True

    if product.gsd_x_m_per_px is not None or product.gsd_y_m_per_px is not None:
        gsd_ok = (
            product.gsd_x_m_per_px is not None
            and product.gsd_y_m_per_px is not None
            and math.isfinite(product.gsd_x_m_per_px)
            and math.isfinite(product.gsd_y_m_per_px)
            and product.gsd_x_m_per_px > 0
            and product.gsd_y_m_per_px > 0
        )
        checks["positive_finite_gsd"] = gsd_ok
        if not gsd_ok:
            errors.append(f"Invalid GSD: ({product.gsd_x_m_per_px}, {product.gsd_y_m_per_px})")
    else:
        checks["positive_finite_gsd"] = False
        if require_georeferenced:
            errors.append("Missing GSD metadata.")

    if require_georeferenced or product.georeferenced:
        crs_ok = False
        if product.crs is not None and product.transform is not None:
            try:
                validate_lunar_crs(product.crs)
                crs_ok = True
            except Exception as exc:
                errors.append(str(exc))
        else:
            errors.append("Georeferencing required but CRS or affine transform is missing.")
        checks["valid_lunar_crs"] = crs_ok
    else:
        checks["valid_lunar_crs"] = True

    return RasterValidationReport(
        path=str(product.path),
        valid=len(errors) == 0,
        checks=checks,
        errors=tuple(errors),
        warnings=tuple(warnings),
        metadata={
            "tier": product.tier,
            "width": product.width,
            "height": product.height,
            "count": product.count,
            "dtypes": list(product.dtypes),
            "gsd_x_m_per_px": product.gsd_x_m_per_px,
            "gsd_y_m_per_px": product.gsd_y_m_per_px,
            "semantic_role": product.semantic_role,
            "numeric_physical_values": product.numeric_physical_values,
            "sha256": product.sha256,
        },
    )


def validate_apollo17_bundle(
    region_dir: str | Path,
    *,
    repo_root: str | Path | None = None,
) -> dict[str, Any]:
    """Load and validate all 4 canonical Apollo 17 Stage 01 scientific GeoTIFF layers."""
    root = Path(region_dir)
    ortho = load_raster_product(root / "imagery" / "orthomosaic.tif", repo_root=repo_root, expected_role="orthomosaic")
    dem = load_raster_product(
        root / "terrain" / "dem.tif",
        repo_root=repo_root,
        expected_role="dem",
        lbl_path=root / "labels" / "NAC_DTM_APOLLO17_2M.LBL",
    )
    slope = load_raster_product(
        root / "terrain" / "slope.tif",
        repo_root=repo_root,
        lbl_path=root / "labels" / "NAC_DTM_APOLLO17_2M_SLOPE.LBL",
    )
    coverage = load_raster_product(root / "masks" / "coverage.tif", repo_root=repo_root, expected_role="coverage")

    reports = {
        "orthomosaic": validate_raster_product(ortho, require_georeferenced=True),
        "dem": validate_raster_product(dem, require_georeferenced=True),
        "slope": validate_raster_product(slope, require_georeferenced=True),
        "coverage": validate_raster_product(coverage, require_georeferenced=True),
    }
    return {
        "valid": all(r.valid for r in reports.values()),
        "products": {"orthomosaic": ortho, "dem": dem, "slope": slope, "coverage": coverage},
        "reports": {k: v.to_dict() for k, v in reports.items()},
    }
