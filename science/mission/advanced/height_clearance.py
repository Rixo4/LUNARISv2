"""Stage 06F optional height-aware spacecraft underbody clearance & strict abstention (Tasks 02–03)."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Literal, Sequence

HeightClearanceStatus = Literal[
    "HEIGHT_EVIDENCE_UNAVAILABLE",
    "COMPATIBLE_UNDERBODY",
    "HEIGHT_EXCEEDS_UNDERBODY",
    "HEIGHT_UNCERTAINTY_OVERLAP",
    "FOOT_HORIZONTAL_EXCLUSION",
    "MISSING_TERRAIN_OR_VERTICAL_REF",
]


@dataclass(frozen=True)
class HeightClearanceAssessment:
    """Optional vertical clearance assessment kept strictly secondary to 2D horizontal exclusion."""

    status: HeightClearanceStatus
    underbody_clearance_m: float
    vertical_clearance_verified: bool
    conservative_2d_preserved: bool
    geometry_or_solar_verified: bool
    terrain_compatible: bool
    checked_count: int
    counts: dict[str, int]
    checked_boulders: tuple[dict[str, Any], ...]
    scientific_limitations: tuple[str, ...]
    reason: str
    is_synthetic: bool = False

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["checked_boulders"] = list(self.checked_boulders)
        d["scientific_limitations"] = list(self.scientific_limitations)
        return d


def assess_height_aware_underbody_clearance(
    boulder_records: Sequence[dict[str, Any]],
    *,
    underbody_clearance_m: float,
    geometry_verified: bool,
    terrain_available: bool,
    vertical_reference_compatible: bool,
    foot_intersects_obstacle: bool = False,
    horizontal_hull_intersects_beyond_underbody: bool = False,
    is_synthetic: bool = False,
) -> HeightClearanceAssessment:
    """
    Evaluate optional vertical boulder clearance strictly WITHOUT relaxing hard landing-foot or 2D rules.

    Missing height evidence ALWAYS returns `HEIGHT_EVIDENCE_UNAVAILABLE`.
    """
    if underbody_clearance_m <= 0.0:
        raise ValueError(f"underbody_clearance_m must be > 0, got {underbody_clearance_m}")

    counts = {
        "within_clearance": 0,
        "exceeds_clearance": 0,
        "uncertainty_overlap": 0,
        "height_unavailable": 0,
    }
    checked: list[dict[str, Any]] = []
    synth_note = (
        ("SYNTHETIC_NON_LUNAR_VALIDATION_DATA: Controlled synthetic height fixture ONLY.",)
        if is_synthetic
        else ()
    )

    if foot_intersects_obstacle or horizontal_hull_intersects_beyond_underbody:
        return HeightClearanceAssessment(
            status="FOOT_HORIZONTAL_EXCLUSION",
            underbody_clearance_m=round(underbody_clearance_m, 4),
            vertical_clearance_verified=False,
            conservative_2d_preserved=True,
            geometry_or_solar_verified=geometry_verified,
            terrain_compatible=terrain_available and vertical_reference_compatible,
            checked_count=len(boulder_records),
            counts=counts,
            checked_boulders=(),
            scientific_limitations=synth_note
            + ("Landing-foot or horizontal exclusion violates mandatory 2D collision constraints regardless of boulder height.",),
            reason="FOOT_HORIZONTAL_EXCLUSION: Landing foot or hard horizontal envelope intersects mapped obstacle.",
            is_synthetic=is_synthetic,
        )

    if not terrain_available or not vertical_reference_compatible:
        return HeightClearanceAssessment(
            status="MISSING_TERRAIN_OR_VERTICAL_REF",
            underbody_clearance_m=round(underbody_clearance_m, 4),
            vertical_clearance_verified=False,
            conservative_2d_preserved=True,
            geometry_or_solar_verified=geometry_verified,
            terrain_compatible=False,
            checked_count=len(boulder_records),
            counts=counts,
            checked_boulders=(),
            scientific_limitations=synth_note
            + ("Terrain registration or vertical datum compatibility is unavailable; cannot verify underbody clearance.",),
            reason="MISSING_TERRAIN_OR_VERTICAL_REF: DEM terrain or vertical datum missing/incompatible.",
            is_synthetic=is_synthetic,
        )

    if not geometry_verified or len(boulder_records) == 0:
        counts["height_unavailable"] = len(boulder_records)
        return HeightClearanceAssessment(
            status="HEIGHT_EVIDENCE_UNAVAILABLE",
            underbody_clearance_m=round(underbody_clearance_m, 4),
            vertical_clearance_verified=False,
            conservative_2d_preserved=True,
            geometry_or_solar_verified=geometry_verified,
            terrain_compatible=True,
            checked_count=len(boulder_records),
            counts=counts,
            checked_boulders=(),
            scientific_limitations=synth_note
            + ("Authoritative 2D horizontal exclusion remains active; unverified or null boulder heights are never assumed clear.",),
            reason="HEIGHT_EVIDENCE_UNAVAILABLE: Verified solar/stereo height geometry or height measurements unavailable.",
            is_synthetic=is_synthetic,
        )

    any_exceeds = False
    any_overlap = False
    any_unavailable = False

    for idx, rec in enumerate(boulder_records):
        bid = str(rec.get("boulder_id") or f"b_{idx}")
        h = rec.get("height_m")
        h_lo = rec.get("height_lower_m")
        h_hi = rec.get("height_upper_m")
        if h is None or h_hi is None:
            counts["height_unavailable"] += 1
            any_unavailable = True
            checked.append({"boulder_id": bid, "outcome": "HEIGHT_EVIDENCE_UNAVAILABLE", "height_m": None})
            continue
        hf = float(h)
        h_upper = float(h_hi)
        h_lower = float(h_lo) if h_lo is not None else hf
        if hf > underbody_clearance_m or h_lower > underbody_clearance_m:
            counts["exceeds_clearance"] += 1
            any_exceeds = True
            checked.append(
                {
                    "boulder_id": bid,
                    "outcome": "HEIGHT_EXCEEDS_UNDERBODY",
                    "height_m": round(hf, 4),
                    "height_upper_m": round(h_upper, 4),
                }
            )
        elif h_upper >= underbody_clearance_m:
            counts["uncertainty_overlap"] += 1
            any_overlap = True
            checked.append(
                {
                    "boulder_id": bid,
                    "outcome": "HEIGHT_UNCERTAINTY_OVERLAP",
                    "height_m": round(hf, 4),
                    "height_upper_m": round(h_upper, 4),
                }
            )
        else:
            counts["within_clearance"] += 1
            checked.append(
                {
                    "boulder_id": bid,
                    "outcome": "COMPATIBLE_UNDERBODY",
                    "height_m": round(hf, 4),
                    "height_upper_m": round(h_upper, 4),
                }
            )

    if any_exceeds:
        st: HeightClearanceStatus = "HEIGHT_EXCEEDS_UNDERBODY"
        verified = False
        reason = "HEIGHT_EXCEEDS_UNDERBODY: At least one obstacle height exceeds configured spacecraft underbody clearance."
    elif any_overlap:
        st = "HEIGHT_UNCERTAINTY_OVERLAP"
        verified = False
        reason = "HEIGHT_UNCERTAINTY_OVERLAP: Height uncertainty upper bound overlaps underbody clearance threshold."
    elif any_unavailable:
        st = "HEIGHT_EVIDENCE_UNAVAILABLE"
        verified = False
        reason = "HEIGHT_EVIDENCE_UNAVAILABLE: One or more boulders lack validated individual height estimates."
    else:
        st = "COMPATIBLE_UNDERBODY"
        verified = True
        reason = f"All {len(boulder_records)} boulders satisfy height_upper_m < underbody_clearance_m ({underbody_clearance_m} m) under provisional screening."

    return HeightClearanceAssessment(
        status=st,
        underbody_clearance_m=round(underbody_clearance_m, 4),
        vertical_clearance_verified=verified,
        conservative_2d_preserved=True,
        geometry_or_solar_verified=geometry_verified,
        terrain_compatible=True,
        checked_count=len(boulder_records),
        counts=counts,
        checked_boulders=tuple(checked),
        scientific_limitations=synth_note
        + (
            "Optional height screening does NOT validate physical landing dynamics, sinkage, or slope-coupled tilt clearance.",
            "Authoritative Stage 06 baseline enforces 2D horizontal exclusion independently.",
        ),
        reason=reason,
        is_synthetic=is_synthetic,
    )
