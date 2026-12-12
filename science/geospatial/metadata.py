"""Planetary product metadata parsers: PDS3 `.LBL`, ESRI World files, and semantic classification."""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from science.geospatial.coordinates import AffineTransform2D


def parse_pds3_lbl(lbl_path: str | Path) -> dict[str, Any]:
    """Parse key planetary metadata from an LROC/PDS3 `.LBL` label file."""
    path = Path(lbl_path)
    text = path.read_text(encoding="utf-8", errors="replace")
    parsed: dict[str, Any] = {"label_path": str(path)}

    str_keys = (
        "DATA_SET_ID",
        "PRODUCT_ID",
        "PRODUCT_VERSION_ID",
        "PRODUCT_TYPE",
        "TARGET_NAME",
        "INSTRUMENT_ID",
        "MAP_PROJECTION_TYPE",
        "PROJECTION_LATITUDE_TYPE",
        "POSITIVE_LONGITUDE_DIRECTION",
    )
    for key in str_keys:
        m = re.search(rf"^\s*{key}\s*=\s*\"?([^\r\n\"]+)\"?", text, flags=re.MULTILINE)
        if m:
            parsed[key.lower()] = m.group(1).strip()

    num_keys = (
        "A_AXIS_RADIUS",
        "B_AXIS_RADIUS",
        "C_AXIS_RADIUS",
        "CENTER_LATITUDE",
        "CENTER_LONGITUDE",
        "MAP_SCALE",
        "MAP_RESOLUTION",
        "MAP_PROJECTION_ROTATION",
        "LINES",
        "LINE_SAMPLES",
        "SAMPLE_BITS",
        "BANDS",
        "MINIMUM_LATITUDE",
        "MAXIMUM_LATITUDE",
        "WESTERNMOST_LONGITUDE",
        "EASTERNMOST_LONGITUDE",
    )
    for key in num_keys:
        m = re.search(
            rf"^\s*{key}\s*=\s*([-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)",
            text,
            flags=re.MULTILINE,
        )
        if m:
            parsed[key.lower()] = float(m.group(1))

    desc_m = re.search(r'DESCRIPTION\s*=\s*"([^"]+)"', text, flags=re.DOTALL)
    if desc_m:
        parsed["description"] = " ".join(desc_m.group(1).split())
    return parsed


def parse_world_file(world_path: str | Path) -> AffineTransform2D:
    """Parse standard 6-line ESRI world file (`a, d, b, e, x_center, y_center`) into corner-origin affine.

    Note: ESRI world files specify line 5 & 6 as the **center** of pixel `(0, 0)`,
    whereas GDAL/Rasterio affine `(c, f)` specifies the **upper-left edge** of pixel `(0, 0)`.
    """
    path = Path(world_path)
    lines = [ln.strip() for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    if len(lines) < 6:
        raise ValueError(f"Invalid world file {path}: expected 6 lines, found {len(lines)}")
    a, d, b, e, x_center, y_center = (float(lines[i]) for i in range(6))
    c_corner = x_center - 0.5 * a - 0.5 * b
    f_corner = y_center - 0.5 * d - 0.5 * e
    return AffineTransform2D(a=a, b=b, c=c_corner, d=d, e=e, f=f_corner)


def find_sidecar_world_file(image_path: str | Path) -> Path | None:
    """Discover a standard sidecar world file for PNG/JPEG/TIFF images."""
    p = Path(image_path)
    ext = p.suffix.lower()
    mapping = {
        ".png": [".pgw", ".pngw", ".wld"],
        ".jpg": [".jgw", ".jpgw", ".wld"],
        ".jpeg": [".jgw", ".jpegw", ".wld"],
        ".tif": [".tfw", ".tifw", ".wld"],
        ".tiff": [".tfw", ".tifw", ".wld"],
    }
    for cand_ext in mapping.get(ext, [".wld"]):
        cand = p.with_suffix(cand_ext)
        if cand.exists():
            return cand
    return None


def classify_raster_semantic_role(
    *,
    path: str | Path,
    count: int,
    dtypes: list[str],
    lbl_info: dict[str, Any] | None = None,
    explicit_role: str | None = None,
) -> tuple[str, bool, list[str]]:
    """Classify raster scientific role and warn against color-browse misuse.

    Returns `(semantic_role, numeric_physical_values, notes)`.
    Specifically detects LROC `NAC_DTM_*_SLOPE.TIF` 3-channel uint8 RGB shaded slope maps
    so they are NEVER misrepresented as numeric degrees!
    """
    notes: list[str] = []
    name = Path(path).name.lower()
    desc = (lbl_info or {}).get("description", "").lower()
    prod_id = str((lbl_info or {}).get("product_id", "")).lower()

    if explicit_role == "color_slope_visualization" or (
        count == 3
        and all("uint8" in d for d in dtypes)
        and ("slope" in name or "slope" in prod_id or "color slope map" in desc)
    ):
        notes.append(
            "3-band uint8 RGB color slope browse GeoTIFF detected (NOT numeric slope in degrees); "
            "numeric terrain slope must be derived from elevation DEM."
        )
        return "color_slope_visualization", False, notes

    if explicit_role == "dem" or "dem" in name or "dtm" in name or (count == 1 and any("float" in d for d in dtypes)):
        notes.append("Numeric elevation raster referenced to lunar sphere R=1,737,400 m (no individual boulder height inference).")
        return "dem_elevation_m", True, notes

    if explicit_role == "coverage" or "coverage" in name or "conf" in prod_id:
        notes.append("Discrete coverage/confidence mask; resample only via nearest-neighbor.")
        return "discrete_coverage_mask", True, notes

    if explicit_role == "orthomosaic" or "ortho" in name or "mosaic" in name:
        return "orthomosaic_imagery", True, notes

    return explicit_role or "imagery", True, notes


def summarize_product_metadata(
    *,
    path: str | Path,
    width: int,
    height: int,
    count: int,
    dtypes: list[str],
    crs_wkt: str | None,
    nodata: float | str | None,
    lbl_path: str | Path | None = None,
) -> dict[str, Any]:
    """Assemble structured provenance & semantic summary for a planetary raster."""
    lbl_info = parse_pds3_lbl(lbl_path) if lbl_path and Path(lbl_path).exists() else None
    role, numeric_valid, notes = classify_raster_semantic_role(
        path=path, count=count, dtypes=dtypes, lbl_info=lbl_info
    )
    return {
        "file_name": Path(path).name,
        "width": int(width),
        "height": int(height),
        "band_count": int(count),
        "dtypes": list(dtypes),
        "nodata": nodata,
        "has_crs_wkt": bool(crs_wkt),
        "semantic_role": role,
        "numeric_physical_values": numeric_valid,
        "lbl_metadata": lbl_info,
        "notes": notes,
    }
