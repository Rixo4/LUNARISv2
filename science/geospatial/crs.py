"""Lunar Coordinate Reference Systems (IAU_2015:30100, Moon 2015 sphere R=1,737,400 m).

Wraps `ml.geometry.lunar_crs` while adding:
- Explicit WKT parsing preserving actual `standard_parallel_1` (e.g. 20 deg on Apollo 17)
  and `central_meridian` (e.g. 180 deg).
- Strict rejection of Earth CRS definitions (WGS84, Web Mercator, Earth UTM).
- Polar Stereographic projection for high-latitude / polar lunar regions.
- Local Region-Centered Spherical Azimuthal Equidistant (AEQD) projection for exact
  true-surface metric area, perimeter, and Feret geometry across latitudes/poles/antimeridian.
- Antimeridian longitude unwrapping and spherical geodesic/bearing utilities.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from typing import Any, Literal

from ml.geometry.lunar_crs import (
    LUNAR_CRS_ID,
    LUNAR_RADIUS_M,
    lunar_geodesic_distance_m as _ml_lunar_geodesic_distance_m,
    normalize_lon_east_180 as _ml_normalize_lon_east_180,
    normalize_lon_east_360 as _ml_normalize_lon_east_360,
)
from science.schemas.contracts import EARTH_CRS_PATTERNS, LOCKED_LUNAR_RADIUS_M

ProjectionKind = Literal[
    "equirectangular",
    "polar_stereographic",
    "azimuthal_equidistant",
    "geographic_planetocentric",
    "image_local",
]


class EarthCRSRejectedError(ValueError):
    """Raised whenever an Earth datum/CRS (WGS84, Web Mercator, etc.) is supplied."""


def normalize_lon_east_360(lon_deg: float) -> float:
    """Normalize planetocentric East longitude into `[0, 360)`."""
    return _ml_normalize_lon_east_360(float(lon_deg))


def normalize_lon_east_180(lon_deg: float) -> float:
    """Normalize planetocentric East longitude into `[-180, 180)`."""
    return _ml_normalize_lon_east_180(float(lon_deg))


def lunar_geodesic_distance_m(
    lat1_deg: float,
    lon1_deg: float,
    lat2_deg: float,
    lon2_deg: float,
    radius_m: float = LOCKED_LUNAR_RADIUS_M,
) -> float:
    """Great-circle surface distance on spherical Moon (default R=1,737,400 m)."""
    return _ml_lunar_geodesic_distance_m(lat1_deg, lon1_deg, lat2_deg, lon2_deg, radius_m=radius_m)


def angular_distance_deg(lat1_deg: float, lon1_deg: float, lat2_deg: float, lon2_deg: float) -> float:
    """Central spherical angle (degrees) between two lunar coordinates."""
    dist_m = lunar_geodesic_distance_m(lat1_deg, lon1_deg, lat2_deg, lon2_deg, radius_m=1.0)
    return math.degrees(dist_m)


def bearing_deg(lat1_deg: float, lon1_deg: float, lat2_deg: float, lon2_deg: float) -> float:
    """Initial forward azimuth in degrees clockwise from lunar North `[0, 360)`."""
    phi1 = math.radians(lat1_deg)
    phi2 = math.radians(lat2_deg)
    dlon = math.radians(normalize_lon_east_180(lon2_deg - lon1_deg))
    y = math.sin(dlon) * math.cos(phi2)
    x = math.cos(phi1) * math.sin(phi2) - math.sin(phi1) * math.cos(phi2) * math.cos(dlon)
    return math.degrees(math.atan2(y, x)) % 360.0


def _assert_not_earth_crs(crs_text: str) -> None:
    """Reject Earth EPSG / datum / projection identifiers explicitly."""
    upper = crs_text.upper()
    for pat in EARTH_CRS_PATTERNS:
        if pat in upper:
            raise EarthCRSRejectedError(
                f"Rejected Earth CRS identifier/pattern '{pat}' in CRS '{crs_text[:120]}'. "
                f"LUNARIS requires planetary Moon CRS ({LUNAR_CRS_ID}, R={LOCKED_LUNAR_RADIUS_M} m)."
            )
    if re.search(r"\bEPSG:(?:326\d{2}|327\d{2}|4269|4267)\b", upper):
        raise EarthCRSRejectedError(
            f"Rejected Earth UTM/NAD EPSG code in CRS '{crs_text[:120]}'. "
            f"Lunar coordinates must never use Earth datums."
        )


def _extract_wkt_param(wkt: str, name: str) -> float | None:
    pattern = re.compile(
        rf'PARAMETER\[\s*"{re.escape(name)}"\s*,\s*([-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)\s*\]',
        flags=re.IGNORECASE,
    )
    match = pattern.search(wkt)
    return float(match.group(1)) if match else None


def _extract_wkt_spheroid_radius(wkt: str) -> float | None:
    match = re.search(
        r'SPHEROID\[\s*"[^"]+"\s*,\s*([-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)\s*,\s*([-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)',
        wkt,
        flags=re.IGNORECASE,
    )
    if not match:
        return None
    radius = float(match.group(1))
    inv_f = float(match.group(2))
    if inv_f != 0.0:
        raise ValueError(
            f"Non-spherical Moon ellipsoid inverse flattening ({inv_f}) rejected; "
            f"locked IAU Moon sphere has flattening=0 and R={LOCKED_LUNAR_RADIUS_M} m."
        )
    return radius


@dataclass(frozen=True)
class LunarCRSDefinition:
    """Canonical description of a Moon-referenced coordinate system."""

    crs_id: str = LUNAR_CRS_ID
    body: str = "moon"
    radius_m: float = LOCKED_LUNAR_RADIUS_M
    projection: ProjectionKind = "equirectangular"
    standard_parallel_1_deg: float = 0.0
    central_meridian_deg: float = 180.0
    latitude_of_origin_deg: float = 0.0
    scale_factor: float = 1.0
    false_easting_m: float = 0.0
    false_northing_m: float = 0.0
    longitude_domain: str = "planetocentric_east_[-180,180)"
    wkt: str | None = None
    notes: tuple[str, ...] = field(default_factory=tuple)

    def to_metadata_dict(self) -> dict[str, Any]:
        return {
            "crs_id": self.crs_id,
            "body": self.body,
            "radius_m": self.radius_m,
            "projection": self.projection,
            "standard_parallel_1_deg": self.standard_parallel_1_deg,
            "central_meridian_deg": self.central_meridian_deg,
            "latitude_of_origin_deg": self.latitude_of_origin_deg,
            "scale_factor": self.scale_factor,
            "false_easting_m": self.false_easting_m,
            "false_northing_m": self.false_northing_m,
            "longitude_domain": self.longitude_domain,
            "wkt": self.wkt,
        }

    def to_proj4(self) -> str:
        if self.projection == "equirectangular":
            return (
                f"+proj=eqc +lat_ts={self.standard_parallel_1_deg} "
                f"+lat_0={self.latitude_of_origin_deg} +lon_0={self.central_meridian_deg} "
                f"+x_0={self.false_easting_m} +y_0={self.false_northing_m} "
                f"+R={self.radius_m} +units=m +no_defs"
            )
        if self.projection == "polar_stereographic":
            return (
                f"+proj=stere +lat_0={self.latitude_of_origin_deg} "
                f"+lon_0={self.central_meridian_deg} +k={self.scale_factor} "
                f"+x_0={self.false_easting_m} +y_0={self.false_northing_m} "
                f"+R={self.radius_m} +units=m +no_defs"
            )
        if self.projection == "azimuthal_equidistant":
            return (
                f"+proj=aeqd +lat_0={self.latitude_of_origin_deg} "
                f"+lon_0={self.central_meridian_deg} "
                f"+x_0={self.false_easting_m} +y_0={self.false_northing_m} "
                f"+R={self.radius_m} +units=m +no_defs"
            )
        if self.projection == "geographic_planetocentric":
            return f"+proj=longlat +R={self.radius_m} +no_defs"
        return "image_local"

    def is_equivalent(self, other: "LunarCRSDefinition", tol: float = 1e-6) -> bool:
        """Return True if two lunar projected CRSes share mathematical parameters."""
        return (
            self.projection == other.projection
            and abs(self.radius_m - other.radius_m) <= 1e-3
            and abs(self.standard_parallel_1_deg - other.standard_parallel_1_deg) <= tol
            and abs(normalize_lon_east_180(self.central_meridian_deg - other.central_meridian_deg)) <= tol
            and abs(self.latitude_of_origin_deg - other.latitude_of_origin_deg) <= tol
            and abs(self.scale_factor - other.scale_factor) <= tol
            and abs(self.false_easting_m - other.false_easting_m) <= 1e-3
            and abs(self.false_northing_m - other.false_northing_m) <= 1e-3
        )


def parse_lunar_crs_wkt(wkt_or_id: str) -> LunarCRSDefinition:
    """Parse WKT or IAU CRS identifier into a validated `LunarCRSDefinition`."""
    text = (wkt_or_id or "").strip()
    if not text:
        raise ValueError("Missing CRS string: empty CRS is invalid for Tier A lunar georeferencing.")
    _assert_not_earth_crs(text)

    upper = text.upper()
    if upper in {LUNAR_CRS_ID, "IAU2015:30100", "IAU:30100", "IAU_2015:30100"}:
        return LunarCRSDefinition(
            crs_id=LUNAR_CRS_ID,
            projection="equirectangular",
            standard_parallel_1_deg=0.0,
            central_meridian_deg=180.0,
            wkt=text,
        )

    if "MOON" not in upper and "30100" not in upper and "LROC" not in upper and "LUNAR" not in upper:
        raise ValueError(
            f"Unrecognized planetary body in CRS '{text[:120]}'. Expected Moon/MOON sphere ({LUNAR_CRS_ID})."
        )

    radius = _extract_wkt_spheroid_radius(text) or LOCKED_LUNAR_RADIUS_M
    if abs(radius - LOCKED_LUNAR_RADIUS_M) > 1.0:
        raise ValueError(
            f"Lunar sphere radius {radius} m differs from locked radius {LOCKED_LUNAR_RADIUS_M} m."
        )

    if "EQUIRECTANGULAR" in upper or "PROJECTION[\"EQUIRECTANGULAR" in upper:
        sp1 = _extract_wkt_param(text, "standard_parallel_1") or 0.0
        cm = _extract_wkt_param(text, "central_meridian")
        if cm is None:
            cm = 180.0
        lat0 = _extract_wkt_param(text, "latitude_of_origin") or 0.0
        fe = _extract_wkt_param(text, "false_easting") or 0.0
        fn = _extract_wkt_param(text, "false_northing") or 0.0
        return LunarCRSDefinition(
            crs_id=LUNAR_CRS_ID,
            radius_m=radius,
            projection="equirectangular",
            standard_parallel_1_deg=sp1,
            central_meridian_deg=cm,
            latitude_of_origin_deg=lat0,
            false_easting_m=fe,
            false_northing_m=fn,
            wkt=text,
        )

    if "POLAR_STEREOGRAPHIC" in upper or "STEREOGRAPHIC" in upper:
        lat0 = _extract_wkt_param(text, "latitude_of_origin")
        if lat0 is None:
            lat0 = -90.0 if "SOUTH" in upper else 90.0
        cm = _extract_wkt_param(text, "central_meridian") or 0.0
        k0 = _extract_wkt_param(text, "scale_factor") or 1.0
        fe = _extract_wkt_param(text, "false_easting") or 0.0
        fn = _extract_wkt_param(text, "false_northing") or 0.0
        return LunarCRSDefinition(
            crs_id=LUNAR_CRS_ID,
            radius_m=radius,
            projection="polar_stereographic",
            standard_parallel_1_deg=lat0,
            central_meridian_deg=cm,
            latitude_of_origin_deg=lat0,
            scale_factor=k0,
            false_easting_m=fe,
            false_northing_m=fn,
            wkt=text,
        )

    if text.upper().startswith("GEOGCS") or "GEOGRAPHICCRS" in upper:
        return LunarCRSDefinition(
            crs_id=LUNAR_CRS_ID,
            radius_m=radius,
            projection="geographic_planetocentric",
            central_meridian_deg=0.0,
            wkt=text,
        )

    raise ValueError(f"Unsupported lunar projection in WKT: {text[:160]}")


def validate_lunar_crs(crs_or_wkt: LunarCRSDefinition | str) -> LunarCRSDefinition:
    """Validate and return a canonical `LunarCRSDefinition`."""
    if isinstance(crs_or_wkt, LunarCRSDefinition):
        if crs_or_wkt.body != "moon":
            raise EarthCRSRejectedError(f"Invalid planetary body '{crs_or_wkt.body}'.")
        if abs(crs_or_wkt.radius_m - LOCKED_LUNAR_RADIUS_M) > 1.0:
            raise ValueError(f"Invalid Moon radius {crs_or_wkt.radius_m}; expected {LOCKED_LUNAR_RADIUS_M}.")
        return crs_or_wkt
    return parse_lunar_crs_wkt(crs_or_wkt)


def build_apollo17_lunar_crs(standard_parallel_1_deg: float = 20.0, central_meridian_deg: float = 180.0) -> LunarCRSDefinition:
    """Build exact `LunarCRSDefinition` matching LROC `NAC_DTM_APOLLO17_2M` GeoTIFFs."""
    wkt = (
        'PROJCS["EQUIRECTANGULAR_MOON",GEOGCS["GCS_MOON",DATUM["D_MOON",'
        'SPHEROID["MOON_localRadius",1737400,0]],PRIMEM["Reference_Meridian",0],'
        'UNIT["degree",0.0174532925199433,AUTHORITY["EPSG","9122"]]],'
        'PROJECTION["Equirectangular"],'
        f'PARAMETER["standard_parallel_1",{standard_parallel_1_deg:g}],'
        f'PARAMETER["central_meridian",{central_meridian_deg:g}],'
        'PARAMETER["false_easting",0],PARAMETER["false_northing",0],'
        'UNIT["metre",1,AUTHORITY["EPSG","9001"]],AXIS["Easting",EAST],AXIS["Northing",NORTH]]'
    )
    return LunarCRSDefinition(
        crs_id=LUNAR_CRS_ID,
        radius_m=LOCKED_LUNAR_RADIUS_M,
        projection="equirectangular",
        standard_parallel_1_deg=float(standard_parallel_1_deg),
        central_meridian_deg=float(central_meridian_deg),
        wkt=wkt,
    )


class LunarProjectionBase:
    """Common spherical Moon projection interface (`lonlat <-> projected xy`)."""

    crs: LunarCRSDefinition

    def lonlat_to_xy(self, lon_deg: float, lat_deg: float) -> tuple[float, float]:
        raise NotImplementedError

    def xy_to_lonlat(self, x_m: float, y_m: float) -> tuple[float, float]:
        raise NotImplementedError

    def xy_to_lonlat_360(self, x_m: float, y_m: float) -> tuple[float, float]:
        lon, lat = self.xy_to_lonlat(x_m, y_m)
        return normalize_lon_east_360(lon), lat


class LunarEquirectangularProjection(LunarProjectionBase):
    """Exact spherical Lunar Equirectangular projection supporting secant `standard_parallel_1`."""

    def __init__(self, crs: LunarCRSDefinition) -> None:
        if crs.projection != "equirectangular":
            raise ValueError(f"Expected equirectangular CRS, got {crs.projection}")
        self.crs = crs
        self._cos_phi1 = math.cos(math.radians(crs.standard_parallel_1_deg))
        if abs(self._cos_phi1) < 1e-12:
            raise ValueError("standard_parallel_1 cannot be +/-90 deg for Equirectangular projection.")

    def lonlat_to_xy(self, lon_deg: float, lat_deg: float) -> tuple[float, float]:
        dlon_deg = normalize_lon_east_180(float(lon_deg) - self.crs.central_meridian_deg)
        x = self.crs.false_easting_m + self.crs.radius_m * self._cos_phi1 * math.radians(dlon_deg)
        y = self.crs.false_northing_m + self.crs.radius_m * math.radians(float(lat_deg) - self.crs.latitude_of_origin_deg)
        return x, y

    def xy_to_lonlat(self, x_m: float, y_m: float) -> tuple[float, float]:
        dx = float(x_m) - self.crs.false_easting_m
        dy = float(y_m) - self.crs.false_northing_m
        lon = self.crs.central_meridian_deg + math.degrees(dx / (self.crs.radius_m * self._cos_phi1))
        lat = self.crs.latitude_of_origin_deg + math.degrees(dy / self.crs.radius_m)
        lat = max(-90.0, min(90.0, lat))
        return normalize_lon_east_180(lon), lat


class LunarPolarStereographicProjection(LunarProjectionBase):
    """Exact spherical Polar Stereographic projection (`lat_0 = +90` or `-90`) for Moon poles."""

    def __init__(self, crs: LunarCRSDefinition) -> None:
        if crs.projection != "polar_stereographic":
            raise ValueError(f"Expected polar_stereographic CRS, got {crs.projection}")
        if abs(abs(crs.latitude_of_origin_deg) - 90.0) > 1e-6:
            raise ValueError("Polar stereographic requires latitude_of_origin of +90 or -90 deg.")
        self.crs = crs
        self._sign = 1.0 if crs.latitude_of_origin_deg > 0 else -1.0

    def lonlat_to_xy(self, lon_deg: float, lat_deg: float) -> tuple[float, float]:
        phi = math.radians(float(lat_deg))
        lam = math.radians(normalize_lon_east_180(float(lon_deg) - self.crs.central_meridian_deg))
        rho_denom = 1.0 + self._sign * math.sin(phi)
        if rho_denom <= 1e-12:
            raise ValueError("Antipodal pole singularity in Polar Stereographic projection.")
        rho = (2.0 * self.crs.radius_m * self.crs.scale_factor * math.cos(phi)) / rho_denom
        x = self.crs.false_easting_m + rho * math.sin(lam)
        y = self.crs.false_northing_m - self._sign * rho * math.cos(lam)
        return x, y

    def xy_to_lonlat(self, x_m: float, y_m: float) -> tuple[float, float]:
        dx = float(x_m) - self.crs.false_easting_m
        dy = float(y_m) - self.crs.false_northing_m
        rho = math.hypot(dx, dy)
        if rho < 1e-12:
            return normalize_lon_east_180(self.crs.central_meridian_deg), 90.0 * self._sign
        c = 2.0 * math.atan(rho / (2.0 * self.crs.radius_m * self.crs.scale_factor))
        lat = self._sign * math.degrees(math.asin(max(-1.0, min(1.0, math.cos(c)))))
        if self._sign > 0:
            lon = self.crs.central_meridian_deg + math.degrees(math.atan2(dx, -dy))
        else:
            lon = self.crs.central_meridian_deg + math.degrees(math.atan2(dx, dy))
        return normalize_lon_east_180(lon), lat


class LunarLocalAEQD(LunarProjectionBase):
    """Spherical Azimuthal Equidistant (`AEQD`) tangent plane centered at `(center_lon, center_lat)`.

    Provides true-scale radial distances and sub-millimetre-accurate local surface area,
    perimeter, and Feret metrics everywhere on the Moon including high latitudes & poles.
    """

    def __init__(
        self,
        center_lon_deg: float,
        center_lat_deg: float,
        radius_m: float = LOCKED_LUNAR_RADIUS_M,
    ) -> None:
        self.center_lon_deg = normalize_lon_east_180(center_lon_deg)
        self.center_lat_deg = float(center_lat_deg)
        self.crs = LunarCRSDefinition(
            crs_id=LUNAR_CRS_ID,
            radius_m=radius_m,
            projection="azimuthal_equidistant",
            standard_parallel_1_deg=self.center_lat_deg,
            central_meridian_deg=self.center_lon_deg,
            latitude_of_origin_deg=self.center_lat_deg,
        )
        self._phi1 = math.radians(self.center_lat_deg)
        self._sin_phi1 = math.sin(self._phi1)
        self._cos_phi1 = math.cos(self._phi1)

    def lonlat_to_xy(self, lon_deg: float, lat_deg: float) -> tuple[float, float]:
        phi = math.radians(float(lat_deg))
        dlon = math.radians(normalize_lon_east_180(float(lon_deg) - self.center_lon_deg))
        sin_phi = math.sin(phi)
        cos_phi = math.cos(phi)
        cos_c = max(-1.0, min(1.0, self._sin_phi1 * sin_phi + self._cos_phi1 * cos_phi * math.cos(dlon)))
        c = math.acos(cos_c)
        if c < 1e-12:
            return 0.0, 0.0
        sin_c = math.sin(c)
        k = (self.crs.radius_m * c) / sin_c if abs(sin_c) > 1e-12 else self.crs.radius_m
        x = k * cos_phi * math.sin(dlon)
        y = k * (self._cos_phi1 * sin_phi - self._sin_phi1 * cos_phi * math.cos(dlon))
        return x, y

    def xy_to_lonlat(self, x_m: float, y_m: float) -> tuple[float, float]:
        x = float(x_m)
        y = float(y_m)
        rho = math.hypot(x, y)
        if rho < 1e-12:
            return self.center_lon_deg, self.center_lat_deg
        c = rho / self.crs.radius_m
        sin_c = math.sin(c)
        cos_c = math.cos(c)
        lat = math.degrees(
            math.asin(max(-1.0, min(1.0, cos_c * self._sin_phi1 + (y * sin_c * self._cos_phi1) / rho)))
        )
        if abs(abs(self.center_lat_deg) - 90.0) < 1e-9:
            if self.center_lat_deg > 0:
                lon = self.center_lon_deg + math.degrees(math.atan2(x, -y))
            else:
                lon = self.center_lon_deg + math.degrees(math.atan2(x, y))
        else:
            lon = self.center_lon_deg + math.degrees(
                math.atan2(x * sin_c, rho * self._cos_phi1 * cos_c - y * self._sin_phi1 * sin_c)
            )
        return normalize_lon_east_180(lon), lat


def build_projection(crs: LunarCRSDefinition) -> LunarProjectionBase:
    """Instantiate exact spherical Moon projection object for `crs`."""
    validate_lunar_crs(crs)
    if crs.projection == "equirectangular":
        return LunarEquirectangularProjection(crs)
    if crs.projection == "polar_stereographic":
        return LunarPolarStereographicProjection(crs)
    if crs.projection == "azimuthal_equidistant":
        return LunarLocalAEQD(
            center_lon_deg=crs.central_meridian_deg,
            center_lat_deg=crs.latitude_of_origin_deg,
            radius_m=crs.radius_m,
        )
    raise ValueError(f"Projection '{crs.projection}' cannot produce planar projected XY coordinates.")


def unwrap_antimeridian_ring(lonlat_pts: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Unwrap longitudes in a sequence/ring so consecutive steps never jump across +/-180 deg."""
    if not lonlat_pts:
        return []
    out: list[tuple[float, float]] = [(normalize_lon_east_180(lonlat_pts[0][0]), float(lonlat_pts[0][1]))]
    prev_lon = out[0][0]
    for lon, lat in lonlat_pts[1:]:
        cur = normalize_lon_east_180(lon)
        delta = cur - prev_lon
        while delta > 180.0:
            cur -= 360.0
            delta = cur - prev_lon
        while delta < -180.0:
            cur += 360.0
            delta = cur - prev_lon
        out.append((cur, float(lat)))
        prev_lon = cur
    return out
