"""Full 6-parameter 2D Affine transformations, GCP fitting, and round-trip verification.

Follows GDAL/Rasterio `AREA_OR_POINT="Area"` pixel geometry:
- `(col=0.0, row=0.0)` is the outer upper-left edge of pixel `(0, 0)`.
- `(col=i + 0.5, row=j + 0.5)` is the center of pixel index `[row=j, col=i]`.
- Image-space detection polygons from Stage 02 live in continuous corner-origin `[0..W, 0..H]`
  pixel coordinates (consistent with OpenCV / YOLO / Rasterio `transform * (x_px, y_px)`).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Literal, Sequence

import numpy as np

from science.geospatial.crs import (
    LunarCRSDefinition,
    LunarLocalAEQD,
    build_projection,
    lunar_geodesic_distance_m,
)

PixelOffsetMode = Literal["corner", "center"]


@dataclass(frozen=True)
class AffineTransform2D:
    """GDAL/Rasterio ordered 2D affine matrix `[a, b, c, d, e, f]`.

    Forward transform:
        x = a * col + b * row + c
        y = d * col + e * row + f
    Supports rotation (`b, d != 0`), shear, axis flips, and non-square pixel scales.
    """

    a: float
    b: float
    c: float
    d: float
    e: float
    f: float

    def __post_init__(self) -> None:
        vals = (self.a, self.b, self.c, self.d, self.e, self.f)
        if not all(math.isfinite(float(v)) for v in vals):
            raise ValueError(f"Non-finite affine coefficient in {vals}")
        if abs(self.determinant) < 1e-18:
            raise ValueError(f"Singular/degenerate affine transform (det={self.determinant}): {vals}")

    @classmethod
    def from_sequence(cls, seq: Sequence[float]) -> "AffineTransform2D":
        if len(seq) < 6:
            raise ValueError(f"Expected at least 6 affine coefficients, got {len(seq)}")
        return cls(float(seq[0]), float(seq[1]), float(seq[2]), float(seq[3]), float(seq[4]), float(seq[5]))

    @classmethod
    def from_rotation(
        cls,
        *,
        origin_x: float,
        origin_y: float,
        pixel_size_x: float,
        pixel_size_y: float,
        rotation_deg: float = 0.0,
        north_up: bool = True,
    ) -> "AffineTransform2D":
        """Construct an affine matrix rotated counter-clockwise by `rotation_deg`."""
        theta = math.radians(rotation_deg)
        cos_t = math.cos(theta)
        sin_t = math.sin(theta)
        sy = -abs(pixel_size_y) if north_up else abs(pixel_size_y)
        sx = abs(pixel_size_x)
        return cls(
            a=sx * cos_t,
            b=-sy * sin_t,
            c=float(origin_x),
            d=sx * sin_t,
            e=sy * cos_t,
            f=float(origin_y),
        )

    @property
    def determinant(self) -> float:
        return self.a * self.e - self.b * self.d

    @property
    def pixel_size_x(self) -> float:
        return math.hypot(self.a, self.d)

    @property
    def pixel_size_y(self) -> float:
        return math.hypot(self.b, self.e)

    @property
    def is_rotated(self) -> bool:
        return abs(self.b) > 1e-12 or abs(self.d) > 1e-12

    @property
    def rotation_deg(self) -> float:
        return math.degrees(math.atan2(self.d, self.a))

    def to_list(self) -> list[float]:
        return [self.a, self.b, self.c, self.d, self.e, self.f]

    def forward(self, col: float, row: float, *, offset: PixelOffsetMode = "corner") -> tuple[float, float]:
        c_eff = float(col) + (0.5 if offset == "center" else 0.0)
        r_eff = float(row) + (0.5 if offset == "center" else 0.0)
        x = self.a * c_eff + self.b * r_eff + self.c
        y = self.d * c_eff + self.e * r_eff + self.f
        return x, y

    def inverse(self, x: float, y: float, *, offset: PixelOffsetMode = "corner") -> tuple[float, float]:
        det = self.determinant
        dx = float(x) - self.c
        dy = float(y) - self.f
        col = (self.e * dx - self.b * dy) / det
        row = (-self.d * dx + self.a * dy) / det
        if offset == "center":
            col -= 0.5
            row -= 0.5
        return col, row

    def bounds(self, width: int, height: int) -> tuple[float, float, float, float]:
        corners = [
            self.forward(0.0, 0.0),
            self.forward(float(width), 0.0),
            self.forward(0.0, float(height)),
            self.forward(float(width), float(height)),
        ]
        xs = [pt[0] for pt in corners]
        ys = [pt[1] for pt in corners]
        return (min(xs), min(ys), max(xs), max(ys))


@dataclass(frozen=True)
class CoordinateRoundTripReport:
    """Quantitative verification of pixel <-> projected <-> lunar lon/lat precision."""

    max_pixel_error_px: float
    mean_pixel_error_px: float
    max_projected_error_m: float
    max_surface_error_m: float
    sample_count: int
    passed: bool


def pixel_to_projected(
    transform: AffineTransform2D,
    col: float,
    row: float,
    *,
    offset: PixelOffsetMode = "corner",
) -> tuple[float, float]:
    return transform.forward(col, row, offset=offset)


def projected_to_pixel(
    transform: AffineTransform2D,
    x_m: float,
    y_m: float,
    *,
    offset: PixelOffsetMode = "corner",
) -> tuple[float, float]:
    return transform.inverse(x_m, y_m, offset=offset)


def pixel_to_lonlat(
    transform: AffineTransform2D,
    crs: LunarCRSDefinition,
    col: float,
    row: float,
    *,
    offset: PixelOffsetMode = "corner",
) -> tuple[float, float]:
    proj = build_projection(crs)
    x_m, y_m = transform.forward(col, row, offset=offset)
    return proj.xy_to_lonlat(x_m, y_m)


def lonlat_to_pixel(
    transform: AffineTransform2D,
    crs: LunarCRSDefinition,
    lon_deg: float,
    lat_deg: float,
    *,
    offset: PixelOffsetMode = "corner",
) -> tuple[float, float]:
    proj = build_projection(crs)
    x_m, y_m = proj.lonlat_to_xy(lon_deg, lat_deg)
    return transform.inverse(x_m, y_m, offset=offset)


def compute_local_scale_factors(
    crs: LunarCRSDefinition,
    lon_deg: float,
    lat_deg: float,
) -> tuple[float, float]:
    """Compute true lunar surface metre scale factor relative to map metres `(sx, sy)` at `(lon, lat)`."""
    if crs.projection == "equirectangular":
        cos_lat = max(1e-6, math.cos(math.radians(lat_deg)))
        cos_phi1 = math.cos(math.radians(crs.standard_parallel_1_deg))
        return abs(cos_lat / cos_phi1), 1.0
    if crs.projection == "polar_stereographic":
        sign = 1.0 if crs.latitude_of_origin_deg > 0 else -1.0
        k = (1.0 + sign * math.sin(math.radians(lat_deg))) / (2.0 * crs.scale_factor)
        # Map distance divided by actual arc distance ~ k^-1 -> actual = map * k
        return abs(k), abs(k)
    return 1.0, 1.0


def verify_coordinate_roundtrip(
    transform: AffineTransform2D,
    crs: LunarCRSDefinition,
    width: int,
    height: int,
    *,
    tol_px: float = 1e-6,
    tol_m: float = 1e-4,
) -> CoordinateRoundTripReport:
    """Test pixel -> projected -> lon/lat -> projected -> pixel round-trip across raster grid."""
    proj = build_projection(crs)
    sample_cols = [0.0, 0.5, width / 2.0, max(0.5, width - 0.5), float(width)]
    sample_rows = [0.0, 0.5, height / 2.0, max(0.5, height - 0.5), float(height)]
    px_errors: list[float] = []
    proj_errors: list[float] = []
    surf_errors: list[float] = []
    for r in sample_rows:
        for c in sample_cols:
            x0, y0 = transform.forward(c, r, offset="corner")
            lon, lat = proj.xy_to_lonlat(x0, y0)
            x1, y1 = proj.lonlat_to_xy(lon, lat)
            lon1, lat1 = proj.xy_to_lonlat(x1, y1)
            c1, r1 = transform.inverse(x1, y1, offset="corner")
            px_errors.append(math.hypot(c1 - c, r1 - r))
            proj_errors.append(math.hypot(x1 - x0, y1 - y0))
            surf_errors.append(lunar_geodesic_distance_m(lat, lon, lat1, lon1, radius_m=crs.radius_m))
    max_px = max(px_errors)
    mean_px = float(sum(px_errors) / len(px_errors))
    max_proj = max(proj_errors)
    max_surf = max(surf_errors)
    return CoordinateRoundTripReport(
        max_pixel_error_px=max_px,
        mean_pixel_error_px=mean_px,
        max_projected_error_m=max_proj,
        max_surface_error_m=max_surf,
        sample_count=len(px_errors),
        passed=(max_px <= tol_px and max_proj <= tol_m),
    )


def fit_affine_from_gcps(
    control_points: Sequence[dict[str, float]],
) -> tuple[AffineTransform2D, float]:
    """Fit a 2D affine transform from `>= 3` non-collinear GCPs (`col`, `row`, `x`, `y`).

    Returns `(AffineTransform2D, rmse_m)`. Raises `ValueError` for fewer than 3 or
    collinear control points.
    """
    if len(control_points) < 3:
        raise ValueError(f"At least 3 non-collinear GCPs are required for affine fitting; got {len(control_points)}.")
    A_rows: list[list[float]] = []
    bx: list[float] = []
    by: list[float] = []
    for gcp in control_points:
        col = float(gcp["col"])
        row = float(gcp["row"])
        x = float(gcp["x"])
        y = float(gcp["y"])
        A_rows.append([col, row, 1.0])
        bx.append(x)
        by.append(y)
    A = np.asarray(A_rows, dtype=np.float64)
    if np.linalg.matrix_rank(A) < 3:
        raise ValueError("Control points are collinear or degenerate; cannot determine a unique 2D affine.")
    px, *_ = np.linalg.lstsq(A, np.asarray(bx, dtype=np.float64), rcond=None)
    py, *_ = np.linalg.lstsq(A, np.asarray(by, dtype=np.float64), rcond=None)
    pred_x = A @ px
    pred_y = A @ py
    residuals = np.hypot(pred_x - np.asarray(bx), pred_y - np.asarray(by))
    rmse_m = float(np.sqrt(np.mean(residuals**2)))
    transform = AffineTransform2D(
        a=float(px[0]),
        b=float(px[1]),
        c=float(px[2]),
        d=float(py[0]),
        e=float(py[1]),
        f=float(py[2]),
    )
    return transform, rmse_m


def transform_pixel_ring_to_local_metric(
    ring_px: Sequence[Sequence[float]],
    transform: AffineTransform2D | None,
    crs: LunarCRSDefinition | None,
    *,
    local_aeqd: LunarLocalAEQD | None = None,
    assumed_gsd_m_per_px: float | None = None,
) -> tuple[list[tuple[float, float]], LunarLocalAEQD | None, list[tuple[float, float]] | None, list[tuple[float, float]] | None]:
    """Project an image-space pixel ring `(x_px, y_px)` into local true-metre `(x_m, y_m)` coordinates.

    Returns `(local_metric_ring, used_aeqd, projected_crs_ring, lunar_lonlat_ring)`.
    - If `transform` and `crs` are present (Tier A / georeferenced Tier B), maps
      `pixel -> projected_crs -> lunar lon/lat -> local AEQD (m)` so secant latitude,
      rotation, non-square pixels, polar stereographic, and antimeridian distortions
      are all accounted for seamlessly.
    - If not georeferenced (Tier B image-local with `assumed_gsd_m_per_px`), scales
      pixel coordinates orthogonally by `assumed_gsd_m_per_px` and leaves lunar rings `None`.
    """
    pts = [(float(p[0]), float(p[1])) for p in ring_px]
    if transform is not None and crs is not None:
        proj = build_projection(crs)
        proj_ring = [transform.forward(col, row, offset="corner") for col, row in pts]
        lonlat_ring = [proj.xy_to_lonlat(xm, ym) for xm, ym in proj_ring]
        if local_aeqd is None:
            mean_lon = sum(p[0] for p in lonlat_ring) / len(lonlat_ring)
            mean_lat = sum(p[1] for p in lonlat_ring) / len(lonlat_ring)
            local_aeqd = LunarLocalAEQD(mean_lon, mean_lat, radius_m=crs.radius_m)
        metric_ring = [local_aeqd.lonlat_to_xy(lon, lat) for lon, lat in lonlat_ring]
        return metric_ring, local_aeqd, proj_ring, lonlat_ring

    if assumed_gsd_m_per_px is None or not math.isfinite(assumed_gsd_m_per_px) or assumed_gsd_m_per_px <= 0:
        raise ValueError("Cannot compute metric geometry without either georeferencing or positive assumed_gsd_m_per_px.")
    scale = float(assumed_gsd_m_per_px)
    metric_ring = [(c * scale, -r * scale) for c, r in pts]
    return metric_ring, None, None, None


def compute_roundtrip_metadata(transform: AffineTransform2D, crs: LunarCRSDefinition, width: int, height: int) -> dict[str, Any]:
    rep = verify_coordinate_roundtrip(transform, crs, width, height)
    return {
        "max_pixel_error_px": rep.max_pixel_error_px,
        "mean_pixel_error_px": rep.mean_pixel_error_px,
        "max_projected_error_m": rep.max_projected_error_m,
        "max_surface_error_m": rep.max_surface_error_m,
        "sample_count": rep.sample_count,
        "passed": rep.passed,
    }
