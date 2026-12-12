"""Scientific evaluation metrics: size-stratified recall, U07 physical sizing, calibration.

Implements docs/TECHNICAL_LOCK.md section 3 & U07:
- Precision, recall, F1, IoU matching using polygons (with bbox fallback).
- Recall stratified by native pixel size (<=5 px, 5-10 px, 10-20 px, >20 px).
- Recall stratified by physical diameter in metres (<1 m, 1-2 m, 2-4 m, >4 m)
  when GSD metadata is present (graceful warning when GSD is missing).
- Diameter MAE and signed bias (pred - gt).
- Expected Calibration Error (ECE) on matched predictions.
"""
from __future__ import annotations

import math
from typing import Any, Sequence

import numpy as np
from shapely.geometry import Polygon, box


PIXEL_SIZE_BANDS = (
    ("le_5px", 0.0, 5.0),
    ("5_to_10px", 5.0, 10.0),
    ("10_to_20px", 10.0, 20.0),
    ("gt_20px", 20.0, float("inf")),
)

PHYSICAL_DIAMETER_BANDS_M = (
    ("lt_1m", 0.0, 1.0),
    ("1_to_2m", 1.0, 2.0),
    ("2_to_4m", 2.0, 4.0),
    ("gt_4m", 4.0, float("inf")),
)


def _to_geometry(inst: dict[str, Any]):
    poly_pts = inst.get("polygon")
    if poly_pts is not None and len(poly_pts) >= 3:
        p = Polygon(poly_pts)
        if not p.is_valid:
            p = p.buffer(0)
        if p.area > 0:
            return p
    bbox = inst.get("bbox")
    if bbox is not None and len(bbox) == 4:
        x0, y0, x1, y1 = map(float, bbox)
        if x1 > x0 and y1 > y0:
            return box(x0, y0, x1, y1)
    return None


def _max_dim_px(inst: dict[str, Any], geom) -> float:
    if "bbox_max_dim_px" in inst and inst["bbox_max_dim_px"] is not None:
        return float(inst["bbox_max_dim_px"])
    minx, miny, maxx, maxy = geom.bounds
    return float(max(maxx - minx, maxy - miny))


def _equiv_diam_px(geom) -> float:
    area = float(geom.area)
    return 2.0 * math.sqrt(area / math.pi) if area > 0 else 0.0


def _bin_label(val: float, bands: tuple[tuple[str, float, float], ...]) -> str:
    for name, lo, hi in bands:
        if lo <= val < hi or (lo == 0.0 and val <= 0.0):
            return name
    return bands[-1][0]


def compute_calibration_ece(
    confidences: Sequence[float],
    correct: Sequence[int],
    n_bins: int = 10,
) -> dict[str, Any]:
    """Compute Expected Calibration Error (ECE) and Brier score."""
    if len(confidences) == 0:
        return {"sample_count": 0, "ece": None, "brier_score": None, "status": "insufficient_samples"}
    confs = np.asarray(confidences, dtype=np.float64)
    ys = np.asarray(correct, dtype=np.float64)
    brier = float(np.mean((confs - ys) ** 2))
    edges = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    bins = []
    n = len(confs)
    for i in range(n_bins):
        lo, hi = edges[i], edges[i + 1]
        if i == n_bins - 1:
            mask = (confs >= lo) & (confs <= hi)
        else:
            mask = (confs >= lo) & (confs < hi)
        cnt = int(np.sum(mask))
        if cnt == 0:
            continue
        avg_conf = float(np.mean(confs[mask]))
        avg_acc = float(np.mean(ys[mask]))
        ece += (cnt / n) * abs(avg_acc - avg_conf)
        bins.append({"bin": [round(float(lo), 2), round(float(hi), 2)], "count": cnt, "avg_conf": round(avg_conf, 4), "accuracy": round(avg_acc, 4)})
    return {
        "sample_count": n,
        "ece": round(float(ece), 5),
        "brier_score": round(brier, 5),
        "bins": bins,
        "status": "computed" if n >= 20 else "provisional_low_sample_count",
    }


def evaluate_detections(
    predictions: Sequence[dict[str, Any]],
    ground_truth: Sequence[dict[str, Any]],
    *,
    iou_threshold: float = 0.5,
    gsd_m_per_px: float | None = None,
) -> dict[str, Any]:
    """Evaluate predicted boulder instances against ground-truth instances on an image/tile."""
    gt_items = []
    for g in ground_truth:
        geom = _to_geometry(g)
        if geom is not None:
            gt_items.append((g, geom))

    pred_items = []
    for p in predictions:
        geom = _to_geometry(p)
        if geom is not None:
            pred_items.append((p, geom, float(p.get("confidence", 0.0))))

    pred_items.sort(key=lambda x: -x[2])
    matched_gt: set[int] = set()
    tp_confs: list[float] = []
    tp_flags: list[int] = []
    diam_errors_px: list[float] = []
    diam_errors_m: list[float] = []
    matched_gt_indices: set[int] = set()

    for p_dict, p_geom, conf in pred_items:
        best_iou = 0.0
        best_idx = -1
        for idx, (_, g_geom) in enumerate(gt_items):
            if idx in matched_gt:
                continue
            if not p_geom.intersects(g_geom):
                continue
            inter = p_geom.intersection(g_geom).area
            if inter <= 0:
                continue
            union = p_geom.area + g_geom.area - inter
            iou = inter / union if union > 0 else 0.0
            if iou >= iou_threshold and iou > best_iou:
                best_iou = iou
                best_idx = idx
        tp_confs.append(conf)
        if best_idx >= 0:
            matched_gt.add(best_idx)
            matched_gt_indices.add(best_idx)
            tp_flags.append(1)
            pred_d = _equiv_diam_px(p_geom)
            gt_d = _equiv_diam_px(gt_items[best_idx][1])
            err_px = pred_d - gt_d
            diam_errors_px.append(err_px)
            if gsd_m_per_px is not None and math.isfinite(gsd_m_per_px) and gsd_m_per_px > 0:
                diam_errors_m.append(err_px * gsd_m_per_px)
        else:
            tp_flags.append(0)

    tp = sum(tp_flags)
    fp = len(pred_items) - tp
    fn = len(gt_items) - tp
    precision = tp / len(pred_items) if pred_items else (1.0 if not gt_items else 0.0)
    recall = tp / len(gt_items) if gt_items else (1.0 if not pred_items else 0.0)
    f1 = (2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

    # Size-stratified recall (pixels)
    px_bands = {name: {"gt": 0, "matched": 0, "recall": None} for name, _, _ in PIXEL_SIZE_BANDS}
    for idx, (g_dict, g_geom) in enumerate(gt_items):
        dim_px = _max_dim_px(g_dict, g_geom)
        bname = _bin_label(dim_px, PIXEL_SIZE_BANDS)
        px_bands[bname]["gt"] += 1
        if idx in matched_gt_indices:
            px_bands[bname]["matched"] += 1
    for b in px_bands.values():
        if b["gt"] > 0:
            b["recall"] = round(b["matched"] / b["gt"], 4)

    # Physical diameter stratified recall (metres) if valid GSD provided
    has_gsd = gsd_m_per_px is not None and math.isfinite(gsd_m_per_px) and gsd_m_per_px > 0
    phys_bands: dict[str, Any] = {}
    warnings: list[str] = []
    if has_gsd:
        phys_bands = {name: {"gt": 0, "matched": 0, "recall": None} for name, _, _ in PHYSICAL_DIAMETER_BANDS_M}
        for idx, (g_dict, g_geom) in enumerate(gt_items):
            diam_m = _equiv_diam_px(g_geom) * float(gsd_m_per_px)
            bname = _bin_label(diam_m, PHYSICAL_DIAMETER_BANDS_M)
            phys_bands[bname]["gt"] += 1
            if idx in matched_gt_indices:
                phys_bands[bname]["matched"] += 1
        for b in phys_bands.values():
            if b["gt"] > 0:
                b["recall"] = round(b["matched"] / b["gt"], 4)
    else:
        warnings.append("Missing or invalid gsd_m_per_px: physical diameter metrics omitted.")

    return {
        "iou_threshold": iou_threshold,
        "gt_count": len(gt_items),
        "pred_count": len(pred_items),
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "recall_by_pixel_size": px_bands,
        "recall_by_physical_diameter_m": phys_bands if has_gsd else None,
        "diameter_mae_px": round(float(np.mean(np.abs(diam_errors_px))), 4) if diam_errors_px else None,
        "diameter_bias_px": round(float(np.mean(diam_errors_px)), 4) if diam_errors_px else None,
        "diameter_mae_m": round(float(np.mean(np.abs(diam_errors_m))), 4) if diam_errors_m else None,
        "diameter_bias_m": round(float(np.mean(diam_errors_m)), 4) if diam_errors_m else None,
        "calibration": compute_calibration_ece(tp_confs, tp_flags),
        "warnings": warnings,
    }
