"""Lunar Region-Local Pyramid Tile Service (`lunaris-local-pyramid-v1`, Tasks 11 & 17).

Explicitly documents coordinate origin (top-left pixel `(0, 0)`), axis orientation
(`+x` East / right column, `+y` South / down row), exact affine transformation to Lunar Projected metres
and `IAU_2015:30100` lon/lat degrees, and transparent partial boundary tiles.
NEVER applies Earth EPSG:3857 Web Mercator XYZ mathematics to lunar terrain!
"""
from __future__ import annotations

import hashlib
import io
import math
from typing import Any

import numpy as np
from PIL import Image

from backend.storage.base import ArtifactStorageBackend

TILE_SCHEME_VERSION = "lunaris-local-pyramid-v1"
DEFAULT_TILE_SIZE_PX = 256


def compute_zoom_levels(width_px: int, height_px: int, tile_size_px: int = DEFAULT_TILE_SIZE_PX) -> dict[str, Any]:
    """Compute discrete power-of-2 region-local zoom pyramid bounds."""
    w = max(1, int(width_px))
    h = max(1, int(height_px))
    ts = max(64, int(tile_size_px))
    z_max = max(0, math.ceil(math.log2(max(w, h) / ts)))
    levels: list[dict[str, int]] = []
    for z in range(z_max + 1):
        scale_factor = 2 ** (z_max - z)
        level_w = math.ceil(w / scale_factor)
        level_h = math.ceil(h / scale_factor)
        nx = math.ceil(level_w / ts)
        ny = math.ceil(level_h / ts)
        levels.append(
            {
                "z": z,
                "downsample_factor": scale_factor,
                "level_width_px": level_w,
                "level_height_px": level_h,
                "tiles_x": nx,
                "tiles_y": ny,
            }
        )
    return {
        "scheme_id": TILE_SCHEME_VERSION,
        "tile_size_px": ts,
        "coordinate_origin": "top_left_pixel_(0,0)",
        "axis_orientation": "+x right (east col), +y down (south row)",
        "earth_web_mercator_used": False,
        "antimeridian_policy": "Normalized East-positive longitude [-180, 180) on source lunar CRS.",
        "polar_policy": "Preserves region-local projected grid without Mercator polar singularity.",
        "min_zoom": 0,
        "max_zoom": z_max,
        "levels": levels,
    }


def render_rgba_tile_from_image(
    rgba_full: np.ndarray,
    *,
    z: int,
    x: int,
    y: int,
    tile_size_px: int = DEFAULT_TILE_SIZE_PX,
    is_categorical: bool = False,
) -> tuple[bytes, dict[str, Any]]:
    """Slice & resample exact region-local pyramid tile `(z, x, y)` preserving transparent out-of-bounds margins."""
    h, w, c = rgba_full.shape
    assert c == 4
    scheme = compute_zoom_levels(w, h, tile_size_px=tile_size_px)
    z_max = int(scheme["max_zoom"])
    if z < 0 or z > z_max:
        raise ValueError(f"Zoom z={z} out of range [0, {z_max}].")

    lvl = scheme["levels"][z]
    nx, ny = lvl["tiles_x"], lvl["tiles_y"]
    if x < 0 or x >= nx or y < 0 or y >= ny:
        raise IndexError(f"Tile ({z}/{x}/{y}) out of pyramid bounds (tiles_x={nx}, tiles_y={ny}).")

    factor = int(lvl["downsample_factor"])
    # Source native pixel window covered by this tile
    src_x0 = x * tile_size_px * factor
    src_y0 = y * tile_size_px * factor
    src_x1 = min(w, src_x0 + tile_size_px * factor)
    src_y1 = min(h, src_y0 + tile_size_px * factor)

    tile_out = Image.new("RGBA", (tile_size_px, tile_size_px), (0, 0, 0, 0))
    if src_x1 > src_x0 and src_y1 > src_y0:
        crop = Image.fromarray(rgba_full[src_y0:src_y1, src_x0:src_x1], mode="RGBA")
        dst_w = max(1, math.ceil((src_x1 - src_x0) / factor))
        dst_h = max(1, math.ceil((src_y1 - src_y0) / factor))
        if factor > 1:
            resample = Image.Resampling.NEAREST if is_categorical else Image.Resampling.BILINEAR
            crop = crop.resize((dst_w, dst_h), resample=resample)
        tile_out.paste(crop, (0, 0))

    buf = io.BytesIO()
    tile_out.save(buf, format="PNG")
    return buf.getvalue(), {
        "z": z,
        "x": x,
        "y": y,
        "downsample_factor": factor,
        "source_pixel_window": [src_x0, src_y0, src_x1, src_y1],
        "scheme_id": TILE_SCHEME_VERSION,
    }


class CachedTileService:
    """Dependency-aware cached tile delivery storing rendered RGBA PNG tiles via ArtifactStorageBackend."""

    def __init__(self, storage: ArtifactStorageBackend) -> None:
        self._storage = storage

    def build_tile_cache_key(
        self,
        *,
        analysis_id: str,
        revision_id: str,
        hazard_version: int,
        layer_id: str,
        source_sha256: str,
        checkpoint_sha256: str,
        style_hash: str,
        z: int,
        x: int,
        y: int,
        tile_size_px: int,
    ) -> str:
        # Dependency-aware scoping (Task 17):
        # Unrelated threshold changes NEVER invalidate imagery, terrain, or AI/review layers!
        if layer_id in ("orthomosaic", "observation_coverage", "visibility_proxy", "dem_elevation", "terrain_slope"):
            scope_ver = "src_only"
            dep_seed = f"{source_sha256[:12]}:{layer_id}:{style_hash}:{TILE_SCHEME_VERSION}:{tile_size_px}"
        elif layer_id in ("physical_diameter", "boulder_density", "rock_abundance", "obstacle_occupancy", "obstacle_clearance"):
            scope_ver = f"{revision_id}"
            dep_seed = f"{source_sha256[:12]}:{checkpoint_sha256[:12]}:{revision_id}:{layer_id}:{style_hash}:{TILE_SCHEME_VERSION}:{tile_size_px}"
        else:
            scope_ver = f"{revision_id}/h{hazard_version}"
            dep_seed = f"{source_sha256[:12]}:{checkpoint_sha256[:12]}:{revision_id}:h{hazard_version}:{layer_id}:{style_hash}:{TILE_SCHEME_VERSION}:{tile_size_px}"
        dep_hash = hashlib.sha256(dep_seed.encode("utf-8")).hexdigest()[:16]
        return f"tiles/{analysis_id}/{scope_ver}/{layer_id}/{dep_hash}/{z}_{x}_{y}.png"

    def get_or_render_tile(
        self,
        *,
        rgba_builder: Any,
        analysis_id: str,
        revision_id: str,
        hazard_version: int,
        layer_id: str,
        source_sha256: str,
        checkpoint_sha256: str,
        style_hash: str,
        z: int,
        x: int,
        y: int,
        tile_size_px: int,
        is_categorical: bool,
    ) -> tuple[bytes, bool, str]:
        """Return `(png_bytes, cache_hit, etag)` cleanly without redundant re-rendering."""
        key = self.build_tile_cache_key(
            analysis_id=analysis_id,
            revision_id=revision_id,
            hazard_version=hazard_version,
            layer_id=layer_id,
            source_sha256=source_sha256,
            checkpoint_sha256=checkpoint_sha256,
            style_hash=style_hash,
            z=z,
            x=x,
            y=y,
            tile_size_px=tile_size_px,
        )
        if self._storage.exists(key):
            data = self._storage.read_bytes(key)
            return data, True, hashlib.sha256(data).hexdigest()[:16]

        rgba_full = rgba_builder()
        png_bytes, _meta = render_rgba_tile_from_image(
            rgba_full,
            z=z,
            x=x,
            y=y,
            tile_size_px=tile_size_px,
            is_categorical=is_categorical,
        )
        sha, _ = self._storage.put_bytes(key, png_bytes, content_type="image/png")
        return png_bytes, False, sha[:16]
