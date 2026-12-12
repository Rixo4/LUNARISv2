"""Validation guards for human verification actions & revision invariants (Task 04)."""
from __future__ import annotations

import math
from typing import Sequence

from shapely.geometry import Polygon

from science.verification.revisions import (
    ALLOWED_REVIEW_ACTIONS,
    DetectionRevision,
    ReviewActionInput,
    compute_records_digest,
)


def _validate_polygon_px(poly: list[list[float]] | None, *, label: str) -> None:
    if not poly or len(poly) < 3:
        raise ValueError(f"{label} polygon_px requires >= 3 finite vertices.")
    pts: list[tuple[float, float]] = []
    for pt in poly:
        if not isinstance(pt, (list, tuple)) or len(pt) < 2:
            raise ValueError(f"{label} contains malformed vertex: {pt}")
        x, y = float(pt[0]), float(pt[1])
        if not (math.isfinite(x) and math.isfinite(y)):
            raise ValueError(f"{label} contains non-finite coordinate ({x}, {y}).")
        pts.append((x, y))
    geom = Polygon(pts)
    if geom.is_empty or geom.buffer(0).area <= 0.0:
        raise ValueError(f"{label} geometry has zero area.")


def validate_review_actions(
    actions: Sequence[ReviewActionInput],
    *,
    reviewer_id: str,
    current_revision: DetectionRevision,
) -> None:
    """Validate review batch before creating a revision (rejects empty/malformed/unknown targets)."""
    if not reviewer_id or not reviewer_id.strip():
        raise ValueError("reviewer_id is required for human verification revisions.")
    if not actions:
        raise ValueError("At least one ReviewActionInput is required.")

    known_ids = {r.boulder_id for r in current_revision.active_records}
    for idx, act in enumerate(actions):
        if act.action not in ALLOWED_REVIEW_ACTIONS:
            raise ValueError(f"Action[{idx}] unsupported action type: {act.action}")
        if not act.reason.strip():
            raise ValueError(f"Action[{idx}] ({act.action}) must provide a non-empty correction reason.")

        if act.action in ("accept_detection", "reject_false_positive", "mark_uncertain"):
            if not act.target_boulder_id or act.target_boulder_id not in known_ids:
                raise ValueError(f"Action[{idx}] unknown target_boulder_id: {act.target_boulder_id}")
        elif act.action == "edit_polygon":
            if not act.target_boulder_id or act.target_boulder_id not in known_ids:
                raise ValueError(f"Action[{idx}] unknown target_boulder_id for edit_polygon: {act.target_boulder_id}")
            _validate_polygon_px(act.polygon_px, label=f"Action[{idx}].edit_polygon")
        elif act.action == "add_missed_boulder":
            _validate_polygon_px(act.polygon_px, label=f"Action[{idx}].add_missed_boulder")
            if act.target_boulder_id and act.target_boulder_id in known_ids:
                raise ValueError(f"Action[{idx}] added boulder_id already exists: {act.target_boulder_id}")
        elif act.action == "mark_unusable_area":
            _validate_polygon_px(act.unusable_polygon_px, label=f"Action[{idx}].mark_unusable_area")
        elif act.action == "add_note":
            if not act.notes.strip():
                raise ValueError(f"Action[{idx}] add_note requires non-empty `notes` text.")


def verify_revision_invariants(revision: DetectionRevision, *, baseline_digest: str) -> list[str]:
    """Verify baseline immutability & non-fabrication of AI confidence on human-added detections."""
    errors: list[str] = []
    if revision.baseline_ai_digest != baseline_digest:
        errors.append("Baseline AI detection digest mismatch: baseline integrity violated.")
    if compute_records_digest(revision.active_records) != revision.catalogue_digest:
        errors.append("Revision catalogue_digest does not match active_records content.")
    if not revision.human_verified_not_ground_truth:
        errors.append("human_verified_not_ground_truth flag must remain True.")

    human_added = set(revision.human_added_boulder_ids)
    for rec in revision.active_records:
        if rec.height_m is not None:
            errors.append(f"Boulder {rec.boulder_id} cannot have fabricated height_m={rec.height_m}.")
        if rec.boulder_id in human_added:
            if rec.confidence_raw is not None or rec.confidence_calibrated is not None:
                errors.append(
                    f"Human-added detection {rec.boulder_id} received fabricated AI confidence ({rec.confidence_raw})."
                )
    return errors
