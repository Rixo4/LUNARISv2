"""U03 + U07: Tiled, SAHI, and adaptive multi-scale instance segmentation inference.

Supports 4 comparable inference methods:
1. ``standard_yolo``: Direct single-pass inference.
2. ``overlapping_tiled_native``: Overlapping native-resolution sliding windows.
3. ``sahi``: Slicing Aided Hyper Inference via ``sahi`` Ultralytics integration.
4. ``adaptive_multiscale``: Multi-scale native inference + optional U09 refinement.

All methods transform segmentation masks/polygons back into original image pixel
coordinates, apply spatially indexed mask-aware duplicate suppression (preserving
adjacent distinct boulders), and attach native pixel / physical metre sizing (U07).
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Sequence

import cv2
import numpy as np
from shapely.geometry import Polygon, box
from shapely.strtree import STRtree

from ml.inference.measurement import measure_boulder_polygon
from ml.inference.region_refinement import refine_selected_regions, select_refinement_regions
from ml.training.experiment_runner import apply_head_max_det


@dataclass(frozen=True)
class TileWindow:
    x0: int
    y0: int
    x1: int
    y1: int

    @property
    def width(self) -> int:
        return self.x1 - self.x0

    @property
    def height(self) -> int:
        return self.y1 - self.y0


def generate_tile_windows(
    image_width: int,
    image_height: int,
    tile_size: int = 512,
    overlap_ratio: float = 0.25,
) -> list[TileWindow]:
    """Generate deterministic overlapping sliding windows covering the full image."""
    if image_width <= 0 or image_height <= 0:
        return []
    if tile_size <= 0:
        raise ValueError("tile_size must be positive")
    if not (0.0 <= overlap_ratio < 1.0):
        raise ValueError("overlap_ratio must be in [0, 1)")

    tw = min(tile_size, image_width)
    th = min(tile_size, image_height)
    step_x = max(1, int(round(tw * (1.0 - overlap_ratio))))
    step_y = max(1, int(round(th * (1.0 - overlap_ratio))))

    xs = list(range(0, max(1, image_width - tw + 1), step_x))
    if not xs or xs[-1] + tw < image_width:
        xs.append(max(0, image_width - tw))

    ys = list(range(0, max(1, image_height - th + 1), step_y))
    if not ys or ys[-1] + th < image_height:
        ys.append(max(0, image_height - th))

    windows = []
    for y0 in ys:
        for x0 in xs:
            windows.append(TileWindow(x0=x0, y0=y0, x1=min(image_width, x0 + tw), y1=min(image_height, y0 + th)))
    return windows


def _ensure_rgb(image: np.ndarray) -> np.ndarray:
    if image.ndim == 2:
        return cv2.cvtColor(image, cv2.COLOR_GRAY2RGB)
    if image.ndim == 3 and image.shape[2] == 1:
        return cv2.cvtColor(image[:, :, 0], cv2.COLOR_GRAY2RGB)
    return image


def _build_detection_record(
    *,
    bbox_xyxy: Sequence[float],
    confidence: float,
    class_id: int,
    polygon_xy: Sequence[Sequence[float]] | None,
    gsd_m_per_px: float | None = None,
    upscale_factor: float = 1.0,
    source_tile: TileWindow | None = None,
) -> dict[str, Any] | None:
    x0, y0, x1, y1 = [float(v) for v in bbox_xyxy]
    if x1 <= x0 or y1 <= y0:
        return None

    poly_list: list[list[float]] | None = None
    measurement = None
    if polygon_xy is not None and len(polygon_xy) >= 3:
        pts = np.asarray(polygon_xy, dtype=np.float64)
        poly = Polygon(pts)
        if not poly.is_valid:
            poly = poly.buffer(0)
        if poly.is_empty or poly.area <= 0:
            poly_list = None
        else:
            # Handle MultiPolygon from buffer(0) by selecting largest component
            if poly.geom_type == "MultiPolygon":
                poly = max(poly.geoms, key=lambda g: g.area)
            if hasattr(poly, "exterior"):
                coords = np.asarray(poly.exterior.coords[:-1], dtype=np.float64)
                if len(coords) >= 3:
                    poly_list = [[round(float(x), 3), round(float(y), 3)] for x, y in coords]
                    measurement = measure_boulder_polygon(
                        coords, gsd_m_per_px=gsd_m_per_px, upscale_factor=upscale_factor
                    )

    if measurement is None:
        bbox_poly = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
        measurement = measure_boulder_polygon(
            bbox_poly, gsd_m_per_px=gsd_m_per_px, upscale_factor=upscale_factor
        )

    rec: dict[str, Any] = {
        "bbox": [round(x0, 3), round(y0, 3), round(x1, 3), round(y1, 3)],
        "confidence": round(float(confidence), 6),
        "class_id": int(class_id),
        "polygon": poly_list,
        "pixel_area": measurement.pixel_area,
        "bbox_max_dim_px": measurement.bbox_max_dim_px,
        "feret_max_px": measurement.feret_max_px,
        "equivalent_diameter_px": measurement.equivalent_diameter_px,
        "gsd_m_per_px": measurement.gsd_m_per_px,
        "area_m2": measurement.area_m2,
        "feret_max_m": measurement.feret_max_m,
        "equivalent_diameter_m": measurement.equivalent_diameter_m,
        "above_provisional_5px_band": measurement.above_provisional_5px_band,
        "native_upscaled": measurement.native_upscaled,
    }
    if measurement.warning:
        rec["warning"] = measurement.warning
    if source_tile is not None:
        rec["tile_origin"] = [source_tile.x0, source_tile.y0]
    return rec


def extract_detections_from_ultralytics_result(
    result: Any,
    *,
    offset_x: float = 0.0,
    offset_y: float = 0.0,
    scale_x: float = 1.0,
    scale_y: float = 1.0,
    gsd_m_per_px: float | None = None,
    upscale_factor: float = 1.0,
    source_tile: TileWindow | None = None,
) -> list[dict[str, Any]]:
    """Extract polygons and boxes from a single Ultralytics ``Results`` object."""
    boxes = getattr(result, "boxes", None)
    if boxes is None or len(boxes) == 0:
        return []

    xyxy = boxes.xyxy.cpu().numpy()
    confs = boxes.conf.cpu().numpy()
    clss = boxes.cls.cpu().numpy()

    masks_xy = None
    masks_obj = getattr(result, "masks", None)
    if masks_obj is not None and getattr(masks_obj, "xy", None) is not None:
        masks_xy = masks_obj.xy

    detections: list[dict[str, Any]] = []
    for idx in range(len(xyxy)):
        bx0, by0, bx1, by1 = xyxy[idx]
        mapped_box = [
            float(bx0) * scale_x + offset_x,
            float(by0) * scale_y + offset_y,
            float(bx1) * scale_x + offset_x,
            float(by1) * scale_y + offset_y,
        ]
        poly_pts = None
        if masks_xy is not None and idx < len(masks_xy) and len(masks_xy[idx]) >= 3:
            pts = np.asarray(masks_xy[idx], dtype=np.float64)
            poly_pts = np.column_stack([pts[:, 0] * scale_x + offset_x, pts[:, 1] * scale_y + offset_y])

        rec = _build_detection_record(
            bbox_xyxy=mapped_box,
            confidence=float(confs[idx]),
            class_id=int(clss[idx]),
            polygon_xy=poly_pts,
            gsd_m_per_px=gsd_m_per_px,
            upscale_factor=upscale_factor,
            source_tile=source_tile,
        )
        if rec is not None:
            detections.append(rec)
    return detections


def _det_geom(det: dict[str, Any]):
    poly = det.get("polygon")
    if poly is not None and len(poly) >= 3:
        g = Polygon(poly)
        if not g.is_valid:
            g = g.buffer(0)
        if not g.is_empty and g.area > 0:
            return g
    x0, y0, x1, y1 = det["bbox"]
    return box(x0, y0, x1, y1)


def deduplicate_detections(
    detections: Sequence[dict[str, Any]],
    *,
    iou_threshold: float = 0.45,
    containment_threshold: float = 0.65,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Spatially indexed mask-aware duplicate suppression across overlapping tiles.

    Suppresses duplicate detections of the same boulder (high mask IoU or high
    containment of a partial tile-edge fragment inside a full mask) while
    preserving neighboring distinct boulders.
    """
    if not detections:
        return [], {"raw_count": 0, "kept_count": 0, "suppressed_count": 0, "duplicate_rate": 0.0}

    ordered = sorted(detections, key=lambda d: -float(d.get("confidence", 0.0)))
    geoms = [_det_geom(d) for d in ordered]
    kept_indices: list[int] = []
    kept_geoms: list[Any] = []
    suppressed = 0

    for idx, geom in enumerate(geoms):
        is_dup = False
        if kept_geoms:
            tree = STRtree(kept_geoms)
            cand_pos = tree.query(geom)
            for pos in cand_pos:
                kg = kept_geoms[int(pos)]
                if not geom.intersects(kg):
                    continue
                inter = geom.intersection(kg).area
                if inter <= 0:
                    continue
                union = geom.area + kg.area - inter
                iou = inter / union if union > 0 else 0.0
                min_area = min(geom.area, kg.area)
                containment = inter / min_area if min_area > 0 else 0.0
                if iou >= iou_threshold or containment >= containment_threshold:
                    is_dup = True
                    break
        if is_dup:
            suppressed += 1
        else:
            kept_indices.append(idx)
            kept_geoms.append(geom)

    kept = [ordered[i] for i in kept_indices]
    raw_n = len(ordered)
    stats = {
        "raw_count": raw_n,
        "kept_count": len(kept),
        "suppressed_count": suppressed,
        "duplicate_rate": round(suppressed / raw_n, 4) if raw_n > 0 else 0.0,
    }
    return kept, stats


def predict_standard_yolo(
    model: Any,
    image: np.ndarray,
    *,
    conf: float = 0.25,
    iou: float = 0.45,
    imgsz: int = 640,
    max_det: int = 1000,
    device: str = "cpu",
    gsd_m_per_px: float | None = None,
) -> dict[str, Any]:
    """Method 1: Standard direct YOLO inference on the input image."""
    rgb = _ensure_rgb(image)
    apply_head_max_det(model, max_det)
    results = model.predict(
        source=rgb,
        conf=conf,
        iou=iou,
        imgsz=imgsz,
        max_det=max_det,
        device=device,
        verbose=False,
    )
    dets = extract_detections_from_ultralytics_result(results[0], gsd_m_per_px=gsd_m_per_px) if results else []
    return {
        "method": "standard_yolo",
        "detections": dets,
        "dedup_stats": {"raw_count": len(dets), "kept_count": len(dets), "suppressed_count": 0, "duplicate_rate": 0.0},
    }


def predict_overlapping_tiled(
    model: Any,
    image: np.ndarray,
    *,
    tile_size: int = 512,
    overlap_ratio: float = 0.25,
    conf: float = 0.25,
    iou: float = 0.45,
    max_det: int = 1000,
    device: str = "cpu",
    gsd_m_per_px: float | None = None,
) -> dict[str, Any]:
    """Method 2: Native-resolution overlapping tiled inference + mask-aware dedup."""
    rgb = _ensure_rgb(image)
    h, w = rgb.shape[:2]
    windows = generate_tile_windows(w, h, tile_size=tile_size, overlap_ratio=overlap_ratio)
    apply_head_max_det(model, max_det)

    raw_dets: list[dict[str, Any]] = []
    for win in windows:
        crop = rgb[win.y0 : win.y1, win.x0 : win.x1]
        imgsz_win = max(32, int(math.ceil(max(win.width, win.height) / 32.0) * 32))
        results = model.predict(
            source=crop,
            conf=conf,
            iou=iou,
            imgsz=imgsz_win,
            max_det=max_det,
            device=device,
            verbose=False,
        )
        if results:
            raw_dets.extend(
                extract_detections_from_ultralytics_result(
                    results[0],
                    offset_x=float(win.x0),
                    offset_y=float(win.y0),
                    gsd_m_per_px=gsd_m_per_px,
                    source_tile=win,
                )
            )

    kept, stats = deduplicate_detections(raw_dets)
    return {
        "method": "overlapping_tiled_native",
        "tile_count": len(windows),
        "detections": kept,
        "dedup_stats": stats,
    }


def _sahi_object_prediction_to_record(obj_pred: Any, gsd_m_per_px: float | None) -> dict[str, Any] | None:
    bbox = obj_pred.bbox.to_xyxy()
    score = float(obj_pred.score.value)
    cat_id = int(obj_pred.category.id)
    poly_xy = None
    mask = getattr(obj_pred, "mask", None)
    if mask is not None:
        seg = getattr(mask, "segmentation", None)
        if seg and isinstance(seg, list) and len(seg[0]) >= 6:
            flat = seg[0]
            poly_xy = [[flat[i], flat[i + 1]] for i in range(0, len(flat) - 1, 2)]
        elif getattr(mask, "bool_mask", None) is not None:
            bm = mask.bool_mask.astype(np.uint8)
            contours, _ = cv2.findContours(bm, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if contours:
                largest = max(contours, key=cv2.contourArea)
                if len(largest) >= 3:
                    poly_xy = [[float(pt[0][0]), float(pt[0][1])] for pt in largest]

    return _build_detection_record(
        bbox_xyxy=bbox,
        confidence=score,
        class_id=cat_id,
        polygon_xy=poly_xy,
        gsd_m_per_px=gsd_m_per_px,
    )


def create_sahi_detection_model(
    model_path: str,
    *,
    confidence_threshold: float = 0.25,
    device: str = "cpu",
    image_size: int = 640,
) -> Any:
    """Create a SAHI AutoDetectionModel wrapping an Ultralytics segmentation model."""
    from sahi import AutoDetectionModel

    return AutoDetectionModel.from_pretrained(
        model_type="ultralytics",
        model_path=model_path,
        confidence_threshold=confidence_threshold,
        device=device,
        image_size=image_size,
    )


def predict_sahi(
    model_path: str,
    image: np.ndarray,
    *,
    tile_size: int = 512,
    overlap_ratio: float = 0.25,
    conf: float = 0.25,
    device: str = "cpu",
    gsd_m_per_px: float | None = None,
    sahi_model: Any | None = None,
) -> dict[str, Any]:
    """Method 3: SAHI sliced inference using official ``sahi`` library."""
    from sahi.predict import get_sliced_prediction

    rgb = _ensure_rgb(image)
    det_model = sahi_model or create_sahi_detection_model(
        model_path,
        confidence_threshold=conf,
        device=device,
        image_size=tile_size,
    )
    sahi_res = get_sliced_prediction(
        rgb,
        det_model,
        slice_height=tile_size,
        slice_width=tile_size,
        overlap_height_ratio=overlap_ratio,
        overlap_width_ratio=overlap_ratio,
        perform_standard_pred=True,
        postprocess_type="NMM",
        postprocess_match_metric="IOS",
        postprocess_match_threshold=0.5,
        verbose=0,
    )
    raw_dets: list[dict[str, Any]] = []
    for op in sahi_res.object_prediction_list:
        rec = _sahi_object_prediction_to_record(op, gsd_m_per_px=gsd_m_per_px)
        if rec is not None:
            raw_dets.append(rec)

    kept, stats = deduplicate_detections(raw_dets)
    return {
        "method": "sahi",
        "detections": kept,
        "dedup_stats": stats,
    }


def predict_adaptive_multiscale(
    model: Any,
    image: np.ndarray,
    *,
    tile_sizes: Sequence[int] = (512, 256),
    overlap_ratio: float = 0.25,
    conf: float = 0.25,
    iou: float = 0.45,
    max_det: int = 1000,
    device: str = "cpu",
    gsd_m_per_px: float | None = None,
    enable_u09_refinement: bool = False,
) -> dict[str, Any]:
    """Method 4: Adaptive multi-scale native tiled inference + optional U09 refinement."""
    rgb = _ensure_rgb(image)
    all_raw: list[dict[str, Any]] = []
    for ts in tile_sizes:
        pass_res = predict_overlapping_tiled(
            model,
            rgb,
            tile_size=int(ts),
            overlap_ratio=overlap_ratio,
            conf=conf,
            iou=iou,
            max_det=max_det,
            device=device,
            gsd_m_per_px=gsd_m_per_px,
        )
        all_raw.extend(pass_res["detections"])

    kept, stats = deduplicate_detections(all_raw)
    refined_rois: list[dict[str, Any]] = []
    if enable_u09_refinement:
        gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
        rois = select_refinement_regions(rgb.shape[:2], kept, image_gray=gray)
        if rois:
            def _roi_pred(crop: np.ndarray) -> list[dict[str, Any]]:
                r = predict_standard_yolo(
                    model,
                    crop,
                    conf=max(0.15, conf * 0.8),
                    iou=iou,
                    imgsz=max(320, int(math.ceil(max(crop.shape[:2]) / 32.0) * 32)),
                    max_det=max_det,
                    device=device,
                    gsd_m_per_px=gsd_m_per_px,
                )
                return r["detections"]

            refined_dets = refine_selected_regions(rgb, rois, _roi_pred)
            kept, stats = deduplicate_detections([*kept, *refined_dets])
            refined_rois = [{"roi_id": r.roi_id, "reason": r.reason, "priority_score": r.priority_score} for r in rois]

    return {
        "method": "adaptive_multiscale",
        "tile_sizes": list(tile_sizes),
        "u09_refined_rois": refined_rois,
        "detections": kept,
        "dedup_stats": stats,
    }
