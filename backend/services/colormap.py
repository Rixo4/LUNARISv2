"""Scientific Color Mapping & Legends for Stage 04D (LUNARIS STREAM, Task 12).

Strictly separates rendered RGBA styling from underlying scientific numeric rasters.
NoData ALWAYS maps to RGBA `(0, 0, 0, 0)` transparent; UNKNOWN NEVER resembles green LOW_MAPPED_HAZARD.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any

import numpy as np

# Categorical color definitions (R, G, B, A)
HAZARD_COLORS_RGBA: dict[int, tuple[int, int, int, int]] = {
    0: (34, 197, 94, 230),    # LOW_MAPPED_HAZARD — Green (#22C55E)
    1: (245, 158, 11, 230),   # CAUTION — Amber (#F59E0B)
    2: (239, 68, 68, 235),    # HIGH_MAPPED_HAZARD — Red (#EF4444)
    3: (148, 163, 184, 215),  # UNKNOWN — Neutral Grey (#94A3B8) (never green)
}

DISCRETE_PALETTES: dict[str, dict[int, tuple[str, str, tuple[int, int, int, int]]]] = {
    "hazard_classification": {
        0: ("LOW_MAPPED_HAZARD", "#22C55E", HAZARD_COLORS_RGBA[0]),
        1: ("CAUTION", "#F59E0B", HAZARD_COLORS_RGBA[1]),
        2: ("HIGH_MAPPED_HAZARD", "#EF4444", HAZARD_COLORS_RGBA[2]),
        3: ("UNKNOWN", "#94A3B8", HAZARD_COLORS_RGBA[3]),
    },
    "observation_coverage": {
        0: ("OUTSIDE_OBSERVED_AREA", "#000000", (0, 0, 0, 0)),
        1: ("OBSERVED_VALID_COVERAGE", "#38BDF8", (56, 189, 248, 180)),
    },
    "obstacle_occupancy": {
        0: ("NO_MAPPED_OBSTACLE", "#000000", (0, 0, 0, 0)),
        1: ("MAPPED_BOULDER_OCCUPANCY", "#F97316", (249, 115, 22, 225)),
    },
    "visibility_proxy": {
        0: ("OUTSIDE_COVERAGE", "#000000", (0, 0, 0, 0)),
        1: ("CLEARLY_OBSERVABLE_PROXY", "#38BDF8", (56, 189, 248, 150)),
        2: ("LOW_CONTRAST_AMBIGUOUS", "#EAB308", (234, 179, 8, 200)),
        3: ("CANDIDATE_DARK_SHADOW_PROXY", "#475569", (71, 85, 105, 225)),
    },
    "detectability_status": {
        0: ("DETECTABILITY_UNSUPPORTED", "#64748B", (100, 116, 139, 215)),
        1: ("EMPIRICAL_RECALL_BELOW_TARGET", "#F59E0B", (245, 158, 11, 220)),
        2: ("DETECTABILITY_SUPPORTED", "#22C55E", (34, 197, 94, 215)),
    },
    "mission_compatibility": {
        0: ("UNSUPPORTED", "#EF4444", (239, 68, 68, 225)),
        1: ("INSUFFICIENT_EVIDENCE", "#94A3B8", (148, 163, 184, 215)),
        2: ("LIMITED", "#F59E0B", (245, 158, 11, 225)),
        3: ("SUPPORTED", "#22C55E", (34, 197, 94, 225)),
    },
}

# Precomputed RGB ramp control points (t in [0, 1]) for dependency-free crisp rendering
CONTINUOUS_RAMPS: dict[str, list[tuple[float, int, int, int]]] = {
    "viridis": [
        (0.0, 68, 1, 84),
        (0.25, 59, 82, 139),
        (0.50, 33, 145, 140),
        (0.75, 94, 201, 98),
        (1.0, 253, 231, 37),
    ],
    "inferno": [
        (0.0, 0, 0, 4),
        (0.25, 87, 16, 110),
        (0.50, 188, 55, 84),
        (0.75, 249, 142, 9),
        (1.0, 252, 255, 164),
    ],
    "terrain": [
        (0.0, 38, 64, 139),
        (0.35, 76, 153, 0),
        (0.65, 210, 180, 100),
        (0.85, 140, 110, 90),
        (1.0, 245, 245, 245),
    ],
    "clearance_cool": [
        (0.0, 239, 68, 68),
        (0.30, 245, 158, 11),
        (0.65, 56, 189, 248),
        (1.0, 16, 185, 129),
    ],
    "grayscale": [
        (0.0, 0, 0, 0),
        (1.0, 255, 255, 255),
    ],
}


def compute_style_hash(style_params: dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(style_params, sort_keys=True).encode("utf-8")).hexdigest()[:12]


def build_layer_legend(
    layer_id: str,
    *,
    kind: str,
    units: str,
    palette: str = "viridis",
    vmin: float | None = None,
    vmax: float | None = None,
    highlight_min: float | None = None,
    highlight_max: float | None = None,
) -> dict[str, Any]:
    """Return structured UI legend descriptor cleanly separated from raw raster storage."""
    if layer_id in DISCRETE_PALETTES:
        items = [
            {"code": code, "label": label, "color_hex": hex_col, "rgba": list(rgba)}
            for code, (label, hex_col, rgba) in DISCRETE_PALETTES[layer_id].items()
        ]
        return {
            "kind": "categorical",
            "units": units,
            "nodata_rendering": "transparent_alpha_0",
            "classes": items,
        }
    if kind == "bitmask":
        return {
            "kind": "bitmask",
            "units": "bitflags",
            "nodata_rendering": "transparent_alpha_0",
            "note": "Any non-zero reason bit highlights active UNKNOWN safeguard reasons; nearest-neighbor only.",
        }
    stops = CONTINUOUS_RAMPS.get(palette, CONTINUOUS_RAMPS["viridis"])
    return {
        "kind": "continuous",
        "palette": palette,
        "units": units,
        "vmin": vmin,
        "vmax": vmax,
        "highlight_range": [highlight_min, highlight_max] if (highlight_min is not None or highlight_max is not None) else None,
        "nodata_rendering": "transparent_alpha_0",
        "stops": [
            {"fraction": t, "hex": f"#{r:02X}{g:02X}{b:02X}", "rgb": [r, g, b]}
            for t, r, g, b in stops
        ],
    }


def colorize_scientific_array(
    arr: np.ndarray,
    *,
    layer_id: str,
    kind: str,
    valid_mask: np.ndarray | None = None,
    nodata_value: float | int | None = None,
    palette: str = "viridis",
    vmin: float | None = None,
    vmax: float | None = None,
    opacity: float = 0.88,
    highlight_min: float | None = None,
    highlight_max: float | None = None,
) -> np.ndarray:
    """Render `(H, W)` or `(C, H, W)` numeric raster into `(H, W, 4)` RGBA uint8 cleanly."""
    alpha_scale = max(0, min(255, int(round(float(opacity) * 255))))

    if arr.ndim == 3:
        # Multi-band imagery (e.g., orthomosaic)
        if arr.shape[0] >= 3:
            rgb = np.transpose(arr[:3], (1, 2, 0))
        else:
            band = arr[0]
            rgb = np.stack([band, band, band], axis=-1)
        if rgb.dtype != np.uint8:
            fin = np.isfinite(rgb)
            if np.any(fin):
                lo = float(np.nanpercentile(rgb[fin], 1)) if vmin is None else float(vmin)
                hi = float(np.nanpercentile(rgb[fin], 99)) if vmax is None else float(vmax)
                scale = max(1e-6, hi - lo)
                rgb = np.clip((rgb.astype(np.float32) - lo) / scale * 255.0, 0, 255).astype(np.uint8)
            else:
                rgb = np.zeros((*arr.shape[1:], 3), dtype=np.uint8)
        h, w = rgb.shape[:2]
        rgba = np.zeros((h, w, 4), dtype=np.uint8)
        rgba[..., :3] = rgb
        mask = np.ones((h, w), dtype=bool) if valid_mask is None else np.asarray(valid_mask, dtype=bool)
        if nodata_value is not None and arr.ndim == 3:
            mask = mask & (arr[0] != nodata_value)
        rgba[..., 3] = np.where(mask, alpha_scale, 0).astype(np.uint8)
        return rgba

    h, w = arr.shape
    mask = np.isfinite(arr) if np.issubdtype(arr.dtype, np.floating) else np.ones((h, w), dtype=bool)
    if valid_mask is not None:
        mask = mask & np.asarray(valid_mask, dtype=bool)
    if nodata_value is not None:
        if np.issubdtype(arr.dtype, np.floating) and np.isnan(float(nodata_value)):
            mask = mask & ~np.isnan(arr)
        else:
            mask = mask & (arr != nodata_value)

    rgba = np.zeros((h, w, 4), dtype=np.uint8)

    if layer_id in DISCRETE_PALETTES:
        pal = DISCRETE_PALETTES[layer_id]
        vals = np.asarray(arr)
        for code, (_lbl, _hex, col_rgba) in pal.items():
            hit = mask & (vals == code)
            if np.any(hit):
                rgba[hit] = [col_rgba[0], col_rgba[1], col_rgba[2], min(col_rgba[3], alpha_scale) if col_rgba[3] > 0 else 0]
        return rgba

    if kind == "bitmask":
        vals = np.asarray(arr, dtype=np.int64)
        nonzero = mask & (vals > 0)
        rgba[nonzero] = [168, 85, 247, min(220, alpha_scale)]  # Distinct purple bitmask highlight
        return rgba

    # Continuous ramp
    farr = arr.astype(np.float64)
    if not np.any(mask):
        return rgba
    lo = float(np.nanmin(farr[mask])) if vmin is None else float(vmin)
    hi = float(np.nanmax(farr[mask])) if vmax is None else float(vmax)
    if hi <= lo:
        hi = lo + 1.0
    norm = np.clip((farr - lo) / (hi - lo), 0.0, 1.0)

    stops = CONTINUOUS_RAMPS.get(palette, CONTINUOUS_RAMPS["viridis"])
    xp = np.array([s[0] for s in stops], dtype=np.float64)
    r_ch = np.interp(norm, xp, [s[1] for s in stops])
    g_ch = np.interp(norm, xp, [s[2] for s in stops])
    b_ch = np.interp(norm, xp, [s[3] for s in stops])

    rgba[mask, 0] = np.clip(r_ch[mask], 0, 255).astype(np.uint8)
    rgba[mask, 1] = np.clip(g_ch[mask], 0, 255).astype(np.uint8)
    rgba[mask, 2] = np.clip(b_ch[mask], 0, 255).astype(np.uint8)
    rgba[mask, 3] = alpha_scale

    if highlight_min is not None or highlight_max is not None:
        hl_lo = -np.inf if highlight_min is None else float(highlight_min)
        hl_hi = np.inf if highlight_max is None else float(highlight_max)
        in_range = mask & (farr >= hl_lo) & (farr <= hl_hi)
        rgba[in_range] = [250, 204, 21, min(245, alpha_scale)]
    return rgba
