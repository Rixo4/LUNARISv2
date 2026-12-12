"""Lunar coordinate reference and metric geometry utilities.

Implements the locked LUNARIS V3 lunar geometry contract:
- Spherical Moon radius R = 1,737,400.0 m (IAU_2015:30100 / LROC PDS Moon_localRadius)
- Planetocentric latitude and positive-east longitude
- Equirectangular (Equidistant Cylindrical) projection transforms
- Spherical lunar great-circle distance (never Earth WGS84)
"""
from __future__ import annotations

import math
from dataclasses import dataclass

LUNAR_RADIUS_M = 1_737_400.0
LUNAR_CRS_ID = "IAU_2015:30100"
LUNAR_WKT_PROTOTYPE = (
    'PROJCS["EQUIRECTANGULAR_MOON",'
    'GEOGCS["GCS_MOON",DATUM["D_MOON",SPHEROID["MOON_localRadius",1737400.0,0.0]],'
    'PRIMEM["Reference_Meridian",0.0],UNIT["Degree",0.0174532925199433]],'
    'PROJECTION["Equidistant_Cylindrical"],'
    'PARAMETER["False_Easting",0.0],PARAMETER["False_Northing",0.0],'
    'PARAMETER["Central_Meridian",{central_meridian}],'
    'PARAMETER["Standard_Parallel_1",{standard_parallel_1}],UNIT["Meter",1.0]]'
)


def normalize_lon_east_360(lon_deg: float) -> float:
    """Normalize planetocentric positive-east longitude into [0, 360)."""
    return lon_deg % 360.0


def normalize_lon_east_180(lon_deg: float) -> float:
    """Normalize planetocentric positive-east longitude into [-180, 180)."""
    return ((lon_deg + 180.0) % 360.0) - 180.0


def lunar_geodesic_distance_m(
    lat1_deg: float,
    lon1_deg: float,
    lat2_deg: float,
    lon2_deg: float,
    radius_m: float = LUNAR_RADIUS_M,
) -> float:
    """Compute spherical great-circle surface distance on the Moon in metres."""
    phi1 = math.radians(lat1_deg)
    phi2 = math.radians(lat2_deg)
    dphi = phi2 - phi1
    dlam = math.radians(normalize_lon_east_180(lon2_deg - lon1_deg))
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2.0) ** 2
    return 2.0 * radius_m * math.asin(min(1.0, math.sqrt(a)))


@dataclass(frozen=True)
class LunarEquirectangularCRS:
    """Equirectangular (Equidistant Cylindrical) lunar projection."""

    central_meridian_deg: float = 180.0
    standard_parallel_1_deg: float = 0.0
    radius_m: float = LUNAR_RADIUS_M

    def lonlat_to_xy(self, lon_deg: float, lat_deg: float) -> tuple[float, float]:
        """Project (east longitude, planetocentric latitude) in degrees to (x, y) metres."""
        dlon_deg = normalize_lon_east_180(lon_deg - self.central_meridian_deg)
        x = self.radius_m * math.radians(dlon_deg) * math.cos(math.radians(self.standard_parallel_1_deg))
        y = self.radius_m * math.radians(lat_deg)
        return x, y

    def xy_to_lonlat(self, x_m: float, y_m: float, lon_360: bool = True) -> tuple[float, float]:
        """Inverse-project (x, y) metres to (east longitude, planetocentric latitude) degrees."""
        lat_deg = math.degrees(y_m / self.radius_m)
        cos_sp = math.cos(math.radians(self.standard_parallel_1_deg))
        if abs(cos_sp) < 1e-12:
            raise ValueError("Invalid standard parallel near pole for Equirectangular projection.")
        lon_deg = self.central_meridian_deg + math.degrees(x_m / (self.radius_m * cos_sp))
        lon_norm = normalize_lon_east_360(lon_deg) if lon_360 else normalize_lon_east_180(lon_deg)
        return lon_norm, lat_deg

    def local_metric_distance_m(self, x1_m: float, y1_m: float, x2_m: float, y2_m: float) -> float:
        """Compute exact spherical lunar geodesic distance between two projected points."""
        lon1, lat1 = self.xy_to_lonlat(x1_m, y1_m)
        lon2, lat2 = self.xy_to_lonlat(x2_m, y2_m)
        return lunar_geodesic_distance_m(lat1, lon1, lat2, lon2, self.radius_m)

    def to_wkt(self) -> str:
        return LUNAR_WKT_PROTOTYPE.format(
            central_meridian=self.central_meridian_deg,
            standard_parallel_1=self.standard_parallel_1_deg,
        )


@dataclass(frozen=True)
class RasterGrid:
    """North-up projected raster grid defined by top-left corner and pixel size."""

    origin_x_m: float
    origin_y_m: float
    pixel_size_x_m: float
    pixel_size_y_m: float
    width: int
    height: int
    crs: LunarEquirectangularCRS

    def pixel_to_xy(self, col: float, row: float) -> tuple[float, float]:
        """Transform pixel (col, row) to projected (x, y) metres (row increases southward)."""
        return (
            self.origin_x_m + col * self.pixel_size_x_m,
            self.origin_y_m - row * self.pixel_size_y_m,
        )

    def xy_to_pixel(self, x_m: float, y_m: float) -> tuple[float, float]:
        """Transform projected (x, y) metres to pixel (col, row)."""
        return (
            (x_m - self.origin_x_m) / self.pixel_size_x_m,
            (self.origin_y_m - y_m) / self.pixel_size_y_m,
        )

    def pixel_to_lonlat(self, col: float, row: float, lon_360: bool = True) -> tuple[float, float]:
        x, y = self.pixel_to_xy(col, row)
        return self.crs.xy_to_lonlat(x, y, lon_360=lon_360)

    def bounds_xy(self) -> tuple[float, float, float, float]:
        """Return (xmin, ymin, xmax, ymax) in projected metres."""
        xmin = self.origin_x_m
        ymax = self.origin_y_m
        xmax = self.origin_x_m + self.width * self.pixel_size_x_m
        ymin = self.origin_y_m - self.height * self.pixel_size_y_m
        return xmin, ymin, xmax, ymax

    def ground_sampling_distance_m(self) -> float:
        """Verify isotropic GSD in metres/pixel."""
        if abs(self.pixel_size_x_m - self.pixel_size_y_m) > 1e-6:
            raise ValueError(f"Anisotropic pixel size: {self.pixel_size_x_m} vs {self.pixel_size_y_m}")
        return float(self.pixel_size_x_m)


def verify_raster_alignment(grid_a: RasterGrid, grid_b: RasterGrid, tol_m: float = 1e-3) -> dict[str, float | bool]:
    """Check whether two grids share CRS and have overlapping metric bounds."""
    if (
        abs(grid_a.crs.central_meridian_deg - grid_b.crs.central_meridian_deg) > 1e-6
        or abs(grid_a.crs.standard_parallel_1_deg - grid_b.crs.standard_parallel_1_deg) > 1e-6
        or abs(grid_a.crs.radius_m - grid_b.crs.radius_m) > 1.0
    ):
        raise ValueError("CRS mismatch between rasters.")
    ax0, ay0, ax1, ay1 = grid_a.bounds_xy()
    bx0, by0, bx1, by1 = grid_b.bounds_xy()
    ox0, oy0 = max(ax0, bx0), max(ay0, by0)
    ox1, oy1 = min(ax1, bx1), min(ay1, by1)
    overlaps = ox1 > ox0 and oy1 > oy0
    return {
        "overlaps": overlaps,
        "origin_dx_m": round(abs(ax0 - bx0), 6),
        "origin_dy_m": round(abs(ay0 - by0), 6),
        "aligned_within_tol": abs(ax0 - bx0) <= tol_m and abs(ay0 - by0) <= tol_m and abs(ax1 - bx1) <= tol_m and abs(ay1 - by1) <= tol_m,
        "overlap_width_m": round(max(0.0, ox1 - ox0), 4),
        "overlap_height_m": round(max(0.0, oy1 - oy0), 4),
    }
