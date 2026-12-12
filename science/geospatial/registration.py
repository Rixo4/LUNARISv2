"""Cross-layer geospatial registration, terrain slope computation, and boulder sampling."""
from __future__ import annotations

import math
import os
from dataclasses import dataclass, field
from typing import Any, Literal

import numpy as np

from science.geospatial.geo_bridge import call_geo_bridge
from science.geospatial.raster import RasterProduct

ResamplingKind = Literal["nearest", "bilinear", "cubic"]


@dataclass(frozen=True)
class CrossLayerRegistrationReport:
    """Verification result comparing a secondary raster grid against a reference raster."""

    reference_path: str
    target_path: str
    crs_equivalent: bool
    overlaps: bool
    origin_dx_m: float
    origin_dy_m: float
    origin_offset_m: float
    overlap_bounds_m: tuple[float, float, float, float] | None
    overlap_width_m: float
    overlap_height_m: float
    overlap_fraction_of_reference: float
    gsd_ratio_x: float
    gsd_ratio_y: float
    aligned_within_tol: bool
    tolerance_m: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "reference_path": self.reference_path,
            "target_path": self.target_path,
            "crs_equivalent": self.crs_equivalent,
            "overlaps": self.overlaps,
            "origin_dx_m": self.origin_dx_m,
            "origin_dy_m": self.origin_dy_m,
            "origin_offset_m": self.origin_offset_m,
            "overlap_bounds_m": list(self.overlap_bounds_m) if self.overlap_bounds_m else None,
            "overlap_width_m": self.overlap_width_m,
            "overlap_height_m": self.overlap_height_m,
            "overlap_fraction_of_reference": self.overlap_fraction_of_reference,
            "gsd_ratio_x": self.gsd_ratio_x,
            "gsd_ratio_y": self.gsd_ratio_y,
            "aligned_within_tol": self.aligned_within_tol,
            "tolerance_m": self.tolerance_m,
        }


@dataclass(frozen=True)
class MultiLayerRegistrationResult:
    """Co-registered DEM, derived numeric slope, and coverage context aligned to imagery."""

    alignment_reports: dict[str, CrossLayerRegistrationReport]
    dem_native_gsd_m: float
    dem_elevation_native_m: np.ndarray  # (H_dem, W_dem) float32
    dem_valid_mask_native: np.ndarray  # (H_dem, W_dem) bool
    dem_slope_deg_native: np.ndarray  # (H_dem, W_dem) float32 (NaN where invalid)
    dem_on_reference_grid_m: np.ndarray | None
    slope_on_reference_grid_deg: np.ndarray | None
    coverage_on_reference_grid: np.ndarray | None
    slope_source_note: str
    terrain_supports_boulder_height: bool = False
    upsampling_adds_terrain_resolution: bool = False
    notes: tuple[str, ...] = field(default_factory=tuple)


def verify_cross_layer_alignment(
    reference: RasterProduct,
    target: RasterProduct,
    *,
    tolerance_m: float = 0.05,
) -> CrossLayerRegistrationReport:
    """Verify CRS equivalence, origin offset, resolution ratio, and footprint overlap."""
    if not reference.georeferenced or not target.georeferenced:
        raise ValueError("Cross-layer registration requires both reference and target to be georeferenced.")
    assert reference.crs is not None and target.crs is not None
    assert reference.bounds_projected_m is not None and target.bounds_projected_m is not None
    assert reference.transform is not None and target.transform is not None

    crs_eq = reference.crs.is_equivalent(target.crs)
    r_minx, r_miny, r_maxx, r_maxy = reference.bounds_projected_m
    t_minx, t_miny, t_maxx, t_maxy = target.bounds_projected_m

    ix_min = max(r_minx, t_minx)
    iy_min = max(r_miny, t_miny)
    ix_max = min(r_maxx, t_maxx)
    iy_max = min(r_maxy, t_maxy)

    overlap_w = max(0.0, ix_max - ix_min)
    overlap_h = max(0.0, iy_max - iy_min)
    overlaps = overlap_w > 0.0 and overlap_h > 0.0
    ref_area = max(1e-12, (r_maxx - r_minx) * (r_maxy - r_miny))
    overlap_frac = (overlap_w * overlap_h) / ref_area if overlaps else 0.0

    origin_dx = target.transform.c - reference.transform.c
    origin_dy = target.transform.f - reference.transform.f
    origin_off = math.hypot(origin_dx, origin_dy)
    gsd_rx = (target.gsd_x_m_per_px or 1.0) / (reference.gsd_x_m_per_px or 1.0)
    gsd_ry = (target.gsd_y_m_per_px or 1.0) / (reference.gsd_y_m_per_px or 1.0)

    return CrossLayerRegistrationReport(
        reference_path=str(reference.path),
        target_path=str(target.path),
        crs_equivalent=crs_eq,
        overlaps=overlaps,
        origin_dx_m=origin_dx,
        origin_dy_m=origin_dy,
        origin_offset_m=origin_off,
        overlap_bounds_m=(ix_min, iy_min, ix_max, iy_max) if overlaps else None,
        overlap_width_m=overlap_w,
        overlap_height_m=overlap_h,
        overlap_fraction_of_reference=overlap_frac,
        gsd_ratio_x=gsd_rx,
        gsd_ratio_y=gsd_ry,
        aligned_within_tol=bool(crs_eq and overlaps and origin_off <= tolerance_m),
        tolerance_m=tolerance_m,
    )


def compute_dem_slope_deg(
    elevation_m: np.ndarray,
    valid_mask: np.ndarray,
    gsd_x_m: float,
    gsd_y_m: float,
) -> np.ndarray:
    """Compute physical terrain slope in degrees from native DEM elevation using central differences.

    Any pixel whose 3x3 finite-difference stencil touches an invalid/NoData pixel is marked `NaN`
    so NoData edges never produce synthetic vertical cliffs.
    """
    if elevation_m.ndim != 2:
        raise ValueError(f"Expected 2D DEM elevation array, got shape {elevation_m.shape}")
    if gsd_x_m <= 0 or gsd_y_m <= 0:
        raise ValueError(f"Invalid DEM spacing: ({gsd_x_m}, {gsd_y_m})")

    arr = np.asarray(elevation_m, dtype=np.float64)
    arr_clean = np.where(valid_mask, arr, np.nan)
    dz_dy, dz_dx = np.gradient(arr_clean, float(gsd_y_m), float(gsd_x_m))
    slope_rad = np.arctan(np.hypot(dz_dx, dz_dy))
    slope_deg = np.degrees(slope_rad)
    slope_deg = np.where(valid_mask & np.isfinite(slope_deg), slope_deg, np.nan)
    return slope_deg.astype(np.float32)


def resample_raster_to_reference(
    source: RasterProduct,
    reference: RasterProduct,
    *,
    resampling: ResamplingKind,
    repo_root: str | None = None,
) -> np.ndarray:
    """Resample `source` onto `reference` grid respecting continuous vs discrete constraints.

    - Discrete masks (`discrete_coverage_mask`, uint8 masks) MUST use `nearest` only.
    - Color RGB slope browse (`color_slope_visualization`) raises ValueError if treated as numeric terrain.
    """
    if not source.georeferenced or not reference.georeferenced:
        raise ValueError("Resampling requires both source and reference to be georeferenced.")
    if source.semantic_role == "discrete_coverage_mask" and resampling != "nearest":
        raise ValueError(
            f"Discrete mask '{source.path.name}' MUST be resampled with 'nearest', not '{resampling}'."
        )
    if not source.numeric_physical_values:
        raise ValueError(
            f"Raster '{source.path.name}' ({source.semantic_role}) does not contain numeric physical values "
            "and must not be resampled for quantitative analysis."
        )

    assert reference.transform is not None and reference.crs is not None
    wkt = reference.crs.wkt or reference.crs.to_proj4()
    resp = call_geo_bridge(
        "reproject_geotiff_to_npz",
        {
            "src_path": str(source.path),
            "dst_transform": reference.transform.to_list(),
            "dst_crs_wkt": wkt,
            "dst_width": reference.width,
            "dst_height": reference.height,
            "resampling": resampling,
        },
        repo_root=repo_root,
    )
    if not resp.ok:
        raise ValueError(f"Resampling via geo_bridge failed: {resp.error}")
    npz_path = resp.result["array_npz_path"]
    try:
        with np.load(npz_path) as npz:
            warped = npz["array"].copy()
    finally:
        if npz_path and os.path.exists(npz_path):
            os.remove(npz_path)
    return warped


def _sample_grid_nearest(
    grid: np.ndarray,
    valid_mask: np.ndarray,
    col: float,
    row: float,
) -> float | None:
    h, w = grid.shape
    c_idx = int(math.floor(col))
    r_idx = int(math.floor(row))
    if c_idx < 0 or c_idx >= w or r_idx < 0 or r_idx >= h:
        return None
    if not bool(valid_mask[r_idx, c_idx]):
        return None
    val = float(grid[r_idx, c_idx])
    return val if math.isfinite(val) else None


def _sample_grid_bilinear(
    grid: np.ndarray,
    valid_mask: np.ndarray,
    col: float,
    row: float,
) -> float | None:
    """Continuous bilinear interpolation centered at pixel centers `(i+0.5, j+0.5)` with strict NoData guard."""
    h, w = grid.shape
    if col < 0.0 or col > w or row < 0.0 or row > h:
        return None
    cx = col - 0.5
    cy = row - 0.5
    x0 = max(0, min(w - 1, int(math.floor(cx))))
    y0 = max(0, min(h - 1, int(math.floor(cy))))
    x1 = min(w - 1, x0 + 1)
    y1 = min(h - 1, y0 + 1)
    fx = max(0.0, min(1.0, cx - x0))
    fy = max(0.0, min(1.0, cy - y0))

    coords = [(y0, x0, (1 - fx) * (1 - fy)), (y0, x1, fx * (1 - fy)), (y1, x0, (1 - fx) * fy), (y1, x1, fx * fy)]
    acc = 0.0
    wsum = 0.0
    for yy, xx, wt in coords:
        if wt <= 0.0:
            continue
        if not bool(valid_mask[yy, xx]):
            return None  # Never interpolate across a NoData boundary!
        v = float(grid[yy, xx])
        if not math.isfinite(v):
            return None
        acc += wt * v
        wsum += wt
    if wsum <= 0.0:
        return None
    return acc / wsum


def register_terrain_layers(
    reference_ortho: RasterProduct,
    *,
    dem: RasterProduct | None = None,
    coverage: RasterProduct | None = None,
    color_slope_browse: RasterProduct | None = None,
    dem_resampling: Literal["bilinear", "cubic"] = "bilinear",
    resample_to_reference_grid: bool = True,
    repo_root: str | None = None,
) -> MultiLayerRegistrationResult:
    """Verify cross-layer alignment and compute numeric terrain context for Stage 03."""
    if not reference_ortho.georeferenced:
        raise ValueError("Cannot register lunar terrain layers to an un-georeferenced image-local raster.")

    reports: dict[str, CrossLayerRegistrationReport] = {}
    notes: list[str] = []

    if dem is None:
        raise ValueError("DEM raster product is required for terrain registration.")
    reports["dem"] = verify_cross_layer_alignment(reference_ortho, dem)
    if not reports["dem"].aligned_within_tol:
        raise ValueError(
            f"DEM and orthomosaic misalignment exceeds tolerance: "
            f"offset={reports['dem'].origin_offset_m:.4f} m, overlaps={reports['dem'].overlaps}, crs_eq={reports['dem'].crs_equivalent}"
        )

    if coverage is not None:
        reports["coverage"] = verify_cross_layer_alignment(reference_ortho, coverage)
        if not reports["coverage"].overlaps:
            raise ValueError("Coverage mask does not overlap reference orthomosaic.")

    if color_slope_browse is not None:
        reports["slope_browse"] = verify_cross_layer_alignment(reference_ortho, color_slope_browse)
        notes.append(
            f"{color_slope_browse.path.name} verified as 3-band RGB browse visualization (`{color_slope_browse.semantic_role}`); "
            "NOT used as numeric slope degrees."
        )

    dem_arr = dem.data[0].astype(np.float32)
    dem_valid = dem.valid_mask.copy()
    slope_native = compute_dem_slope_deg(
        dem_arr,
        dem_valid,
        dem.gsd_x_m_per_px or 2.0,
        dem.gsd_y_m_per_px or 2.0,
    )

    dem_ref: np.ndarray | None = None
    slope_ref: np.ndarray | None = None
    cov_ref: np.ndarray | None = None

    if resample_to_reference_grid:
        warped_dem = resample_raster_to_reference(dem, reference_ortho, resampling=dem_resampling, repo_root=repo_root)
        dem_ref = warped_dem[0].astype(np.float32)
        if dem.nodata is not None and not isinstance(dem.nodata, str):
            dem_ref = np.where(np.isclose(dem_ref, float(dem.nodata)) | (dem_ref < -1e20), np.nan, dem_ref)

        # Vectorized bilinear sample of native 2.0 m slope onto reference grid (strict NaN propagation)
        cols = np.arange(reference_ortho.width, dtype=np.float64) + 0.5
        rows = np.arange(reference_ortho.height, dtype=np.float64) + 0.5
        cc, rr = np.meshgrid(cols, rows)
        xm = reference_ortho.transform.a * cc + reference_ortho.transform.b * rr + reference_ortho.transform.c
        ym = reference_ortho.transform.d * cc + reference_ortho.transform.e * rr + reference_ortho.transform.f
        det = dem.transform.determinant
        dx_d = xm - dem.transform.c
        dy_d = ym - dem.transform.f
        dem_cols = (dem.transform.e * dx_d - dem.transform.b * dy_d) / det - 0.5
        dem_rows = (-dem.transform.d * dx_d + dem.transform.a * dy_d) / det - 0.5
        x0 = np.clip(np.floor(dem_cols).astype(np.intp), 0, dem.width - 1)
        y0 = np.clip(np.floor(dem_rows).astype(np.intp), 0, dem.height - 1)
        x1 = np.minimum(dem.width - 1, x0 + 1)
        y1 = np.minimum(dem.height - 1, y0 + 1)
        fx = np.clip(dem_cols - x0, 0.0, 1.0)
        fy = np.clip(dem_rows - y0, 0.0, 1.0)
        s00 = slope_native[y0, x0]
        s01 = slope_native[y0, x1]
        s10 = slope_native[y1, x0]
        s11 = slope_native[y1, x1]
        slope_ref = (
            (1.0 - fx) * (1.0 - fy) * s00
            + fx * (1.0 - fy) * s01
            + (1.0 - fx) * fy * s10
            + fx * fy * s11
        ).astype(np.float32)

        if coverage is not None:
            warped_cov = resample_raster_to_reference(coverage, reference_ortho, resampling="nearest", repo_root=repo_root)
            cov_ref = warped_cov[0]

    notes.append(
        f"Numeric terrain slope computed analytically from {dem.gsd_x_m_per_px:.2f} m/px float32 DEM "
        "(resampling onto 0.6 m grid does NOT create sub-2 m terrain detail or support individual boulder height)."
    )

    return MultiLayerRegistrationResult(
        alignment_reports=reports,
        dem_native_gsd_m=float(dem.nominal_gsd_m_per_px or 2.0),
        dem_elevation_native_m=dem_arr,
        dem_valid_mask_native=dem_valid,
        dem_slope_deg_native=slope_native,
        dem_on_reference_grid_m=dem_ref,
        slope_on_reference_grid_deg=slope_ref,
        coverage_on_reference_grid=cov_ref,
        slope_source_note=(
            f"Derived mathematically from native {dem.nominal_gsd_m_per_px:.2f} m/px DEM elevation gradients "
            "(NAC_DTM_APOLLO17_2M); NOT read from 3-band RGB slope.tif browse image."
        ),
        terrain_supports_boulder_height=False,
        upsampling_adds_terrain_resolution=False,
        notes=tuple(notes),
    )


def sample_layers_at_points(
    projected_points_m: list[tuple[float, float]],
    *,
    dem: RasterProduct,
    reg_result: MultiLayerRegistrationResult,
    coverage: RasterProduct | None = None,
) -> list[dict[str, Any]]:
    """Sample native-resolution `dem_elevation_m`, `dem_slope_deg`, and `coverage` at projected XY."""
    assert dem.transform is not None
    slope_valid = np.isfinite(reg_result.dem_slope_deg_native)
    cov_arr = coverage.data[0] if coverage is not None else None

    samples: list[dict[str, Any]] = []
    for x_m, y_m in projected_points_m:
        col, row = dem.transform.inverse(x_m, y_m, offset="corner")
        elev = _sample_grid_bilinear(reg_result.dem_elevation_native_m, reg_result.dem_valid_mask_native, col, row)
        slope = _sample_grid_bilinear(reg_result.dem_slope_deg_native, slope_valid, col, row)
        if slope is None and elev is not None:
            # Border pixel on edge of DEM grid -> nearest valid slope cell if valid
            slope = _sample_grid_nearest(reg_result.dem_slope_deg_native, slope_valid, col, row)
        cov_dn: int | None = None
        cov_valid: bool | None = None
        if coverage is not None and coverage.transform is not None and cov_arr is not None:
            cc, cr = coverage.transform.inverse(x_m, y_m, offset="corner")
            raw_cov = _sample_grid_nearest(cov_arr, coverage.valid_mask, cc, cr)
            if raw_cov is not None:
                cov_dn = int(round(raw_cov))
                cov_valid = cov_dn > 0
            else:
                cov_valid = False
        samples.append({
            "dem_elevation_m": round(elev, 4) if elev is not None else None,
            "dem_slope_deg": round(slope, 4) if slope is not None else None,
            "coverage_dn": cov_dn,
            "coverage_valid": cov_valid,
            "dem_native_gsd_m": float(reg_result.dem_native_gsd_m),
        })
    return samples
