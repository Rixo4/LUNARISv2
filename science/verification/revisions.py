"""Versioned human verification revision ledger, audit models & restore support (Tasks 04 & 05)."""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

from science.measurements.boulder import BoulderAnalysisResult
from science.schemas.contracts import BoulderCatalogueRecord

ReviewActionType = Literal[
    "accept_detection",
    "reject_false_positive",
    "add_missed_boulder",
    "edit_polygon",
    "mark_uncertain",
    "mark_unusable_area",
    "add_note",
    "restore_revision",
]

ALLOWED_REVIEW_ACTIONS: tuple[str, ...] = (
    "accept_detection",
    "reject_false_positive",
    "add_missed_boulder",
    "edit_polygon",
    "mark_uncertain",
    "mark_unusable_area",
    "add_note",
    "restore_revision",
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def compute_records_digest(records: tuple[BoulderCatalogueRecord, ...] | list[BoulderCatalogueRecord]) -> str:
    """Deterministic SHA-256 fingerprint of a set of boulder records."""
    payload = [
        {
            "boulder_id": r.boulder_id,
            "polygon_px": r.polygon_px,
            "confidence_raw": r.confidence_raw,
            "area_m2": r.area_m2,
            "feret_max_m": r.feret_max_m,
            "uncertainty_flags": r.uncertainty_flags,
        }
        for r in records
    ]
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode("utf-8")).hexdigest()[:20]


@dataclass(frozen=True)
class ReviewActionInput:
    """Single requested human verification operation."""

    action: ReviewActionType
    target_boulder_id: str | None = None
    polygon_px: list[list[float]] | None = None
    unusable_polygon_px: list[list[float]] | None = None
    reason: str = ""
    notes: str = ""


@dataclass(frozen=True)
class ReviewActionRecord:
    """Immutable provenance entry for one human verification action."""

    action_id: str
    revision_id: str
    parent_revision_id: str | None
    reviewer_id: str
    timestamp_utc: str
    action: ReviewActionType
    target_boulder_id: str | None
    polygon_px_before: list[list[float]] | None
    polygon_px_after: list[list[float]] | None
    unusable_polygon_px: list[list[float]] | None
    reason: str
    notes: str
    source_image: str
    model_id: str
    checkpoint_sha256: str
    is_demonstration_only: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class DetectionRevision:
    """Immutable versioned detection catalogue state produced by human verification."""

    revision_id: str
    parent_revision_id: str | None
    revision_number: int
    created_utc: str
    reviewer_id: str
    summary_reason: str
    actions: tuple[ReviewActionRecord, ...]
    active_records: tuple[BoulderCatalogueRecord, ...]
    rejected_boulder_ids: tuple[str, ...]
    accepted_boulder_ids: tuple[str, ...]
    uncertain_boulder_ids: tuple[str, ...]
    human_added_boulder_ids: tuple[str, ...]
    edited_boulder_ids: tuple[str, ...]
    unusable_areas_px: tuple[dict[str, Any], ...]
    reviewer_notes: tuple[dict[str, Any], ...]
    stale_modules: tuple[str, ...]
    catalogue_digest: str
    baseline_ai_digest: str
    is_demonstration_only: bool = False
    human_verified_not_ground_truth: bool = True

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "revision_id": self.revision_id,
            "parent_revision_id": self.parent_revision_id,
            "revision_number": self.revision_number,
            "created_utc": self.created_utc,
            "reviewer_id": self.reviewer_id,
            "summary_reason": self.summary_reason,
            "active_boulder_count": len(self.active_records),
            "accepted_count": len(self.accepted_boulder_ids),
            "rejected_count": len(self.rejected_boulder_ids),
            "uncertain_count": len(self.uncertain_boulder_ids),
            "human_added_count": len(self.human_added_boulder_ids),
            "edited_count": len(self.edited_boulder_ids),
            "unusable_area_count": len(self.unusable_areas_px),
            "note_count": len(self.reviewer_notes),
            "stale_modules": list(self.stale_modules),
            "catalogue_digest": self.catalogue_digest,
            "baseline_ai_digest": self.baseline_ai_digest,
            "is_demonstration_only": self.is_demonstration_only,
            "human_verified_not_ground_truth": self.human_verified_not_ground_truth,
            "actions": [a.to_dict() for a in self.actions],
        }


class VerificationRevisionHistory:
    """Append-only human verification history keeping original AI predictions strictly immutable."""

    def __init__(self, baseline_analysis: BoulderAnalysisResult) -> None:
        self._baseline_analysis = baseline_analysis
        self._baseline_digest = compute_records_digest(baseline_analysis.records)
        init_rev = DetectionRevision(
            revision_id="rev_0000_ai_baseline",
            parent_revision_id=None,
            revision_number=0,
            created_utc=utc_now_iso(),
            reviewer_id="system_ai_baseline",
            summary_reason="Immutable Stage 02/03B baseline AI detection catalogue.",
            actions=(),
            active_records=baseline_analysis.records,
            rejected_boulder_ids=(),
            accepted_boulder_ids=(),
            uncertain_boulder_ids=(),
            human_added_boulder_ids=(),
            edited_boulder_ids=(),
            unusable_areas_px=(),
            reviewer_notes=(),
            stale_modules=(),
            catalogue_digest=self._baseline_digest,
            baseline_ai_digest=self._baseline_digest,
            is_demonstration_only=False,
            human_verified_not_ground_truth=True,
        )
        self._revisions: list[DetectionRevision] = [init_rev]
        self._active_index: int = 0

    @property
    def baseline_analysis(self) -> BoulderAnalysisResult:
        return self._baseline_analysis

    @property
    def baseline_digest(self) -> str:
        return self._baseline_digest

    @property
    def revisions(self) -> tuple[DetectionRevision, ...]:
        return tuple(self._revisions)

    @property
    def active_revision(self) -> DetectionRevision:
        return self._revisions[self._active_index]

    def get_revision(self, revision_id: str) -> DetectionRevision:
        for r in self._revisions:
            if r.revision_id == revision_id:
                return r
        raise KeyError(f"Unknown revision_id: {revision_id}")

    def append_revision(self, revision: DetectionRevision) -> DetectionRevision:
        self._revisions.append(revision)
        self._active_index = len(self._revisions) - 1
        return revision

    def restore_revision(
        self,
        target_revision_id: str,
        *,
        reviewer_id: str,
        reason: str = "Restore prior verified detection revision.",
        is_demonstration_only: bool = False,
    ) -> DetectionRevision:
        """Non-destructively append a restore checkpoint pointing back to `target_revision_id` state."""
        if not reviewer_id.strip():
            raise ValueError("reviewer_id is required to restore a revision.")
        target = self.get_revision(target_revision_id)
        prev = self.active_revision
        next_num = len(self._revisions)
        rev_id = f"rev_{next_num:04d}_{target.catalogue_digest[:8]}"
        ts = utc_now_iso()
        act = ReviewActionRecord(
            action_id=f"act_{next_num:04d}_00",
            revision_id=rev_id,
            parent_revision_id=prev.revision_id,
            reviewer_id=reviewer_id,
            timestamp_utc=ts,
            action="restore_revision",
            target_boulder_id=None,
            polygon_px_before=None,
            polygon_px_after=None,
            unusable_polygon_px=None,
            reason=f"{reason} (restored from {target_revision_id})",
            notes=f"Target revision_id={target_revision_id}",
            source_image=self._baseline_analysis.source_raster.path.name,
            model_id=self._baseline_analysis.stage02.model_id,
            checkpoint_sha256=self._baseline_analysis.stage02.checkpoint_sha256,
            is_demonstration_only=is_demonstration_only,
        )
        restored = DetectionRevision(
            revision_id=rev_id,
            parent_revision_id=prev.revision_id,
            revision_number=next_num,
            created_utc=ts,
            reviewer_id=reviewer_id,
            summary_reason=reason,
            actions=(act,),
            active_records=target.active_records,
            rejected_boulder_ids=target.rejected_boulder_ids,
            accepted_boulder_ids=target.accepted_boulder_ids,
            uncertain_boulder_ids=target.uncertain_boulder_ids,
            human_added_boulder_ids=target.human_added_boulder_ids,
            edited_boulder_ids=target.edited_boulder_ids,
            unusable_areas_px=target.unusable_areas_px,
            reviewer_notes=target.reviewer_notes,
            stale_modules=("hazards", "uncertainty", "photometry", "population"),
            catalogue_digest=target.catalogue_digest,
            baseline_ai_digest=self._baseline_digest,
            is_demonstration_only=is_demonstration_only,
            human_verified_not_ground_truth=True,
        )
        return self.append_revision(restored)
