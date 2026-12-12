"""Segmentation & detection metrics for LUNARIS boulder evaluation."""
from __future__ import annotations

from collections import defaultdict
from typing import Any

import numpy as np
from shapely.geometry import Polygon


def mask_iou(mask_a: np.ndarray, mask_b: np.ndarray) -> float:
    """Compute binary mask Intersection-over-Union."""
    a = np.asarray(mask_a, dtype=bool)
    b = np.asarray(mask_b, dtype=bool)
    union = np.logical_or(a, b).sum()
    if union == 0:
        return 0.0
    inter = np.logical_and(a, b).sum()
    return float(inter / union)


def polygon_iou(pts_a: list[tuple[float, float]], pts_b: list[tuple[float, float]]) -> float:
    """Compute Shapely polygon Intersection-over-Union."""
    pa = Polygon(pts_a)
    pb = Polygon(pts_b)
    if not pa.is_valid:
        pa = pa.buffer(0)
    if not pb.is_valid:
        pb = pb.buffer(0)
    if pa.is_empty or pb.is_empty:
        return 0.0
    union = pa.union(pb).area
    if union <= 0.0:
        return 0.0
    return float(pa.intersection(pb).area / union)


def _instance_iou(pred: dict[str, Any], gt: dict[str, Any]) -> float:
    if "mask" in pred and "mask" in gt:
        return mask_iou(pred["mask"], gt["mask"])
    if "polygon" in pred and "polygon" in gt:
        return polygon_iou(pred["polygon"], gt["polygon"])
    raise ValueError("Instances must contain either 'mask' or 'polygon'.")


def _compute_ap(recalls: np.ndarray, precisions: np.ndarray) -> float:
    """COCO-style 101-point right-continuous interpolated Average Precision."""
    if len(recalls) == 0:
        return 0.0
    mrec = np.asarray(recalls, dtype=np.float64)
    mpre = np.asarray(precisions, dtype=np.float64)
    # Enforce monotonically non-increasing precision envelope
    for i in range(len(mpre) - 2, -1, -1):
        mpre[i] = max(mpre[i], mpre[i + 1])
    recall_thresholds = np.linspace(0.0, 1.0, 101)
    ap_vals = []
    for rt in recall_thresholds:
        mask = mrec >= rt
        ap_vals.append(float(np.max(mpre[mask])) if np.any(mask) else 0.0)
    return float(np.mean(ap_vals))


def compute_detection_metrics(
    predictions: list[dict[str, Any]],
    ground_truths: list[dict[str, Any]],
    iou_threshold: float = 0.50,
) -> dict[str, Any]:
    """Match predictions to ground truths per image_id at a given IoU threshold."""
    gt_by_img: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for g in ground_truths:
        gt_by_img[g["image_id"]].append(g)

    preds_sorted = sorted(predictions, key=lambda p: float(p.get("score", 1.0)), reverse=True)
    matched_gt: dict[str, set[int]] = defaultdict(set)
    tps = np.zeros(len(preds_sorted), dtype=np.float64)
    fps = np.zeros(len(preds_sorted), dtype=np.float64)
    matched_ious: list[float] = []

    for i, pred in enumerate(preds_sorted):
        img_id = pred["image_id"]
        gts = gt_by_img.get(img_id, [])
        best_iou = 0.0
        best_j = -1
        for j, gt in enumerate(gts):
            if j in matched_gt[img_id]:
                continue
            iou = _instance_iou(pred, gt)
            if iou >= iou_threshold and iou > best_iou:
                best_iou = iou
                best_j = j
        if best_j >= 0:
            matched_gt[img_id].add(best_j)
            tps[i] = 1.0
            matched_ious.append(best_iou)
        else:
            fps[i] = 1.0

    total_gt = len(ground_truths)
    tp_total = int(tps.sum())
    fp_total = int(fps.sum())
    fn_total = max(0, total_gt - tp_total)

    precision = float(tp_total / (tp_total + fp_total)) if (tp_total + fp_total) > 0 else 0.0
    recall = float(tp_total / total_gt) if total_gt > 0 else 0.0
    f1 = float(2 * precision * recall / (precision + recall)) if (precision + recall) > 0 else 0.0

    if len(preds_sorted) > 0 and total_gt > 0:
        cum_tp = np.cumsum(tps)
        cum_fp = np.cumsum(fps)
        rec_curve = cum_tp / total_gt
        prec_curve = cum_tp / np.maximum(cum_tp + cum_fp, 1e-12)
        ap = _compute_ap(rec_curve, prec_curve)
    else:
        ap = 0.0

    return {
        "iou_threshold": iou_threshold,
        "precision": round(precision, 6),
        "recall": round(recall, 6),
        "f1": round(f1, 6),
        "ap": round(ap, 6),
        "mean_iou": round(float(np.mean(matched_ious)) if matched_ious else 0.0, 6),
        "confusion_matrix": {"tp": tp_total, "fp": fp_total, "fn": fn_total},
    }


def compute_map(
    predictions: list[dict[str, Any]],
    ground_truths: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute mAP@0.50, mAP@0.50:0.95, and summary metrics."""
    thresholds = [round(0.50 + 0.05 * k, 2) for k in range(10)]
    per_thr = {str(t): compute_detection_metrics(predictions, ground_truths, iou_threshold=t) for t in thresholds}
    ap50 = per_thr["0.5"]["ap"]
    map50_95 = float(np.mean([per_thr[str(t)]["ap"] for t in thresholds]))
    base = per_thr["0.5"]
    return {
        "precision_50": base["precision"],
        "recall_50": base["recall"],
        "f1_50": base["f1"],
        "mAP50": round(ap50, 6),
        "mAP50_95": round(map50_95, 6),
        "mean_seg_iou_50": base["mean_iou"],
        "confusion_matrix_50": base["confusion_matrix"],
        "by_iou_threshold": per_thr,
    }


def _size_band(max_dim_px: float) -> str:
    if max_dim_px <= 5.0:
        return "small_le_5px"
    if max_dim_px <= 10.0:
        return "medium_5_to_10px"
    return "large_gt_10px"


def stratify_by_boulder_size(
    predictions: list[dict[str, Any]],
    ground_truths: list[dict[str, Any]],
    iou_threshold: float = 0.50,
) -> dict[str, Any]:
    """Stratify precision/recall/F1 by boulder size using global per-image matching.

    Matched TPs are assigned to their ground-truth size band so a single object
    whose predicted size falls in an adjacent band is never double-counted as both FP and FN.
    """
    bands = ("small_le_5px", "medium_5_to_10px", "large_gt_10px")
    gt_by_img: dict[str, list[tuple[int, dict[str, Any]]]] = defaultdict(list)
    for idx, g in enumerate(ground_truths):
        gt_by_img[g["image_id"]].append((idx, g))

    preds_sorted = sorted(predictions, key=lambda p: float(p.get("score", 1.0)), reverse=True)
    matched_gt_indices: set[int] = set()
    tp_by_band: dict[str, int] = {b: 0 for b in bands}
    fp_by_band: dict[str, int] = {b: 0 for b in bands}
    gt_count_by_band: dict[str, int] = {b: 0 for b in bands}
    pred_count_by_band: dict[str, int] = {b: 0 for b in bands}

    for g in ground_truths:
        gt_count_by_band[_size_band(float(g.get("max_dim_px", 0.0)))] += 1

    for pred in preds_sorted:
        p_band = _size_band(float(pred.get("max_dim_px", 0.0)))
        pred_count_by_band[p_band] += 1
        img_id = pred["image_id"]
        best_iou = 0.0
        best_gt_idx = -1
        best_gt_band = p_band
        for g_idx, gt in gt_by_img.get(img_id, []):
            if g_idx in matched_gt_indices:
                continue
            iou = _instance_iou(pred, gt)
            if iou >= iou_threshold and iou > best_iou:
                best_iou = iou
                best_gt_idx = g_idx
                best_gt_band = _size_band(float(gt.get("max_dim_px", 0.0)))
        if best_gt_idx >= 0:
            matched_gt_indices.add(best_gt_idx)
            tp_by_band[best_gt_band] += 1
        else:
            fp_by_band[p_band] += 1

    out: dict[str, Any] = {}
    for band in bands:
        tp = tp_by_band[band]
        fp = fp_by_band[band]
        fn = max(0, gt_count_by_band[band] - tp)
        prec = float(tp / (tp + fp)) if (tp + fp) > 0 else 0.0
        rec = float(tp / gt_count_by_band[band]) if gt_count_by_band[band] > 0 else 0.0
        f1 = float(2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        out[band] = {
            "gt_count": gt_count_by_band[band],
            "pred_count": pred_count_by_band[band],
            "iou_threshold": iou_threshold,
            "precision": round(prec, 6),
            "recall": round(rec, 6),
            "f1": round(f1, 6),
            "confusion_matrix": {"tp": tp, "fp": fp, "fn": fn},
        }
    return out


def stratify_by_geographic_group(
    predictions: list[dict[str, Any]],
    ground_truths: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute metrics per lunar geographic region_group (including FP-only groups)."""
    groups = sorted(
        {g["region_group"] for g in ground_truths if g.get("region_group")}
        | {p["region_group"] for p in predictions if p.get("region_group")}
    )
    out: dict[str, Any] = {}
    for grp in groups:
        gts_g = [g for g in ground_truths if g.get("region_group") == grp]
        preds_g = [p for p in predictions if p.get("region_group") == grp]
        res = compute_detection_metrics(preds_g, gts_g, iou_threshold=0.50)
        out[grp] = {"gt_count": len(gts_g), "pred_count": len(preds_g), **res}
    return out
