"""Human verification audit trail & integrity reporter (Tasks 04 & 05)."""
from __future__ import annotations

from typing import Any

from science.verification.revisions import VerificationRevisionHistory, compute_records_digest
from science.verification.validation import verify_revision_invariants


def build_verification_audit_report(history: VerificationRevisionHistory) -> dict[str, Any]:
    """Generate machine-readable verification audit ledger & invariant checks."""
    baseline = history.baseline_analysis
    actual_baseline_digest = compute_records_digest(baseline.records)
    baseline_intact = actual_baseline_digest == history.baseline_digest

    active = history.active_revision
    invariant_errors = verify_revision_invariants(active, baseline_digest=history.baseline_digest)

    return {
        "workflow_isolation": "stage03g_post_analysis_human_verification_SEPARATE_from_stage02_eval_adjudication",
        "baseline_ai_record_count": len(baseline.records),
        "baseline_ai_digest": history.baseline_digest,
        "baseline_ai_immutable_intact": baseline_intact,
        "active_revision_id": active.revision_id,
        "active_revision_number": active.revision_number,
        "total_revisions": len(history.revisions),
        "active_boulder_count": len(active.active_records),
        "counts": {
            "accepted": len(active.accepted_boulder_ids),
            "rejected_false_positive": len(active.rejected_boulder_ids),
            "uncertain": len(active.uncertain_boulder_ids),
            "human_added": len(active.human_added_boulder_ids),
            "edited_polygon": len(active.edited_boulder_ids),
            "unusable_areas": len(active.unusable_areas_px),
            "notes": len(active.reviewer_notes),
        },
        "is_demonstration_only": active.is_demonstration_only,
        "human_verified_not_independent_ground_truth": active.human_verified_not_ground_truth,
        "invariant_errors": invariant_errors,
        "revisions": [r.to_summary_dict() for r in history.revisions],
    }
