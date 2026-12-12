"""LUNARIS V3.1 Stage 03G human verification, revision lineage & audit package."""
from science.verification.audit import build_verification_audit_report
from science.verification.corrections import apply_human_verification_revision
from science.verification.revisions import (
    ALLOWED_REVIEW_ACTIONS,
    DetectionRevision,
    ReviewActionInput,
    ReviewActionRecord,
    ReviewActionType,
    VerificationRevisionHistory,
    compute_records_digest,
)
from science.verification.validation import validate_review_actions, verify_revision_invariants

__all__ = [
    "ALLOWED_REVIEW_ACTIONS",
    "DetectionRevision",
    "ReviewActionInput",
    "ReviewActionRecord",
    "ReviewActionType",
    "VerificationRevisionHistory",
    "apply_human_verification_revision",
    "build_verification_audit_report",
    "compute_records_digest",
    "validate_review_actions",
    "verify_revision_invariants",
]
