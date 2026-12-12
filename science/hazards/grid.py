"""Configurable, georeferenced lunar metric analysis grid aligned to source imagery."""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any

import numpy as np

from science.geospatial.coordinates import AffineTransform2D, compute_local_scale_factors
from science.geospatial.crs import LunarCRSDefinition, build_projection
from science.geospatial.raster import RasterProduct


@dataclass(frozen=True)
class MetricAnalysisGrid:
    """Georeferenced lunar analysis grid keeping source CRS, validity, and native GSD provenance."""

    width: int
    height: int
    cell_size_x_m: float
    cell_size_y_m: float
    transform: AffineTransform2D
    bounds_projected_m: tuple[float, float, float, float]
    crs: LunarCRSDefinition | None
    coordinate_system_mode: str
    observed_mask: np.ndarray  # bool (height, width)
    coverage_fraction_grid: np.ndarray  # float32 [0.0..1.0] (height, width)
    cell_surface_area_m2: np.ndarray  # float64 true spherical surface area per cell (height, width)
    native_imagery_gsd_m: float | None
    native_dem_gsd_m: float | None
    grid_spacing_equals_resolving_capability: bool = False
    notes: tuple[str, ...] = field(default_factory=tuple)

    @property
    def nominal_cell_area_m2(self) -> float:
        return float(self.cell_size_x_m * self.cell_size_y_m)

    @property
    def observed_area_m2(self) -> float:
        return float(self.cell_surface_area_m2[self.observed_mask].sum())

    def projected_to_cell(self, x_m: float, y_m: float) -> tuple[int, int] | None:
        """Return integer `(col, row)` containing projected `(x_m, y_m)` or `None` if outside grid."""
        col_f, row_f = self.transform.inverse(x_m, y_m, offset="corner")
        col = int(math.floor(col_f))
        row = int(math.floor(row_f))
        if 0 <= col < self.width and 0 <= row < self.height:
            return col, row
        return None

    def cell_centers_projected(self) -> tuple[np.ndarray, np.ndarray]:
        """Return `(xx_m, yy_m)` 2D meshgrids of projected analysis cell centers."""
        cols = np.arange(self.width, dtype=np.float64) + 0.5
        rows = np.arange(self.height, dtype=np.float64) + 0.5
        cc, rr = np.meshgrid(cols, rows)
        xx = self.transform.a * cc + self.transform.b * rr + self.transform.c
        yy = self.transform.d * cc + self.transform.e * rr + self.transform.f
        return xx, yy

    def to_metadata_dict(self) -> dict[str, Any]:
        return {
            "width": self.width,
            "height": self.height,
            "cell_size_x_m": self.cell_size_x_m,
            "cell_size_y_m": self.cell_size_y_m,
            "transform": self.transform.to_list(),
            "bounds_projected_m": list(self.bounds_projected_m),
            "coordinate_system_mode": self.coordinate_system_mode,
            "crs_id": self.crs.crs_id if self.crs else None,
            "crs": self.crs.to_metadata_dict() if self.crs else None,
            "observed_cell_count": int(self.observed_mask.sum()),
            "total_cell_count": int(self.width * self.height),
            "observed_area_m2": round(self.observed_area_m2, 3),
            "native_imagery_gsd_m": self.native_imagery_gsd_m,
            "native_dem_gsd_m": self.native_dem_gsd_m,
            "grid_spacing_equals_resolving_capability": self.grid_spacing_equals_resolving_capability,
            "notes": list(self.notes),
        }


def _resample_valid_mask_to_grid(
    src_mask: np.ndarray,
    src_transform: AffineTransform2D,
    grid_transform: AffineTransform2D,
    grid_width: int,
    grid_height: int,
) -> np.ndarray:
    """Nearest-neighbor sampling of source valid observation mask onto target analysis grid."""
    src_h, src_w = src_mask.shape
    cols = np.arange(grid_width, dtype=np.float64) + 0.5
    rows = np.arange(grid_height, dtype=np.float64) + 0.5
    cc, rr = np.meshgrid(cols, rows)
    xm = grid_transform.a * cc + grid_transform.b * rr + grid_transform.c
    ym = grid_transform.d * cc + grid_transform.e * rr + grid_transform.f
    det = src_transform.determinant
    dx = xm - src_transform.c
    dy = ym - src_transform.f
    sc = np.floor((src_transform.e * dx - src_transform.b * dy) / det).astype(np.intp)
    sr = np.floor((-src_transform.d * dx + src_transform.a * dy) / det).astype(np.intp)
    inside = (sc >= 0) & (sc < src_w) & (sr >= 0) & (sr < src_h)
    sc_safe = np.clip(sc, 0, src_w - 1)
    sr_safe = np.clip(sr, 0, src_h - 1)
    return inside & src_mask[sr_safe, sc_safe]


def build_metric_analysis_grid(
    source_raster: RasterProduct,
    *,
    cell_size_m: float = 1.0,
    dem_native_gsd_m: float | None = None,
    coverage_mask_product: RasterProduct | None = None,
) -> MetricAnalysisGrid:
    """Construct a lunar metric analysis grid aligned to `source_raster` extent & CRS."""
    if not math.isfinite(cell_size_m) or cell_size_m <= 0.0:
        raise ValueError(f"Invalid analysis grid cell_size_m: {cell_size_m}")

    if source_raster.georeferenced:
        assert source_raster.bounds_projected_m is not None and source_raster.transform is not None
        assert source_raster.crs is not None
        minx, miny, maxx, maxy = source_raster.bounds_projected_m
        width = max(1, int(math.ceil((maxx - minx - 1e-9) / cell_size_m)))
        height = max(1, int(math.ceil((maxy - miny - 1e-9) / cell_size_m)))
        # Keep north-up metric transform anchored strictly on source upper-left origin (minx, maxy)
        grid_tr = AffineTransform2D(
            a=float(cell_size_m),
            b=0.0,
            c=float(minx),
            d=0.0,
            e=-float(cell_size_m),
            f=float(maxy),
        )
        src_tr = source_raster.transform
        observed_mask = _resample_valid_mask_to_grid(
            source_raster.valid_mask, src_tr, grid_tr, width, height
        )
        if coverage_mask_product is not None and coverage_mask_product.transform is not None:
            cov_bin = coverage_mask_product.valid_mask & (coverage_mask_product.data[0] > 0)
            cov_on_grid = _resample_valid_mask_to_grid(
                cov_bin, coverage_mask_product.transform, grid_tr, width, height
            )
            observed_mask = observed_mask & cov_on_grid

        # True lunar surface area per cell accounting for CRS map scale factor
        proj = build_projection(source_raster.crs)
        rows = np.arange(height, dtype=np.float64) + 0.5
        cols = np.arange(width, dtype=np.float64) + 0.5
        xm = grid_tr.a * cols[0] + grid_tr.c
        cell_areas = np.empty((height, width), dtype=np.float64)
        for r_idx, row_center in enumerate(rows):
            ym = grid_tr.e * row_center + grid_tr.f
            lon, lat = proj.xy_to_lonlat(xm, ym)
            sx, sy = compute_local_scale_factors(source_raster.crs, lon, lat)
            cell_areas[r_idx, :] = (cell_size_m * sx) * (cell_size_m * sy)

        notes: list[str] = [
            f"Metric analysis grid ({width}x{height} @ {cell_size_m:.2f} m/cell) aligned to {source_raster.crs.crs_id}.",
            "Output analysis grid spacing does NOT increase source imagery or DEM resolving capability.",
        ]
        if source_raster.nominal_gsd_m_per_px and cell_size_m < source_raster.nominal_gsd_m_per_px:
            notes.append(
                f"Notice: analysis cell ({cell_size_m:.2f} m) is finer than source imagery GSD ({source_raster.nominal_gsd_m_per_px:.2f} m)."
            )
        return MetricAnalysisGrid(
            width=width,
            height=height,
            cell_size_x_m=float(cell_size_m),
            cell_size_y_m=float(cell_size_m),
            transform=grid_tr,
            bounds_projected_m=grid_tr.bounds(width, height),
            crs=source_raster.crs,
            coordinate_system_mode="lunar_georeferenced",
            observed_mask=observed_mask,
            coverage_fraction_grid=observed_mask.astype(np.float32),
            cell_surface_area_m2=cell_areas,
            native_imagery_gsd_m=source_raster.nominal_gsd_m_per_px,
            native_dem_gsd_m=dem_native_gsd_m,
            grid_spacing_equals_resolving_capability=False,
            notes=tuple(notes),
        )

    # Image-local fallback mode (Tier B with known scale or pixel scale)
    gsd = source_raster.nominal_gsd_m_per_px
    if gsd is None:
        raise ValueError(
            "Cannot build MetricAnalysisGrid for un-georeferenced raster without GSD scale metadata."
        )
    extent_x_m = source_raster.width * gsd
    extent_y_m = source_raster.height * gsd
    width = max(1, int(math.ceil((extent_x_m - 1e-9) / cell_size_m)))
    height = max(1, int(math.ceil((extent_y_m - 1e-9) / cell_size_m)))
    grid_tr = AffineTransform2D(float(cell_size_m), 0.0, 0.0, 0.0, -float(cell_size_m), 0.0)
    src_local_tr = AffineTransform2D(gsd, 0.0, 0.0, 0.0, -gsd, 0.0)
    observed_mask = _resample_valid_mask_to_grid(
        source_raster.valid_mask, src_local_tr, grid_tr, width, height
    )
    cell_areas = np.full((height, width), float(cell_size_m * cell_size_m), dtype=np.float64)
    return MetricAnalysisGrid(
        width=width,
        height=height,
        cell_size_x_m=float(cell_size_m),
        cell_size_y_m=float(cell_size_m),
        transform=grid_tr,
        bounds_projected_m=grid_tr.bounds(width, height),
        crs=None,
        coordinate_system_mode="image_local",
        observed_mask=observed_mask,
        coverage_fraction_grid=observed_mask.astype(np.float32),
        cell_surface_area_m2=cell_areas,
        native_imagery_gsd_m=gsd,
        native_dem_gsd_m=dem_native_gsd_m,
        grid_spacing_equals_resolving_capability=False,
        notes=("Image-local metric analysis grid (NOT georeferenced onto lunar coordinates).",),
    )
