"""Versioned repeated-observation validation & provenance checks (Task 04)."""
from __future__ import annotations

from science.reconstruction.contracts import RepeatedObservationRecord


def validate_repeated_observation_record(rec: RepeatedObservationRecord) -> tuple[bool, list[str]]:
    """Reject blended mosaics or incomplete records from acting as multi-illumination observations."""
    reasons: list[str] = []
    if rec.is_blended_mosaic:
        reasons.append(
            f"BLENDED_MOSAIC_REJECTED ({rec.observation_id}): Single blended mosaic cannot represent repeated independent acquisitions."
        )
    if not rec.source_raster_hash.strip():
        reasons.append(f"MISSING_SOURCE_HASH ({rec.observation_id})")
    if not rec.crs_id.strip():
        reasons.append(f"MISSING_CRS_ID ({rec.observation_id})")
    if rec.valid_coverage_fraction <= 0.0:
        reasons.append(f"ZERO_VALID_COVERAGE ({rec.observation_id})")
    if not rec.checkpoint_sha256.strip() or not rec.model_id.strip():
        reasons.append(f"MISSING_MODEL_PROVENANCE ({rec.observation_id})")
    return len(reasons) == 0, reasons
