"""Multi-resolution lunar tile pyramid engine (LROC WAC cache + map-projected NAC strips + crop compositing)."""
from __future__ import annotations

import io
import json
import math
import threading
import urllib.request
from collections import OrderedDict
from pathlib import Path
from typing import Any

import cv2
import numpy as np
from PIL import Image

from science.localization.pds_lroc import DEFAULT_PDS_CACHE_DIR, _strip_corners_from_polygon

Image.MAX_IMAGE_PIXELS = None

DEFAULT_TILE_CACHE_DIR = Path(__file__).resolve().parents[2] / "scientific_data" / "tile_cache"
WAC_WMTS_TEMPLATE = (
    "https://trek.nasa.gov/tiles/Moon/EQ/LRO_WAC_Mosaic_Global_303ppd_v02/"
    "1.0.0/default/default028mm/{z}/{y}/{x}.png"
)


def _make_empty_tile_png() -> bytes:
    buf = io.BytesIO()
    Image.new("RGBA", (256, 256), (0, 0, 0, 0)).save(buf, format="PNG")
    return buf.getvalue()


EMPTY_TILE_PNG: bytes = _make_empty_tile_png()


def tile_bounds_geographic(z: int, x: int, y: int) -> tuple[float, float, float, float]:
    """Return (west, south, east, north) in degrees for Cesium GeographicTilingScheme."""
    n_x = 2 << z
    n_y = 1 << z
    deg_x = 360.0 / float(n_x)
    deg_y = 180.0 / float(n_y)
    west = -180.0 + x * deg_x
    east = west + deg_x
    north = 90.0 - y * deg_y
    south = north - deg_y
    return west, south, east, north


def _boxes_intersect(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> bool:
    return a[0] < b[2] and a[2] > b[0] and a[1] < b[3] and a[3] > b[1]


def get_wac_tile_bytes(
    z: int,
    x: int,
    y: int,
    cache_dir: Path = DEFAULT_TILE_CACHE_DIR,
) -> bytes | None:
    """Return cached LROC WAC Global tile or fetch & cache from NASA Moon Trek."""
    if z < 0 or z > 8 or x < 0 or y < 0 or x >= (2 << z) or y >= (1 << z):
        return None
    tile_path = cache_dir / "wac" / str(z) / str(x) / f"{y}.png"
    if tile_path.is_file():
        return tile_path.read_bytes()

    url = WAC_WMTS_TEMPLATE.format(z=z, y=y, x=x)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "LUNARIS/3.1"})
        with urllib.request.urlopen(req, timeout=8) as resp:
            data = resp.read()
        if data and data.startswith(b"\x89PNG"):
            tile_path.parent.mkdir(parents=True, exist_ok=True)
            tile_path.write_bytes(data)
            return data
    except Exception:
        pass
    return None


class _StripEntry:
    def __init__(
        self,
        strip_id: str,
        obs_id: str,
        tif_path: Path,
        bounds: tuple[float, float, float, float],
        corners_lonlat: tuple[list[float], list[float], list[float], list[float]],
    ) -> None:
        self.strip_id = strip_id
        self.obs_id = obs_id
        self.tif_path = tif_path
        self.bounds = bounds  # (w, s, e, n)
        self.nw, self.ne, self.se, self.sw = corners_lonlat
        self.frame_sizes: list[tuple[int, int]] = []
        with Image.open(tif_path) as im:
            for i in range(getattr(im, "n_frames", 1)):
                im.seek(i)
                self.frame_sizes.append(im.size)

    def select_frame_for_deg_per_px(self, target_deg_per_px: float) -> int:
        if not self.frame_sizes:
            return 0
        span_deg = max(1e-6, self.bounds[3] - self.bounds[1])
        best_idx = len(self.frame_sizes) - 1
        # Pick coarsest pyramid frame whose resolution is <= 1.25x target_deg_per_px (or finest available)
        for idx in range(len(self.frame_sizes) - 1, -1, -1):
            _, h = self.frame_sizes[idx]
            frame_deg_per_px = span_deg / max(1, h)
            best_idx = idx
            if frame_deg_per_px <= target_deg_per_px * 1.25:
                break
        return best_idx


class DiscoveryTileEngine:
    """Thread-safe on-demand pyramidal tile generator with LRU frame cache & disk tile cache."""

    def __init__(
        self,
        pds_cache_dir: Path = DEFAULT_PDS_CACHE_DIR,
        tile_cache_dir: Path = DEFAULT_TILE_CACHE_DIR,
    ) -> None:
        self.pds_cache_dir = pds_cache_dir
        self.tile_cache_dir = tile_cache_dir
        self._lock = threading.Lock()
        self._strips: list[_StripEntry] | None = None
        self._hi_frame_cache: OrderedDict[tuple[str, int], np.ndarray] = OrderedDict()
        self._lo_frame_cache: OrderedDict[tuple[str, int], np.ndarray] = OrderedDict()
        self._crop_cache: OrderedDict[str, np.ndarray] = OrderedDict()

    def _ensure_strips(self) -> list[_StripEntry]:
        if self._strips is not None:
            return self._strips
        with self._lock:
            if self._strips is not None:
                return self._strips
            entries: list[_StripEntry] = []
            if self.pds_cache_dir.is_dir():
                for jf in sorted(self.pds_cache_dir.glob("M*.json")):
                    try:
                        meta = json.loads(jf.read_text(encoding="utf-8"))
                    except Exception:
                        continue
                    obs_id = str(meta.get("obs_id") or jf.stem).upper()
                    for var in meta.get("variants") or []:
                        pname = str(var.get("product_name") or "").replace(".IMG", "")
                        if not pname:
                            continue
                        tif_path = self.pds_cache_dir / f"{pname}_pyr.tif"
                        if not tif_path.is_file():
                            continue
                        b = var.get("bounds_lonlat_deg")
                        poly = var.get("footprint_polygon")
                        if not (isinstance(b, list) and len(b) == 4 and isinstance(poly, list) and len(poly) >= 4):
                            continue
                        corners = _strip_corners_from_polygon(poly)
                        entries.append(
                            _StripEntry(
                                strip_id=pname,
                                obs_id=obs_id,
                                tif_path=tif_path,
                                bounds=(float(b[0]), float(b[1]), float(b[2]), float(b[3])),
                                corners_lonlat=corners,
                            )
                        )
            self._strips = entries
            return entries

    def _get_strip_frame(self, strip: _StripEntry, frame_idx: int) -> np.ndarray:
        key = (strip.strip_id, frame_idx)
        cache = self._hi_frame_cache if frame_idx <= 1 else self._lo_frame_cache
        max_items = 2 if frame_idx <= 1 else 16
        with self._lock:
            if key in cache:
                cache.move_to_end(key)
                return cache[key]
        with Image.open(strip.tif_path) as im:
            im.seek(frame_idx)
            arr = np.array(im.convert("L"), dtype=np.uint8)
        with self._lock:
            cache[key] = arr
            cache.move_to_end(key)
            while len(cache) > max_items:
                cache.popitem(last=False)
        return arr

    def _get_crop_gray(self, img_path: Path) -> np.ndarray | None:
        key = str(img_path)
        with self._lock:
            if key in self._crop_cache:
                self._crop_cache.move_to_end(key)
                return self._crop_cache[key]
        if not img_path.is_file():
            return None
        try:
            with Image.open(img_path) as im:
                arr = np.array(im.convert("L"), dtype=np.uint8)
        except Exception:
            return None
        with self._lock:
            self._crop_cache[key] = arr
            self._crop_cache.move_to_end(key)
            while len(self._crop_cache) > 32:
                self._crop_cache.popitem(last=False)
        return arr

    def render_discovery_tile(
        self,
        z: int,
        x: int,
        y: int,
        *,
        registrations: list[dict[str, Any]],
        dataset_paths: dict[str, Path],
        current_only: bool = False,
        current_dataset_id: str | None = None,
        mode: str = "composited",
    ) -> bytes:
        if z < 6 or z > 18 or x < 0 or y < 0 or x >= (2 << z) or y >= (1 << z):
            return EMPTY_TILE_PNG

        tile_box = tile_bounds_geographic(z, x, y)
        w_t, s_t, e_t, n_t = tile_box

        # Filter registrations if current_only is active
        active_regs: list[dict[str, Any]] = []
        active_obs_ids: set[str] = set()
        for reg in registrations:
            did = reg.get("dataset_id")
            if current_only and current_dataset_id and did != current_dataset_id:
                continue
            b = reg.get("bounds_lonlat_deg")
            if not (isinstance(b, list) and len(b) == 4):
                continue
            active_regs.append(reg)
            dname = str(reg.get("dataset_name") or "")
            for s in self._ensure_strips():
                if s.obs_id in dname.upper():
                    active_obs_ids.add(s.obs_id)

        strips = self._ensure_strips()
        hit_strips = [
            s
            for s in strips
            if _boxes_intersect(s.bounds, tile_box)
            and (not current_only or not active_obs_ids or s.obs_id in active_obs_ids)
        ]
        hit_crops = [
            reg
            for reg in active_regs
            if _boxes_intersect(
                (
                    float(reg["bounds_lonlat_deg"][0]),
                    float(reg["bounds_lonlat_deg"][1]),
                    float(reg["bounds_lonlat_deg"][2]),
                    float(reg["bounds_lonlat_deg"][3]),
                ),
                tile_box,
            )
        ]

        if not hit_strips and not hit_crops:
            return EMPTY_TILE_PNG

        # Check disk cache for composited tiles (all-discoveries mode)
        cache_tag = f"{mode}_{current_dataset_id if current_only else 'all'}"
        cache_path = self.tile_cache_dir / "discovery" / cache_tag / str(z) / str(x) / f"{y}.png"
        if cache_path.is_file():
            return cache_path.read_bytes()

        canvas_rgba = np.zeros((256, 256, 4), dtype=np.uint8)
        deg_per_px = (e_t - w_t) / 256.0

        # 1. Render map-projected parent LROC NAC strips
        for strip in hit_strips:
            frame_idx = strip.select_frame_for_deg_per_px(deg_per_px)
            frame = self._get_strip_frame(strip, frame_idx)
            fh, fw = frame.shape

            # Source corners in strip frame pixels -> destination (lon, lat) -> tile pixels (0..256)
            src_pts = np.float32([[0, 0], [fw, 0], [fw, fh], [0, fh]])
            dst_pts = np.float32(
                [
                    [((pt[0] - w_t) / (e_t - w_t)) * 256.0, ((n_t - pt[1]) / (n_t - s_t)) * 256.0]
                    for pt in (strip.nw, strip.ne, strip.se, strip.sw)
                ]
            )
            H = cv2.getPerspectiveTransform(src_pts, dst_pts)
            H_inv = np.linalg.inv(H)
            tile_corners = np.float32([[0, 0], [256, 0], [256, 256], [0, 256]]).reshape(-1, 1, 2)
            mapped_src = cv2.perspectiveTransform(tile_corners, H_inv).reshape(-1, 2)
            sx0 = max(0, int(math.floor(float(np.min(mapped_src[:, 0])))) - 4)
            sx1 = min(fw, int(math.ceil(float(np.max(mapped_src[:, 0])))) + 4)
            sy0 = max(0, int(math.floor(float(np.min(mapped_src[:, 1])))) - 4)
            sy1 = min(fh, int(math.ceil(float(np.max(mapped_src[:, 1])))) + 4)
            if sx1 <= sx0 or sy1 <= sy0:
                continue

            sub_frame = frame[sy0:sy1, sx0:sx1]
            sh, sw = sub_frame.shape
            shift_M = np.array([[1.0, 0.0, float(sx0)], [0.0, 1.0, float(sy0)], [0.0, 0.0, 1.0]], dtype=np.float64)
            H_sub = H @ shift_M
            warped = cv2.warpPerspective(
                sub_frame,
                H_sub,
                (256, 256),
                flags=cv2.INTER_LINEAR,
                borderMode=cv2.BORDER_CONSTANT,
                borderValue=0,
            )
            mask_src = np.full((sh, sw), 255, dtype=np.uint8)
            warped_mask = cv2.warpPerspective(
                mask_src,
                H_sub,
                (256, 256),
                flags=cv2.INTER_NEAREST,
                borderMode=cv2.BORDER_CONSTANT,
                borderValue=0,
            )
            valid = warped_mask > 0
            if np.any(valid):
                canvas_rgba[valid, 0] = warped[valid]
                canvas_rgba[valid, 1] = warped[valid]
                canvas_rgba[valid, 2] = warped[valid]
                canvas_rgba[valid, 3] = 255

        # 2. Composite analyzed crops onto their exact verified geographic bounds
        for reg in hit_crops:
            did = reg.get("dataset_id")
            img_path = dataset_paths.get(str(did))
            if not img_path:
                continue
            crop_gray = self._get_crop_gray(img_path)
            if crop_gray is None:
                continue

            cw, cs, ce, cn = [float(v) for v in reg["bounds_lonlat_deg"]]
            x0 = ((cw - w_t) / (e_t - w_t)) * 256.0
            x1 = ((ce - w_t) / (e_t - w_t)) * 256.0
            y0 = ((n_t - cn) / (n_t - s_t)) * 256.0
            y1 = ((n_t - cs) / (n_t - s_t)) * 256.0

            ix0 = max(0, int(math.floor(x0)))
            ix1 = min(256, int(math.ceil(x1)))
            iy0 = max(0, int(math.floor(y0)))
            iy1 = min(256, int(math.ceil(y1)))
            if ix1 <= ix0 or iy1 <= iy0:
                continue

            ch_px, cw_px = crop_gray.shape
            # Sample crop pixels directly at sub-pixel coordinates corresponding to tile pixels
            gx = np.linspace(ix0 + 0.5, ix1 - 0.5, ix1 - ix0, dtype=np.float32)
            gy = np.linspace(iy0 + 0.5, iy1 - 0.5, iy1 - iy0, dtype=np.float32)
            u = ((gx - x0) / max(1e-6, x1 - x0)) * cw_px
            v = ((gy - y0) / max(1e-6, y1 - y0)) * ch_px
            map_x, map_y = np.meshgrid(u, v)
            sampled = cv2.remap(
                crop_gray,
                map_x,
                map_y,
                interpolation=cv2.INTER_LINEAR,
                borderMode=cv2.BORDER_REPLICATE,
            )

            sub_alpha = np.ones_like(sampled, dtype=np.float32)
            if mode == "composited":
                # Localized tonal matching against parent strip pixels where available + soft 6% edge blend
                existing_bg = canvas_rgba[iy0:iy1, ix0:ix1, 0]
                bg_valid = canvas_rgba[iy0:iy1, ix0:ix1, 3] > 0
                if np.count_nonzero(bg_valid) > 16:
                    bg_mean = float(np.mean(existing_bg[bg_valid]))
                    fg_mean = float(np.mean(sampled[bg_valid]))
                    bg_std = max(8.0, float(np.std(existing_bg[bg_valid])))
                    fg_std = max(8.0, float(np.std(sampled[bg_valid])))
                    gain = max(0.75, min(1.35, bg_std / fg_std))
                    sampled_f = np.clip((sampled.astype(np.float32) - fg_mean) * gain + bg_mean, 0.0, 255.0)
                    sampled = sampled_f.astype(np.uint8)

                # Soft 6% edge feather into parent strip
                u_norm = np.clip(np.minimum(map_x / max(1.0, cw_px * 0.06), (cw_px - map_x) / max(1.0, cw_px * 0.06)), 0.0, 1.0)
                v_norm = np.clip(np.minimum(map_y / max(1.0, ch_px * 0.06), (ch_px - map_y) / max(1.0, ch_px * 0.06)), 0.0, 1.0)
                sub_alpha = np.minimum(u_norm, v_norm)
                sub_alpha = sub_alpha * sub_alpha * (3.0 - 2.0 * sub_alpha)
                # Keep full opacity where no parent strip underlies
                sub_alpha = np.where(bg_valid, sub_alpha, 1.0)

            for ch_i in range(3):
                bg_ch = canvas_rgba[iy0:iy1, ix0:ix1, ch_i].astype(np.float32)
                blended = bg_ch * (1.0 - sub_alpha) + sampled.astype(np.float32) * sub_alpha
                canvas_rgba[iy0:iy1, ix0:ix1, ch_i] = np.clip(blended, 0, 255).astype(np.uint8)
            canvas_rgba[iy0:iy1, ix0:ix1, 3] = 255

        buf = io.BytesIO()
        Image.fromarray(canvas_rgba, mode="RGBA").save(buf, format="PNG")
        out_bytes = buf.getvalue()
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        cache_path.write_bytes(out_bytes)
        return out_bytes
