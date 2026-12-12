"""U09: Optional adaptive region refinement interface.

Provides a clean interface for selectively flagging and reprocessing difficult
or scientifically relevant regions (e.g., dense boulder clusters, boundary zones,
shadow transitions, or candidate landing sites) without prioritizing this
stretch capability over the core inference engine.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Sequence

import numpy as np


@dataclass(frozen=True)
class RefinementCandidate:
    """A spatial region-of-interest queued for higher-overlap or finer-scale pass."""

    roi_id: str
    x0: int
    y0: int
    x1: int
    y1: int
    reason: str
    priority_score: float


def select_refinement_regions(
    image_shape: tuple[int, int],
    detections: Sequence[dict[str, Any]],
    *,
    window_size_px: int = 256,
    dense_threshold: int = 25,
    low_conf_threshold: float = 0.35,
    image_gray: np.ndarray | None = None,
    shadow_dn_cutoff: int = 35,
    max_regions: int = 8,
) -> list[RefinementCandidate]:
    """Identify candidate regions that may benefit from adaptive refinement."""
    height, width = image_shape[:2]
    candidates: list[RefinementCandidate] = []
    if height <= 0 or width <= 0:
        return candidates

    step = max(64, window_size_px // 2)
    idx = 0
    for y0 in range(0, height, step):
        y1 = min(height, y0 + window_size_px)
        for x0 in range(0, width, step):
            x1 = min(width, x0 + window_size_px)
            in_box = []
            for det in detections:
                bx0, by0, bx1, by1 = det.get("bbox", (0, 0, 0, 0))
                cx = 0.5 * (bx0 + bx1)
                cy = 0.5 * (by0 + by1)
                if x0 <= cx < x1 and y0 <= cy < y1:
                    in_box.append(det)

            reasons: list[str] = []
            score = 0.0
            if len(in_box) >= dense_threshold:
                reasons.append(f"dense_cluster({len(in_box)})")
                score += len(in_box) * 1.5

            low_conf = sum(1 for d in in_box if float(d.get("confidence", 1.0)) < low_conf_threshold)
            if low_conf >= 3:
                reasons.append(f"low_confidence({low_conf})")
                score += low_conf * 2.0

            if image_gray is not None and image_gray.size > 0:
                patch = image_gray[y0:y1, x0:x1]
                if patch.size > 0:
                    shadow_frac = float(np.mean(patch < shadow_dn_cutoff))
                    if 0.15 <= shadow_frac <= 0.75:
                        reasons.append(f"shadow_transition({shadow_frac:.2f})")
                        score += 10.0

            if reasons:
                idx += 1
                candidates.append(
                    RefinementCandidate(
                        roi_id=f"roi_{idx:03d}",
                        x0=x0,
                        y0=y0,
                        x1=x1,
                        y1=y1,
                        reason=";".join(reasons),
                        priority_score=round(score, 3),
                    )
                )

    candidates.sort(key=lambda c: (-c.priority_score, c.y0, c.x0))
    return candidates[:max_regions]


def refine_selected_regions(
    image: np.ndarray,
    candidates: Sequence[RefinementCandidate],
    predictor_fn: Callable[[np.ndarray], list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """Run an optional predictor callback on each selected ROI and map coords back."""
    refined: list[dict[str, Any]] = []
    for roi in candidates:
        crop = image[roi.y0 : roi.y1, roi.x0 : roi.x1]
        if crop.size == 0:
            continue
        preds = predictor_fn(crop)
        for p in preds:
            item = dict(p)
            bx0, by0, bx1, by1 = item["bbox"]
            item["bbox"] = [bx0 + roi.x0, by0 + roi.y0, bx1 + roi.x0, by1 + roi.y0]
            if "polygon" in item and item["polygon"] is not None:
                item["polygon"] = [[float(x + roi.x0), float(y + roi.y0)] for x, y in item["polygon"]]
            item["refinement_roi_id"] = roi.roi_id
            refined.append(item)
    return refined
