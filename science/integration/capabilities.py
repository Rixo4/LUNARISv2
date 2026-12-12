"""Machine-readable Stage 03G capability discovery & honest availability grading (Task 03)."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Literal

CapabilityStatus = Literal[
    "AVAILABLE",
    "AVAILABLE_WITH_LIMITATIONS",
    "INSUFFICIENT_EVIDENCE",
    "MISSING_REQUIRED_DATA",
    "EXPERIMENTAL",
    "NOT_AVAILABLE",
]

ALLOWED_CAPABILITY_STATUSES: tuple[str, ...] = (
    "AVAILABLE",
    "AVAILABLE_WITH_LIMITATIONS",
    "INSUFFICIENT_EVIDENCE",
    "MISSING_REQUIRED_DATA",
    "EXPERIMENTAL",
    "NOT_AVAILABLE",
)


@dataclass(frozen=True)
class CapabilityEntry:
    """Single subsystem availability & scientific-caveat descriptor."""

    capability_id: str
    status: CapabilityStatus
    executed: bool
    reason: str
    limitations: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.status not in ALLOWED_CAPABILITY_STATUSES:
            raise ValueError(f"Invalid capability status: {self.status}")

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def discover_capabilities(
    *,
    mode: str,
    georeferenced: bool,
    dem_available: bool,
    coverage_available: bool,
    g1_passed: bool,
    calibration_applicable: bool,
    detectability_supported: bool,
    uncertainty_executed: bool,
    photometry_executed: bool,
    solar_geometry_available: bool,
    population_executed: bool,
    population_validation_status: str | None,
    has_human_revisions: bool,
) -> dict[str, Any]:
    """Compute machine-readable capability matrix distinguishing execution vs scientific validity."""
    entries: dict[str, CapabilityEntry] = {}

    entries["geospatial_registration"] = CapabilityEntry(
        capability_id="geospatial_registration",
        status="AVAILABLE" if (georeferenced and coverage_available) else ("AVAILABLE_WITH_LIMITATIONS" if georeferenced else "MISSING_REQUIRED_DATA"),
        executed=True,
        reason="Georeferenced Lunar CRS (`IAU_2015:30100`) verified." if georeferenced else "Image-local pixel mode only.",
        limitations=() if coverage_available else ("No discrete coverage mask provided; observed mask reflects source imagery only.",),
    )

    entries["ai_perception"] = CapabilityEntry(
        capability_id="ai_perception",
        status="AVAILABLE" if g1_passed else "AVAILABLE_WITH_LIMITATIONS",
        executed=True,
        reason="G1 validated detector active." if g1_passed else "Fallback checkpoint active; Stage 02 Gate G1 has NOT passed.",
        limitations=() if calibration_applicable else ("Confidence score uncalibrated or profile/checkpoint mismatch.",),
    )

    entries["physical_measurements"] = CapabilityEntry(
        capability_id="physical_measurements",
        status="AVAILABLE_WITH_LIMITATIONS" if not dem_available else "AVAILABLE_WITH_LIMITATIONS",
        executed=True,
        reason="2D planar polygon geometry & AEQD diameters computed; boulder heights remain null without verified shadow/stereo inversion.",
        limitations=("DEM slope unavailable." if not dem_available else "DEM resolution is coarser than orthomosaic boulder footprints; height_m remains null.",),
    )

    entries["dynamic_hazards"] = CapabilityEntry(
        capability_id="dynamic_hazards",
        status="AVAILABLE_WITH_LIMITATIONS" if (not g1_passed or not dem_available) else "AVAILABLE",
        executed=True,
        reason="Dynamic 4-class hazard classification active with conservative detectability safeguards.",
        limitations=(
            "G1 pending &/or terrain/detectability limits hold non-HIGH areas in UNKNOWN cleanly.",
        ),
    )

    if not uncertainty_executed:
        entries["uncertainty_intelligence"] = CapabilityEntry(
            capability_id="uncertainty_intelligence",
            status="NOT_AVAILABLE",
            executed=False,
            reason=f"Skipped because execution mode='{mode}' (requires 'scientific' or 'research').",
        )
    else:
        entries["uncertainty_intelligence"] = CapabilityEntry(
            capability_id="uncertainty_intelligence",
            status="AVAILABLE_WITH_LIMITATIONS" if not detectability_supported else "AVAILABLE",
            executed=True,
            reason="Visibility proxy, empirical detectability registry, measurement bounds, and interval propagation active.",
            limitations=("Empirical detectability below target or G1 pending; interval propagation only (no failure probability).",),
        )

    if not photometry_executed:
        entries["shadow_photometry"] = CapabilityEntry(
            capability_id="shadow_photometry",
            status="NOT_AVAILABLE",
            executed=False,
            reason=f"Optional photometry not requested in mode='{mode}'.",
        )
    elif not solar_geometry_available:
        entries["shadow_photometry"] = CapabilityEntry(
            capability_id="shadow_photometry",
            status="MISSING_REQUIRED_DATA",
            executed=True,
            reason="SOLAR_GEOMETRY_UNAVAILABLE: single-acquisition illumination angles missing or blended multi-orbit mosaic detected; boulder heights preserved null.",
            limitations=("Candidate dark components may still be flagged, but physical height inversion abstained honestly.",),
        )
    else:
        entries["shadow_photometry"] = CapabilityEntry(
            capability_id="shadow_photometry",
            status="EXPERIMENTAL",
            executed=True,
            reason="Conditional shadow height estimation executed under explicit solar geometry assumptions.",
            limitations=("Photometric heights are conditional estimates, not stereo ground truth.",),
        )

    if not population_executed:
        entries["population_modeling"] = CapabilityEntry(
            capability_id="population_modeling",
            status="NOT_AVAILABLE",
            executed=False,
            reason=f"Optional population modeling not requested in mode='{mode}'.",
        )
    elif population_validation_status == "INDEPENDENTLY_VALIDATED":
        entries["population_modeling"] = CapabilityEntry(
            capability_id="population_modeling",
            status="AVAILABLE",
            executed=True,
            reason="Observed SFDs and externally validated population fits available.",
        )
    else:
        entries["population_modeling"] = CapabilityEntry(
            capability_id="population_modeling",
            status="EXPERIMENTAL" if population_validation_status == "EXPERIMENTAL_CONDITIONAL" else "INSUFFICIENT_EVIDENCE",
            executed=True,
            reason=f"Population modeling status='{population_validation_status}'; observed SFDs reliable, unresolved extrapolations unvalidated.",
            limitations=("Detection completeness unestablished & zero co-located <0.3 m/px external validation.",),
        )

    entries["human_verification"] = CapabilityEntry(
        capability_id="human_verification",
        status="AVAILABLE_WITH_LIMITATIONS" if has_human_revisions else "AVAILABLE",
        executed=has_human_revisions,
        reason="Append-only manual review revisions active (immutable baseline AI preserved; reviewer confirmation != ground truth).",
    )

    entries["scientific_export"] = CapabilityEntry(
        capability_id="scientific_export",
        status="AVAILABLE",
        executed=True,
        reason="Strict JSON manifest, SHA-256 verified export packaging & ZIP archiving ready.",
    )

    return {
        "execution_mode": mode,
        "entries": {k: v.to_dict() for k, v in entries.items()},
    }
