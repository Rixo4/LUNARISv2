"""Environment-bridged `.venv-geo` <-> `.venv-ml` worker and client for `rasterio`/`pyproj`.

Because `.venv-geo` carries `rasterio` + `pyproj` while `.venv-ml` carries `torch` +
`ultralytics` + `shapely` + `scipy` + `cv2`, this module provides a clean versioned
JSON/NPZ bridge:
- If `rasterio` and `pyproj` are importable in the current process, actions run directly
  in-process.
- Otherwise, actions invoke `C:\\FILES\\LUNARIS\\.venv-geo\\Scripts\\python.exe -m
  science.geospatial.geo_bridge` cleanly over stdin/stdout JSON using `GeoBridgeRequest`
  and `GeoBridgeResponse`.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

from science.schemas.contracts import (
    STAGE03_SCHEMA_VERSION,
    GeoBridgeRequest,
    GeoBridgeResponse,
)


def _has_geo_libs() -> bool:
    return (
        importlib.util.find_spec("rasterio") is not None
        and importlib.util.find_spec("pyproj") is not None
    )


def discover_geo_python(repo_root: str | Path | None = None) -> Path | None:
    """Locate `.venv-geo` Python executable when current process lacks `rasterio`."""
    env_override = os.environ.get("LUNARIS_GEO_PYTHON")
    if env_override and Path(env_override).exists():
        return Path(env_override)
    candidates: list[Path] = []
    if repo_root is not None:
        root = Path(repo_root)
    else:
        root = Path(__file__).resolve().parents[2]
    candidates.extend([
        root / ".venv-geo" / "Scripts" / "python.exe",
        root / ".venv-geo" / "bin" / "python",
    ])
    for cand in candidates:
        if cand.exists():
            return cand
    return None


def _execute_geo_action_inprocess(action: str, payload: dict[str, Any]) -> dict[str, Any]:
    """Run authoritative `rasterio` / `pyproj` actions directly inside `.venv-geo`."""
    import pyproj
    import rasterio
    from rasterio.warp import Resampling, reproject

    if action == "env_info":
        return {
            "rasterio": rasterio.__version__,
            "pyproj": pyproj.__version__,
            "numpy": np.__version__,
        }

    if action == "inspect_geotiff":
        path = Path(payload["path"])
        include_array_npz = bool(payload.get("include_array_npz", False))
        npz_path = payload.get("array_npz_path")
        raw_bytes = path.read_bytes()
        sha256 = hashlib.sha256(raw_bytes).hexdigest()
        with rasterio.open(path) as src:
            arr = src.read()
            nodata = src.nodata
            if nodata is not None:
                valid_mask = ~np.isnan(arr) if np.isnan(nodata) else (arr != nodata)
            else:
                valid_mask = np.ones_like(arr, dtype=bool)
            if np.issubdtype(arr.dtype, np.floating):
                valid_mask = valid_mask & np.isfinite(arr)
                nan_count = int(np.isnan(arr).sum())
                inf_count = int(np.isinf(arr).sum())
            else:
                nan_count = 0
                inf_count = 0
            valid_vals = arr[valid_mask]
            crs_wkt = src.crs.to_wkt() if src.crs else None
            proj4 = src.crs.to_proj4() if src.crs else None
            if include_array_npz:
                if not npz_path:
                    fd, npz_path = tempfile.mkstemp(prefix="lunaris_geo_", suffix=".npz")
                    os.close(fd)
                np.savez(npz_path, array=arr, valid_mask=valid_mask.astype(np.uint8))
            return {
                "path": str(path),
                "sha256": sha256,
                "file_size_bytes": len(raw_bytes),
                "driver": src.driver,
                "width": int(src.width),
                "height": int(src.height),
                "count": int(src.count),
                "dtypes": list(src.dtypes),
                "res": [float(src.res[0]), float(src.res[1])],
                "transform": [float(v) for v in list(src.transform)[:6]],
                "bounds": [float(v) for v in src.bounds],
                "nodata": None if nodata is None else (float(nodata) if not np.isnan(nodata) else "NaN"),
                "valid_pixel_count": int(valid_mask.sum()),
                "total_element_count": int(arr.size),
                "valid_fraction": float(valid_mask.sum() / arr.size) if arr.size > 0 else 0.0,
                "nan_count": nan_count,
                "inf_count": inf_count,
                "min_val": float(valid_vals.min()) if valid_vals.size else None,
                "max_val": float(valid_vals.max()) if valid_vals.size else None,
                "mean_val": float(valid_vals.mean()) if valid_vals.size else None,
                "std_val": float(valid_vals.std()) if valid_vals.size else None,
                "tags": {str(k): str(v) for k, v in src.tags().items()},
                "crs_wkt": crs_wkt,
                "proj4": proj4,
                "array_npz_path": str(npz_path) if include_array_npz else None,
            }

    if action == "pyproj_transform_points":
        src_crs = pyproj.CRS.from_user_input(payload["src_crs"])
        dst_crs = pyproj.CRS.from_user_input(payload["dst_crs"])
        tr = pyproj.Transformer.from_crs(src_crs, dst_crs, always_xy=True)
        pts = payload["points"]
        xs = [float(p[0]) for p in pts]
        ys = [float(p[1]) for p in pts]
        ox, oy = tr.transform(xs, ys)
        return {"points": [[float(x), float(y)] for x, y in zip(ox, oy)]}

    if action == "reproject_geotiff_to_npz":
        src_path = Path(payload["src_path"])
        dst_transform_list = payload["dst_transform"]
        dst_crs_wkt = payload["dst_crs_wkt"]
        dst_width = int(payload["dst_width"])
        dst_height = int(payload["dst_height"])
        mode = str(payload.get("resampling", "bilinear"))
        resampling_map = {
            "nearest": Resampling.nearest,
            "bilinear": Resampling.bilinear,
            "cubic": Resampling.cubic,
        }
        if mode not in resampling_map:
            raise ValueError(f"Unsupported resampling mode: {mode}")
        from affine import Affine
        dst_transform = Affine(*dst_transform_list[:6])
        dst_crs = rasterio.crs.CRS.from_wkt(dst_crs_wkt)
        with rasterio.open(src_path) as src:
            dst_dtype = np.float32 if np.issubdtype(np.dtype(src.dtypes[0]), np.floating) else np.dtype(src.dtypes[0])
            dst_arr = np.zeros((src.count, dst_height, dst_width), dtype=dst_dtype)
            reproject(
                source=rasterio.band(src, list(range(1, src.count + 1))),
                destination=dst_arr,
                src_transform=src.transform,
                src_crs=src.crs,
                src_nodata=src.nodata,
                dst_transform=dst_transform,
                dst_crs=dst_crs,
                dst_nodata=src.nodata,
                resampling=resampling_map[mode],
            )
            fd, out_npz = tempfile.mkstemp(prefix="lunaris_warp_", suffix=".npz")
            os.close(fd)
            np.savez(out_npz, array=dst_arr)
            return {
                "array_npz_path": out_npz,
                "nodata": None if src.nodata is None else float(src.nodata),
                "count": int(src.count),
            }

    if action == "write_geotiff":
        from affine import Affine

        out_path = Path(payload["out_path"])
        out_path.parent.mkdir(parents=True, exist_ok=True)
        npz_path = Path(payload["array_npz_path"])
        with np.load(npz_path) as npz:
            arr = npz["array"].copy()
        if arr.ndim == 2:
            arr = arr[np.newaxis, :, :]
        count, height, width = arr.shape
        transform = Affine(*payload["transform"][:6])
        crs = rasterio.crs.CRS.from_wkt(payload["crs_wkt"]) if payload.get("crs_wkt") else None
        nodata = payload.get("nodata")
        tags = {str(k): str(v) for k, v in (payload.get("tags") or {}).items()}
        with rasterio.open(
            out_path,
            "w",
            driver="GTiff",
            height=height,
            width=width,
            count=count,
            dtype=str(arr.dtype),
            crs=crs,
            transform=transform,
            nodata=nodata,
            compress="LZW",
        ) as dst:
            dst.write(arr)
            dst.update_tags(AREA_OR_POINT="Area", **tags)
        raw_bytes = out_path.read_bytes()
        return {
            "out_path": str(out_path),
            "sha256": hashlib.sha256(raw_bytes).hexdigest(),
            "file_size_bytes": len(raw_bytes),
        }

    if action == "convert_to_cog":
        from affine import Affine

        src_path = payload.get("src_path")
        npz_path = payload.get("array_npz_path")
        out_path = Path(payload["out_path"])
        out_path.parent.mkdir(parents=True, exist_ok=True)
        layer_kind = str(payload.get("layer_kind", "continuous"))  # continuous | categorical | bitmask
        overview_resampling = "nearest" if layer_kind in ("categorical", "bitmask") else "average"
        blocksize = int(payload.get("blocksize", 256))

        if src_path:
            with rasterio.open(src_path) as src:
                arr = src.read()
                crs = src.crs
                transform = src.transform
                nodata = payload.get("nodata", src.nodata)
                dtype_str = str(src.dtypes[0])
                tags = dict(src.tags())
        elif npz_path:
            with np.load(npz_path) as npz:
                arr = npz["array"].copy()
            if arr.ndim == 2:
                arr = arr[np.newaxis, :, :]
            crs = rasterio.crs.CRS.from_user_input(payload["crs_wkt"]) if payload.get("crs_wkt") else None
            transform = Affine(*payload["transform"][:6])
            nodata = payload.get("nodata")
            dtype_str = str(arr.dtype)
            tags = {str(k): str(v) for k, v in (payload.get("tags") or {}).items()}
        else:
            raise ValueError("convert_to_cog requires src_path or array_npz_path.")

        if np.dtype(dtype_str) == np.bool_:
            arr = arr.astype(np.uint8)
            dtype_str = "uint8"

        count, height, width = arr.shape
        cog_kwargs: dict[str, Any] = {
            "driver": "COG",
            "height": height,
            "width": width,
            "count": count,
            "dtype": dtype_str,
            "transform": transform,
            "compress": "DEFLATE",
            "blocksize": blocksize,
            "overview_resampling": overview_resampling,
        }
        if crs is not None:
            cog_kwargs["crs"] = crs
        if nodata is not None:
            cog_kwargs["nodata"] = nodata

        with rasterio.open(out_path, "w", **cog_kwargs) as dst:
            dst.write(arr)
            dst.update_tags(
                AREA_OR_POINT="Area",
                LUNARIS_DERIVED_COG="true",
                LUNARIS_OVERVIEW_RESAMPLING=overview_resampling,
                **tags,
            )

        with rasterio.open(out_path) as chk:
            cog_arr = chk.read()
            max_abs_diff = 0.0
            exact_equal = bool(np.array_equal(arr, cog_arr))
            if not exact_equal and np.issubdtype(arr.dtype, np.floating):
                both_fin = np.isfinite(arr) & np.isfinite(cog_arr)
                if np.any(both_fin):
                    max_abs_diff = float(np.max(np.abs(arr[both_fin].astype(np.float64) - cog_arr[both_fin].astype(np.float64))))
                exact_equal = max_abs_diff < 1e-6 and bool(np.array_equal(np.isnan(arr), np.isnan(cog_arr)))
            raw_bytes = out_path.read_bytes()
            return {
                "out_path": str(out_path),
                "sha256": hashlib.sha256(raw_bytes).hexdigest(),
                "file_size_bytes": len(raw_bytes),
                "width": int(chk.width),
                "height": int(chk.height),
                "count": int(chk.count),
                "dtype": str(chk.dtypes[0]),
                "nodata": None if chk.nodata is None else float(chk.nodata),
                "is_tiled": bool(chk.is_tiled),
                "block_shapes": [list(b) for b in chk.block_shapes],
                "overviews": [int(x) for x in chk.overviews(1)],
                "compression": str(chk.compression.value if chk.compression else None),
                "image_structure": dict(chk.tags(ns="IMAGE_STRUCTURE")),
                "overview_resampling": overview_resampling,
                "layer_kind": layer_kind,
                "exact_numeric_match": exact_equal,
                "max_abs_diff": max_abs_diff,
                "crs_preserved": bool((chk.crs is None and crs is None) or (chk.crs == crs)),
            }

    raise ValueError(f"Unknown geo_bridge action: {action}")


def call_geo_bridge(
    action: str,
    payload: dict[str, Any],
    *,
    repo_root: str | Path | None = None,
) -> GeoBridgeResponse:
    """Execute a geospatial worker action in-process (if `.venv-geo`) or via `.venv-geo` subprocess."""
    if _has_geo_libs():
        try:
            import pyproj
            import rasterio
            res = _execute_geo_action_inprocess(action, payload)
            return GeoBridgeResponse(
                ok=True,
                action=action,
                result=res,
                geo_env={"rasterio": rasterio.__version__, "pyproj": pyproj.__version__, "mode": "inprocess"},
            )
        except Exception as exc:
            return GeoBridgeResponse(ok=False, action=action, error=f"{type(exc).__name__}: {exc}")

    geo_python = discover_geo_python(repo_root=repo_root)
    if geo_python is None:
        return GeoBridgeResponse(
            ok=False,
            action=action,
            error="Neither current interpreter nor .venv-geo contains rasterio/pyproj.",
        )

    req = GeoBridgeRequest(action=action, payload=payload)
    root = Path(repo_root) if repo_root is not None else Path(__file__).resolve().parents[2]
    proc = subprocess.run(
        [str(geo_python), "-m", "science.geospatial.geo_bridge"],
        input=json.dumps(req.to_dict()),
        capture_output=True,
        text=True,
        cwd=str(root),
        timeout=60,
        check=False,
    )
    if proc.returncode != 0 and not proc.stdout.strip():
        return GeoBridgeResponse(
            ok=False,
            action=action,
            error=f"geo_bridge subprocess failed (rc={proc.returncode}): {proc.stderr.strip()}",
        )
    try:
        resp_data = json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        return GeoBridgeResponse(
            ok=False,
            action=action,
            error=f"Invalid JSON from geo_bridge: {exc} | stderr={proc.stderr.strip()}",
        )
    return GeoBridgeResponse.from_dict(resp_data)


def main() -> int:
    raw = sys.stdin.read()
    try:
        req = json.loads(raw)
        action = str(req.get("action", ""))
        payload = dict(req.get("payload") or {})
        result = _execute_geo_action_inprocess(action, payload)
        import pyproj
        import rasterio
        resp = {
            "ok": True,
            "action": action,
            "schema_version": STAGE03_SCHEMA_VERSION,
            "result": result,
            "error": None,
            "geo_env": {"rasterio": rasterio.__version__, "pyproj": pyproj.__version__, "mode": "subprocess"},
        }
        sys.stdout.write(json.dumps(resp))
        return 0
    except Exception as exc:
        resp = {
            "ok": False,
            "action": "",
            "schema_version": STAGE03_SCHEMA_VERSION,
            "result": {},
            "error": f"{type(exc).__name__}: {exc}",
            "geo_env": {},
        }
        sys.stdout.write(json.dumps(resp))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
