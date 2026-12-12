"""Searchable multi-resolution lunar reference imagery database indexed with FAISS."""
from __future__ import annotations

import json
import math
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import cv2
import faiss
import numpy as np

REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INDEX_DIR = REPO_ROOT / "scientific_data" / "reference_index"
APOLLO17_ORTHO_PATH = REPO_ROOT / "scientific_data" / "sample_regions" / "apollo17" / "imagery" / "orthomosaic.tif"
APOLLO17_BOUNDS_LONLAT: tuple[float, float, float, float] = (
    30.7628208,
    20.1824664,
    30.7805083,
    20.1990872,
)
LUNAR_RADIUS_M = 1_737_400.0

TREK_REFERENCE_REGIONS: list[dict[str, Any]] = [
    {
        "region_id": "apollo15_hadley",
        "name": "Apollo 15 — Hadley–Apennine",
        "wmts_layer": "LRO_NAC_Mosaic_26N004E_50cmp",
        "center_lon": 3.634,
        "center_lat": 26.132,
        "zoom_levels": [12, 13],
        "source": "NASA Moon Trek / LRO LROC NAC (50 cm/px source)",
    },
    {
        "region_id": "apollo16_descartes",
        "name": "Apollo 16 — Descartes Highlands",
        "wmts_layer": "LRO_NAC_Mosaic_09S015E_50cmp",
        "center_lon": 15.500,
        "center_lat": -8.973,
        "zoom_levels": [12, 13],
        "source": "NASA Moon Trek / LRO LROC NAC (50 cm/px source)",
    },
    {
        "region_id": "apollo11_tranquility",
        "name": "Apollo 11 — Mare Tranquillitatis",
        "wmts_layer": "LRO_NAC_Apollo11_Mosaic_p",
        "center_lon": 23.473,
        "center_lat": 0.674,
        "zoom_levels": [12, 13],
        "source": "NASA Moon Trek / LRO LROC NAC",
    },
    {
        "region_id": "tycho_crater",
        "name": "Tycho Crater — Central Peak",
        "wmts_layer": "LRO_NAC_Mosaic_43S349E_50cmp",
        "center_lon": -11.36,
        "center_lat": -43.31,
        "zoom_levels": [12, 13],
        "source": "NASA Moon Trek / LRO LROC NAC (50 cm/px source)",
    },
    {
        "region_id": "aristarchus_plateau",
        "name": "Aristarchus Plateau",
        "wmts_layer": "LRO_NAC_Mosaic_25N311E_50cmp",
        "center_lon": -48.74,
        "center_lat": 24.69,
        "zoom_levels": [12, 13],
        "source": "NASA Moon Trek / LRO LROC NAC (50 cm/px source)",
    },
    {
        "region_id": "alphonsus_crater",
        "name": "Alphonsus Crater",
        "wmts_layer": "LRO_NAC_Mosaic_13S358E_50cmp",
        "center_lon": -2.30,
        "center_lat": -12.60,
        "zoom_levels": [12, 13],
        "source": "NASA Moon Trek / LRO LROC NAC (50 cm/px source)",
    },
    {
        "region_id": "aitken_crater",
        "name": "Aitken Crater",
        "wmts_layer": "LRO_NAC_Mosaic_17S173E_50cmp",
        "center_lon": 173.46,
        "center_lat": -16.78,
        "zoom_levels": [12, 13],
        "source": "NASA Moon Trek / LRO LROC NAC (50 cm/px source)",
    },
    {
        "region_id": "hortensius_domes",
        "name": "Hortensius Domes",
        "wmts_layer": "LRO_NAC_Mosaic_08N332E_50cmp",
        "center_lon": -27.77,
        "center_lat": 7.57,
        "zoom_levels": [12, 13],
        "source": "NASA Moon Trek / LRO LROC NAC (50 cm/px source)",
    },
    {
        "region_id": "gruithuisen_domes",
        "name": "Gruithuisen Domes",
        "wmts_layer": "LRO_NAC_Mosaic_36N320E_50cmp",
        "center_lon": -39.98,
        "center_lat": 36.20,
        "zoom_levels": [12, 13],
        "source": "NASA Moon Trek / LRO LROC NAC (50 cm/px source)",
    },
]


@dataclass
class ReferenceTileRecord:
    tile_id: str
    region_id: str
    region_name: str
    image_rel_path: str
    width_px: int
    height_px: int
    resolution_m_per_px: float
    orientation_deg: float
    bounds_lonlat_deg: list[float]  # [west, south, east, north]
    source: str
    zoom_level: int | None = None


def lonlat_to_wmts_tile(lon: float, lat: float, z: int) -> tuple[int, int]:
    ncols = 2 * (2**z)
    nrows = 2**z
    col = int((lon + 180.0) / 360.0 * ncols)
    row = int((90.0 - lat) / 180.0 * nrows)
    return col, row


def wmts_tile_bounds(col: int, row: int, z: int) -> tuple[float, float, float, float]:
    ncols = 2 * (2**z)
    nrows = 2**z
    w = -180.0 + col * (360.0 / ncols)
    e = w + (360.0 / ncols)
    n = 90.0 - row * (180.0 / nrows)
    s = n - (180.0 / nrows)
    return (w, s, e, n)


def approx_gsd_m_per_px(bounds: tuple[float, float, float, float], width_px: int) -> float:
    w, s, e, n = bounds
    mid_lat = math.radians((s + n) / 2.0)
    width_m = abs(e - w) * (math.pi / 180.0) * LUNAR_RADIUS_M * max(0.05, math.cos(mid_lat))
    return round(width_m / max(1, width_px), 3)


def compute_global_descriptor(gray: np.ndarray, dim: int = 128) -> np.ndarray:
    """Rotation- and contrast-tolerant radial-gradient + ring-intensity descriptor for FAISS."""
    if gray.ndim == 3:
        gray = cv2.cvtColor(gray, cv2.COLOR_BGR2GRAY)
    resized = cv2.resize(gray, (128, 128), interpolation=cv2.INTER_AREA).astype(np.float32)
    mean = float(resized.mean())
    std = float(resized.std())
    if std > 1e-5:
        normed = (resized - mean) / std
    else:
        normed = resized - mean

    # Radial ring statistics (rotation-invariant)
    yy, xx = np.mgrid[0:128, 0:128]
    rr = np.sqrt((xx - 63.5) ** 2 + (yy - 63.5) ** 2)
    rings = np.linspace(0.0, 64.0, 17)
    ring_feats: list[float] = []
    for i in range(16):
        mask = (rr >= rings[i]) & (rr < rings[i + 1])
        vals = normed[mask]
        if vals.size > 0:
            ring_feats.extend([float(vals.mean()), float(vals.std())])
        else:
            ring_feats.extend([0.0, 0.0])

    # Multi-scale gradient magnitude & Laplacian energy histograms (rotation-invariant)
    gx = cv2.Sobel(normed, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(normed, cv2.CV_32F, 0, 1, ksize=3)
    gmag = np.sqrt(gx * gx + gy * gy)
    lap = np.abs(cv2.Laplacian(normed, cv2.CV_32F, ksize=3))

    g_hist, _ = np.histogram(gmag, bins=48, range=(0.0, 6.0))
    l_hist, _ = np.histogram(lap, bins=48, range=(0.0, 8.0))

    vec = np.concatenate([
        np.asarray(ring_feats, dtype=np.float32),
        g_hist.astype(np.float32) / max(1.0, float(g_hist.sum())),
        l_hist.astype(np.float32) / max(1.0, float(l_hist.sum())),
    ])
    if vec.shape[0] != dim:
        vec = np.resize(vec, dim).astype(np.float32)
    norm = float(np.linalg.norm(vec))
    if norm > 1e-8:
        vec /= norm
    return vec.astype(np.float32)


class LunarReferenceIndex:
    """In-memory + disk-backed FAISS lunar reference tile index."""

    def __init__(self, index_dir: Path = DEFAULT_INDEX_DIR) -> None:
        self.index_dir = Path(index_dir)
        self.tiles: list[ReferenceTileRecord] = []
        self.regions: list[dict[str, Any]] = []
        self.faiss_index: faiss.IndexFlatIP | None = None
        self.descriptor_dim: int = 128

    def load(self) -> bool:
        meta_path = self.index_dir / "tiles_metadata.json"
        regions_path = self.index_dir / "regions.json"
        faiss_path = self.index_dir / "faiss_index.bin"
        if not (meta_path.exists() and regions_path.exists() and faiss_path.exists()):
            return False
        raw_tiles = json.loads(meta_path.read_text(encoding="utf-8"))
        self.tiles = [ReferenceTileRecord(**t) for t in raw_tiles]
        self.regions = json.loads(regions_path.read_text(encoding="utf-8"))
        self.faiss_index = faiss.read_index(str(faiss_path))
        self.descriptor_dim = int(self.faiss_index.d)
        return True

    def save(self, descriptors: np.ndarray) -> None:
        self.index_dir.mkdir(parents=True, exist_ok=True)
        (self.index_dir / "tiles_metadata.json").write_text(
            json.dumps([asdict(t) for t in self.tiles], indent=2),
            encoding="utf-8",
        )
        (self.index_dir / "regions.json").write_text(
            json.dumps(self.regions, indent=2),
            encoding="utf-8",
        )
        index = faiss.IndexFlatIP(self.descriptor_dim)
        if descriptors.shape[0] > 0:
            index.add(np.ascontiguousarray(descriptors, dtype=np.float32))
        faiss.write_index(index, str(self.index_dir / "faiss_index.bin"))
        self.faiss_index = index

    def search(self, query_gray: np.ndarray, top_k: int = 24) -> list[tuple[ReferenceTileRecord, float]]:
        if self.faiss_index is None or self.faiss_index.ntotal == 0:
            return []
        q_vec = compute_global_descriptor(query_gray, dim=self.descriptor_dim).reshape(1, -1)
        # Search across all indexed tiles so no single dense region (e.g. Apollo 17) crowds out others,
        # then return top_k balanced across regions (up to 3 per region + global top).
        total = int(self.faiss_index.ntotal)
        scores, idxs = self.faiss_index.search(q_vec, total)
        per_region_count: dict[str, int] = {}
        selected: list[tuple[ReferenceTileRecord, float]] = []
        seen_ids: set[str] = set()
        for score, idx in zip(scores[0], idxs[0]):
            if not (0 <= int(idx) < len(self.tiles)):
                continue
            tile = self.tiles[int(idx)]
            cnt = per_region_count.get(tile.region_id, 0)
            if cnt < 3:
                selected.append((tile, float(score)))
                seen_ids.add(tile.tile_id)
                per_region_count[tile.region_id] = cnt + 1
            if len(selected) >= top_k:
                break
        if len(selected) < top_k:
            for score, idx in zip(scores[0], idxs[0]):
                if not (0 <= int(idx) < len(self.tiles)):
                    continue
                tile = self.tiles[int(idx)]
                if tile.tile_id not in seen_ids:
                    selected.append((tile, float(score)))
                    seen_ids.add(tile.tile_id)
                if len(selected) >= top_k:
                    break
        return selected

    def get_tile_image(self, tile: ReferenceTileRecord) -> np.ndarray | None:
        path = self.index_dir / tile.image_rel_path
        if not path.exists():
            return None
        return cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)


def build_default_reference_index(
    index_dir: Path = DEFAULT_INDEX_DIR,
    fetch_remote_trek: bool = True,
) -> LunarReferenceIndex:
    """Build multi-resolution overlapping reference tile database + FAISS index."""
    idx = LunarReferenceIndex(index_dir=index_dir)
    tile_img_dir = index_dir / "tile_images"
    region_preview_dir = index_dir / "region_previews"
    tile_img_dir.mkdir(parents=True, exist_ok=True)
    region_preview_dir.mkdir(parents=True, exist_ok=True)

    descriptors: list[np.ndarray] = []

    # 1. Local Apollo 17 LROC NAC Orthomosaic (0.6 m/px, 840x840) -> overlapping tiles at 0.6 m/px & 1.2 m/px
    if APOLLO17_ORTHO_PATH.exists():
        img = cv2.imread(str(APOLLO17_ORTHO_PATH), cv2.IMREAD_GRAYSCALE)
        if img is not None:
            h, w = img.shape[:2]
            preview_rel = "region_previews/apollo17_taurus_littrow.png"
            cv2.imwrite(str(index_dir / preview_rel), img)
            west, south, east, north = APOLLO17_BOUNDS_LONLAT
            idx.regions.append({
                "region_id": "apollo17_taurus_littrow",
                "name": "Apollo 17 — Taurus–Littrow (0.6 m/px NAC)",
                "bounds_lonlat_deg": [west, south, east, north],
                "resolution_m_per_px": 0.6,
                "width_px": int(w),
                "height_px": int(h),
                "preview_rel_path": preview_rel,
                "source": "NASA LROC NAC / NAC_DTM_APOLLO17_2M_MOSAIC_60CM",
            })

            # Native 0.6 m/px overlapping tiles (320x320 stride 160 + 480x480 stride 180)
            for scale_factor, gsd, sizes in [(1.0, 0.6, [(320, 160), (480, 180)]), (0.5, 1.2, [(240, 100)])]:
                src = img if scale_factor == 1.0 else cv2.resize(
                    img, (int(w * scale_factor), int(h * scale_factor)), interpolation=cv2.INTER_AREA
                )
                sh, sw = src.shape[:2]
                for win, stride in sizes:
                    if win > sh or win > sw:
                        continue
                    ys = list(range(0, sh - win + 1, stride))
                    if ys[-1] != sh - win:
                        ys.append(sh - win)
                    xs = list(range(0, sw - win + 1, stride))
                    if xs[-1] != sw - win:
                        xs.append(sw - win)
                    for y0 in ys:
                        for x0 in xs:
                            crop = src[y0 : y0 + win, x0 : x0 + win]
                            t_w = west + (x0 / sw) * (east - west)
                            t_e = west + ((x0 + win) / sw) * (east - west)
                            t_n = north - (y0 / sh) * (north - south)
                            t_s = north - ((y0 + win) / sh) * (north - south)
                            tid = f"a17_s{int(gsd*10)}_w{win}_x{x0}_y{y0}"
                            rel = f"tile_images/{tid}.png"
                            cv2.imwrite(str(index_dir / rel), crop)
                            descriptors.append(compute_global_descriptor(crop, dim=idx.descriptor_dim))
                            idx.tiles.append(
                                ReferenceTileRecord(
                                    tile_id=tid,
                                    region_id="apollo17_taurus_littrow",
                                    region_name="Apollo 17 — Taurus–Littrow",
                                    image_rel_path=rel,
                                    width_px=win,
                                    height_px=win,
                                    resolution_m_per_px=gsd,
                                    orientation_deg=0.0,
                                    bounds_lonlat_deg=[t_w, t_s, t_e, t_n],
                                    source="NASA LROC NAC (Local Apollo 17)",
                                )
                            )

    # 2. Bounded Apollo 11, 15, 16 & Tycho NASA Moon Trek LROC NAC reference tiles (z=12 & z=13)
    if fetch_remote_trek:
        for reg in TREK_REFERENCE_REGIONS:
            reg_id = reg["region_id"]
            layer = reg["wmts_layer"]
            z12_col, z12_row = lonlat_to_wmts_tile(reg["center_lon"], reg["center_lat"], 12)
            # Fetch 2x2 grid at z=12 around site center for region preview + overlapping tiles
            grid_imgs: list[list[np.ndarray | None]] = [[None, None], [None, None]]
            z12_bounds_list: list[tuple[float, float, float, float]] = []
            for dy in (0, 1):
                for dx in (0, 1):
                    c = z12_col - 1 + dx if dx == 0 and (reg["center_lon"] < wmts_tile_bounds(z12_col, z12_row, 12)[0] + 0.01) else z12_col + dx
                    r = z12_row + dy
                    # Keep deterministic 2x2 centered around (z12_col, z12_row)
                    c = z12_col + dx - 0
                    url = f"https://trek.nasa.gov/tiles/Moon/EQ/{layer}/1.0.0/default/default028mm/12/{r}/{c}.png"
                    try:
                        req = urllib.request.Request(url, headers={"User-Agent": "LUNARIS/3.1"})
                        with urllib.request.urlopen(req, timeout=8) as resp:
                            arr = np.frombuffer(resp.read(), dtype=np.uint8)
                        tile_gray = cv2.imdecode(arr, cv2.IMREAD_GRAYSCALE)
                        if tile_gray is not None:
                            grid_imgs[dy][dx] = tile_gray
                            b = wmts_tile_bounds(c, r, 12)
                            z12_bounds_list.append(b)
                            tid = f"{reg_id}_z12_{r}_{c}"
                            rel = f"tile_images/{tid}.png"
                            cv2.imwrite(str(index_dir / rel), tile_gray)
                            descriptors.append(compute_global_descriptor(tile_gray, dim=idx.descriptor_dim))
                            idx.tiles.append(
                                ReferenceTileRecord(
                                    tile_id=tid,
                                    region_id=reg_id,
                                    region_name=reg["name"],
                                    image_rel_path=rel,
                                    width_px=int(tile_gray.shape[1]),
                                    height_px=int(tile_gray.shape[0]),
                                    resolution_m_per_px=approx_gsd_m_per_px(b, tile_gray.shape[1]),
                                    orientation_deg=0.0,
                                    bounds_lonlat_deg=list(b),
                                    source=reg["source"],
                                    zoom_level=12,
                                )
                            )
                    except Exception:
                        pass

            # Stitch 2x2 preview if all 4 tiles loaded
            if all(grid_imgs[y][x] is not None for y in (0, 1) for x in (0, 1)):
                top = np.hstack([grid_imgs[0][0], grid_imgs[0][1]])
                bot = np.hstack([grid_imgs[1][0], grid_imgs[1][1]])
                stitched = np.vstack([top, bot])
                b_nw = wmts_tile_bounds(z12_col, z12_row, 12)
                b_se = wmts_tile_bounds(z12_col + 1, z12_row + 1, 12)
                reg_bounds = [b_nw[0], b_se[1], b_se[2], b_nw[3]]
                preview_rel = f"region_previews/{reg_id}.png"
                cv2.imwrite(str(index_dir / preview_rel), stitched)
                idx.regions.append({
                    "region_id": reg_id,
                    "name": reg["name"],
                    "bounds_lonlat_deg": reg_bounds,
                    "resolution_m_per_px": approx_gsd_m_per_px(tuple(reg_bounds), stitched.shape[1]),  # type: ignore[arg-type]
                    "width_px": int(stitched.shape[1]),
                    "height_px": int(stitched.shape[0]),
                    "preview_rel_path": preview_rel,
                    "source": reg["source"],
                })

                # Also add overlapping 256x256 tiles at center of stitched 512x512
                for y0, x0 in [(128, 0), (128, 128), (128, 256), (0, 128), (256, 128)]:
                    crop = stitched[y0 : y0 + 256, x0 : x0 + 256]
                    tw = reg_bounds[0] + (x0 / 512.0) * (reg_bounds[2] - reg_bounds[0])
                    te = reg_bounds[0] + ((x0 + 256) / 512.0) * (reg_bounds[2] - reg_bounds[0])
                    tn = reg_bounds[3] - (y0 / 512.0) * (reg_bounds[3] - reg_bounds[1])
                    ts = reg_bounds[3] - ((y0 + 256) / 512.0) * (reg_bounds[3] - reg_bounds[1])
                    tid = f"{reg_id}_z12_ov_{x0}_{y0}"
                    rel = f"tile_images/{tid}.png"
                    cv2.imwrite(str(index_dir / rel), crop)
                    descriptors.append(compute_global_descriptor(crop, dim=idx.descriptor_dim))
                    idx.tiles.append(
                        ReferenceTileRecord(
                            tile_id=tid,
                            region_id=reg_id,
                            region_name=reg["name"],
                            image_rel_path=rel,
                            width_px=256,
                            height_px=256,
                            resolution_m_per_px=approx_gsd_m_per_px((tw, ts, te, tn), 256),
                            orientation_deg=0.0,
                            bounds_lonlat_deg=[tw, ts, te, tn],
                            source=reg["source"],
                            zoom_level=12,
                        )
                    )

            # Fetch 2x2 at z=13 (~2.6 m/px) around site center
            z13_col, z13_row = lonlat_to_wmts_tile(reg["center_lon"], reg["center_lat"], 13)
            for dy in (0, 1):
                for dx in (0, 1):
                    c = z13_col + dx
                    r = z13_row + dy
                    url = f"https://trek.nasa.gov/tiles/Moon/EQ/{layer}/1.0.0/default/default028mm/13/{r}/{c}.png"
                    try:
                        req = urllib.request.Request(url, headers={"User-Agent": "LUNARIS/3.1"})
                        with urllib.request.urlopen(req, timeout=8) as resp:
                            arr = np.frombuffer(resp.read(), dtype=np.uint8)
                        tile_gray = cv2.imdecode(arr, cv2.IMREAD_GRAYSCALE)
                        if tile_gray is not None:
                            b = wmts_tile_bounds(c, r, 13)
                            tid = f"{reg_id}_z13_{r}_{c}"
                            rel = f"tile_images/{tid}.png"
                            cv2.imwrite(str(index_dir / rel), tile_gray)
                            descriptors.append(compute_global_descriptor(tile_gray, dim=idx.descriptor_dim))
                            idx.tiles.append(
                                ReferenceTileRecord(
                                    tile_id=tid,
                                    region_id=reg_id,
                                    region_name=reg["name"],
                                    image_rel_path=rel,
                                    width_px=int(tile_gray.shape[1]),
                                    height_px=int(tile_gray.shape[0]),
                                    resolution_m_per_px=approx_gsd_m_per_px(b, tile_gray.shape[1]),
                                    orientation_deg=0.0,
                                    bounds_lonlat_deg=list(b),
                                    source=reg["source"],
                                    zoom_level=13,
                                )
                            )
                    except Exception:
                        pass

    desc_mat = np.vstack(descriptors).astype(np.float32) if descriptors else np.zeros((0, idx.descriptor_dim), dtype=np.float32)
    idx.save(desc_mat)
    return idx
